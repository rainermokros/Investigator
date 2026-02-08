"""
Daily Derived Statistics Scheduler

This script runs the derived statistics calculation on a schedule.
Designed to be run via cron or systemd timer.

Usage:
    # Run once immediately
    python -m src.v6.scripts.schedule_derived_statistics

    # Run via cron (every day at 6 PM ET)
    0 18 * * 1-5 cd /path/to/bot && python -m src.v6.scripts.schedule_derived_statistics

    # Run via systemd (see unit file in v6/systemd/)
"""

import asyncio
import signal
import sys
from datetime import datetime, time, timedelta
from pathlib import Path

from loguru import logger

from v6.data.derived_statistics import DerivedStatisticsTable
from v6.data.option_snapshots import OptionSnapshotsTable
from v6.scripts.derive_statistics import StatisticsCalculator


class StatisticsScheduler:
    """
    Scheduler for daily derived statistics calculation.

    Runs once per day after market close (default: 6 PM ET).
    """

    def __init__(
        self,
        run_time: time = time(18, 0),  # 6 PM
        symbols: list[str] = ["SPY", "QQQ", "IWM"]
    ):
        """
        Initialize scheduler.

        Args:
            run_time: Time to run calculation (default: 6 PM ET)
            symbols: List of symbols to process
        """
        self.run_time = run_time
        self.symbols = symbols
        self.running = False

        # Configure logging
        self._setup_logging()

    def _setup_logging(self):
        """Configure logging."""
        log_dir = Path("logs")
        log_dir.mkdir(exist_ok=True)

        logger.remove()
        logger.add(
            sys.stderr,
            level="INFO",
            format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
        )
        logger.add(
            log_dir / "derived_statistics_scheduler.log",
            rotation="50 MB",
            retention="30 days",
            level="DEBUG",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}"
        )

    def run_once(self) -> int:
        """
        Run statistics calculation once.

        Returns:
            int: Number of statistics records saved
        """
        logger.info("Starting derived statistics calculation...")

        try:
            # Create tables
            snapshots_table = OptionSnapshotsTable()
            stats_table = DerivedStatisticsTable()

            # Create calculator
            calculator = StatisticsCalculator(snapshots_table, stats_table)

            # Check if we have snapshots data
            snapshots_summary = snapshots_table.get_snapshot_stats()
            logger.info(f"Option snapshots: {snapshots_summary['total_rows']} rows")

            if snapshots_summary['total_rows'] == 0:
                logger.warning("No option snapshots data available - skipping calculation")
                return 0

            # Calculate and save statistics
            records_saved = calculator.calculate_and_save(
                symbols=self.symbols,
                overwrite=True  # Overwrite in case we're recalculating
            )

            logger.info(f"✓ Saved {records_saved} statistics records")

            # Print summary
            summary = stats_table.get_statistics_summary()
            logger.info(f"Statistics table summary: {summary}")

            return records_saved

        except Exception as e:
            logger.error(f"Failed to calculate derived statistics: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return 0

    async def run_scheduled(self):
        """
        Run scheduler continuously (waiting for run time each day).

        This is useful for running as a background service.
        """
        logger.info(f"Starting derived statistics scheduler (runs at {self.run_time})...")
        self.running = True

        # Setup signal handlers
        def signal_handler(sig, frame):
            logger.info("Received shutdown signal")
            self.running = False

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        while self.running:
            now = datetime.now()

            # Check if it's time to run
            if now.time() >= self.run_time:
                # Check if we haven't run yet today
                if not self._has_run_today():
                    logger.info("Scheduled run time reached!")
                    records_saved = self.run_once()
                    self._mark_run_today()

                    if records_saved > 0:
                        logger.info(f"✓ Scheduled calculation completed: {records_saved} records")
                    else:
                        logger.warning("Scheduled calculation completed with no records")

            # Calculate time until next run
            if now.time() < self.run_time:
                # Run time is later today
                next_run = now.replace(
                    hour=self.run_time.hour,
                    minute=self.run_time.minute,
                    second=0,
                    microsecond=0
                )
            else:
                # Run time is tomorrow
                next_run = (now.replace(
                    hour=self.run_time.hour,
                    minute=self.run_time.minute,
                    second=0,
                    microsecond=0
                ) + timedelta(days=1))

            seconds_until_run = (next_run - now).total_seconds()

            logger.info(f"Next run at {next_run} (in {seconds_until_run/3600:.1f} hours)")

            # Sleep for 1 minute (or until next run if less than 1 minute)
            sleep_time = min(60, seconds_until_run)
            await asyncio.sleep(sleep_time)

        logger.info("Scheduler stopped")

    def _has_run_today(self) -> bool:
        """Check if calculation has already run today."""
        marker_file = Path("logs/.last_stats_run")
        if not marker_file.exists():
            return False

        try:
            last_run = datetime.fromtimestamp(marker_file.stat().st_mtime)
            return last_run.date() == datetime.now().date()
        except Exception:
            return False

    def _mark_run_today(self):
        """Mark that calculation has run today."""
        marker_file = Path("logs/.last_stats_run")
        marker_file.touch()


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Derived Statistics Scheduler"
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run once and exit (default: run continuously)"
    )
    parser.add_argument(
        "--time",
        type=str,
        default="18:00",
        help="Run time in HH:MM format (default: 18:00)"
    )
    parser.add_argument(
        "--symbols",
        type=str,
        nargs="+",
        default=["SPY", "QQQ", "IWM"],
        help="Symbols to process (default: SPY QQQ IWM)"
    )

    args = parser.parse_args()

    # Parse run time
    hour, minute = map(int, args.time.split(":"))
    run_time = time(hour=hour, minute=minute)

    # Create scheduler
    scheduler = StatisticsScheduler(
        run_time=run_time,
        symbols=args.symbols
    )

    if args.once:
        # Run once and exit
        logger.info("Running derived statistics calculation once...")
        records_saved = scheduler.run_once()

        if records_saved > 0:
            logger.info(f"✓ Calculation completed: {records_saved} records saved")
            sys.exit(0)
        else:
            logger.warning("Calculation completed with no records saved")
            sys.exit(1)
    else:
        # Run continuously
        try:
            asyncio.run(scheduler.run_scheduled())
        except KeyboardInterrupt:
            logger.info("Interrupted by user")
            sys.exit(0)


if __name__ == "__main__":
    main()
