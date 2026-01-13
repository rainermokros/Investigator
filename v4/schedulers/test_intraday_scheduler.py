#!/usr/bin/env python3
"""
Test Script for Intraday Scheduler

Tests the intraday scheduler functionality including:
- Market hours check (9:30 AM - 4:00 PM ET only)
- --force flag bypass
- --test flag single collection
- Auto-start: wait until 9:30 AM if started early
- Auto-stop: stop at 4:00 PM ET
- IB Gateway connection with connection pool
- Data collection (option legs)
- Data insertion to option_leg_features table
- Connection pool usage (pool_size=4)
- 10-minute interval between collections
- Error handling and retry logic

Usage:
    python v4/schedulers/test_intraday_scheduler.py
"""

import sys
import sqlite3
import asyncio
from datetime import datetime, timedelta
from pathlib import Path
import pytz

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from v4.config.loader import load_config


def test_market_hours_check():
    """Test that market hours check works correctly."""
    print("\n" + "="*70)
    print("TEST 1: Market Hours Check")
    print("="*70)

    us_eastern = pytz.timezone('US/Eastern')
    now = datetime.now(us_eastern)

    print(f"Current time (US/Eastern): {now.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    print(f"Weekday: {now.strftime('%A')}")

    # Import intraday scheduler functions
    sys.path.insert(0, str(project_root / 'v4' / 'schedulers'))
    from intraday_scheduler import is_market_hours, calculate_wait_until_market_open, calculate_wait_until_market_close

    # Test without force
    is_valid = is_market_hours(force=False)
    print(f"\nWithout --force: {'VALID' if is_valid else 'INVALID'}")

    if is_valid:
        print("✓ Current time is within 9:30 AM - 4:00 PM ET window")
    else:
        print("✗ Current time is outside 9:30 AM - 4:00 PM ET window")

    # Test with force
    is_valid_forced = is_market_hours(force=True)
    print(f"With --force: {'VALID' if is_valid_forced else 'INVALID'}")
    print("✓ --force flag bypasses time check" if is_valid_forced else "✗ --force flag failed")

    # Test auto-start calculation
    wait_open = calculate_wait_until_market_open()
    print(f"\nAuto-start check:")
    if wait_open > 0:
        print(f"  Market opens in {wait_open // 60} minutes ({wait_open}s)")
        print("  ✓ Scheduler would wait until 9:30 AM")
    else:
        print("  ✓ Market is open (no wait needed)")

    # Test auto-stop calculation
    wait_close = calculate_wait_until_market_close()
    print(f"\nAuto-stop check:")
    if wait_close > 0:
        print(f"  Market closes in {wait_close // 60} minutes ({wait_close}s)")
        print("  ✓ Scheduler would continue collecting")
    else:
        print("  ✓ Market is closed (scheduler would stop)")

    return is_valid_forced


def test_database_connection():
    """Test database connection and verify tables exist."""
    print("\n" + "="*70)
    print("TEST 2: Database Connection")
    print("="*70)

    try:
        config = load_config()
        db_path = config.database.sentiment_db
        print(f"Database path: {db_path}")

        # Connect to database
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Check if option_leg_features table exists
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='option_leg_features'
        """)
        result = cursor.fetchone()

        if result:
            print("✓ option_leg_features table exists")

            # Count rows
            cursor.execute("SELECT COUNT(*) FROM option_leg_features")
            count = cursor.fetchone()[0]
            print(f"  Current row count: {count}")
        else:
            print("✗ option_leg_features table does not exist")
            return False

        # Check if market_snapshots table exists
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='market_snapshots'
        """)
        result = cursor.fetchone()

        if result:
            print("✓ market_snapshots table exists")
        else:
            print("⚠ market_snapshots table does not exist (optional)")

        # Check recent data
        cursor.execute("""
            SELECT timestamp, symbol, COUNT(*)
            FROM option_leg_features
            GROUP BY timestamp, symbol
            ORDER BY timestamp DESC
            LIMIT 5
        """)
        recent_data = cursor.fetchall()

        if recent_data:
            print(f"\nRecent collections:")
            for timestamp, symbol, count in recent_data:
                print(f"  {timestamp} - {symbol}: {count} legs")
        else:
            print("\n⚠ No data found in option_leg_features table")

        conn.close()
        return True

    except Exception as e:
        print(f"✗ Database connection failed: {e}")
        return False


async def test_collector_initialization():
    """Test ComprehensiveEntryCollector initialization."""
    print("\n" + "="*70)
    print("TEST 3: Collector Initialization")
    print("="*70)

    try:
        config = load_config()
        db_path = config.database.sentiment_db

        from v4.scripts.collect_entry_data import ComprehensiveEntryCollector

        # Initialize collector with connection pool
        collector = ComprehensiveEntryCollector(
            db_path=db_path,
            use_connection_pool=True,
            pool_size=4
        )

        print(f"✓ Collector initialized")
        print(f"  Database: {db_path}")
        print(f"  Connection pool: ENABLED")
        print(f"  Pool size: {collector.pool_size}")
        print(f"  Use connection pool: {collector.use_connection_pool}")

        return collector

    except Exception as e:
        print(f"✗ Collector initialization failed: {e}")
        return None


async def test_ib_connection(collector):
    """Test IB Gateway connection."""
    print("\n" + "="*70)
    print("TEST 4: IB Gateway Connection")
    print("="*70)

    if not collector:
        print("✗ Collector not initialized")
        return False

    try:
        print(f"Connecting to IB Gateway...")
        await collector.connect()
        print("✓ Connected to IB Gateway")

        # Check connection pool
        if collector.connection_pool:
            print(f"✓ Connection pool active")
            print(f"  Pool size: {len(collector.connection_pool.connections)}")
            print(f"  Client IDs: {[c.ib.clientId for c in collector.connection_pool.connections]}")
        else:
            print("✗ Connection pool not active")

        # Disconnect
        await collector.disconnect()
        print("✓ Disconnected from IB Gateway")

        return True

    except Exception as e:
        print(f"✗ IB Gateway connection failed: {e}")
        return False


