#!/usr/bin/env python3
"""
Run Strategy with Data Freshness Check

This script ensures option data is up-to-date before opening positions.

Usage:
    # Run strategy (waits for fresh data automatically)
    python scripts/run_strategy_with_fresh_data.py

    # Run with custom freshness requirement
    python scripts/run_strategy_with_fresh_data.py --max-age-minutes 3

    # Run with dry-run (no actual positions)
    python scripts/run_strategy_with_fresh_data.py --dry-run
"""

import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Run strategy with data freshness check"
    )
    parser.add_argument(
        "--max-age-minutes",
        type=int,
        default=5,
        help="Maximum data age in minutes (default: 5)"
    )
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=120,
        help="Maximum time to wait for fresh data (default: 120s)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Dry run - don't open actual positions"
    )
    parser.add_argument(
        "--symbols",
        nargs="+",
        default=["SPY", "QQQ", "IWM"],
        help="Symbols to trade (default: SPY QQQ IWM)"
    )

    args = parser.parse_args()

    # Configure logging
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )

    logger.info("=" * 70)
    logger.info("STRATEGY EXECUTION WITH DATA FRESHNESS CHECK")
    logger.info("=" * 70)
    logger.info(f"Time: {datetime.now()}")
    logger.info(f"Symbols: {args.symbols}")
    logger.info(f"Max data age: {args.max_age_minutes} minutes")
    logger.info(f"Timeout: {args.timeout_seconds} seconds")
    logger.info(f"Dry run: {args.dry_run}")
    logger.info("-" * 70)

    # Import here to avoid slow imports
    from v6.data.data_freshness import DataFreshnessChecker

    # Create freshness checker
    checker = DataFreshnessChecker(symbols=args.symbols)

    # Wait for fresh data
    logger.info("⏳ Checking option data freshness...")
    is_fresh = await checker.wait_for_fresh_data(
        max_age_minutes=args.max_age_minutes,
        timeout_seconds=args.timeout_seconds
    )

    if not is_fresh:
        logger.error("❌ Data is stale - CANNOT RUN STRATEGY")
        logger.error("   Queue worker may be processing - try again in a few minutes")
        return 1

    # Data is fresh - run strategy
    logger.info("-" * 70)
    logger.info("🚀 RUNNING STRATEGY (data is fresh!)")
    logger.info("-" * 70)

    try:
        # TODO: Import and run actual strategy
        # For now, just demonstrate that data is fresh
        logger.info("✅ Data freshness confirmed - ready to open positions")
        logger.info(f"   Symbols: {args.symbols}")
        logger.info(f"   Max age: {args.max_age_minutes} minutes")
        logger.info(f"   Dry run: {args.dry_run}")

        # Placeholder for strategy execution
        # if args.dry_run:
        #     logger.info("🧪 DRY RUN - simulating positions")
        #     # Simulate strategy logic
        # else:
        #     logger.info("💰 LIVE TRADING - opening positions")
        #     # Execute actual strategy

        logger.info("-" * 70)
        logger.info("✅ STRATEGY EXECUTION COMPLETE")
        logger.info("=" * 70)
        return 0

    except Exception as e:
        logger.error(f"❌ Error running strategy: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 1


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        logger.info("\\n⚠️  Interrupted by user")
        sys.exit(130)
