#!/usr/bin/env python3
"""
Test IB Gateway connection and verify ETF universe.

This script:
1. Connects to IB Gateway on port 4002
2. Qualifies contracts for all 71 ETFs in trading table
3. Reports which ETFs succeed/fail qualification
4. Logs conIds for successful qualifications
5. Tests a small historical data request (1 day) for first 3 ETFs

Usage:
    python3 v4/scripts/test_etf_universe.py
"""

import sys
from pathlib import Path
import sqlite3
from typing import List, Dict, Tuple
import json

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from ib_async import IB, Contract, Stock, util
from v4.config.loader import load_config


class ETFUniverseTester:
    """Test IB Gateway connection and ETF qualification."""

    def __init__(self, db_path: str = None):
        self.config = load_config()
        if db_path is None:
            db_path = self.config.database.sentiment_db
        self.db_path = db_path
        self.ib = IB()
        self.results = {
            'qualified': [],
            'failed': [],
            'test_fetch': []
        }

    def get_etfs_from_db(self) -> List[Tuple]:
        """Get all unique ETFs from trading table."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            SELECT DISTINCT symbol, exchange, currency
            FROM trading
            WHERE sec_type = 'STK'
            ORDER BY symbol
        """)

        etfs = cursor.fetchall()
        conn.close()

        return etfs

    def connect(self) -> bool:
        """Connect to IB Gateway."""
        try:
            print(f"Connecting to IB Gateway at {self.config.ib.host}:{self.config.ib.port}...")
            self.ib.connect(
                self.config.ib.host,
                self.config.ib.port,
                clientId=99
            )
            print("✓ Connected to IB Gateway")
            return True
        except Exception as e:
            print(f"✗ Failed to connect: {e}")
            return False

    def qualify_etfs(self, etfs: List[Tuple]) -> None:
        """Qualify all ETF contracts and log results."""
        print(f"\nQualifying {len(etfs)} ETFs...")
        print("=" * 70)

        for i, (symbol, exchange, currency) in enumerate(etfs, 1):
            # Create stock contract
            contract = Stock(
                symbol=symbol,
                exchange=exchange,
                currency=currency if currency else 'USD'
            )

            try:
                # Qualify contract
                qualified = self.ib.qualifyContracts(contract)

                if qualified and len(qualified) > 0:
                    qualified_contract = qualified[0]
                    conId = qualified_contract.conId

                    print(f"{i:3}. ✓ {symbol:8} conId={conId}")

                    self.results['qualified'].append({
                        'symbol': symbol,
                        'conId': conId,
                        'exchange': exchange,
                        'currency': currency
                    })
                else:
                    print(f"{i:3}. ✗ {symbol:8} Failed qualification (no qualified contract returned)")

                    self.results['failed'].append({
                        'symbol': symbol,
                        'reason': 'No qualified contract returned'
                    })

            except Exception as e:
                print(f"{i:3}. ✗ {symbol:8} Error: {e}")

                self.results['failed'].append({
                    'symbol': symbol,
                    'reason': str(e)
                })

        print("=" * 70)
        print(f"\n✓ Qualified {len(self.results['qualified'])} of {len(etfs)} ETFs")

        if self.results['failed']:
            print(f"\n✗ Failed ETFs ({len(self.results['failed'])}):")
            for fail in self.results['failed']:
                print(f"  - {fail['symbol']}: {fail['reason']}")

    def test_data_fetch(self, num_tests: int = 3) -> None:
        """Test historical data fetch for first few ETFs."""
        if not self.results['qualified']:
            print("\n✗ No qualified ETFs to test data fetch")
            return

        test_etfs = self.results['qualified'][:num_tests]

        print(f"\nTesting historical data fetch for {len(test_etfs)} ETFs...")
        print("=" * 70)

        for i, etf_info in enumerate(test_etfs, 1):
            symbol = etf_info['symbol']
            conId = etf_info['conId']

            # Create contract using conId for efficiency
            contract = Contract(conId=conId)

            try:
                print(f"\n{i}. Testing {symbol} (conId={conId})...")

                # Request 1 day of data
                bars = self.ib.reqHistoricalData(
                    contract,
                    endDateTime='',
                    durationStr='1 D',
                    barSizeSetting='1 hour',
                    whatToShow='TRADES',
                    useRTH=False,
                    timeout=60,
                    formatDate=1
                )

                if bars:
                    print(f"   ✓ Received {len(bars)} bars")

                    # Show first and last bar
                    if len(bars) > 0:
                        first = bars[0]
                        last = bars[-1]
                        print(f"   Range: {first.date} to {last.date}")
                        print(f"   Price range: ${min(bar.close for bar in bars):.2f} - ${max(bar.close for bar in bars):.2f}")

                    self.results['test_fetch'].append({
                        'symbol': symbol,
                        'success': True,
                        'bars': len(bars)
                    })
                else:
                    print(f"   ✗ No bars received")

                    self.results['test_fetch'].append({
                        'symbol': symbol,
                        'success': False,
                        'bars': 0,
                        'error': 'No bars received'
                    })

            except Exception as e:
                print(f"   ✗ Error: {e}")

                self.results['test_fetch'].append({
                    'symbol': symbol,
                    'success': False,
                    'bars': 0,
                    'error': str(e)
                })

        print("\n" + "=" * 70)

        successful_fetches = sum(1 for t in self.results['test_fetch'] if t['success'])
        print(f"\n✓ Test data fetch: {successful_fetches}/{len(test_etfs)} successful")

    def save_results(self, output_file: str = '/tmp/test_etf_universe_results.json'):
        """Save test results to JSON file."""
        with open(output_file, 'w') as f:
            json.dump(self.results, f, indent=2)

        print(f"\n✓ Results saved to {output_file}")

    def run(self) -> None:
        """Run complete test suite."""
        print("\n" + "=" * 70)
        print("ETF UNIVERSE VERIFICATION TEST")
        print("=" * 70)

        # Connect to IB Gateway
        if not self.connect():
            print("\n✗ Cannot proceed without IB Gateway connection")
            return

        try:
            # Get ETFs from database
            etfs = self.get_etfs_from_db()
            print(f"\n✓ Found {len(etfs)} unique ETFs in trading table")

            # Qualify all ETFs
            self.qualify_etfs(etfs)

            # Test data fetch for first few ETFs
            if self.results['qualified']:
                self.test_data_fetch(num_tests=3)

            # Save results
            self.save_results()

            # Print summary
            print("\n" + "=" * 70)
            print("TEST SUMMARY")
            print("=" * 70)
            print(f"Total ETFs tested:     {len(etfs)}")
            print(f"Qualified:             {len(self.results['qualified'])} ({len(self.results['qualified'])/len(etfs)*100:.1f}%)")
            print(f"Failed:                {len(self.results['failed'])}")

            if self.results['test_fetch']:
                successful_fetches = sum(1 for t in self.results['test_fetch'] if t['success'])
                print(f"Test fetch successful: {successful_fetches}/{len(self.results['test_fetch'])}")

            print("=" * 70)

        finally:
            self.ib.disconnect()
            print("\n✓ Disconnected from IB Gateway")


def main():
    """Main entry point."""
    tester = ETFUniverseTester()
    tester.run()


if __name__ == '__main__':
    main()