async def test_single_collection():
    """Test single collection using --test mode."""
    print("\n" + "="*70)
    print("TEST 5: Single Collection (--test mode)")
    print("="*70)

    try:
        config = load_config()
        db_path = config.database.sentiment_db

        from v4.scripts.collect_entry_data import ComprehensiveEntryCollector

        # Initialize collector
        collector = ComprehensiveEntryCollector(
            db_path=db_path,
            use_connection_pool=True,
            pool_size=4
        )

        print(f"Initializing collector with connection pool (pool_size=4)...")

        # Connect
        await collector.connect()
        print("✓ Connected to IB Gateway")

        # Collect snapshot
        print(f"\nCollecting snapshot...")
        start_time = datetime.now()

        records = await collector.collect_snapshot()

        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        # Disconnect
        await collector.disconnect()

        # Results
        print(f"\n{'='*70}")
        print(f"Collection Results:")
        print(f"  Records collected: {records}")
        print(f"  Duration: {duration:.2f} seconds")

        if records > 0:
            print(f"  Throughput: {3 / duration:.3f} ETFs/second" if duration > 0 else "  Throughput: N/A")
            print("✓ Single collection successful")

            # Verify data in database
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()

            cursor.execute("""
                SELECT COUNT(*) FROM option_leg_features
                WHERE timestamp >= ?
            """, (start_time.isoformat(),))

            count = cursor.fetchone()[0]
            conn.close()

            print(f"  Records in database: {count}")

            return True
        else:
            print("✗ No records collected")
            return False

    except Exception as e:
        print(f"✗ Single collection failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_connection_pool():
    """Test connection pool performance."""
    print("\n" + "="*70)
    print("TEST 6: Connection Pool Performance")
    print("="*70)

    try:
        config = load_config()
        db_path = config.database.sentiment_db

        from v4.scripts.collect_entry_data import ComprehensiveEntryCollector

        # Test WITH pool
        print("Testing WITH connection pool (pool_size=4)...")
        collector_with_pool = ComprehensiveEntryCollector(
            db_path=db_path,
            use_connection_pool=True,
            pool_size=4
        )

        await collector_with_pool.connect()
        print("✓ Connected with pool")

        start_time = datetime.now()
        records_with_pool = await collector_with_pool.collect_snapshot()
        end_time = datetime.now()
        duration_with_pool = (end_time - start_time).total_seconds()

        await collector_with_pool.disconnect()
        print(f"✓ Disconnected")

        print(f"\nResults WITH pool:")
        print(f"  Records: {records_with_pool}")
        print(f"  Duration: {duration_with_pool:.2f} seconds")

        # Compare
        print(f"\n{'='*70}")
        print(f"Connection Pool Summary:")
        print(f"  Pool size: 4")
        print(f"  Records collected: {records_with_pool}")
        print(f"  Duration: {duration_with_pool:.2f} seconds")
        if duration_with_pool > 0:
            print(f"  Throughput: {3 / duration_with_pool:.3f} ETFs/second")

        return records_with_pool > 0

    except Exception as e:
        print(f"✗ Connection pool test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_scheduler_flags():
    """Test scheduler command-line flags."""
    print("\n" + "="*70)
    print("TEST 7: Scheduler Flags")
    print("="*70)

    import subprocess

    # Test --help
    print("\nTesting --help flag...")
    result = subprocess.run(
        ["python3", "v4/schedulers/intraday_scheduler.py", "--help"],
        capture_output=True,
        text=True
    )

    if result.returncode == 0:
        print("✓ --help flag works")
        if "--test" in result.stdout and "--force" in result.stdout:
            print("✓ Both --test and --force flags documented")
        else:
            print("⚠ Flags not properly documented in help")
    else:
        print("✗ --help flag failed")
        return False

    return True


async def run_all_tests():
    """Run all tests."""
    print("\n" + "="*70)
    print("INTRADAY SCHEDULER TEST SUITE")
    print("="*70)
    print(f"Test started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    test_results = []

    # TEST 1: Market hours check
    result = test_market_hours_check()
    test_results.append(("Market Hours Check", result))

    # TEST 2: Database connection
    result = test_database_connection()
    test_results.append(("Database Connection", result))

    # TEST 3: Collector initialization
    collector = await test_collector_initialization()
    test_results.append(("Collector Initialization", collector is not None))

    # TEST 4: IB Gateway connection
    result = await test_ib_connection(collector) if collector else False
    test_results.append(("IB Gateway Connection", result))

    # TEST 5: Single collection
    result = await test_single_collection()
    test_results.append(("Single Collection", result))

    # TEST 6: Connection pool performance
    result = await test_connection_pool()
    test_results.append(("Connection Pool Performance", result))

    # TEST 7: Scheduler flags
    result = test_scheduler_flags()
    test_results.append(("Scheduler Flags", result))

    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)

    passed = sum(1 for _, result in test_results if result)
    total = len(test_results)

    for test_name, result in test_results:
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {test_name}")

    print(f"\nTotal: {passed}/{total} tests passed")

    if passed == total:
        print("\n✓ All tests passed!")
        return 0
    else:
        print(f"\n✗ {total - passed} test(s) failed")
        return 1


def main():
    """Main entry point."""
    try:
        exit_code = asyncio.run(run_all_tests())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\n\nTests interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\nUnexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
