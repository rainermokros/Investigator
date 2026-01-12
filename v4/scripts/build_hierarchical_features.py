#!/usr/bin/env python3
"""
V4 Hierarchical Feature Building

Builds features for the 2-tier prediction system:
1. Regime features: 6-month aggregated statistics
2. Strategy features: 5-day short-term features + regime probabilities

This script:
1. Loads data from 4 database views (trades, bid, ask, iv indicators)
2. For each timestamp:
   - Extracts last 6 months → calculates regime features
   - Extracts last 5 days → calculates short-term features
   - Creates targets (regime class + strategy class)
3. Saves parquet files for training

Usage:
    # Build features for all symbols
    python3 v4/scripts/build_hierarchical_features.py

    # Build specific symbol
    python3 v4/scripts/build_hierarchical_features.py --symbols SPY QQQ
"""

import sys
import sqlite3
import argparse
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class HierarchicalFeatureBuilder:
    """Build features for 2-tier prediction system."""

    def __init__(self, db_path='db/sentiment_data.db', output_dir='v4/data/hierarchical'):
        self.db_path = db_path
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True, parents=True)

        # Constants
        self.bars_per_day = 6  # 4-hour intervals
        self.bars_6mo = 180 * self.bars_per_day  # ~6 months = 1,080 bars
        self.bars_5d = 5 * self.bars_per_day  # 5 days = 30 bars
        self.forward_bars_5d = 5 * self.bars_per_day  # 5 days forward = 30 bars

        # Views to load
        self.views = {
            'trades_indicators': 44,
            'bid_indicators': 40,
            'ask_indicators': 40
        }

    def load_view_data(self, symbol, view_name):
        """Load data from a single view."""
        try:
            conn = sqlite3.connect(self.db_path)

            query = f"SELECT * FROM {view_name} WHERE symbol = ? ORDER BY date"
            df = pd.read_sql(query, conn, params=(symbol,))
            conn.close()

            if df.empty:
                return None

            # Process dates
            df['date'] = pd.to_datetime(df['date'], errors='coerce')
            df = df[df['date'].notna()]
            df['date'] = df['date'].dt.tz_localize(None)
            df.set_index('date', inplace=True)
            df = df[~df.index.duplicated(keep='last')]
            df.sort_index(inplace=True)

            return df

        except Exception as e:
            print(f"  ✗ Error loading {view_name}: {e}")
            return None

    def load_all_data(self, symbol):
        """Load data from all views and market data."""
        print(f"\n{'='*70}")
        print(f"LOADING DATA FOR {symbol}")
        print(f"{'='*70}")

        all_data = {}

        # Load indicator views
        for view_name in self.views.keys():
            df = self.load_view_data(symbol, view_name)
            if df is not None:
                all_data[view_name] = df
                print(f"  ✓ {view_name}: {len(df)} rows")
            else:
                print(f"  ✗ {view_name}: No data")

        # Load market data (for targets)
        conn = sqlite3.connect(self.db_path)
        query = "SELECT date, close FROM market_data WHERE symbol = ? ORDER BY date"
        df_market = pd.read_sql(query, conn, params=(symbol,))
        conn.close()

        df_market['date'] = pd.to_datetime(df_market['date'], errors='coerce')
        df_market = df_market[df_market['date'].notna()]
        df_market['date'] = df_market['date'].dt.tz_localize(None)
        df_market.set_index('date', inplace=True)
        df_market = df_market[~df_market.index.duplicated(keep='last')]
        df_market.sort_index(inplace=True)

        all_data['market'] = df_market
        print(f"  ✓ market_data: {len(df_market)} rows")

        if not all_data:
            return None

        # Combine all data
        df_list = [all_data[key] for key in ['trades_indicators', 'bid_indicators', 'ask_indicators']
                   if key in all_data]
        df_combined = pd.concat(df_list, axis=1)
        df_combined = df_combined.loc[:, ~df_combined.columns.duplicated()]

        # Join with market data (drop close if it already exists in indicators)
        if 'close' in df_combined.columns:
            df_combined = df_combined.drop(columns=['close'])
        df_combined = df_combined.join(all_data['market']['close'], how='left')

        print(f"\n✓ Combined features: {df_combined.shape[1] - 1}")  # -1 for close
        print(f"✓ Date range: {df_combined.index[0]} to {df_combined.index[-1]}")
        print(f"✓ Total bars: {len(df_combined)}")

        return df_combined

    def classify_regime(self, returns_6m, volatility_6m):
        """
        Classify market regime based on 6-month return and volatility.

        Regimes:
        0: Bull Calm - Up trend, low volatility
        1: Bull Volatile - Up trend, high volatility
        2: Bear Calm - Down trend, low volatility
        3: Bear Volatile - Down trend, high volatility ⚠️ AVOID
        4: Range Calm - Sideways, low volatility
        5: Range Volatile - Sideways, high volatility
        """
        # Thresholds (tunable)
        trend_threshold = 0.05  # 5% over 6 months
        vol_threshold = 0.15  # 15% annualized volatility

        if returns_6m > trend_threshold:
            trend = "Bull"
        elif returns_6m < -trend_threshold:
            trend = "Bear"
        else:
            trend = "Range"

        if volatility_6m < vol_threshold:
            vol = "Calm"
        else:
            vol = "Volatile"

        regime_map = {
            ("Bull", "Calm"): 0,
            ("Bull", "Volatile"): 1,
            ("Bear", "Calm"): 2,
            ("Bear", "Volatile"): 3,
            ("Range", "Calm"): 4,
            ("Range", "Volatile"): 5
        }

        return regime_map.get((trend, vol), 4)  # Default to Range Calm

    def classify_strategy(self, forward_return_5d):
        """
        Classify best strategy based on 5-day forward return.

        Strategies:
        0: PUT Spread - Strong DOWN
        1: CALL Spread - Strong UP
        2: Iron Condor - Flat/Ranging
        3: Wait - Weak signal
        """
        strong_threshold = 0.01  # 1%
        flat_threshold = 0.005  # 0.5%

        if forward_return_5d < -strong_threshold:
            return 0  # PUT Spread
        elif forward_return_5d > strong_threshold:
            return 1  # CALL Spread
        elif abs(forward_return_5d) < flat_threshold:
            return 2  # Iron Condor
        else:
            return 3  # Wait

    def calculate_regime_features(self, df_history):
        """
        Calculate aggregated features from 6-month history.

        Returns: dict of aggregated statistics
        """
        exclude_cols = ['close', 'symbol']
        feature_cols = [col for col in df_history.columns if col not in exclude_cols]

        regime_features = {}

        # Calculate statistics for each feature
        for col in feature_cols:
            if df_history[col].dtype in ['float64', 'int64']:
                # Basic stats
                regime_features[f'{col}_mean'] = df_history[col].mean()
                regime_features[f'{col}_std'] = df_history[col].std()
                regime_features[f'{col}_min'] = df_history[col].min()
                regime_features[f'{col}_max'] = df_history[col].max()

                # Trend (linear regression slope)
                if len(df_history) >= 10:
                    x = np.arange(len(df_history))
                    y = df_history[col].values
                    try:
                        slope = np.polyfit(x, y, 1)[0]
                        regime_features[f'{col}_trend'] = slope
                    except:
                        regime_features[f'{col}_trend'] = 0
                else:
                    regime_features[f'{col}_trend'] = 0

        return regime_features

    def calculate_shortterm_features(self, df_recent):
        """
        Calculate short-term features from last 5 days.

        Returns: dict of recent statistics (no aggregation, use latest values)
        """
        exclude_cols = ['close', 'symbol']
        feature_cols = [col for col in df_recent.columns if col not in exclude_cols]

        shortterm_features = {}

        # Use latest values + momentum
        for col in feature_cols:
            if df_recent[col].dtype in ['float64', 'int64']:
                # Latest value
                shortterm_features[f'{col}_latest'] = df_recent[col].iloc[-1]

                # Momentum (change over recent period)
                if len(df_recent) >= 5:
                    shortterm_features[f'{col}_momentum_5'] = (
                        df_recent[col].iloc[-1] - df_recent[col].iloc[-5]
                    )

                if len(df_recent) >= 10:
                    shortterm_features[f'{col}_momentum_10'] = (
                        df_recent[col].iloc[-1] - df_recent[col].iloc[-10]
                    )

        return shortterm_features

    def build_features(self, symbol):
        """Build hierarchical features for a symbol."""
        # Load data
        df = self.load_all_data(symbol)
        if df is None:
            return False

        print(f"\n{'='*70}")
        print(f"BUILDING FEATURES FOR {symbol}")
        print(f"{'='*70}")

        # Calculate forward returns
        df['forward_close_5d'] = df['close'].shift(-self.forward_bars_5d)
        df['forward_return_5d'] = df['forward_close_5d'] / df['close'] - 1

        # Calculate 6-month return and volatility for regime target
        df['close_6mo_ago'] = df['close'].shift(self.bars_6mo)
        df['return_6m'] = df['close'] / df['close_6mo_ago'] - 1

        # Calculate rolling volatility (6-month annualized)
        df['returns'] = df['close'].pct_change()
        df['volatility_6m'] = df['returns'].rolling(window=self.bars_6mo).std() * np.sqrt(self.bars_per_day * 252)

        # Remove rows without targets
        df_valid = df.dropna(subset=['forward_return_5d', 'return_6m', 'volatility_6m'])

        print(f"\n✓ Valid samples: {len(df_valid)}")
        print(f"  Need {self.bars_6mo + self.forward_bars_5d} bars to generate one sample")

        if len(df_valid) < 100:
            print(f"✗ Insufficient data: {len(df_valid)} < 100")
            return False

        # Build samples
        regime_features_list = []
        shortterm_features_list = []
        regime_targets = []
        strategy_targets = []
        timestamps = []

        total_samples = len(df_valid)

        for i, (idx, row) in enumerate(df_valid.iterrows()):
            if i % 100 == 0:
                print(f"  Processing: {i}/{total_samples} ({i/total_samples*100:.1f}%)")

            # Get position in full dataframe
            current_pos = df.index.get_loc(idx)

            # Extract 6-month history
            start_pos_6mo = max(0, current_pos - self.bars_6mo)
            df_6mo = df.iloc[start_pos_6mo:current_pos]

            # Extract 5-day recent history
            start_pos_5d = max(0, current_pos - self.bars_5d)
            df_5d = df.iloc[start_pos_5d:current_pos]

            # Calculate features
            regime_feats = self.calculate_regime_features(df_6mo)
            shortterm_feats = self.calculate_shortterm_features(df_5d)

            # Create targets
            regime_target = self.classify_regime(row['return_6m'], row['volatility_6m'])
            strategy_target = self.classify_strategy(row['forward_return_5d'])

            regime_features_list.append(regime_feats)
            shortterm_features_list.append(shortterm_feats)
            regime_targets.append(regime_target)
            strategy_targets.append(strategy_target)
            timestamps.append(idx)

        # Convert to DataFrames
        df_regime = pd.DataFrame(regime_features_list, index=timestamps)
        df_shortterm = pd.DataFrame(shortterm_features_list, index=timestamps)
        df_targets = pd.DataFrame({
            'regime_target': regime_targets,
            'strategy_target': strategy_targets
        }, index=timestamps)

        # Combine
        df_combined = pd.concat([df_regime, df_shortterm, df_targets], axis=1)

        print(f"\n✓ Regime features: {df_regime.shape[1]}")
        print(f"✓ Short-term features: {df_shortterm.shape[1]}")
        print(f"✓ Total features: {df_regime.shape[1] + df_shortterm.shape[1]}")
        print(f"✓ Samples: {len(df_combined)}")

        # Show target distributions
        print(f"\nRegime distribution:")
        regime_labels = ['Bull Calm', 'Bull Volatile', 'Bear Calm', 'Bear Volatile', 'Range Calm', 'Range Volatile']
        for i, label in enumerate(regime_labels):
            count = (df_targets['regime_target'] == i).sum()
            pct = count / len(df_targets) * 100
            print(f"  {label:15} {count:5} ({pct:5.1f}%)")

        print(f"\nStrategy distribution:")
        strategy_labels = ['PUT Spread', 'CALL Spread', 'Iron Condor', 'Wait']
        for i, label in enumerate(strategy_labels):
            count = (df_targets['strategy_target'] == i).sum()
            pct = count / len(df_targets) * 100
            print(f"  {label:15} {count:5} ({pct:5.1f}%)")

        # Save
        output_file = self.output_dir / f"{symbol.lower()}_hierarchical_features.parquet"
        df_combined.to_parquet(output_file)
        print(f"\n✓ Saved: {output_file}")

        return True

    def build_all(self, symbols=None):
        """Build features for all symbols."""
        print("="*70)
        print("V4 HIERARCHICAL FEATURE BUILDING")
        print("="*70)
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"\nParameters:")
        print(f"  6-month window: {self.bars_6mo} bars")
        print(f"  5-day window: {self.bars_5d} bars")
        print(f"  5-day forward: {self.forward_bars_5d} bars")

        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM']

        success_count = 0

        for symbol in symbols:
            if self.build_features(symbol):
                success_count += 1

        # Summary
        print("\n" + "="*70)
        print("BUILD SUMMARY")
        print("="*70)
        print(f"Symbols: {len(symbols)}")
        print(f"Successful: {success_count}")
        print(f"Failed: {len(symbols) - success_count}")
        print(f"Completed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*70)

        return success_count == len(symbols)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='V4 Hierarchical Feature Building'
    )

    parser.add_argument(
        '--symbols',
        nargs='+',
        default=['SPY', 'QQQ', 'IWM'],
        help='Symbols to build for (default: SPY QQQ IWM)'
    )

    parser.add_argument(
        '--db-path',
        type=str,
        default='db/sentiment_data.db',
        help='Database path'
    )

    parser.add_argument(
        '--output-dir',
        type=str,
        default='v4/data/hierarchical',
        help='Output directory'
    )

    args = parser.parse_args()

    # Create builder
    builder = HierarchicalFeatureBuilder(
        db_path=args.db_path,
        output_dir=args.output_dir
    )

    # Build features
    success = builder.build_all(symbols=args.symbols)

    if success:
        print("\n✓ All features built successfully!")
        print("\nNext step: Train models")
        print("  python3 v4/scripts/train_hierarchical_models.py")
        sys.exit(0)
    else:
        print("\n✗ Some features failed to build")
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
