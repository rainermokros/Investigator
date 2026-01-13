#!/usr/bin/env python3
"""
Update trading table with conIds from ETF universe test.

This script:
1. Reads test results from ETF universe test (or re-runs qualification)
2. Adds conId column to trading table if it doesn't exist
3. Updates trading table with conIds for all ETFs
4. Reports update count and any issues

Usage:
    python3 v4/scripts/update_conids.py
"""

import sys
from pathlib import Path
import sqlite3
import json
from typing import Dict, List

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from ib_async import IB, Stock
from v4.config.loader import load_config


class ConIdUpdater:
    """Update trading table with conIds."""

    def __init__(self, db_path: str = None):
        self.config = load_config()
        if db_path is None:
            db_path = self.config.database.sentiment_db
        self.db_path = db_path
        self.ib = IB()

    def add_conid_column(self) -> bool:
        """Add conId column to trading table if it doesn't exist."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Check if column exists
            cursor.execute("PRAGMA table_info(trading)")
            columns = [col[1] for col in cursor.fetchall()]

            if 'conId' not in columns:
                print("Adding conId column to trading table...")
                cursor.execute("ALTER TABLE trading ADD COLUMN conId INTEGER")
                conn.commit()
                print("✓ Added conId column")
                return True
            else:
                print("✓ conId column already exists")
                return False

        except Exception as e:
            print(f"✗ Error adding column: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()

    def load_test_results(self) -> Dict:
        """Load test results from file."""
        test_file = '/tmp/test_etf_universe_results.json'

        try:
            with open(test_file, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            print(f"✗ Test results file not found: {test_file}")
            print("   Run test_etf_universe.py first to generate results")
            return None
        except json.JSONDecodeError as e:
            print(f"✗ Error parsing test results: {e}")
            return None

    def update_conids_from_results(self, results: Dict) -> int:
        """Update trading table with conIds from test results."""
        if not results or 'qualified' not in results:
            print("✗ No qualified ETFs in results")
            return 0

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        updated = 0
        errors = 0

        print(f"\nUpdating {len(results['qualified'])} ETFs with conIds...")

        for etf in results['qualified']:
            symbol = etf['symbol']
            conid = etf['conId']

            try:
                # Update all rows for this symbol (may have multiple what_to_show entries)
                cursor.execute(
                    "UPDATE trading SET conId = ? WHERE symbol = ? AND sec_type = 'STK'",
                    (conid, symbol)
                )

                rows_updated = cursor.rowcount
                updated += rows_updated

                if rows_updated > 0:
                    print(f"  ✓ {symbol}: conId={conid} ({rows_updated} rows updated)")

            except Exception as e:
                print(f"  ✗ {symbol}: Error - {e}")
                errors += 1

        conn.commit()
        conn.close()

        print(f"\n✓ Updated {updated} rows with conIds")
        if errors > 0:
            print(f"  ⚠ {errors} errors encountered")

        return updated

    def get_update_stats(self) -> Dict:
        """Get statistics about conId updates."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Count total ETFs (STK)
        cursor.execute("SELECT COUNT(DISTINCT symbol) FROM trading WHERE sec_type = 'STK'")
        total_etfs = cursor.fetchone()[0]

        # Count ETFs with conId
        cursor.execute("SELECT COUNT(DISTINCT symbol) FROM trading WHERE sec_type = 'STK' AND conId IS NOT NULL")
        with_conid = cursor.fetchone()[0]

        # Count ETFs without conId
        without_conid = total_etfs - with_conid

        # Get ETFs without conId
        cursor.execute("SELECT DISTINCT symbol FROM trading WHERE sec_type = 'STK' AND conId IS NULL")
        missing_symbols = [row[0] for row in cursor.fetchall()]

        conn.close()

        return {
            'total_etfs': total_etfs,
            'with_conid': with_conid,
            'without_conid': without_conid,
            'missing_symbols': missing_symbols
        }

    def run(self) -> None:
        """Run complete update process."""
        print("\n" + "=" * 70)
        print("TRADING TABLE conId UPDATE")
        print("=" * 70)

        # Add conId column if needed
        self.add_conid_column()

        # Load test results
        print("\nLoading test results...")
        results = self.load_test_results()

        if not results:
            print("\n✗ Cannot proceed without test results")
            print("  Run: python3 v4/scripts/test_etf_universe.py")
            return

        # Update conIds
        updated = self.update_conids_from_results(results)

        # Show statistics
        print("\n" + "=" * 70)
        print("UPDATE STATISTICS")
        print("=" * 70)

        stats = self.get_update_stats()
        print(f"Total ETFs:          {stats['total_etfs']}")
        print(f"With conId:          {stats['with_conid']} ({stats['with_conid']/stats['total_etfs']*100:.1f}%)")
        print(f"Without conId:       {stats['without_conid']}")

        if stats['missing_symbols']:
            print(f"\nETFs without conId:")
            for symbol in stats['missing_symbols']:
                print(f"  - {symbol}")

        print("=" * 70)

        if stats['with_conid'] >= 70:
            print("\n✓ Update complete: 70+ ETFs have conIds")
        else:
            print(f"\n⚠ Only {stats['with_conid']} ETFs have conIds (expected 70+)")


def main():
    """Main entry point."""
    updater = ConIdUpdater()
    updater.run()


if __name__ == '__main__':
    main()
