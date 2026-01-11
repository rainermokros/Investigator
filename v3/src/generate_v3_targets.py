#!/usr/bin/env python3
"""
V3 Target Generator - Creates 3 Targets for Ensemble Models

Based on V3 spec PDF, this script generates:

1. REGIME_TARGET (Monthly Regime - 24-Day Rolling Window)
   - Bullish (1): Price > 1.0 Z-Score AND 24-day SMA slope positive
   - Bearish (-1): Price < -1.0 Z-Score AND 24-day SMA slope negative
   - Neutral (0): Within ±1.0 Z-Score of 6-month mean

2. MACRO_FILTER (6-Month Z-Score)
   - Z = (Price_current - μ_126d) / σ_126d
   - Extreme Overbought: Z > 2.0
   - Extreme Oversold: Z < -2.0
   - Fair Value: -2.0 ≤ Z ≤ 2.0

3. SHORT_DELTA_TARGET (5-Day Forward Signal)
   - Bullish (1): Price at t+5 > +0.5% AND (Zt > 1.0 OR slope positive)
   - Bearish (-1): Price at t+5 > -0.5% AND (Zt < -1.0 OR slope negative)
   - Neutral (0): Within ±0.5% OR |Zt| ≤ 1.0

Output:
  - final_features_all_targets.parquet (UPDATED with 3 new targets)

Usage:
  python3 v3/src/generate_v3_targets.py --asset SPY
  python3 v3/src/generate_v3_targets.py --asset QQQ
  python3 v3/src/generate_v3_targets.py --asset IWM
"""

