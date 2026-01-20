#!/usr/bin/env python3
"""
Intraday Scheduler - Option Legs Data Collection

Runs every 10 minutes from 9:30 AM - 4:00 PM ET to collect option legs data.
This is the ML training database - collects ALL available data (price, volume,
IV, Greeks, etc.) for 24 option legs per strategy.

Usage:
    python v4/schedulers/intraday_scheduler.py [--test] [--force]

Options:
    --test    Run single collection and exit (useful for testing)
    --force   Skip time check and run immediately (useful for testing)

Time Window:
    Normal execution: 9:30 AM - 4:00 PM ET (Monday-Friday)
    Auto-start: If started before 9:30 AM, sleeps until 9:30 AM
    Auto-stop: Stops execution at 4:00 PM ET
    With --force or --test: Any time
"""

import argparse
import asyncio
import logging
import signal
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytz

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from v4.scripts.collect_entry_data import ComprehensiveEntryCollector
from v4.config.loader import load_config
from v4.schedulers.validation import Validator
from v4.utils.nyse_calendar import should_skip_today


# Global flag for graceful shutdown
shutdown_requested = False


def setup_logging():
    """Configure logging to both file and console."""
    log_dir = Path("/tmp")
    log_file = log_dir / "intraday_scheduler.log"

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler(sys.stdout)
        ]
    )
    return logging.getLogger(__name__)


def signal_handler(signum, frame):
    """Handle SIGTERM/SIGINT for graceful shutdown."""
    global shutdown_requested
    logger.info(f"Received signal {signum}, initiating graceful shutdown...")
    shutdown_requested = True


def is_market_hours(force=False):
    """
    Check if current time is within market hours.

    Args:
        force: If True, bypass time check

    Returns:
        bool: True if within market hours or force=True
    """
    if force:
        return True

    us_eastern = pytz.timezone('US/Eastern')
    now = datetime.now(us_eastern)

    # Check if it's a weekday (Monday=0, Friday=4)
    if now.weekday() >= 5:  # Saturday or Sunday
        return False

    # Check if today is a market holiday
    should_skip, reason = should_skip_today()
    if should_skip:
        logger.warning(f"Today is a market holiday ({reason}), skipping execution")
        return False

    # Check if time is between 9:30 AM and 4:00 PM ET
    start_time = now.replace(hour=9, minute=30, second=0, microsecond=0)
    end_time = now.replace(hour=16, minute=0, second=0, microsecond=0)

    return start_time <= now < end_time


def calculate_wait_until_market_open():
    """
    Calculate seconds until market opens at 9:30 AM ET.

    Returns:
        int: Seconds to wait until market open
    """
    us_eastern = pytz.timezone('US/Eastern')
    now = datetime.now(us_eastern)

    # Market open time today
    market_open = now.replace(hour=9, minute=30, second=0, microsecond=0)

    # If already past market open, return 0
    if now >= market_open:
        return 0

    # Calculate seconds until market open
    wait_seconds = int((market_open - now).total_seconds())
    return max(0, wait_seconds)


def calculate_wait_until_market_close():
    """
    Calculate seconds until market closes at 4:00 PM ET.

    Returns:
        int: Seconds until market close
    """
    us_eastern = pytz.timezone('US/Eastern')
    now = datetime.now(us_eastern)

    # Market close time today
    market_close = now.replace(hour=16, minute=0, second=0, microsecond=0)

    # Calculate seconds until market close
    wait_seconds = int((market_close - now).total_seconds())
    return max(0, wait_seconds)


async def collect_with_retry(collector, max_retries=2, retry_delay=30):
    """
    Collect one snapshot with retry logic.

    Args:
        collector: ComprehensiveEntryCollector instance
        max_retries: Maximum number of collection attempts
        retry_delay: Delay in seconds between retries

    Returns:
        int: Number of records collected, or 0 if all retries failed
    """
    for attempt in range(max_retries):
        try:
            logger.info(f"Collection attempt {attempt + 1}/{max_retries}")
            records = await collector.collect_snapshot()
            logger.info(f"✓ Collection successful: {records} records")
            return records

        except Exception as e:
            logger.warning(f"Collection attempt {attempt + 1}/{max_retries} failed: {e}")
            if attempt < max_retries - 1:
                logger.info(f"Retrying in {retry_delay} seconds...")
                await asyncio.sleep(retry_delay)
            else:
                logger.error("All collection attempts failed")
                return 0


