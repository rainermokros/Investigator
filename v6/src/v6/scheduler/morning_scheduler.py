"""
Morning Scheduler - 9:00 AM Historical ETF Data Collection

This scheduler runs at 9:00 AM ET to collect historical ETF data (SPY, QQQ, IWM).
Establishes the daily baseline for prices, volume, Greeks, IV, and historical volatility.

**Schedule:** 9:00 AM ET Monday-Friday (market days only)
**Window:** 9:00-9:45 AM ET (45-minute execution window)
**Purpose:** One-time daily historical data collection

Usage:
    # Run immediately (skip time check)
    python -m src.v6.scheduler.morning_scheduler --force

    # Run with time check (only within 9:00-9:45 AM ET window)
    python -m src.v6.scheduler.morning_scheduler

Cron setup:
    0 9 * * 1-5 cd /home/bigballs/project/bot && python -m src.v6.scheduler.morning_scheduler
"""

import argparse
import asyncio
import sys
from datetime import datetime, time
from pathlib import Path

from loguru import logger

from v6.scheduler.nyse_calendar import NYSECalendar


class MorningScheduler:
    """
    Morning scheduler for historical ETF data collection.

    Runs at 9:00 AM ET to fetch daily historical data for SPY, QQQ, IWM.
    Uses existing load_historical_data module for data collection.
    """

    # Time window for execution (9:00-9:45 AM ET)
    WINDOW_START = time(9, 0)   # 9:00 AM
    WINDOW_END = time(9, 45)    # 9:45 AM

    def __init__(self, force_run: bool = False):
        """
        Initialize morning scheduler.

        Args:
            force_run: Skip time window check and run immediately
        """
        self.force_run = force_run
        self.nyse = NYSECalendar()
        self._setup_logging()

    def _setup_logging(self):
        """Configure logging."""
        log_dir = Path("logs/scheduler")
        log_dir.mkdir(parents=True, exist_ok=True)

        logger.remove()
        logger.add(
            sys.stderr,
            level="INFO",
            format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
        )
        logger.add(
            log_dir / "morning_scheduler.log",
            rotation="50 MB",
            retention="30 days",
            level="DEBUG",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}"
        )

    def is_within_time_window(self) -> bool:
        """
        Check if current time is within execution window.

        Returns:
            True if within 9:00-9:45 AM ET window, False otherwise
        """
        now = datetime.now()
        current_time = now.time()

        # Check if within window
        within_window = self.WINDOW_START <= current_time <= self.WINDOW_END

        logger.info(f"Time check: {now.strftime('%H:%M:%S')} ET (window: 9:00-9:45 AM ET)")
        logger.info(f"Within window: {within_window}")

        return within_window

    def should_run(self) -> bool:
        """
        Check if scheduler should run now.

        Returns:
            True if all conditions met, False otherwise
        """
        # Force flag bypasses all checks
        if self.force_run:
            logger.warning("FORCE mode: Bypassing time and trading day checks")
            return True

        # Check if trading day
        if not self.nyse.is_trading_day():
            logger.info(f"Not a trading day: {datetime.now().date()}")
            return False

        # Check time window
        if not self.is_within_time_window():
            logger.info(f"Outside time window (9:00-9:45 AM ET)")
            return False

        return True

    async def collect_data(self) -> bool:
        """
        Collect historical ETF data from IB Gateway.

        Uses existing load_historical_data module to fetch:
        - Daily OHLCV bars (last 5 days)
        - Implied Volatility (IV)
        - Historical Volatility (HV)

        Returns:
            True if collection succeeded, False otherwise
        """
        try:
            from v6.scripts.load_historical_data import load_from_ib_async

            symbols = ["SPY", "QQQ", "IWM"]

            logger.info("=" * 70)
            logger.info("MORNING SCHEDULER - HISTORICAL DATA COLLECTION")
            logger.info("=" * 70)
            logger.info(f"Symbols: {symbols}")
            logger.info(f"Data types: OHLCV, IV, HV")
            logger.info(f"Duration: Last 5 trading days")
            logger.info("-" * 70)

            # Load 5 days of daily bars
            total_bars = await load_from_ib_async(
                symbols=symbols,
                interval="1d",
                days=5,
                ib_host="127.0.0.1",
                ib_port=4002,
            )

            if total_bars > 0:
                logger.info("=" * 70)
                logger.info(f"SUCCESS: Collected {total_bars} bars")
                logger.info("=" * 70)
                return True
            else:
                logger.error("FAILED: No data collected")
                return False

        except Exception as e:
            logger.error(f"Error during data collection: {e}", exc_info=True)
            return False

    async def run(self) -> int:
        """
        Run morning scheduler.

        Returns:
            Exit code (0 = success, 1 = failure)
        """
        logger.info("=" * 70)
        logger.info("MORNING SCHEDULER STARTED")
        logger.info("=" * 70)
        logger.info(f"Time: {datetime.now()}")
        logger.info(f"Force mode: {self.force_run}")
        logger.info("-" * 70)

        # Check if should run
        if not self.should_run():
            logger.info("Scheduler conditions not met - exiting")
            return 0  # Not an error, just not time yet

        # Collect data with retry on failure
        max_retries = 2  # Initial attempt + 1 retry
        retry_delay = 30  # 30 seconds

        for attempt in range(max_retries):
            try:
                if attempt > 0:
                    logger.info(f"Retry attempt {attempt}/{max_retries - 1} (after {retry_delay}s delay)...")
                    await asyncio.sleep(retry_delay)

                success = await self.collect_data()

                if success:
                    logger.info("=" * 70)
                    logger.info("MORNING SCHEDULER COMPLETED SUCCESSFULLY")
                    logger.info("=" * 70)
                    return 0
                else:
                    if attempt < max_retries - 1:
                        logger.warning("Collection failed, will retry...")
                    else:
                        logger.error("Collection failed after all retries")

            except Exception as e:
                logger.error(f"Error on attempt {attempt + 1}: {e}", exc_info=True)

                if attempt < max_retries - 1:
                    logger.warning(f"Will retry in {retry_delay}s...")
                else:
                    logger.error("All retry attempts exhausted")

        logger.error("=" * 70)
        logger.error("MORNING SCHEDULER FAILED")
        logger.error("=" * 70)
        return 1


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Morning scheduler - 9:00 AM historical ETF data collection"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Skip time check and run immediately"
    )

    args = parser.parse_args()

    # Create and run scheduler
    scheduler = MorningScheduler(force_run=args.force)

    exit_code = asyncio.run(scheduler.run())

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
