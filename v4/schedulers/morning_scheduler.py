#!/usr/bin/env python3
"""
Morning Scheduler - Historical ETF Data Collection

Runs at 9:00 AM ET to collect historical data for 70+ ETFs.
This establishes the baseline for each day (prices, volume, Greeks, IV, historical volatility).

Usage:
    python v4/schedulers/morning_scheduler.py [--force]

Options:
    --force    Skip time check and run immediately (useful for testing)

Time Window:
    Normal execution: 9:00 AM - 9:45 AM ET (Monday-Friday)
    With --force: Any time
"""

import argparse
import logging
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytz

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from tws_data_fetcher import TWSDataFetcher
from v4.config import get_config


def setup_logging():
    """Configure logging to both file and console."""
    log_dir = Path("/tmp")
    log_file = log_dir / "morning_scheduler.log"

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler(sys.stdout)
        ]
    )
    return logging.getLogger(__name__)


def is_valid_time_window(force=False):
    """
    Check if current time is within the valid execution window.

    Args:
        force: If True, bypass time check

    Returns:
        bool: True if within valid time window or force=True
    """
    if force:
        return True

    us_eastern = pytz.timezone('US/Eastern')
    now = datetime.now(us_eastern)

    # Check if it's a weekday (Monday=0, Friday=5)
    if now.weekday() >= 5:  # Saturday or Sunday
        return False

    # Check if time is between 9:00 AM and 9:45 AM ET
    start_time = now.replace(hour=9, minute=0, second=0, microsecond=0)
    end_time = now.replace(hour=9, minute=45, second=0, microsecond=0)

    return start_time <= now <= end_time


def connect_with_retry(fetcher, max_retries=2, retry_delay=30):
    """
    Connect to IB Gateway with retry logic.

    Args:
        fetcher: TWSDataFetcher instance
        max_retries: Maximum number of connection attempts
        retry_delay: Delay in seconds between retries

    Returns:
        bool: True if connection successful, False otherwise
    """
    for attempt in range(max_retries):
        try:
            fetcher._connect_tws()
            logger.info("Successfully connected to IB Gateway")
            return True
        except Exception as e:
            logger.warning(f"Connection attempt {attempt + 1}/{max_retries} failed: {e}")
            if attempt < max_retries - 1:
                logger.info(f"Retrying in {retry_delay} seconds...")
                time.sleep(retry_delay)
            else:
                logger.error("All connection attempts failed")
                return False


def run_scheduler(force=False):
    """
    Run the morning data collection scheduler.

    Args:
        force: Skip time check and run immediately

    Returns:
        int: Exit code (0 = success, 1 = failure)
    """
    # Check time window
    if not is_valid_time_window(force):
        us_eastern = pytz.timezone('US/Eastern')
        now = datetime.now(us_eastern)
        logger.warning(
            f"Current time {now.strftime('%Y-%m-%d %H:%M:%S %Z')} is outside "
            "valid window (9:00-9:45 AM ET, Monday-Friday). "
            "Use --force to override."
        )
        return 1

    logger.info("Starting morning data collection scheduler")

    # Get configuration
    try:
        config = get_config()
        db_path = config.database.sentiment_data
        ib_port = config.ib.port
    except Exception as e:
        logger.error(f"Failed to load configuration: {e}")
        return 1

    # Initialize data fetcher
    fetcher = TWSDataFetcher(db_path=db_path, tws_port=ib_port)

    # Connect to IB Gateway with retry
    if not connect_with_retry(fetcher):
        logger.error("Failed to connect to IB Gateway after retries")
        return 1

    try:
        # Get contracts to fetch
        logger.info("Checking for contracts needing data updates...")
        contracts_to_fetch = fetcher.get_contracts_to_fetch()

        if not contracts_to_fetch:
            logger.info("No contracts need data updates at this time")
            return 0

        logger.info(f"Found {len(contracts_to_fetch)} contracts to update")

        # Fetch historical data
        total_bars = 0
        successful_contracts = 0
        failed_contracts = 0

        for params in contracts_to_fetch:
            contract = params['contract']
            logger.info(
                f"Fetching {contract.symbol} - {params['whatToShow']} "
                f"({params['durationStr']} {params['barSizeSetting']})"
            )

            try:
                bars = fetcher.ib.reqHistoricalData(
                    contract,
                    endDateTime=params['endDateTime'],
                    durationStr=params['durationStr'],
                    barSizeSetting=params['barSizeSetting'],
                    whatToShow=params['whatToShow'],
                    useRTH=params['useRTH'],
                    timeout=params['timeout'],
                    formatDate=params['formatDate']
                )

                if bars:
                    # Insert data into database
                    import sqlite3
                    symbol = contract.symbol
                    what_to_show = params['whatToShow']

                    with fetcher._get_db_connection() as conn:
                        cursor = conn.cursor()

                        # Get sec_type from trading table
                        cursor.execute(
                            "SELECT sec_type FROM trading WHERE symbol = ? AND what_to_show = ? LIMIT 1",
                            (symbol, what_to_show)
                        )
                        result = cursor.fetchone()
                        sec_type = result[0] if result else 'STK'

                        data_to_insert = [
                            (symbol, what_to_show, bar.date, bar.open, bar.high, bar.low,
                             bar.close, bar.volume, bar.average, bar.barCount, sec_type)
                            for bar in bars
                        ]

                        cursor.executemany(
                            "INSERT OR REPLACE INTO market_data "
                            "(symbol, what_to_show, date, open, high, low, close, volume, "
                            "average, barCount, sec_type) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            data_to_insert
                        )
                        conn.commit()

                    total_bars += len(bars)
                    successful_contracts += 1
                    logger.info(f"  ✓ Received {len(bars)} bars")
                else:
                    failed_contracts += 1
                    logger.warning(f"  ✗ No bars received")

            except Exception as e:
                failed_contracts += 1
                logger.error(f"  ✗ Error fetching {contract.symbol}: {e}")

        # Summary
        logger.info("=" * 60)
        logger.info("Morning Collection Summary")
        logger.info("=" * 60)
        logger.info(f"Total contracts attempted: {len(contracts_to_fetch)}")
        logger.info(f"Successful: {successful_contracts}")
        logger.info(f"Failed: {failed_contracts}")
        logger.info(f"Total bars inserted: {total_bars}")
        logger.info("=" * 60)

        return 0 if failed_contracts == 0 else 1

    except Exception as e:
        logger.error(f"Unexpected error during data collection: {e}", exc_info=True)
        return 1
    finally:
        # Always disconnect
        fetcher._disconnect_tws()
        logger.info("Disconnected from IB Gateway")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Morning scheduler for historical ETF data collection"
    )
    parser.add_argument(
        '--force',
        action='store_true',
        help='Skip time check and run immediately'
    )

    args = parser.parse_args()

    # Setup logging
    global logger
    logger = setup_logging()

    # Run scheduler
    exit_code = run_scheduler(force=args.force)

    # Exit
    logger.info(f"Scheduler completed with exit code {exit_code}")
    sys.exit(exit_code)


if __name__ == '__main__':
    main()
