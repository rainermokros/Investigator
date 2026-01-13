#!/usr/bin/env python3
"""
Test rate limiting with IB Gateway connection.

This script:
1. Connects to IB Gateway with rate limiting enabled
2. Iterates through 10 ETFs from trading table
3. Requests historical data for each
4. Measures total time and verifies rate limiting
5. Logs rate limit events to /tmp/test_rate_limit.log

Expected behavior:
- With rate limiting (5 req/s), 10 ETFs should take ~2-3 seconds
- Without rate limiting, 10 ETFs would complete much faster
- No IB rate limit errors (321, 162, 200) should occur

Usage:
    python3 v4/scripts/test_rate_limit.py
"""

import sys
import time
import logging
from pathlib import Path
import sqlite3
from typing import List, Tuple

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from ib_async import IB, Stock, BarData
from v4.config.loader import load_config
from v4.utils.logging_setup import get_logger


# Setup logging to file
LOG_FILE = "/tmp/test_rate_limit.log"
file_handler = logging.FileHandler(LOG_FILE)
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))


class RateLimitTester:
    """Test rate limiting with IB Gateway."""

    def __init__(self, db_path: str = None):
        self.config = load_config()
        if db_path is None:
            db_path = self.config.database.sentiment_db
        self.db_path = db_path

        # Setup logger
        self.logger = get_logger(__name__)
        self.logger.addHandler(file_handler)

        self.ib = IB()
        self.results = {
            'success': [],
            'failed': [],
            'rate_limit_events': []
        }

    def get_etfs_from_db(self, limit: int = 10) -> List[Tuple]:
        """
        Get ETFs from trading table.

        Args:
            limit: Maximum number of ETFs to return (default: 10)

        Returns:
            List of (symbol, exchange, currency, conId) tuples
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            SELECT DISTINCT symbol, exchange, currency, conId
            FROM trading
            WHERE sec_type = 'STK' AND conId IS NOT NULL
            ORDER BY symbol
            LIMIT ?
        """, (limit,))

        etfs = cursor.fetchall()
        conn.close()

        return etfs

    def connect(self) -> bool:
        """Connect to IB Gateway."""
        try:
            self.logger.info(f"Connecting to IB Gateway at {self.config.ib.host}:{self.config.ib.port}...")
            print(f"Connecting to IB Gateway at {self.config.ib.host}:{self.config.ib.port}...")

            # Check if rate limiting is enabled
            if hasattr(self.config, 'rate_limit') and self.config.rate_limit.enabled:
                rate = self.config.rate_limit.requests_per_second
                burst = self.config.rate_limit.burst_capacity
                print(f"✓ Rate limiting ENABLED: {rate} req/s, burst capacity {burst}")
                self.logger.info(f"Rate limiting enabled: {rate} req/s, burst {burst}")
            else:
                print("✓ Rate limiting DISABLED")
                self.logger.warning("Rate limiting disabled - this may cause API errors")

            self.ib.connect(
                self.config.ib.host,
                self.config.ib.port,
                clientId=98
            )
            print("✓ Connected to IB Gateway")
            self.logger.info("Connected to IB Gateway")
            return True
        except Exception as e:
            print(f"✗ Failed to connect: {e}")
            self.logger.error(f"Failed to connect: {e}")
            return False

    def fetch_historical_data(self, symbol: str, exchange: str, currency: str, conId: int) -> bool:
        """
        Fetch historical data for an ETF.

        Args:
            symbol: ETF symbol
            exchange: Exchange
            currency: Currency
            conId: Contract ID

        Returns:
            True if successful, False otherwise
        """
        try:
            # Create contract using conId for efficiency
            contract = Stock(conId=conId, exchange=exchange)

            # Request historical data (1 day bars, last 1 day)
            self.logger.info(f"Requesting historical data for {symbol}...")

            bars = self.ib.reqHistoricalData(
                contract,
                endDateTime='',
                durationStr='1 D',
                barSizeSetting='1 day',
                whatToShow='TRADES',
                useRTH=True,
                formatDate=1
            )

            if bars and len(bars) > 0:
                self.logger.info(f"✓ {symbol}: received {len(bars)} bars")
                return True
            else:
                self.logger.warning(f"✗ {symbol}: no data received")
                return False

        except Exception as e:
            error_msg = str(e)
            self.logger.error(f"✗ {symbol}: {error_msg}")

            # Check for rate limit errors
            if any(code in error_msg for code in ['321', '162', '200']):
                self.results['rate_limit_events'].append({
                    'symbol': symbol,
                    'error': error_msg
                })
                self.logger.error(f"RATE LIMIT ERROR for {symbol}: {error_msg}")

            return False

    def run_test(self, num_etfs: int = 10) -> None:
        """
        Run rate limit test.

        Args:
            num_etfs: Number of ETFs to test (default: 10)
        """
        print("\n" + "=" * 70)
        print("Rate Limit Test")
        print("=" * 70)
        print(f"Testing {num_etfs} ETFs with rate limiting")
        print(f"Log file: {LOG_FILE}")
        print("=" * 70)

        # Get ETFs
        etfs = self.get_etfs_from_db(limit=num_etfs)

        if not etfs:
            print("✗ No ETFs found in database")
            self.logger.error("No ETFs found in database")
            return

        print(f"\nTesting {len(etfs)} ETFs...")
        print("-" * 70)

        # Start timing
        start_time = time.time()

        # Test each ETF
        for i, (symbol, exchange, currency, conId) in enumerate(etfs, 1):
            print(f"{i:2}. Fetching {symbol}...", end=' ')

            success = self.fetch_historical_data(symbol, exchange, currency, conId)

            if success:
                print(f"✓")
                self.results['success'].append(symbol)
            else:
                print(f"✗")
                self.results['failed'].append(symbol)

        # End timing
        elapsed_time = time.time() - start_time

        # Print results
        print("\n" + "=" * 70)
        print("Test Results")
        print("=" * 70)
        print(f"Total time: {elapsed_time:.2f} seconds")
        print(f"ETFs tested: {len(etfs)}")
        print(f"Successful: {len(self.results['success'])}")
        print(f"Failed: {len(self.results['failed'])}")

        # Analyze timing
        avg_time = elapsed_time / len(etfs)
        print(f"Average time per ETF: {avg_time:.2f} seconds")

        # Check if rate limiting was effective
        if hasattr(self.config, 'rate_limit') and self.config.rate_limit.enabled:
            expected_rate = self.config.rate_limit.requests_per_second
            expected_min_time = len(etfs) / expected_rate

            print(f"\nRate limiting analysis:")
            print(f"  Expected rate: {expected_rate} req/s")
            print(f"  Expected minimum time: {expected_min_time:.2f} seconds")

            if elapsed_time >= expected_min_time * 0.8:  # Allow 20% tolerance
                print(f"  ✓ Rate limiting appears ACTIVE (elapsed >= expected)")
            else:
                print(f"  ⚠ Rate limiting may not be working (elapsed < expected)")

        # Check for rate limit errors
        if self.results['rate_limit_events']:
            print(f"\n⚠ RATE LIMIT ERRORS DETECTED: {len(self.results['rate_limit_events'])}")
            for event in self.results['rate_limit_events']:
                print(f"  - {event['symbol']}: {event['error'][:50]}...")
        else:
            print(f"\n✓ No rate limit errors (321, 162, 200) detected")

        print("\n" + "=" * 70)
        print(f"Log file: {LOG_FILE}")
        print("=" * 70)

        # Log summary
        self.logger.info("=" * 70)
        self.logger.info("Test Summary")
        self.logger.info("=" * 70)
        self.logger.info(f"Total time: {elapsed_time:.2f} seconds")
        self.logger.info(f"ETFs tested: {len(etfs)}")
        self.logger.info(f"Successful: {len(self.results['success'])}")
        self.logger.info(f"Failed: {len(self.results['failed'])}")
        self.logger.info(f"Rate limit errors: {len(self.results['rate_limit_events'])}")

        if self.results['rate_limit_events']:
            self.logger.warning("Rate limit errors detected - rate may be too high")
        else:
            self.logger.info("No rate limit errors - rate limiting working correctly")

    def disconnect(self) -> None:
        """Disconnect from IB Gateway."""
        try:
            self.ib.disconnect()
            self.logger.info("Disconnected from IB Gateway")
        except:
            pass


def main():
    """Main test function."""
    tester = RateLimitTester()

    try:
        # Connect
        if not tester.connect():
            print("Failed to connect to IB Gateway")
            sys.exit(1)

        # Run test with 10 ETFs
        tester.run_test(num_etfs=10)

    finally:
        # Disconnect
        tester.disconnect()


if __name__ == "__main__":
    main()