import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import argparse
from pathlib import Path
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class V3TargetGenerator:
    """
    Generate 3 targets for V3 ensemble models based on V3 spec PDF.
    """

    def __init__(self, db_path='db/sentiment_data.db', asset='QQQ'):
        """
        Initialize target generator.

        Args:
            db_path: Path to V2 database
            asset: Asset symbol (SPY, QQQ, IWM)
        """
        self.db_path = db_path
        self.asset = asset.upper()
        self.what_to_show = 'TRADES'

        logger.info(f"Initializing V3 Target Generator for {self.asset}")

    def load_price_data(self):
        """
        Load daily OHLCV data from V2 database.

        Returns:
            DataFrame with price data
        """
        logger.info(f"Loading {self.asset} price data from database...")

        conn = sqlite3.connect(self.db_path)

        query = """
        SELECT date, open, high, low, close, volume
        FROM market_data
        WHERE symbol = ?
          AND what_to_show = ?
        ORDER BY date
        """

        df = pd.read_sql_query(query, conn, params=[self.asset, self.what_to_show])
        conn.close()

        # Convert to datetime (handle various date formats with timezone)
        # Use errors='coerce' to handle problematic dates
        df['date'] = pd.to_datetime(df['date'], errors='coerce')

        # Drop any rows with NaT (not a time) due to parsing errors
        df = df.dropna(subset=['date'])

        # Remove timezone info for consistency
        if df['date'].dt.tz is not None:
            df['date'] = df['date'].dt.tz_localize(None)

        df = df.set_index('date').sort_index()

        logger.info(f"✓ Loaded {len(df)} daily bars")
        logger.info(f"  Date range: {df.index.min()} to {df.index.max()}")

        return df

    def calculate_z_score(self, df, window=126):
        """
        Calculate Z-Score (Macro Filter).

        Z = (Price_current - μ_126d) / σ_126d

        Args:
            df: Price DataFrame
            window: Rolling window (default 126 days = 6 months)

        Returns:
            Series with Z-Score values
        """
        logger.info(f"Calculating {window}-day Z-Score (Macro Filter)...")

        # Calculate rolling mean and std
        rolling_mean = df['close'].rolling(window=window, min_periods=window).mean()
        rolling_std = df['close'].rolling(window=window, min_periods=window).std()

        # Calculate Z-Score
        z_score = (df['close'] - rolling_mean) / rolling_std

        # Statistics
        logger.info(f"  Z-Score range: {z_score.min():.2f} to {z_score.max():.2f}")
        logger.info(f"  |Z| > 2.0: {(np.abs(z_score) > 2.0).sum()} days")
        logger.info(f"  |Z| ≤ 1.0: {(np.abs(z_score) <= 1.0).sum()} days")

        return z_score

    def calculate_slope(self, df, window=24):
        """
        Calculate 24-day linear regression slope.

        Args:
            df: Price DataFrame
            window: Rolling window (default 24 days)

        Returns:
            Series with slope values
        """
        logger.info(f"Calculating {window}-day slope (Monthly Regime)...")

        def linear_regression_slope(series):
            """Calculate slope of linear regression."""
            x = np.arange(len(series))
            y = series.values
            if len(x) < 2:
                return np.nan
            slope = np.polyfit(x, y, 1)[0]
            # Normalize by mean to make it comparable across prices
            return slope / series.mean() if series.mean() != 0 else 0

        slope = df['close'].rolling(window=window, min_periods=window).apply(linear_regression_slope)

        logger.info(f"  Slope range: {slope.min():.6f} to {slope.max():.6f}")
        logger.info(f"  Positive slope: {(slope > 0).sum()} days")
        logger.info(f"  Negative slope: {(slope < 0).sum()} days")

        return slope

    def calculate_future_return(self, df, days=5):
        """
        Calculate future return (price change t+days).

        Args:
            df: Price DataFrame
            days: Days forward (default 5)

        Returns:
            Series with future returns
        """
        logger.info(f"Calculating {days}-day forward return...")

        # Calculate future return: (Price[t+days] - Price[t]) / Price[t]
        future_return = df['close'].shift(-days) / df['close'] - 1

        # Remove last 5 days (no future data)
        future_return = future_return.iloc[:-days]

        logger.info(f"  Future return range: {future_return.min()*100:.2f}% to {future_return.max()*100:.2f}%")
        logger.info(f"  Mean: {future_return.mean()*100:.2f}%")

        return future_return

    def generate_regime_target(self, z_score, slope):
        """
        Generate REGIME_TARGET (Monthly Regime - 24-Day Rolling Window).

        Rules (XGBoost binary classes [0, 1]):
        - Bullish (1): Price > 1.0 Z-Score AND 24-day SMA slope positive
        - Bearish (0): Price < -1.0 Z-Score AND 24-day SMA slope negative
        - Neutral (excluded): Within ±1.0 Z-Score of 6-month mean

        Note: Using [0, 1] for XGBoost binary classification compatibility.
        0 = Bearish/DOWN, 1 = Bullish/UP

        Args:
            z_score: Z-Score series
            slope: Slope series

        Returns:
            Series with regime targets (0, 1, or NaN for neutral)
        """
        logger.info("Generating REGIME_TARGET (Monthly Regime)...")

        # Initialize with NaN (neutral will be excluded)
        regime_target = pd.Series(np.nan, index=z_score.index)

        # Bullish: Z > 1.0 AND slope positive
        bullish_mask = (z_score > 1.0) & (slope > 0)
        regime_target[bullish_mask] = 1

        # Bearish: Z < -1.0 AND slope negative
        bearish_mask = (z_score < -1.0) & (slope < 0)
        regime_target[bearish_mask] = 0

        # Neutral remains NaN (will be excluded from binary training)

        # Statistics
        valid_count = regime_target.notna().sum()
        logger.info(f"  Bullish (1): {(regime_target == 1).sum()} ({(regime_target == 1).sum()/valid_count*100:.1f}% of valid)")
        logger.info(f"  Bearish (0): {(regime_target == 0).sum()} ({(regime_target == 0).sum()/valid_count*100:.1f}% of valid)")
        logger.info(f"  Neutral (excluded): {regime_target.isna().sum()} ({regime_target.isna().sum()/len(regime_target)*100:.1f}%)")
        logger.info(f"  Total valid samples: {valid_count}")

        return regime_target

    def generate_macro_filter(self, z_score):
        """
        Generate MACRO_FILTER (6-Month Z-Score).

        Returns:
            Series with macro filter categories
        """
        logger.info("Generating MACRO_FILTER (6-Month Z-Score)...")

        # Categorize Z-Score
        macro_filter = pd.Series('FAIR_VALUE', index=z_score.index)
        macro_filter[z_score > 2.0] = 'EXTREME_OVERBOUGHT'
        macro_filter[z_score < -2.0] = 'EXTREME_OVERSOLD'

        # Statistics
        logger.info(f"  Extreme Overbought: {(macro_filter == 'EXTREME_OVERBOUGHT').sum()} ({(macro_filter == 'EXTREME_OVERBOUGHT').sum()/len(macro_filter)*100:.1f}%)")
        logger.info(f"  Fair Value: {(macro_filter == 'FAIR_VALUE').sum()} ({(macro_filter == 'FAIR_VALUE').sum()/len(macro_filter)*100:.1f}%)")
        logger.info(f"  Extreme Oversold: {(macro_filter == 'EXTREME_OVERSOLD').sum()} ({(macro_filter == 'EXTREME_OVERSOLD').sum()/len(macro_filter)*100:.1f}%)")

        return macro_filter

    def generate_short_delta_target(self, df, z_score, slope, future_return):
        """
        Generate SHORT_DELTA_TARGET (5-Day Forward Signal).

        Rules (XGBoost binary classes [0, 1]):
        - Bullish (1): Price at t+5 > +0.5% AND (Zt > 1.0 OR slope positive)
        - Bearish (0): Price at t+5 > -0.5% AND (Zt < -1.0 OR slope negative)
        - Neutral (excluded): Within ±0.5% OR |Zt| ≤ 1.0

        Note: Using [0, 1] for XGBoost binary classification compatibility.
        0 = Bearish/DOWN, 1 = Bullish/UP

        Args:
            df: Price DataFrame
            z_score: Z-Score series
            slope: Slope series
            future_return: Future return series

        Returns:
            Series with short delta targets (0, 1, or NaN for neutral)
        """
        logger.info("Generating SHORT_DELTA_TARGET (5-Day Forward Signal)...")

        # Initialize with NaN (neutral will be excluded)
        short_delta_target = pd.Series(np.nan, index=future_return.index)

        # Thresholds
        return_threshold = 0.005  # ±0.5%
        z_threshold = 1.0

        # Bullish: Future return > 0.5% AND (Z > 1.0 OR slope positive)
        bullish_mask = (future_return > return_threshold) & ((z_score > z_threshold) | (slope > 0))
        short_delta_target[bullish_mask] = 1

        # Bearish: Future return < -0.5% AND (Z < -1.0 OR slope negative)
        bearish_mask = (future_return < -return_threshold) & ((z_score < -z_threshold) | (slope < 0))
        short_delta_target[bearish_mask] = 0

        # Neutral remains NaN (will be excluded from binary training)

        # Statistics
        valid_count = short_delta_target.notna().sum()
        logger.info(f"  Bullish (1): {(short_delta_target == 1).sum()} ({(short_delta_target == 1).sum()/valid_count*100:.1f}% of valid)")
        logger.info(f"  Bearish (0): {(short_delta_target == 0).sum()} ({(short_delta_target == 0).sum()/valid_count*100:.1f}% of valid)")
        logger.info(f"  Neutral (excluded): {short_delta_target.isna().sum()} ({short_delta_target.isna().sum()/len(short_delta_target)*100:.1f}%)")
        logger.info(f"  Total valid samples: {valid_count}")

        return short_delta_target

    def generate_targets(self):
        """
        Generate all 3 targets for V3.

        Returns:
            DataFrame with original data + 3 new targets
        """
        logger.info("="*70)
        logger.info(f"V3 TARGET GENERATOR - {self.asset}")
        logger.info("="*70)

        # 1. Load price data
        df = self.load_price_data()

        # 2. Calculate indicators
        z_score = self.calculate_z_score(df, window=126)
        slope = self.calculate_slope(df, window=24)
        future_return = self.calculate_future_return(df, days=5)

        # 3. Generate targets
        regime_target = self.generate_regime_target(z_score, slope)
        macro_filter = self.generate_macro_filter(z_score)
        short_delta_target = self.generate_short_delta_target(df, z_score, slope, future_return)

        # 4. Combine into DataFrame
        targets_df = pd.DataFrame({
            f'{self.asset}_close': df['close'],
            f'{self.asset}_z_score_126d': z_score,
            f'{self.asset}_slope_24d': slope,
            f'{self.asset}_future_return_5d': future_return,
            f'{self.asset}_regime_target': regime_target,
            f'{self.asset}_macro_filter': macro_filter,
            f'{self.asset}_short_delta_target': short_delta_target
        })

        # Drop NaN rows (last 5 days with no future data)
        targets_df = targets_df.dropna()

        logger.info(f"\n✓ Generated {len(targets_df)} target rows")
        logger.info(f"  Date range: {targets_df.index.min()} to {targets_df.index.max()}")

        return targets_df

    def save_targets(self, targets_df, output_path='final_features_all_targets.parquet'):
        """
        Merge targets with existing features and save.

        Args:
            targets_df: DataFrame with 3 targets
            output_path: Path to save merged features
        """
        logger.info(f"\nSaving targets to {output_path}...")

        # Check if file exists
        if Path(output_path).exists():
            logger.info(f"  Loading existing features from {output_path}...")
            existing_df = pd.read_parquet(output_path)

            # Remove existing asset-specific columns to avoid duplicates
            asset_cols = [col for col in existing_df.columns if col.startswith(f'{self.asset}_')]
            if asset_cols:
                logger.info(f"  Removing {len(asset_cols)} existing {self.asset} columns to avoid duplicates")
                existing_df = existing_df.drop(columns=asset_cols)

            # Merge on date index
            merged_df = pd.concat([existing_df, targets_df], axis=1)

            logger.info(f"  ✓ Merged shape: {merged_df.shape}")
        else:
            logger.warning(f"  File {output_path} not found, creating new...")
            merged_df = targets_df

        # Save to parquet
        merged_df.to_parquet(output_path)

        logger.info(f"✓ Saved to {output_path}")

        # Show target statistics
        target_col = f'{self.asset}_regime_target'
        if target_col in merged_df.columns:
            logger.info(f"\n  {target_col} statistics:")
            logger.info(f"    Valid (non-NaN): {merged_df[target_col].notna().sum()}")
            logger.info(f"    Bullish (1): {(merged_df[target_col] == 1).sum()}")
            logger.info(f"    Bearish (0): {(merged_df[target_col] == 0).sum()}")
            logger.info(f"    Neutral (NaN): {merged_df[target_col].isna().sum()}")

        return merged_df


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Generate V3 targets for ensemble models'
    )
    parser.add_argument(
        '--asset',
        type=str,
        required=True,
        choices=['SPY', 'QQQ', 'IWM'],
        help='Asset symbol (SPY, QQQ, or IWM)'
    )
    parser.add_argument(
        '--db-path',
        type=str,
        default='db/sentiment_data.db',
        help='Path to V2 database'
    )
    parser.add_argument(
        '--output',
        type=str,
        default='final_features_all_targets.parquet',
        help='Output parquet file path'
    )

    args = parser.parse_args()

    # Generate targets
    generator = V3TargetGenerator(db_path=args.db_path, asset=args.asset)
    targets_df = generator.generate_targets()

    # Save to parquet
    generator.save_targets(targets_df, output_path=args.output)

    logger.info(f"\n✓ Target generation complete for {args.asset}")
    logger.info(f"\nNext steps:")
    logger.info(f"  1. Generate targets for other assets: --asset SPY, --asset IWM")
    logger.info(f"  2. Train V3 models: python3 v3/src/train_v3_models.py")


if __name__ == '__main__':
    main()
