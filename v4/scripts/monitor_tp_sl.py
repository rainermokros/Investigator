#!/usr/bin/env python3
"""
Monitor open positions and auto-close on TP/SL conditions.

Usage:
    python v4/scripts/monitor_tp_sl.py [--dry-run]

Schedule:
    Run Tuesday-Thursday (avoid Mon/Fri volatility)
    Recommended: 9:30 AM ET (market open)

Conditions:
    - TP: Premium down to 20% of entry (80% profit)
    - SL: Premium up to 2x entry OR |delta| > 0.30
    - Time Exit: DTE <= 5 days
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
from datetime import datetime

from v4.config import Config
from v4.data.strategy_logger import StrategyLogger
from v4.execution.position_monitor import PositionMonitor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def should_run_today() -> bool:
    """
    Check if monitoring should run today.

    Returns:
        True if Tuesday-Thursday
    """
    today = datetime.now().weekday()  # Monday=0, Sunday=6

    # Run on Tue (1), Wed (2), Thu (3)
    # Skip Mon (0), Fri (4), Sat (5), Sun (6)
    return today in [1, 2, 3]


async def main():
    """Main monitoring flow."""
    parser = argparse.ArgumentParser(description='Monitor and close positions on TP/SL')
    parser.add_argument('--dry-run', action='store_true',
                        help='Check conditions but don\'t close positions')
    parser.add_argument('--force', action='store_true',
                        help='Run even if not Tue-Thu')
    args = parser.parse_args()

    logger.info("=" * 60)
    logger.info("Position Monitoring Started")
    logger.info("=" * 60)

    # Check day of week
    if not should_run_today() and not args.force:
        logger.info("Skipping monitoring (not Tue-Thu). Use --force to override.")
        return

    if args.dry_run:
        logger.info("DRY RUN MODE - No positions will be closed")

    # Load config
    config = Config()

    # Initialize monitor
    logger_db = StrategyLogger()
    monitor = PositionMonitor(config, logger_db)

    # Check and close positions
    results = await monitor.check_and_close_positions(dry_run=args.dry_run)

    # Print summary
    logger.info("=" * 60)
    logger.info("Monitoring Results")
    logger.info("=" * 60)
    logger.info(f"Positions checked: {results['positions_checked']}")
    logger.info(f"Positions closed: {results['positions_closed']}")
    logger.info("Close reasons:")
    for reason, count in results['close_reasons'].items():
        logger.info(f"  {reason}: {count}")
    if results['errors']:
        logger.info(f"Errors: {len(results['errors'])}")
        for error in results['errors']:
            logger.error(f"  - {error}")
    logger.info("=" * 60)


if __name__ == '__main__':
    asyncio.run(main())
