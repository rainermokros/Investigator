#!/usr/bin/env python
"""
Calculate Daily Statistics

Cron-friendly script to calculate end-of-day statistics from option data.
Designed to run once daily at 6:00 PM ET (after market close).

Usage:
    python scripts/calculate_daily_statistics.py [--symbols SPY,QQQ,IWM]

Exit codes:
    0: Success
    1: Recoverable error
    2: Fatal error
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from v6.data.option_snapshots import OptionSnapshotsTable
from v6.data.derived_statistics import DerivedStatisticsTable


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Calculate daily statistics"
    )
    parser.add_argument(
        "--symbols",
        type=str,
        default="SPY,QQQ,IWM",
        help="Comma-separated list of symbols (default: SPY,QQQ,IWM)"
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing statistics for today"
    )

    return parser.parse_args()


def calculate_statistics(symbols: list, overwrite: bool) -> int:
    """
    Calculate derived statistics for all symbols.

    Args:
        symbols: List of symbols to calculate
        overwrite: Whether to overwrite existing statistics

    Returns:
        Number of statistics records saved

    Raises:
        Exception: If calculation fails
    """
    logger.info("Loading option snapshots and statistics tables...")

    snapshots_table = OptionSnapshotsTable()
    stats_table = DerivedStatisticsTable()

    # Check if we have snapshots to calculate from
    snapshot_summary = snapshots_table.get_snapshot_stats()

    if snapshot_summary["total_rows"] == 0:
        logger.warning("No option snapshots available - skipping")
        return 0

    logger.info(f"Found {snapshot_summary['total_rows']} option snapshots")
    logger.info(f"Latest snapshot: {snapshot_summary['latest_timestamp']}")

    # Calculate statistics
    from v6.scripts.derive_statistics import StatisticsCalculator

    calculator = StatisticsCalculator(snapshots_table, stats_table)

    logger.info(f"Calculating statistics for: {', '.join(symbols)}")

    records_saved = calculator.calculate_and_save(
        symbols=symbols,
        overwrite=overwrite
    )

    return records_saved


def main():
    """Main entry point."""
    args = parse_args()

    # Setup logging
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )

    logger.info("=" * 70)
    logger.info("CALCULATE DAILY STATISTICS")
    logger.info("=" * 70)
    logger.info(f"Time: {datetime.now()}")
    logger.info(f"Symbols: {args.symbols}")
    logger.info(f"Overwrite: {args.overwrite}")
    logger.info("-" * 70)

    try:
        # Parse symbols
        symbols = [s.strip().upper() for s in args.symbols.split(",")]

        # Calculate statistics
        import asyncio

        records_saved = asyncio.run(calculate_statistics(symbols, args.overwrite))

        logger.info("-" * 70)
        logger.info(f"✓ Saved {records_saved} statistics records")
        logger.info("=" * 70)

        return 0

    except Exception as e:
        logger.error(f"✗ Failed to calculate statistics: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 2


if __name__ == "__main__":
    sys.exit(main())
