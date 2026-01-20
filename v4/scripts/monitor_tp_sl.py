#!/usr/bin/env python3
"""
Monitor open positions and auto-close on TP/SL conditions.

Usage:
    python v4/scripts/monitor_tp_sl.py [--dry-run] [--check-interval-seconds N]

Schedule:
    Run Monday-Friday during market hours (9:30 AM - 4:00 PM ET)
    Checks positions every 10 minutes by default (configurable)
    Auto-starts at 9:30 AM, auto-stops at 4:00 PM ET

Conditions:
    - TP: Premium down to 20% of entry (80% profit)
    - SL: Premium up to 2x entry
    - Time Exit: DTE <= 21 days

Note: Delta is tracked but does NOT trigger auto-close (informational only)
"""

import sys
import os
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import argparse
import asyncio
import logging
from datetime import datetime, time
from zoneinfo import ZoneInfo

from v4.config import Config
from v4.data.strategy_logger import StrategyLogger
from v4.execution.position_monitor import PositionMonitor
from v4.utils.nyse_calendar import should_skip_today

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def is_market_hours() -> bool:
    """
    Check if current time is within market hours.

    Returns:
        True if Monday-Friday (non-holiday) and 9:30 AM - 4:00 PM ET
    """
    now_et = datetime.now(ZoneInfo('America/New_York'))

    # Check if weekday (Monday=0, Friday=4)
    if now_et.weekday() > 4:  # Saturday (5) or Sunday (6)
        return False

    # Check if today is a market holiday
    should_skip, skip_reason = should_skip_today()
    if should_skip:
        logger.info(f"Market holiday detected: {skip_reason}")
        return False

    # Check if within market hours (9:30 AM - 4:00 PM ET)
    market_open = time(9, 30)
    market_close = time(16, 0)
    current_time = now_et.time()

    return market_open <= current_time < market_close


def should_run_today() -> bool:
    """
    Check if monitoring should run today.

    Returns:
        True if Monday-Friday and NOT a market holiday
    """
    # Check if weekday (Monday=0, Friday=4)
    today = datetime.now(ZoneInfo('America/New_York')).weekday()
    if today > 4:  # Saturday (5) or Sunday (6)
        return False

    # Check if today is a market holiday
    should_skip, skip_reason = should_skip_today()
    if should_skip:
        logger.info(f"Skipping monitoring: Market holiday ({skip_reason})")
        return False

    return True


async def continuous_monitoring(
    monitor: PositionMonitor,
    dry_run: bool,
    check_interval_seconds: int = 60
):
    """
    Run continuous monitoring during market hours.

    Args:
        monitor: PositionMonitor instance
        dry_run: If True, check conditions but don't close positions
        check_interval_seconds: Seconds between position checks (default: 60)
    """
    logger.info("=" * 60)
    logger.info("Continuous Position Monitoring Started")
    logger.info(f"Check interval: {check_interval_seconds} seconds")
    logger.info(f"Market hours: 9:30 AM - 4:00 PM ET (Mon-Fri)")
    logger.info("=" * 60)

    if dry_run:
        logger.info("DRY RUN MODE - No positions will be closed")

    check_count = 0

    try:
        while True:
            # Check if still within market hours
            if not is_market_hours():
                logger.info(
                    f"Outside market hours (9:30 AM - 4:00 PM ET). "
                    f"Exiting monitoring."
                )
                break

            # Perform position check
            check_count += 1
            now_et = datetime.now(ZoneInfo('America/New_York')).strftime('%Y-%m-%d %H:%M:%S %Z')

            logger.info("-" * 60)
            logger.info(f"Check #{check_count} at {now_et}")
            logger.info("-" * 60)

            try:
                results = await monitor.check_and_close_positions(dry_run=dry_run)

                # Log results
                logger.info(f"Positions checked: {results['positions_checked']}")
                logger.info(f"Positions closed: {results['positions_closed']}")

                if results['positions_closed'] > 0:
                    logger.info("Close reasons:")
                    for reason, count in results['close_reasons'].items():
                        if count > 0:
                            logger.info(f"  {reason}: {count}")

                if results['errors']:
                    logger.error(f"Errors: {len(results['errors'])}")
                    for error in results['errors']:
                        logger.error(f"  - {error}")

            except Exception as e:
                logger.error(f"Error during position check #{check_count}: {e}")
                logger.exception("Full traceback:")

            # Wait before next check
            logger.info(f"Waiting {check_interval_seconds} seconds until next check...")
            await asyncio.sleep(check_interval_seconds)

    except KeyboardInterrupt:
        logger.info("\nMonitoring stopped by user (Ctrl+C)")

    logger.info("=" * 60)
    logger.info(f"Monitoring Complete. Performed {check_count} checks.")
    logger.info("=" * 60)


async def single_check(monitor: PositionMonitor, dry_run: bool):
    """
    Perform a single position check (useful for testing).

    Args:
        monitor: PositionMonitor instance
        dry_run: If True, check conditions but don't close positions
    """
    logger.info("=" * 60)
    logger.info("Single Position Check")
    logger.info("=" * 60)

    if dry_run:
        logger.info("DRY RUN MODE - No positions will be closed")

    results = await monitor.check_and_close_positions(dry_run=dry_run)

    # Log results
    logger.info("=" * 60)
    logger.info("Check Results")
    logger.info("=" * 60)
    logger.info(f"Positions checked: {results['positions_checked']}")
    logger.info(f"Positions closed: {results['positions_closed']}")

    if results['positions_closed'] > 0:
        logger.info("Close reasons:")
        for reason, count in results['close_reasons'].items():
            if count > 0:
                logger.info(f"  {reason}: {count}")

    if results['errors']:
        logger.error(f"Errors: {len(results['errors'])}")
        for error in results['errors']:
            logger.error(f"  - {error}")

    logger.info("=" * 60)


async def main():
    """Main monitoring flow."""
    parser = argparse.ArgumentParser(
        description='Monitor and close positions on TP/SL conditions'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Check conditions but don\'t close positions'
    )
    parser.add_argument(
        '--single-check',
        action='store_true',
        help='Perform single check instead of continuous monitoring'
    )
    parser.add_argument(
        '--force',
        action='store_true',
        help='Run even if outside market hours (for testing)'
    )
    parser.add_argument(
        '--check-interval-seconds',
        type=int,
        default=600,
        help='Seconds between position checks (default: 600 = 10 minutes)'
    )

    args = parser.parse_args()

    # Load config
    config = Config()

    # Initialize monitor
    logger_db = StrategyLogger()
    monitor = PositionMonitor(config, logger_db)

    # Single check mode (useful for testing)
    if args.single_check or args.force:
        await single_check(monitor, args.dry_run)
        return

    # Check if today is a trading day
    if not should_run_today():
        logger.info("Not a trading day (Mon-Fri). Use --force to override.")
        return

    # Check if within market hours
    if not is_market_hours():
        now_et = datetime.now(ZoneInfo('America/New_York')).strftime('%Y-%m-%d %H:%M:%S %Z')
        logger.info(
            f"Outside market hours (9:30 AM - 4:00 PM ET). "
            f"Current time: {now_et}. "
            f"Use --force to run anyway."
        )
        return

    # Run continuous monitoring during market hours
    await continuous_monitoring(
        monitor,
        args.dry_run,
        args.check_interval_seconds
    )


if __name__ == '__main__':
    asyncio.run(main())
