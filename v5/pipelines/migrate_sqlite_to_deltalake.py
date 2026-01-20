"""
SQLite to Delta Lake Migration Script

Migrates V4 SQLite data to V5 Delta Lake format.
Reads from V4's sentiment_data.db and writes to Delta Lake tables.

This is a ONE-TIME migration to bootstrap V5 with historical data.
"""

import sqlite3
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Tuple

import polars as pl

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v5.config.constants import SQLITE_DB_PATH, DELTA_TABLES
from v5.utils.delta_writer import (
    OptionSnapshotsWriter,
    MarketDataDailyWriter,
    PredictionsWriter,
)

logger = logging.getLogger(__name__)


class SQLiteToDeltaMigrator:
    """
    Migrate V4 SQLite data to V5 Delta Lake.

    Tables to migrate:
    1. option_snapshots → Delta Lake option_snapshots
    2. market_data_daily → Delta Lake market_data_daily
    3. daily_predictions → Delta Lake predictions (if exists)
    """

    def __init__(self, sqlite_path: Path = SQLITE_DB_PATH):
        """
        Initialize migrator.

        Args:
            sqlite_path: Path to V4 SQLite database
        """
        self.sqlite_path = sqlite_path

        if not self.sqlite_path.exists():
            raise FileNotFoundError(f"SQLite database not found: {sqlite_path}")

        logger.info(f"SQLiteToDeltaMigrator initialized: {sqlite_path}")

    def _get_sqlite_connection(self) -> sqlite3.Connection:
        """Get SQLite connection."""
        conn = sqlite3.connect(str(self.sqlite_path))
        conn.row_factory = sqlite3.Row
        return conn

    def migrate_option_snapshots(
        self,
        batch_size: int = 10000,
        limit: Optional[int] = None,
    ) -> int:
        """
        Migrate option_snapshots table from SQLite to Delta Lake.

        Args:
            batch_size: Number of rows to process per batch
            limit: Optional limit on number of rows to migrate

        Returns:
            Number of rows migrated
        """
        logger.info("=" * 70)
        logger.info("Migrating option_snapshots table")
        logger.info("=" * 70)

        conn = self._get_sqlite_connection()

        # Check if table exists
        table_check = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='option_snapshots'"
        ).fetchone()

        if not table_check:
            logger.warning("option_snapshots table not found in SQLite, skipping")
            conn.close()
            return 0

        # Get total count
        total_count = conn.execute("SELECT COUNT(*) FROM option_snapshots").fetchone()[0]
        logger.info(f"Total rows in SQLite: {total_count:,}")

        if limit:
            logger.info(f"Limiting migration to {limit:,} rows")
            total_count = min(total_count, limit)

        # Initialize Delta Lake writer
        writer = OptionSnapshotsWriter()

        # Read data in batches
        offset = 0
        total_migrated = 0

        while offset < total_count:
            logger.info(f"Reading batch: offset={offset:,}, batch_size={batch_size:,}")

            # Read batch from SQLite
            query = """
                SELECT
                    snapshot_date,
                    symbol,
                    expiration_date,
                    dte,
                    strike,
                    right,
                    bid,
                    ask,
                    mid,
                    delta,
                    gamma,
                    theta,
                    vega,
                    implied_vol,
                    volume,
                    open_int
                FROM option_snapshots
                ORDER BY snapshot_date, symbol, expiration_date, strike
                LIMIT ? OFFSET ?
            """

            batch = conn.execute(query, (batch_size, offset)).fetchall()

            if not batch:
                break

            # Convert to Polars DataFrame
            df = pl.DataFrame(dict(row) for row in batch)

            # Rename columns to match Delta Lake schema
            df = df.rename({
                "open_int": "open_interest",
                "implied_vol": "implied_volatility",
            })

            # Add missing columns
            df = df.with_columns([
                # Metadata
                pl.lit(datetime.now()).cast(pl.Datetime).alias("snapshot_timestamp"),
                pl.lit(0).cast(pl.Int64).alias("conid"),  # Use 0 for migrated data

                # Contract spec
                pl.lit("SMART").alias("exchange"),
                pl.lit("USD").alias("currency"),

                # Market data - use bid as last if bid is not null, else 0
                pl.when(pl.col("bid").is_not_null())
                .then(pl.col("bid"))
                .otherwise(0.0)
                .alias("last"),

                # Data quality
                pl.lit("migrated").alias("batch_id"),  # Mark as migrated data
            ])

            # Fill null values with appropriate defaults for all numeric columns
            df = df.with_columns([
                pl.col("bid").fill_null(0.0),
                pl.col("ask").fill_null(0.0),
                pl.col("mid").fill_null(0.0),
                pl.col("volume").fill_null(0),
                pl.col("open_interest").fill_null(0),
                pl.col("delta").fill_null(0.0),
                pl.col("gamma").fill_null(0.0),
                pl.col("theta").fill_null(0.0),
                pl.col("vega").fill_null(0.0),
                pl.col("implied_volatility").fill_null(0.0),
            ])

            # Reorder columns to match schema
            column_order = [
                "snapshot_date",
                "snapshot_timestamp",
                "symbol",
                "conid",
                "expiration_date",
                "dte",
                "strike",
                "right",
                "exchange",
                "currency",
                "bid",
                "ask",
                "mid",
                "last",
                "volume",
                "open_interest",
                "delta",
                "gamma",
                "theta",
                "vega",
                "implied_volatility",
                "batch_id",
            ]

            df = df.select(column_order)

            # Convert data types
            df = df.with_columns([
                pl.col("snapshot_date").str.strptime(pl.Date, "%Y-%m-%d"),
                pl.col("expiration_date").cast(pl.Int32).cast(pl.String).str.strptime(pl.Date, "%Y%m%d"),
                pl.col("right").cast(pl.String),
            ])

            # Write to Delta Lake
            rows_written = writer.write(df, mode="append")
            total_migrated += rows_written

            logger.info(f"✓ Migrated batch: {rows_written:,} rows (total: {total_migrated:,})")

            offset += batch_size

            # Stop if limit reached
            if limit and total_migrated >= limit:
                break

        conn.close()

        logger.info("=" * 70)
        logger.info(f"✓ Migrated {total_migrated:,} rows from option_snapshots")
        logger.info("=" * 70)

        return total_migrated

    def migrate_market_data_daily(
        self,
        batch_size: int = 10000,
        limit: Optional[int] = None,
    ) -> int:
        """
        Migrate market_data_daily table from SQLite to Delta Lake.

        Args:
            batch_size: Number of rows to process per batch
            limit: Optional limit on number of rows to migrate

        Returns:
            Number of rows migrated
        """
        logger.info("=" * 70)
        logger.info("Migrating market_data_daily table")
        logger.info("=" * 70)

        conn = self._get_sqlite_connection()

        # Check if table exists
        table_check = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='market_data_daily'"
        ).fetchone()

        if not table_check:
            logger.warning("market_data_daily table not found in SQLite, skipping")
            conn.close()
            return 0

        # Get total count
        total_count = conn.execute("SELECT COUNT(*) FROM market_data_daily").fetchone()[0]
        logger.info(f"Total rows in SQLite: {total_count:,}")

        if limit:
            logger.info(f"Limiting migration to {limit:,} rows")
            total_count = min(total_count, limit)

        # Initialize Delta Lake writer
        writer = MarketDataDailyWriter()

        # Read data in batches
        offset = 0
        total_migrated = 0

        while offset < total_count:
            logger.info(f"Reading batch: offset={offset:,}, batch_size={batch_size:,}")

            # Read batch from SQLite
            query = """
                SELECT
                    symbol,
                    date,
                    what_to_show,
                    sec_type,
                    open,
                    high,
                    low,
                    close,
                    volume,
                    average,
                    barCount
                FROM market_data_daily
                ORDER BY date, symbol
                LIMIT ? OFFSET ?
            """

            batch = conn.execute(query, (batch_size, offset)).fetchall()

            if not batch:
                break

            # Convert to Polars DataFrame
            df = pl.DataFrame(dict(row) for row in batch)

            # Rename columns to match schema
            df = df.rename({
                "barCount": "bar_count",
                "what_to_show": "what_to_show",
                "sec_type": "sec_type",
            })

            # Convert data types - handle date format (YYYY-MM-DD HH:MM:SS)
            # Extract just the date part (first 10 characters)
            df = df.with_columns([
                pl.col("date").str.slice(0, 10).str.strptime(pl.Date, "%Y-%m-%d").alias("date_clean"),
            ])

            # Drop rows where date parsing failed
            df = df.drop_nulls("date_clean")

            # Replace date column
            df = df.drop("date")
            df = df.rename({"date_clean": "date"})

            # Cast other columns
            df = df.with_columns([
                pl.col("what_to_show").cast(pl.String),
                pl.col("sec_type").cast(pl.String),
                pl.col("bar_count").cast(pl.Int64),
            ])

            # Write to Delta Lake
            rows_written = writer.write(df, mode="append")
            total_migrated += rows_written

            logger.info(f"✓ Migrated batch: {rows_written:,} rows (total: {total_migrated:,})")

            offset += batch_size

            # Stop if limit reached
            if limit and total_migrated >= limit:
                break

        conn.close()

        logger.info("=" * 70)
        logger.info(f"✓ Migrated {total_migrated:,} rows from market_data_daily")
        logger.info("=" * 70)

        return total_migrated

    def migrate_predictions(
        self,
        batch_size: int = 10000,
        limit: Optional[int] = None,
    ) -> int:
        """
        Migrate daily_predictions table from SQLite to Delta Lake.

        Args:
            batch_size: Number of rows to process per batch
            limit: Optional limit on number of rows to migrate

        Returns:
            Number of rows migrated
        """
        logger.info("=" * 70)
        logger.info("Migrating daily_predictions table")
        logger.info("=" * 70)

        conn = self._get_sqlite_connection()

        # Check if table exists
        table_check = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='daily_predictions'"
        ).fetchone()

        if not table_check:
            logger.warning("daily_predictions table not found in SQLite, skipping")
            conn.close()
            return 0

        # Get total count
        total_count = conn.execute("SELECT COUNT(*) FROM daily_predictions").fetchone()[0]
        logger.info(f"Total rows in SQLite: {total_count:,}")

        if limit:
            logger.info(f"Limiting migration to {limit:,} rows")
            total_count = min(total_count, limit)

        # Initialize Delta Lake writer
        writer = PredictionsWriter()

        # Read data in batches
        offset = 0
        total_migrated = 0

        while offset < total_count:
            logger.info(f"Reading batch: offset={offset:,}, batch_size={batch_size:,}")

            # Read batch from SQLite
            query = """
                SELECT
                    date,
                    symbol,
                    predicted_class,
                    probabilities,
                    confidence,
                    created_at,
                    model_id
                FROM daily_predictions
                ORDER BY date, symbol
                LIMIT ? OFFSET ?
            """

            batch = conn.execute(query, (batch_size, offset)).fetchall()

            if not batch:
                break

            # Convert to Polars DataFrame
            df = pl.DataFrame(dict(row) for row in batch)

            # Parse probabilities JSON to extract class_1 probability
            import json
            def extract_prob(prob_json):
                try:
                    prob_dict = json.loads(prob_json)
                    return prob_dict.get("class_1", 0.5)
                except:
                    return 0.5

            # Add missing columns
            df = df.with_columns([
                # Use date as both prediction_date and feature_date (for migrated data)
                pl.col("date").str.strptime(pl.Date, "%Y-%m-%d").alias("prediction_date"),
                pl.col("date").str.strptime(pl.Date, "%Y-%m-%d").alias("feature_date"),

                # Convert prediction to int8
                pl.col("predicted_class").cast(pl.Int8).alias("prediction"),

                # Extract probability from JSON
                pl.col("probabilities").map_elements(extract_prob).alias("probability"),

                # Add missing columns
                pl.lit("v4_migrated").alias("model_version"),
                pl.lit("XGBClassifier").alias("model_type"),
                pl.lit(None).cast(pl.Int32).alias("feature_count"),
                pl.lit(None).cast(pl.Float64).alias("actual_return"),
                pl.lit(None).cast(pl.Boolean).alias("correct"),
            ])

            # Drop intermediate columns
            df = df.drop("date", "probabilities")

            # Select and reorder columns
            column_order = [
                "prediction_date",
                "feature_date",
                "symbol",
                "created_at",
                "prediction",
                "probability",
                "confidence",
                "model_version",
                "model_type",
                "feature_count",
                "actual_return",
                "correct",
            ]

            df = df.select(column_order)

            # Convert data types
            df = df.with_columns([
                # Dates are already parsed
                # created_at is already in string format, keep as is for now
                # (will be converted to datetime by schema if needed)
            ])

            # Write to Delta Lake
            rows_written = writer.write(df, mode="append")
            total_migrated += rows_written

            logger.info(f"✓ Migrated batch: {rows_written:,} rows (total: {total_migrated:,})")

            offset += batch_size

            # Stop if limit reached
            if limit and total_migrated >= limit:
                break

        conn.close()

        logger.info("=" * 70)
        logger.info(f"✓ Migrated {total_migrated:,} rows from daily_predictions")
        logger.info("=" * 70)

        return total_migrated

    def migrate_all(
        self,
        batch_size: int = 10000,
        limit: Optional[int] = None,
    ) -> dict:
        """
        Migrate all tables from SQLite to Delta Lake.

        Args:
            batch_size: Number of rows to process per batch
            limit: Optional limit on number of rows to migrate

        Returns:
            Dictionary with row counts for each table
        """
        start_time = datetime.now()

        logger.info("=" * 70)
        logger.info("SQLite to Delta Lake Migration")
        logger.info("=" * 70)
        logger.info(f"Started: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"SQLite database: {self.sqlite_path}")
        logger.info(f"Delta Lake location: {DELTA_TABLES['option_snapshots'].parent}")
        logger.info("=" * 70)

        results = {}

        # Migrate each table
        results["option_snapshots"] = self.migrate_option_snapshots(
            batch_size=batch_size,
            limit=limit,
        )

        results["market_data_daily"] = self.migrate_market_data_daily(
            batch_size=batch_size,
            limit=limit,
        )

        results["predictions"] = self.migrate_predictions(
            batch_size=batch_size,
            limit=limit,
        )

        # Summary
        elapsed = (datetime.now() - start_time).total_seconds()

        logger.info("=" * 70)
        logger.info("Migration Summary")
        logger.info("=" * 70)
        logger.info(f"Total elapsed time: {elapsed:.1f}s")

        for table, count in results.items():
            logger.info(f"  {table}: {count:,} rows")

        total_rows = sum(results.values())
        logger.info(f"  Total: {total_rows:,} rows")
        logger.info("=" * 70)

        return results


# =============================================================================
# Main
# =============================================================================

def main():
    """Run migration."""
    import sys

    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Parse arguments
    import argparse
    parser = argparse.ArgumentParser(
        description="Migrate V4 SQLite data to V5 Delta Lake"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=10000,
        help="Batch size for migration (default: 10000)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit number of rows to migrate (default: no limit)",
    )
    parser.add_argument(
        "--table",
        type=str,
        choices=["option_snapshots", "market_data_daily", "predictions", "all"],
        default="all",
        help="Table to migrate (default: all)",
    )

    args = parser.parse_args()

    # Run migration
    migrator = SQLiteToDeltaMigrator()

    if args.table == "all":
        migrator.migrate_all(batch_size=args.batch_size, limit=args.limit)
    elif args.table == "option_snapshots":
        migrator.migrate_option_snapshots(batch_size=args.batch_size, limit=args.limit)
    elif args.table == "market_data_daily":
        migrator.migrate_market_data_daily(batch_size=args.batch_size, limit=args.limit)
    elif args.table == "predictions":
        migrator.migrate_predictions(batch_size=args.batch_size, limit=args.limit)


if __name__ == "__main__":
    main()