def validate_and_store_snapshot(validator, symbol, strategy_name, legs_data):
    """
    Validate option legs data before database insertion.

    Args:
        validator: Validator instance
        symbol: Symbol being validated
        strategy_name: Strategy being validated
        legs_data: List of leg data dictionaries

    Returns:
        Tuple of (is_valid, valid_legs_count, error_messages)
    """
    if not legs_data:
        logger.warning(f"No data provided for {symbol}-{strategy_name}")
        return False, 0, ["No data provided"]

    # Validate the data
    is_valid, errors = validator.validate_option_legs(legs_data, symbol, strategy_name)

    if not is_valid:
        logger.error(f"✗ Validation failed for {symbol}-{strategy_name}:")
        for error in errors:
            logger.error(f"  - {error}")
        return False, 0, errors

    # Data is valid - insert into database
    # This is handled by the collector itself, so just return success
    return True, len(legs_data), []


async def run_scheduler(test=False, force=False):
    """
    Run the intraday data collection scheduler.

    Args:
        test: Run single collection and exit
        force: Skip time check

    Returns:
        int: Exit code (0 = success, 1 = failure)
    """
    global shutdown_requested

    logger.info("Starting intraday data collection scheduler")
    logger.info(f"Mode: {'TEST (single collection)' if test else 'CONTINUOUS (every 10 minutes)'}")

    # Get configuration
    try:
        config = load_config()
        db_path = config.database.sentiment_db
        logger.info(f"Database: {db_path}")
        logger.info(f"IB Gateway: {config.ib.host}:{config.ib.port}")
    except Exception as e:
        logger.error(f"Failed to load configuration: {e}")
        return 1

    # Initialize validator
    try:
        validator = Validator(db_path=db_path)
        logger.info("Validator initialized")
    except Exception as e:
        logger.error(f"Failed to initialize validator: {e}")
        return 1

    # Initialize collector with connection pool
    try:
        collector = ComprehensiveEntryCollector(
            db_path=db_path,
            use_connection_pool=True,
            pool_size=4,
            validator=validator  # Pass validator to collector
        )
        logger.info("Collector initialized with connection pool (pool_size=4)")
        logger.info("Validation enabled for option legs data")
    except Exception as e:
        logger.error(f"Failed to initialize collector: {e}")
        return 1

    # Connect to IB Gateway
    try:
        await collector.connect()
        logger.info("✓ Connected to IB Gateway")
    except Exception as e:
        logger.error(f"Failed to connect to IB Gateway: {e}")
        return 1

    try:
        # Test mode: single collection
        if test:
            logger.info("Running single collection test...")
            start_time = datetime.now()

            records = await collect_with_retry(collector)

            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            if records > 0:
                logger.info(f"✓ Test successful: {records} records in {duration:.2f} seconds")
                return 0
            else:
                logger.error("✗ Test failed: No records collected")
                return 1

        # Continuous mode
        logger.info("Entering continuous collection mode (every 10 minutes)")

        collection_count = 0
        total_records = 0
        total_validated = 0
        total_rejected = 0
        interval_minutes = 10

        # Auto-start: wait until market open if started early
        if not force and not is_market_hours():
            us_eastern = pytz.timezone('US/Eastern')
            now = datetime.now(us_eastern)

            # Check if we're before market open
            wait_seconds = calculate_wait_until_market_open()
            if wait_seconds > 0:
                market_open_time = now + timedelta(seconds=wait_seconds)
                logger.info(f"Market not open yet. Waiting until {market_open_time.strftime('%H:%M:%S %Z')}")
                logger.info(f"Sleeping for {wait_seconds} seconds...")

                # Sleep in small increments to check for shutdown signal
                slept = 0
                while slept < wait_seconds and not shutdown_requested:
                    sleep_time = min(60, wait_seconds - slept)
                    await asyncio.sleep(sleep_time)
                    slept += sleep_time

                if shutdown_requested:
                    logger.info("Shutdown requested before market open")
                    return 0

                logger.info("✓ Market open time reached")

        # Main collection loop
        while not shutdown_requested:
            us_eastern = pytz.timezone('US/Eastern')
            now = datetime.now(us_eastern)

            # Check if within market hours
            if not is_market_hours(force=force):
                # Check if market closed
                if now.hour >= 16:  # 4:00 PM or later
                    logger.info(f"Market closed at {now.strftime('%H:%M:%S %Z')}")
                    logger.info("Auto-stop triggered. Ending collection.")
                    break
                elif now.weekday() >= 5:  # Weekend
                    logger.info(f"Weekend detected. Market closed.")
                    break
                else:
                    # Before market open (shouldn't reach here due to auto-start)
                    logger.info(f"Outside market hours: {now.strftime('%H:%M:%S %Z')}")
                    logger.info("Waiting 5 minutes to check again...")
                    await asyncio.sleep(300)
                    continue

            # Calculate time until market close
            seconds_until_close = calculate_wait_until_market_close()
            if seconds_until_close <= 0:
                logger.info("Market close time reached")
                break

            # Collection
            logger.info("=" * 70)
            logger.info(f"Collection #{collection_count + 1} at {now.strftime('%Y-%m-%d %H:%M:%S %Z')}")
            logger.info(f"Market closes in {seconds_until_close // 60} minutes")

            start_time = datetime.now()
            records = await collect_with_retry(collector)
            end_time = datetime.now()

            duration = (end_time - start_time).total_seconds()

            if records > 0:
                collection_count += 1
                total_records += records
                total_validated += collector.stats_validated
                total_rejected += collector.stats_rejected
                logger.info(f"✓ Collection #{collection_count} complete: {records} records in {duration:.2f}s")
                logger.info(f"  Total: {collection_count} collections, {total_records} records")
                logger.info(f"  Validation: {collector.stats_validated} validated, {collector.stats_rejected} rejected")
            else:
                logger.warning(f"✗ Collection #{collection_count + 1} failed")

            # Check for shutdown
            if shutdown_requested:
                logger.info("Shutdown requested, ending collection")
                break

            # Calculate next collection time
            next_collection = now + timedelta(minutes=interval_minutes)

            # Check if next collection would be after market close
            seconds_until_close = calculate_wait_until_market_close()
            if seconds_until_close < interval_minutes * 60:
                logger.info(f"Next collection would be after market close (closes in {seconds_until_close}s)")
                logger.info("Ending collection for the day")
                break

            # Wait until next collection
            wait_seconds = interval_minutes * 60
            logger.info(f"Next collection at {next_collection.strftime('%H:%M:%S %Z')}")
            logger.info(f"Waiting {wait_seconds}s...")

            # Sleep in small increments to check for shutdown signal
            slept = 0
            while slept < wait_seconds and not shutdown_requested:
                sleep_time = min(60, wait_seconds - slept)
                await asyncio.sleep(sleep_time)
                slept += sleep_time

        # Summary
        logger.info("=" * 70)
        logger.info("Intraday Collection Summary")
        logger.info("=" * 70)
        logger.info(f"Total collections: {collection_count}")
        logger.info(f"Total records: {total_records}")
        logger.info(f"Total validated: {total_validated}")
        logger.info(f"Total rejected: {total_rejected}")
        if collection_count > 0:
            logger.info(f"Average records/collection: {total_records / collection_count:.1f}")
            logger.info(f"Validation rate: {total_validated / (total_validated + total_rejected) * 100:.1f}%")
        logger.info("=" * 70)

        return 0

    except Exception as e:
        logger.error(f"Unexpected error during data collection: {e}", exc_info=True)
        return 1

    finally:
        # Always disconnect
        await collector.disconnect()
        logger.info("Disconnected from IB Gateway")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Intraday scheduler for option legs data collection"
    )
    parser.add_argument(
        '--test',
        action='store_true',
        help='Run single collection and exit'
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

    # Setup signal handlers for graceful shutdown
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    # Run scheduler
    exit_code = asyncio.run(run_scheduler(test=args.test, force=args.force))

    # Exit
    logger.info(f"Scheduler completed with exit code {exit_code}")
    sys.exit(exit_code)


if __name__ == '__main__':
    main()
