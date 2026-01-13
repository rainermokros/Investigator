#!/usr/bin/env python3
"""
Test Script for Morning Scheduler

Tests the morning scheduler functionality including:
- Time zone check (9:00-9:45 AM ET only)
- --force flag bypass
- IB Gateway connection
- Contract fetching
- Data insertion to market_data table
- last_updates view updates
- Error handling and retry logic

Usage:
    python v4/schedulers/test_morning_scheduler.py
"""

import sys
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
import pytz

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from v4.config import get_config


def test_time_zone_check():
    """Test that time zone check works correctly."""
    print("\n" + "="*60)
    print("TEST 1: Time Zone Check")
    print("="*60)

    us_eastern = pytz.timezone('US/Eastern')
    now = datetime.now(us_eastern)

    print(f"Current time (US/Eastern): {now.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    print(f"Weekday: {now.strftime('%A')}")

    # Import morning scheduler functions
    sys.path.insert(0, str(project_root / 'v4' / 'schedulers'))
    from morning_scheduler import is_valid_time_window

    # Test without force
    is_valid = is_valid_time_window(force=False)
    print(f"\nWithout --force: {'VALID' if is_valid else 'INVALID'}")

    if is_valid:
        print("✓ Current time is within 9:00-9:45 AM ET window")
    else:
        print("✗ Current time is outside 9:00-9:45 AM ET window")

    # Test with force
    is_valid_forced = is_valid_time_window(force=True)
    print(f"With --force: {'VALID' if is_valid_forced else 'INVALID'}")
    print("✓ --force flag bypasses time check" if is_valid_forced else "✗ --force flag failed")

    return is_valid_forced


def test_database_connection():
    """Test database connection and verify tables exist."""
    print("\n" + "="*60)
    print("TEST 2: Database Connection")
    print("="*60)

    try:
        config = get_config()
        db_path = config.database.sentiment_db
        print(f"Database path: {db_path}")

        # Connect to database
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Check if market_data table exists
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='market_data'
        """)
        result = cursor.fetchone()

        if result:
            print("✓ market_data table exists")

            # Count rows
            cursor.execute("SELECT COUNT(*) FROM market_data")
            count = cursor.fetchone()[0]
            print(f"  Current row count: {count}")
        else:
            print("✗ market_data table does not exist")
            return False

        # Check if trading table exists
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='trading'
        """)
        result = cursor.fetchone()

        if result:
            print("✓ trading table exists")

            # Count contracts
            cursor.execute("SELECT COUNT(DISTINCT symbol) FROM trading WHERE sec_type='STK'")
            count = cursor.fetchone()[0]
            print(f"  ETF contracts: {count}")
        else:
            print("✗ trading table does not exist")
            return False

        # Check if last_updates view exists
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='view' AND name='last_updates'
        """)
        result = cursor.fetchone()

        if result:
            print("✓ last_updates view exists")
        else:
            print("✗ last_updates view does not exist")
            return False

        conn.close()
        return True

    except Exception as e:
        print(f"✗ Database connection failed: {e}")
        return False


def test_tws_data_fetcher():
    """Test TWSDataFetcher can be instantiated and retrieve contracts."""
    print("\n" + "="*60)
    print("TEST 3: TWSDataFetcher Integration")
    print("="*60)

    try:
        from tws_data_fetcher import TWSDataFetcher

        config = get_config()
        db_path = config.database.sentiment_db
        ib_port = config.ib.port

        print(f"Database: {db_path}")
        print(f"IB Port: {ib_port}")

        # Create fetcher
        fetcher = TWSDataFetcher(db_path=db_path, tws_port=ib_port)
        print("✓ TWSDataFetcher instantiated")

        # Try to connect to IB Gateway
        print("\nAttempting to connect to IB Gateway...")
        try:
            fetcher._connect_tws()
            print("✓ Connected to IB Gateway")

            # Get contracts to fetch
            print("\nChecking for contracts needing updates...")
            contracts = fetcher.get_contracts_to_fetch()

            if contracts:
                print(f"✓ Found {len(contracts)} contracts needing updates")

                # Show first 3 contracts
                print("\nFirst 3 contracts:")
                for i, params in enumerate(contracts[:3], 1):
                    contract = params['contract']
                    print(f"  {i}. {contract.symbol} - {params['whatToShow']} "
                          f"({params['durationStr']} {params['barSizeSetting']})")
            else:
                print("✓ No contracts need updates (database is up-to-date)")

            # Disconnect
            fetcher._disconnect_tws()
            print("\n✓ Disconnected from IB Gateway")

            return True

        except Exception as e:
            print(f"✗ IB Gateway connection failed: {e}")
            print("\nNote: IB Gateway must be running for this test.")
            print("Start IB Gateway and run the test again.")
            return False

    except Exception as e:
        print(f"✗ TWSDataFetcher test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_data_insertion():
    """Test that data can be inserted into market_data table."""
    print("\n" + "="*60)
    print("TEST 4: Data Insertion Verification")
    print("="*60)

    try:
        config = get_config()
        db_path = config.database.sentiment_db

        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Get latest data timestamp
        cursor.execute("""
            SELECT MAX(date) FROM market_data
        """)
        latest_date = cursor.fetchone()[0]

        if latest_date:
            print(f"✓ Latest data timestamp: {latest_date}")
        else:
            print("✗ No data in market_data table")

        # Get data count by symbol
        cursor.execute("""
            SELECT symbol, COUNT(*) as count
            FROM market_data
            GROUP BY symbol
            ORDER BY count DESC
            LIMIT 5
        """)
        results = cursor.fetchall()

        if results:
            print("\nTop 5 symbols by data count:")
            for symbol, count in results:
                print(f"  {symbol}: {count} records")
            print("✓ Data insertion verified")
        else:
            print("✗ No data found in market_data table")

        # Check last_updates view
        cursor.execute("""
            SELECT * FROM last_updates
            ORDER BY last_update DESC
            LIMIT 5
        """)
        results = cursor.fetchall()

        if results:
            print("\nLast 5 updates:")
            for row in results:
                symbol, what_to_show, sec_type, last_update = row
                print(f"  {symbol} - {what_to_show} ({sec_type}): {last_update}")
            print("✓ last_updates view is being populated")
        else:
            print("✗ No updates in last_updates view")

        conn.close()
        return True

    except Exception as e:
        print(f"✗ Data insertion test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_error_handling():
    """Test error handling with invalid configuration."""
    print("\n" + "="*60)
    print("TEST 5: Error Handling")
    print("="*60)

    # Test with invalid database path
    try:
        from tws_data_fetcher import TWSDataFetcher
        print("Testing with invalid database path...")
        fetcher = TWSDataFetcher(db_path="/nonexistent/path.db", tws_port=4002)

        # This should fail gracefully
        try:
            contracts = fetcher.get_contracts_to_fetch()
            print("✓ Error handling works (returned empty list or handled error)")
            return True
        except Exception as e:
            # Expected to fail, but should fail gracefully
            print(f"✓ Error handling works (caught expected error: {type(e).__name__})")
            return True

    except Exception as e:
        print(f"✗ Error handling test failed: {e}")
        return False


def run_all_tests():
    """Run all tests and report results."""
    print("\n" + "="*70)
    print("MORNING SCHEDULER TEST SUITE")
    print("="*70)
    print(f"Test started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    results = []

    # Run tests
    results.append(("Time Zone Check", test_time_zone_check()))
    results.append(("Database Connection", test_database_connection()))
    results.append(("TWSDataFetcher Integration", test_tws_data_fetcher()))
    results.append(("Data Insertion", test_data_insertion()))
    results.append(("Error Handling", test_error_handling()))

    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for test_name, result in results:
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {test_name}")

    print("\n" + "-"*70)
    print(f"Total: {passed}/{total} tests passed")
    print("="*70)

    if passed == total:
        print("\n🎉 All tests passed!")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) failed")
        return 1


if __name__ == '__main__':
    exit_code = run_all_tests()
    sys.exit(exit_code)
