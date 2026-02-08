"""
Derived Statistics Delta Lake Table

This module provides Delta Lake persistence for derived market statistics
that don't require real-time updates. Includes IV ranges, percentiles,
Greeks statistics, and other calculated metrics.

Key features:
- DerivedStatisticsTable: Delta Lake table for derived metrics
- Partitioned by symbol and date for efficient queries
- Daily updates (not real-time)
- Supports historical analysis and backtesting
"""

from datetime import date, datetime
from pathlib import Path
from typing import List, Optional

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger


class DerivedStatisticsTable:
    """
    Delta Lake table for derived market statistics with daily updates.

    Schema:
    - date: Date of the statistics (primary key component)
    - symbol: Underlying symbol (SPY, QQQ, IWM)
    - iv_min: Minimum IV for the day
    - iv_max: Maximum IV for the day
    - iv_mean: Mean IV for the day
    - iv_median: Median IV for the day
    - iv_std: Standard deviation of IV
    - iv_p25: 25th percentile of IV
    - iv_p75: 75th percentile of IV
    - iv_rank_30d: IV rank over 30 days
    - iv_rank_60d: IV rank over 60 days
    - iv_rank_90d: IV rank over 90 days
    - iv_percentile_1y: IV percentile over 1 year
    - delta_mean: Mean delta for the day
    - gamma_mean: Mean gamma for the day
    - theta_mean: Mean theta for the day
    - vega_mean: Mean vega for the day
    - volume_total: Total option volume for the day
    - open_interest_total: Total open interest for the day
    - put_call_ratio: Put/call volume ratio
    - atm_iv_mean: Mean IV of ATM options
    - otom_iv_mean: Mean IV of OTM options
    - itm_iv_mean: Mean IV of ITM options
    - term_structure_slope: IV slope across expirations
    - vix_close: VIX closing value
    - underlying_close: Underlying closing price
    - underlying_return: Daily return
    - volatility_20d: 20-day realized volatility
    - trend_20d: 20-day trend (SMA slope)
    - regime: Market regime (low_vol, high_vol, trending, range_bound)
    - updated_at: Timestamp when statistics were calculated

    Partitioning:
    - symbol: Partition by underlying symbol
    - yearmonth: Partition by year-month for efficient querying
    """

    def __init__(self, table_path: str = "data/lake/derived_statistics"):
        """
        Initialize derived statistics table.

        Args:
            table_path: Path to Delta Lake table (default: data/lake/derived_statistics)
        """
        self.table_path = Path(table_path)
        self._ensure_table_exists()

    def _ensure_table_exists(self) -> None:
        """Create table if it doesn't exist."""
        if DeltaTable.is_deltatable(str(self.table_path)):
            return

        # Schema for derived statistics
        schema = pl.Schema({
            'date': pl.Date,
            'symbol': pl.String,
            'iv_min': pl.Float64,
            'iv_max': pl.Float64,
            'iv_mean': pl.Float64,
            'iv_median': pl.Float64,
            'iv_std': pl.Float64,
            'iv_p25': pl.Float64,
            'iv_p75': pl.Float64,
            'iv_rank_30d': pl.Float64,
            'iv_rank_60d': pl.Float64,
            'iv_rank_90d': pl.Float64,
            'iv_percentile_1y': pl.Float64,
            'delta_mean': pl.Float64,
            'gamma_mean': pl.Float64,
            'theta_mean': pl.Float64,
            'vega_mean': pl.Float64,
            'volume_total': pl.Int64,
            'open_interest_total': pl.Int64,
            'put_call_ratio': pl.Float64,
            'atm_iv_mean': pl.Float64,
            'otom_iv_mean': pl.Float64,
            'itm_iv_mean': pl.Float64,
            'term_structure_slope': pl.Float64,
            'vix_close': pl.Float64,
            'underlying_close': pl.Float64,
            'underlying_return': pl.Float64,
            'volatility_20d': pl.Float64,
            'trend_20d': pl.Float64,
            'regime': pl.String,
            'updated_at': pl.Datetime("us"),
            'yearmonth': pl.Int32,  # For partitioning
        })

        # Create empty table
        empty_df = pl.DataFrame(schema=schema)
        write_deltalake(
            str(self.table_path),
            empty_df.limit(0),
            mode="overwrite",
            partition_by=["symbol", "yearmonth"]
        )

        logger.info(f"✓ Created Delta Lake table: {self.table_path}")

    def get_table(self) -> DeltaTable:
        """Get DeltaTable instance."""
        return DeltaTable(str(self.table_path))

    def write_statistics(self, stats_df: pl.DataFrame) -> int:
        """
        Write derived statistics with idempotent deduplication.

        Deduplication key: date + symbol

        Args:
            stats_df: Polars DataFrame with statistics

        Returns:
            int: Number of statistics written
        """
        if len(stats_df) == 0:
            return 0

        # Add yearmonth for partitioning
        stats_df = stats_df.with_columns([
            pl.col("date").dt.strftime("%Y%m").cast(pl.Int32).alias("yearmonth")
        ])

        # Use overwrite mode for idempotent writes
        # DeltaTable will handle merging with existing data
        dt = self.get_table()

        # Check for existing data for these dates/symbols
        existing_df = pl.from_pandas(dt.to_pandas()).select(['date', 'symbol'])

        # Filter to only new/updated records
        new_stats = stats_df.join(
            existing_df,
            on=['date', 'symbol'],
            how='anti'
        )

        if len(new_stats) > 0:
            write_deltalake(
                str(self.table_path),
                new_stats,
                mode="append"
            )
            logger.info(
                f"✓ Wrote {len(new_stats)} daily statistics records "
                f"(skipped {len(stats_df) - len(new_stats)} duplicates)"
            )
        else:
            logger.debug("No new statistics to write (all duplicates)")

        return len(new_stats)

    def overwrite_day(self, stats_df: pl.DataFrame) -> None:
        """
        Overwrite statistics for a specific day (idempotent update).

        Args:
            stats_df: Polars DataFrame with statistics for one day
        """
        if len(stats_df) == 0:
            return

        # Add yearmonth for partitioning
        stats_df = stats_df.with_columns([
            pl.col("date").dt.strftime("%Y%m").cast(pl.Int32).alias("yearmonth")
        ])

        # Delete existing data for these date/symbol combinations
        dt = self.get_table()

        for row in stats_df.select(['date', 'symbol']).unique().to_dicts():
            dt.delete(
                predicate=f"date = cast('{row['date']}' as date) AND symbol = '{row['symbol']}'"
            )

        # Write new data
        write_deltalake(
            str(self.table_path),
            stats_df,
            mode="append"
        )

        logger.info(f"✓ Overwrote {len(stats_df)} statistics records")

    def read_latest_statistics(self, symbol: str, days: int = 30) -> pl.DataFrame:
        """
        Read latest statistics for symbol.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            days: Number of days to read (default: 30)

        Returns:
            pl.DataFrame: Latest statistics
        """
        from datetime import timedelta

        dt = self.get_table()

        # Read all data for symbol
        df = pl.from_pandas(dt.to_pandas()).filter(
            pl.col("symbol") == symbol
        ).sort("date", descending=True).limit(days)

        if len(df) == 0:
            logger.warning(f"No statistics found for {symbol}")
            return pl.DataFrame()

        logger.info(f"✓ Read {len(df)} days of statistics for {symbol}")

        return df

    def read_iv_history(
        self,
        symbol: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> pl.DataFrame:
        """
        Read IV history for symbol.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            start_date: Start date (default: 60 days ago)
            end_date: End date (default: today)

        Returns:
            pl.DataFrame: IV history with min, max, mean, percentiles
        """
        dt = self.get_table()

        # Read all data for symbol
        df = pl.from_pandas(dt.to_pandas()).filter(
            pl.col("symbol") == symbol
        ).sort("date")

        # Apply date filters if provided
        if start_date:
            df = df.filter(pl.col("date") >= start_date)
        if end_date:
            df = df.filter(pl.col("date") <= end_date)

        if len(df) == 0:
            logger.warning(f"No IV history found for {symbol}")
            return pl.DataFrame()

        # Select IV columns
        iv_df = df.select([
            'date',
            'iv_min',
            'iv_max',
            'iv_mean',
            'iv_median',
            'iv_p25',
            'iv_p75',
            'iv_rank_30d',
            'iv_rank_60d',
            'iv_rank_90d'
        ])

        logger.info(f"✓ Read {len(iv_df)} days of IV history for {symbol}")

        return iv_df

    def read_iv_ranges(
        self,
        symbol: str,
        lookback_days: int = 252
    ) -> dict:
        """
        Calculate IV ranges over lookback period.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            lookback_days: Number of days to look back (default: 252 = 1 year)

        Returns:
            dict: IV range statistics
        """
        from datetime import timedelta

        dt = self.get_table()

        # Read historical data
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=lookback_days)

        df = pl.from_pandas(dt.to_pandas()).filter(
            (pl.col("symbol") == symbol) &
            (pl.col("date") >= start_date) &
            (pl.col("date") <= end_date)
        )

        if len(df) == 0:
            logger.warning(f"No IV range data found for {symbol}")
            return {}

        # Calculate ranges
        ranges = {
            "symbol": symbol,
            "lookback_days": lookback_days,
            "date_range": {
                "start": start_date,
                "end": end_date,
            },
            "iv_mean": {
                "min": df.select(pl.col("iv_mean").min()).item(),
                "max": df.select(pl.col("iv_mean").max()).item(),
                "current": df.sort("date", descending=True).select(pl.col("iv_mean")).row(0)[0],
            },
            "iv_daily": {
                "min": df.select(pl.col("iv_min").min()).item(),
                "max": df.select(pl.col("iv_max").max()).item(),
                "avg_min": df.select(pl.col("iv_min").mean()).item(),
                "avg_max": df.select(pl.col("iv_max").mean()).item(),
            },
            "iv_rank_current": {
                "30d": df.sort("date", descending=True).select(pl.col("iv_rank_30d")).row(0)[0],
                "60d": df.sort("date", descending=True).select(pl.col("iv_rank_60d")).row(0)[0],
                "90d": df.sort("date", descending=True).select(pl.col("iv_rank_90d")).row(0)[0],
            }
        }

        logger.info(f"✓ Calculated IV ranges for {symbol}")

        return ranges

    def read_regime_history(
        self,
        symbol: str,
        days: int = 90
    ) -> pl.DataFrame:
        """
        Read market regime history.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            days: Number of days to read (default: 90)

        Returns:
            pl.DataFrame: Regime history
        """
        dt = self.get_table()

        # Read latest data
        df = pl.from_pandas(dt.to_pandas()).filter(
            pl.col("symbol") == symbol
        ).sort("date", descending=True).limit(days)

        if len(df) == 0:
            logger.warning(f"No regime history found for {symbol}")
            return pl.DataFrame()

        # Select relevant columns
        regime_df = df.select([
            'date',
            'regime',
            'iv_mean',
            'volatility_20d',
            'trend_20d',
            'underlying_return'
        ])

        logger.info(f"✓ Read {len(regime_df)} days of regime history for {symbol}")

        return regime_df

    def get_statistics_summary(self) -> dict:
        """
        Get summary of derived statistics table.

        Returns:
            dict: Table summary
        """
        dt = self.get_table()

        # Read all data
        df = pl.from_pandas(dt.to_pandas())

        if len(df) == 0:
            return {
                "total_rows": 0,
                "symbols": [],
                "date_range": None,
                "latest_date": None,
            }

        # Calculate summary
        summary = {
            "total_rows": len(df),
            "symbols": df.select("symbol").unique().to_series().to_list(),
            "date_range": {
                "start": df.select(pl.col("date").min()).item(),
                "end": df.select(pl.col("date").max()).item(),
            },
            "latest_date": df.select(pl.col("date").max()).item(),
            "rows_per_symbol": {}
        }

        # Count rows per symbol
        for symbol in summary["symbols"]:
            count = df.filter(pl.col("symbol") == symbol).shape[0]
            summary["rows_per_symbol"][symbol] = count

        return summary
