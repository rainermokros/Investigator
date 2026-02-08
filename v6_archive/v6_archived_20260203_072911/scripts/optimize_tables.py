#!/usr/bin/env python3
"""
Delta Lake Table Optimization with Z-Ordering

This script provides periodic optimization for Delta Lake tables using Z-ordering.
Z-ordering colocates data with similar values, improving query performance for
filtered columns.

Performance improvements (Phase 8-03):
- Time-range queries: Faster data skipping on timestamp column
- Correlation analysis: Improved performance for time-series joins
- Data freshness queries: Better performance for recent data queries

Usage:
    # Optimize all tables
    python scripts/optimize_tables.py

    # Optimize specific table
    python scripts/optimize_tables.py --table futures_snapshots

    # Dry run (show what would be optimized)
    python scripts/optimize_tables.py --dry-run

Cron recommendation:
    # Run daily at 2 AM (off-hours)
    0 2 * * * /usr/bin/python3 /path/to/v6/scripts/optimize_tables.py
"""

import argparse
import sys
from pathlib import Path
from typing import List

from deltalake import DeltaTable
from loguru import logger


# Table configurations with Z-ordering columns
TABLE_CONFIGS = {
    "futures_snapshots": {
        "path": "data/lake/futures_snapshots",
        "z_order_cols": ["timestamp"],
        "description": "Futures data with pre-calculated change metrics",
    },
    "position_updates": {
        "path": "data/lake/position_updates",
        "z_order_cols": ["timestamp"],
        "description": "Streaming position updates from IB",
    },
    "option_snapshots": {
        "path": "data/lake/option_snapshots",
        "z_order_cols": ["timestamp"],
        "description": "Option chain data with Greeks",
    },
}


def optimize_table(table_path: str, z_order_cols: List[str], dry_run: bool = False) -> bool:
    """
    Optimize Delta Lake table with Z-ordering.

    Args:
        table_path: Path to Delta Lake table
        z_order_cols: Columns to Z-order on
        dry_run: If True, skip actual optimization

    Returns:
        True if optimization successful, False otherwise
    """
    try:
        # Check if table exists
        if not DeltaTable.is_deltatable(table_path):
            logger.warning(f"⚠️  Table does not exist: {table_path}")
            return False

        # Load table
        dt = DeltaTable(table_path)

        if dry_run:
            logger.info(f"[DRY RUN] Would optimize: {table_path}")
            logger.info(f"[DRY RUN] Z-order columns: {z_order_cols}")
            return True

        # Perform Z-order optimization
        logger.info(f"🔧 Optimizing {table_path}...")
        logger.info(f"   Z-order columns: {z_order_cols}")

        dt.optimize.z_order(z_order_cols)

        logger.success(f"✅ Optimized {table_path}")
        return True

    except Exception as e:
        logger.error(f"❌ Failed to optimize {table_path}: {e}")
        return False


def optimize_all_tables(table_names: List[str] | None = None, dry_run: bool = False) -> dict:
    """
    Optimize multiple Delta Lake tables.

    Args:
        table_names: List of table names to optimize (None = all tables)
        dry_run: If True, skip actual optimization

    Returns:
        Dict with optimization results
    """
    results = {
        "success": [],
        "failed": [],
        "skipped": [],
    }

    # Determine which tables to optimize
    if table_names is None:
        table_names = list(TABLE_CONFIGS.keys())

    # Optimize each table
    for table_name in table_names:
        if table_name not in TABLE_CONFIGS:
            logger.warning(f"⚠️  Unknown table: {table_name}")
            results["skipped"].append(table_name)
            continue

        config = TABLE_CONFIGS[table_name]
        table_path = config["path"]
        z_order_cols = config["z_order_cols"]

        logger.info(f"\n{'='*60}")
        logger.info(f"Table: {table_name}")
        logger.info(f"Description: {config['description']}")
        logger.info(f"{'='*60}")

        success = optimize_table(table_path, z_order_cols, dry_run)

        if success:
            results["success"].append(table_name)
        else:
            results["failed"].append(table_name)

    return results


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Optimize Delta Lake tables with Z-ordering",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Optimize all tables
  %(prog)s

  # Optimize specific table
  %(prog)s --table futures_snapshots

  # Dry run
  %(prog)s --dry-run

  # Optimize multiple tables
  %(prog)s --table futures_snapshots --table position_updates
        """
    )

    parser.add_argument(
        "--table",
        action="append",
        dest="tables",
        help="Table to optimize (can be specified multiple times)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be optimized without doing it"
    )

    args = parser.parse_args()

    # Configure logger
    logger.remove()
    logger.add(sys.stderr, format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>")

    logger.info("🚀 Delta Lake Table Optimization (Phase 8-03)")
    logger.info("="*60)

    if args.dry_run:
        logger.info("🔍 DRY RUN MODE - No changes will be made")

    # Optimize tables
    results = optimize_all_tables(args.tables, args.dry_run)

    # Print summary
    logger.info("\n" + "="*60)
    logger.info("📊 Optimization Summary")
    logger.info("="*60)

    if results["success"]:
        logger.success(f"✅ Successful: {', '.join(results['success'])}")

    if results["failed"]:
        logger.error(f"❌ Failed: {', '.join(results['failed'])}")

    if results["skipped"]:
        logger.warning(f"⚠️  Skipped: {', '.join(results['skipped'])}")

    # Exit with error code if any failures
    if results["failed"]:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
