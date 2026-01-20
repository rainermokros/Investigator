"""
Phase 2: Feature Engineering Pipeline

This script performs feature engineering on Delta Lake data:
1. Z-score normalization (lag=1 to prevent data leakage)
2. Technical indicators (trend, momentum, alpha, volume)
3. Write to Delta Lake features tables

Reuses V4's proven feature calculations but uses V5's Delta Lake storage.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta
import logging

import polars as pl
import numpy as np

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v5.config.constants import (
    SQLITE_DB_PATH,
    Z_SCORE_WINDOW,
    Z_SCORE_MIN_PERIODS,
    Z_SCORE_LAG,
    MOMENTUM_DAYS,
    TREND_WINDOWS,
    ALPHA_DAYS,
    VOLUME_DAYS,
    DELTA_TABLES,
    TARGET_SYMBOLS,
)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


class FeatureEngineeringPipeline:
    """
    Feature Engineering Pipeline for Delta Lake data.

    This pipeline:
    1. Reads raw market data from Delta Lake
    2. Calculates z-score normalized features (lag=1 to prevent leakage)
    3. Calculates technical indicators (momentum, trend, alpha, volume)
    4. Writes to Delta Lake features tables
    """

    def __init__(self):
        """Initialize feature engineering pipeline."""
        logger.info("Initializing Feature Engineering Pipeline...")

    def normalize_features_z_score(
        self,
        df: pl.DataFrame,
        columns: list,
        lag: int = Z_SCORE_LAG,
        window: int = Z_SCORE_WINDOW,
        min_periods: int = Z_SCORE_MIN_PERIODS,
    ) -> pl.DataFrame:
        """
        Z-score normalization with lag to prevent data leakage (OPTIMIZED).

        Vectorized implementation - calculates all columns at once.

        Args:
            df: Input DataFrame with features
            columns: List of columns to normalize
            lag: Number of days to shift (default: 1)
            window: Rolling window size (default: 126 days)
            min_periods: Minimum periods (default: 60)

        Returns:
            DataFrame with normalized features
        """
        logger.info(f"  Normalizing {len(columns)} features (z-score, lag={lag}, window={window})")

        # OPTIMIZATION: Vectorized calculation - all columns at once
        # Instead of looping through columns, use list comprehension to build expressions
        normalized_exprs = [
            (
                (pl.col(col) - pl.col(col).rolling_mean(window_size=window, min_samples=min_periods).shift(lag)) /
                pl.col(col).rolling_std(window_size=window, min_samples=min_periods).shift(lag)
            ).alias(f"{col}_zscore")
            for col in columns
        ]

        # Apply all expressions in a single pass
        df = df.with_columns(normalized_exprs)

        logger.info(f"  ✓ Normalized {len(columns)} features (vectorized)")
        return df

    def calculate_momentum_features(
        self,
        df: pl.DataFrame,
        close_col: str = "close",
        volume_col: str = "volume",
    ) -> pl.DataFrame:
        """
        Calculate momentum features (1-10 days) (OPTIMIZED).
        momentum_d = (close_t - close_t-d) / close_t-d

        Vectorized implementation - all features calculated at once.

        Args:
            df: DataFrame with 'date' and close/volume columns

        Returns:
            DataFrame with momentum features
        """
        logger.info("  Calculating momentum features (1-10 days)")

        df = df.sort("date")

        # OPTIMIZATION: Vectorized calculation - all momentum features at once
        momentum_exprs = [
            (
                (pl.col(close_col) - pl.col(close_col).shift(days)) /
                pl.col(close_col).shift(days)
            ).alias(f"momentum_{days}d")
            for days in MOMENTUM_DAYS
        ]

        # Apply all expressions in a single pass
        df = df.with_columns(momentum_exprs)

        logger.info(f"  ✓ Calculated {len(MOMENTUM_DAYS)} momentum features (vectorized)")
        return df

    def calculate_trend_features(
        self,
        df: pl.DataFrame,
        close_col: str = "close",
    ) -> pl.DataFrame:
        """
        Calculate trend features (Z-score with various windows) (OPTIMIZED).

        trend_z_10, trend_z_20, ..., trend_z_100

        Vectorized implementation - all features calculated at once.
        """
        logger.info(f"  Calculating trend features (windows: {TREND_WINDOWS})")

        df = df.sort("date")

        # OPTIMIZATION: Vectorized calculation - all trend features at once
        trend_exprs = [
            (
                (pl.col(close_col) - pl.col(close_col).rolling_mean(window_size=window, min_samples=window).shift(1)) /
                pl.col(close_col).rolling_std(window_size=window, min_samples=window).shift(1)
            ).alias(f"trend_z_{window}")
            for window in TREND_WINDOWS
        ]

        # Apply all expressions in a single pass
        df = df.with_columns(trend_exprs)

        logger.info(f"  ✓ Calculated {len(TREND_WINDOWS)} trend features (vectorized)")
        return df

    def calculate_alpha_features(
        self,
        df: pl.DataFrame,
        iv_col: str = "iv_close",
    ) -> pl.DataFrame:
        """
        Calculate alpha features (IV changes 1-10 days) (OPTIMIZED).

        alpha_d = IV_t - IV_t-d

        Vectorized implementation - all features calculated at once.
        """
        logger.info(f"  Calculating alpha features ({len(ALPHA_DAYS)} days)")

        df = df.sort("date")

        # OPTIMIZATION: Vectorized calculation - all alpha features at once
        alpha_exprs = [
            (pl.col(iv_col) - pl.col(iv_col).shift(days)).alias(f"alpha_{days}d")
            for days in ALPHA_DAYS
        ]

        # Apply all expressions in a single pass
        df = df.with_columns(alpha_exprs)

        logger.info(f"  ✓ Calculated {len(ALPHA_DAYS)} alpha features (vectorized)")
        return df

    def calculate_volume_features(
        self,
        df: pl.DataFrame,
        close_col: str = "close",
        volume_col: str = "volume",
    ) -> pl.DataFrame:
        """
        Calculate volume ratio features (1-10 days) (OPTIMIZED).

        volume_ratio_d = volume_t / volume_avg (rolling window)

        Vectorized implementation - all features calculated at once.

        Args:
            df: DataFrame with date, close, volume columns

        Returns:
            DataFrame with volume features
        """
        logger.info(f"  Calculating volume features ({len(VOLUME_DAYS)} days)")

        df = df.sort("date")

        # OPTIMIZATION: Vectorized calculation - all volume features at once
        volume_exprs = [
            (
                pl.col(volume_col) /
                pl.col(volume_col).shift(1).rolling_mean(window_size=days, min_samples=days)
            ).alias(f"volume_ratio_{days}d")
            for days in VOLUME_DAYS
        ]

        # Apply all expressions in a single pass
        df = df.with_columns(volume_exprs)

        logger.info(f"  ✓ Calculated {len(VOLUME_DAYS)} volume features (vectorized)")
        return df

    def aggregate_to_daily(self, symbol: str, df: pl.DataFrame) -> pl.DataFrame:
        """
        Aggregate intraday data to daily OHLCV data.

        Args:
            symbol: Symbol to aggregate
            df: DataFrame with timestamped data

        Returns:
            DataFrame with daily OHLCV data
        """
        logger.info(f"Aggregating to daily OHLCV for {symbol}")

        # Date column is already a Date type, no conversion needed

        # Aggregate to daily using last close, max high, min low, sum volume
        df_daily = df.group_by("date").agg([
            pl.col("close").last().alias("close"),
            pl.col("high").max().alias("high"),
            pl.col("low").min().alias("low"),
            pl.col("volume").sum().alias("volume"),
            pl.col("average").mean().alias("average"),
            pl.col("bar_count").sum().alias("bar_count"),
        ])

        # Add symbol column
        df_daily = df_daily.with_columns([
            pl.lit(symbol).alias("symbol")
        ])

        logger.info(f"  ✓ Aggregated to {len(df_daily)} daily bars")
        return df_daily

    def run_feature_pipeline(self, symbols: list[str] = None):
        """
        Run complete feature engineering pipeline.

        Args:
            symbols: List of symbols to process (default: TARGET_SYMBOLS)
        """
        print("=" * 70)
        print("Phase 2: Feature Engineering Pipeline")
        print("=" * 70)
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        if symbols is None:
            symbols = TARGET_SYMBOLS

        print(f"Target symbols: {', '.join(symbols)}")

        # Process each symbol
        for symbol in symbols:
            print("\n" + "=" * 70)
            print(f"Processing {symbol}")
            print("=" * 70)

            try:
                # 1. Read raw market data from Delta Lake
                print(f"\n1. Reading market data from Delta Lake...")
                df = self.read_market_data(symbol)

                if df is None or df.is_empty():
                    print(f"  ⚠ No data found for {symbol}")
                    continue

                print(f"  ✓ Read {len(df)} rows")
                print(f"     Date range: {df['date'].min()} to {df['date'].max()}")

            except Exception as e:
                logger.error(f"✗ Error reading data for {symbol}: {e}")
                continue

            # 2. Aggregate to daily OHLCV if needed
            try:
                if len(df) > 1000:  # Only aggregate if intraday data
                    print(f"\n2. Aggregating to daily OHLCV...")
                    df_daily = self.aggregate_to_daily(symbol, df)

                    # Replace df with daily data
                    df = df_daily
                    print(f"  ✓ Aggregated to {len(df_daily)} daily bars")
                    print(f"     Date range: {df['date'].min()} to {df['date'].max()}")
                else:
                    print(f"\n2. Already daily data ({len(df)} rows), skipping aggregation")

            except Exception as e:
                logger.error(f"✗ Error aggregating for {symbol}: {e}")
                continue

            # 3. Normalize features (z-score, lag=1)
            try:
                print(f"\n3. Calculating z-score normalized features...")

                # Select numeric columns (excluding date and symbol)
                numeric_cols = [
                    col for col in ["close", "volume", "open", "high", "low", "average", "bar_count"]
                    if col in df.columns
                ]

                if numeric_cols:
                    df = self.normalize_features_z_score(
                        df,
                        columns=numeric_cols,
                        lag=Z_SCORE_LAG,
                        window=Z_SCORE_WINDOW,
                        min_periods=Z_SCORE_MIN_PERIODS,
                    )
                    print(f"  ✓ Normalized {len(numeric_cols)} features")
                else:
                    print("  ⚠ No numeric columns found")

            except Exception as e:
                logger.error(f"✗ Error normalizing features for {symbol}: {e}")

            # 4. Calculate momentum features
            try:
                print(f"\n4. Calculating momentum features...")
                df = self.calculate_momentum_features(df)
                print(f"  ✓ Calculated 10 momentum features")

            except Exception as e:
                logger.error(f"✗ Error calculating momentum for {symbol}: {e}")

            # 5. Calculate trend features
            try:
                print(f"\n5. Calculating trend features...")
                df = self.calculate_trend_features(df)
                print(f"  ✓ Calculated {len(TREND_WINDOWS)} trend features")

            except Exception as e:
                logger.error(f"✗ Error calculating trend for {symbol}: {e}")

            # 6. Calculate alpha features (IV features)
            try:
                if "iv_close" in df.columns:
                    print(f"\n6. Calculating alpha features...")
                    df = self.calculate_alpha_features(df)
                    print(f"  ✓ Calculated {len(ALPHA_DAYS)} alpha features")
                else:
                    print("\n6. No iv_close column found, skipping alpha features")

            except Exception as e:
                logger.error(f"✗ Error calculating alpha for {symbol}: {e}")

            # 7. Calculate volume features
            try:
                print(f"\n7. Calculating volume features...")
                df = self.calculate_volume_features(df)
                print(f"  ✓ Calculated {len(VOLUME_DAYS)} volume features")

            except Exception as e:
                logger.error(f"✗ Error calculating volume for {symbol}: {e}")

            # 8. Save features to Delta Lake
            if not df.is_empty() and len(df.columns) > 2:
                print(f"\n8. Saving features to Delta Lake...")
                self.save_features_to_deltalake(df, symbol)
                print(f"  ✓ Saved features to Delta Lake")
            else:
                print(f"\n✗ No features generated for {symbol}")

        print("\n" + "=" * 70)
        print("Feature Engineering Pipeline Complete")
        print("=" * 70)
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    def read_market_data(self, symbol: str) -> pl.DataFrame:
        """
        Read market data from Delta Lake for a symbol.

        Args:
            symbol: Symbol to read data for

        Returns:
            DataFrame with market data
        """
        import deltalake as dl

        try:
            from v5.utils.delta_writer import MarketDataDailyWriter

            writer = MarketDataDailyWriter()

            if not writer.table_exists():
                logger.error(f"Table not found: {writer.table_path}")
                return None

            # Read all data for symbol (TRADES and AGGTRADES)
            df = pl.from_pandas(
                dl.DeltaTable(str(writer.table_path)).to_pandas(
                    filters=[
                        ('symbol', '=', symbol),
                        ('what_to_show', 'in', ['TRADES', 'AGGTRADES'])
                    ]
                )
            )

            if df.is_empty():
                logger.warning(f"No data found for {symbol}")
                return None

            logger.info(f"  Read {len(df)} rows from Delta Lake")

            # Date column is already date32 type, no conversion needed
            # Just ensure it's the right type
            if df["date"].dtype != pl.Date:
                df = df.with_columns([
                    pl.col("date").str.strptime(pl.Date, "%Y-%m-%d").alias("date")
                ])

            return df

        except Exception as e:
            logger.error(f"Failed to read market data for {symbol}: {e}")
            return None

    def save_features_to_deltalake(
        self,
        df: pl.DataFrame,
        symbol: str,
    ):
        """
        Save features to Delta Lake with proper schema.

        Args:
            df: DataFrame with features
            symbol: Symbol to save features for
        """
        import deltalake as dl
        import pyarrow as pa

        try:
            # Get all feature columns (exclude date and symbol)
            feature_cols = [col for col in df.columns if col not in ["date", "symbol"]]

            if not feature_cols:
                logger.warning(f"No feature columns found in data for {symbol}")
                return

            # Select date, symbol, and all feature columns
            df_features = df.select(["date", "symbol"] + feature_cols)

            # Build schema dynamically based on available features
            schema_fields = [
                ("date", pa.date32()),
                ("symbol", pa.string()),
            ]

            # Add float fields for each feature column
            for col in feature_cols:
                schema_fields.append((col, pa.float64()))

            schema = pa.schema(schema_fields)

            # Write to Delta Lake using deltalake directly
            table_path = str(DELTA_TABLES["features_technical"])

            # Convert to pandas for writing
            df_pandas = df_features.to_pandas()

            # Use deltalake write API (schema is inferred from dataframe)
            dl.write_deltalake(
                table_path,
                df_pandas,
                mode="append",
                partition_by=["date"],
            )

            logger.info(f"✓ Saved {len(df_features)} features to Delta Lake for {symbol}")

        except Exception as e:
            logger.error(f"✗ Failed to save features for {symbol}: {e}")
            import traceback
            traceback.print_exc()


if __name__ == "__main__":
    # Run pipeline
    pipeline = FeatureEngineeringPipeline()
    pipeline.run_feature_pipeline(symbols=TARGET_SYMBOLS)

    print("\n✓ Feature Engineering Pipeline Complete!")
