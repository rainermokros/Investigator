"""
SQLite to Delta Lake Migration Script for Trading Data

Migrates V4's trading tables (strategy_executions, option_legs) to V5 Delta Lake.
This completes the Delta Lake migration by moving the remaining SQLite tables.

Usage:
    # Migrate all trading data
    python v5/pipelines/migrate_trading_data.py

    # Migrate specific table
    python v5/pipelines/migrate_trading_data.py --table strategy_executions

    # Dry run (don't write, just report)
    python v5/pipelines/migrate_trading_data.py --dry-run
"""

import sqlite3
import logging
import sys
import argparse
from datetime import datetime
from pathlib import Path
from typing import Optional

import polars as pl

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v5.config.constants import SQLITE_DB_PATH, DELTA_TABLES
from v5.utils.delta_writer import (
    StrategyExecutionsWriter,
    OptionLegsWriter,
)

logger = logging.getLogger(__name__)


class TradingDataMigrator:
    """
    Migrate trading data from V4 SQLite to V5 Delta Lake.

    Tables:
    1. strategy_executions → Delta Lake strategy_executions
    2. option_legs → Delta Lake option_legs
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

        logger.info(f"TradingDataMigrator initialized: {sqlite_path}")

    def _get_sqlite_connection(self) -> sqlite3.Connection:
        """Get SQLite connection."""
        conn = sqlite3.connect(str(self.sqlite_path))
        conn.row_factory = sqlite3.Row
        return conn

    def migrate_strategy_executions(
        self,
        dry_run: bool = False,
    ) -> int:
        """
        Migrate strategy_executions table from SQLite to Delta Lake.

        Args:
            dry_run: If True, don't write to Delta Lake

        Returns:
            Number of rows migrated
        """
        logger.info("=" * 70)
        logger.info("Migrating strategy_executions table")
        logger.info("=" * 70)

        conn = self._get_sqlite_connection()

        # Check if table exists
        table_check = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='strategy_executions'"
        ).fetchone()

        if not table_check:
            logger.warning("strategy_executions table not found in SQLite, skipping")
            conn.close()
            return 0

        # Get total count
        total_count = conn.execute("SELECT COUNT(*) FROM strategy_executions").fetchone()[0]
        logger.info(f"Total rows in SQLite: {total_count:,}")

        if total_count == 0:
            logger.info("No data to migrate, table is empty")
            conn.close()
            return 0

        # Read all data (trading tables are small)
        query = """
            SELECT
                id,
                execution_date,
                symbol,
                ml_probability,
                strategy_type,
                oca_group,
                total_premium,
                status,
                created_at
            FROM strategy_executions
            ORDER BY execution_date, id
        """

        rows = conn.execute(query).fetchall()
        conn.close()

        # Convert to Polars DataFrame
        df = pl.DataFrame(dict(row) for row in rows)

        # Parse dates
        df = df.with_columns([
            pl.col("execution_date").str.strptime(pl.Date, "%Y-%m-%d"),
            pl.col("created_at").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S"),
        ])

        # Convert data types
        df = df.with_columns([
            pl.col("ml_probability").cast(pl.Float64),
            pl.col("total_premium").cast(pl.Float64),
        ])

        # Fill null values
        df = df.with_columns([
            pl.col("oca_group").fill_null(""),
        ])

        logger.info(f"✓ Read {len(df)} rows from SQLite")
        logger.info(f"Schema: {df.schema}")

        if dry_run:
            logger.info("DRY RUN - Skipping write to Delta Lake")
            return len(df)

        # Write to Delta Lake
        writer = StrategyExecutionsWriter()
        rows_written = writer.write(df, mode="overwrite")

        logger.info("=" * 70)
        logger.info(f"✓ Migrated {rows_written:,} rows from strategy_executions")
        logger.info("=" * 70)

        return rows_written

    def migrate_option_legs(
        self,
        dry_run: bool = False,
    ) -> int:
        """
        Migrate option_legs table from SQLite to Delta Lake.

        Args:
            dry_run: If True, don't write to Delta Lake

        Returns:
            Number of rows migrated
        """
        logger.info("=" * 70)
        logger.info("Migrating option_legs table")
        logger.info("=" * 70)

        conn = self._get_sqlite_connection()

        # Check if table exists
        table_check = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='option_legs'"
        ).fetchone()

        if not table_check:
            logger.warning("option_legs table not found in SQLite, skipping")
            conn.close()
            return 0

        # Get total count
        total_count = conn.execute("SELECT COUNT(*) FROM option_legs").fetchone()[0]
        logger.info(f"Total rows in SQLite: {total_count:,}")

        if total_count == 0:
            logger.info("No data to migrate, table is empty")
            conn.close()
            return 0

        # Read all data
        query = """
            SELECT
                id,
                strategy_execution_id,
                leg_number,
                action,
                right,
                strike,
                expiration,
                dte_entry,
                entry_price,
                premium,
                quantity,
                exit_price,
                exit_date,
                exit_reason,
                profit_loss,
                delta,
                vega,
                theta,
                gamma,
                current_premium,
                status,
                created_at,
                updated_at
            FROM option_legs
            ORDER BY strategy_execution_id, leg_number
        """

        rows = conn.execute(query).fetchall()
        conn.close()

        # Convert to Polars DataFrame
        df = pl.DataFrame(dict(row) for row in rows)

        # Parse dates
        df = df.with_columns([
            pl.col("expiration").str.strptime(pl.Date, "%Y-%m-%d"),
            pl.col("exit_date").fill_null(None).cast(pl.Date),
            pl.col("created_at").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S"),
            pl.col("updated_at").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S"),
        ])

        # Convert data types
        df = df.with_columns([
            pl.col("strike").cast(pl.Float64),
            pl.col("entry_price").cast(pl.Float64),
            pl.col("premium").cast(pl.Float64),
            pl.col("exit_price").fill_null(None).cast(pl.Float64),
            pl.col("profit_loss").fill_null(None).cast(pl.Float64),
            pl.col("delta").fill_null(0.0).cast(pl.Float64),
            pl.col("vega").fill_null(0.0).cast(pl.Float64),
            pl.col("theta").fill_null(0.0).cast(pl.Float64),
            pl.col("gamma").fill_null(0.0).cast(pl.Float64),
            pl.col("current_premium").fill_null(0.0).cast(pl.Float64),
        ])

        logger.info(f"✓ Read {len(df)} rows from SQLite")
        logger.info(f"Schema: {df.schema}")

        if dry_run:
            logger.info("DRY RUN - Skipping write to Delta Lake")
            return len(df)

        # Write to Delta Lake
        writer = OptionLegsWriter()
        rows_written = writer.write(df, mode="overwrite")

        logger.info("=" * 70)
        logger.info(f"✓ Migrated {rows_written:,} rows from option_legs")
        logger.info("=" * 70)

        return rows_written

    def migrate_all(
        self,
        dry_run: bool = False,
    ) -> dict:
        """
        Migrate all trading tables from SQLite to Delta Lake.

        Args:
            dry_run: If True, don't write to Delta Lake

        Returns:
            Dictionary with row counts for each table
        """
        start_time = datetime.now()

        logger.info("=" * 70)
        logger.info("Trading Data Migration (SQLite → Delta Lake)")
        logger.info("=" * 70)
        logger.info(f"Started: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"SQLite database: {self.sqlite_path}")
        logger.info(f"Delta Lake location: {DELTA_TABLES['strategy_executions'].parent}")
        if dry_run:
            logger.info("DRY RUN MODE - No data will be written")
        logger.info("=" * 70)

        results = {}

        # Migrate each table
        results["strategy_executions"] = self.migrate_strategy_executions(dry_run=dry_run)
        results["option_legs"] = self.migrate_option_legs(dry_run=dry_run)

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

        if dry_run:
            logger.info("DRY RUN COMPLETE - No data was written")

        return results


# =============================================================================
# Main
# =============================================================================

def main():
    """Run migration."""
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Parse arguments
    parser = argparse.ArgumentParser(
        description="Migrate V4 trading data to V5 Delta Lake"
    )
    parser.add_argument(
        "--table",
        type=str,
        choices=["strategy_executions", "option_legs", "all"],
        default="all",
        help="Table to migrate (default: all)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Dry run - don't write to Delta Lake",
    )

    args = parser.parse_args()

    # Run migration
    migrator = TradingDataMigrator()

    if args.table == "all":
        migrator.migrate_all(dry_run=args.dry_run)
    elif args.table == "strategy_executions":
        migrator.migrate_strategy_executions(dry_run=args.dry_run)
    elif args.table == "option_legs":
        migrator.migrate_option_legs(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
