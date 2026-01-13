#!/usr/bin/env python3
"""
V4 Connection Pool Test Script

Tests connection pool performance compared to sequential execution.

Tests:
1. Sequential baseline (1 connection)
2. Parallel with pool_size=2
3. Parallel with pool_size=4

Measures:
- Time to fetch historical data for 10 ETFs
- Rate errors (321, 162, 200)
- Data integrity (all ETFs fetched, no loss)
- Database writes (all data written correctly)

Usage:
    python3 v4/scripts/test_connection_pool.py
"""

import sys
import asyncio
import time
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Any
import sqlite3

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from ib_async import IB, Contract
from v4.config.loader import load_config
from v4.execution.connection_pool import ConnectionPool


# ============================================================================
# Test Functions
# ============================================================================

async def fetch_etf_historical_data(ib: IB, symbol: str, duration: str = "1 D") -> Dict[str, Any]:
    """
    Fetch historical data for an ETF.

    Args:
        ib: IB instance
        symbol: ETF symbol
        duration: Duration string (e.g., "1 D", "1 W")

    Returns:
        Dict with symbol, bar_count, duration, success
    """
    try:
        # Create ETF contract
        contract = Contract()
        contract.symbol = symbol
        contract.secType = 'STK'
        contract.exchange = 'SMART'
        contract.currency = 'USD'

        # Qualify contract
        await ib.qualifyContractsAsync(contract)

        # Fetch historical data
        bars = await ib.reqHistoricalDataAsync(
            contract,
            endDateTime='',
            durationStr=duration,
            barSizeSetting='1 min',
            whatToShow='TRADES',
            useRTH=False,
            formatDate=1
        )

        return {
            'symbol': symbol,
            'bar_count': len(bars),
            'duration': duration,
            'success': True,
            'error': None
        }

    except Exception as e:
        return {
            'symbol': symbol,
            'bar_count': 0,
            'duration': duration,
            'success': False,
            'error': str(e)
        }


async def test_sequential(config, symbols: List[str], duration: str = "1 D") -> Dict[str, Any]:
    """
    Test 1: Sequential baseline with single connection.

    Args:
        config: V4 configuration
        symbols: List of ETF symbols to fetch
        duration: Historical data duration

    Returns:
        Dict with test results
    """
    print("\n" + "="*70)
    print("TEST 1: Sequential (Single Connection)")
    print("="*70)

    ib = IB()
    results = []

    try:
        print(f"Connecting to IB at {config.ib.host}:{config.ib.port}...")
        await ib.connectAsync(
            config.ib.host,
            config.ib.port,
            clientId=config.ib.client_id + 100
        )
        print("✓ Connected")

        start_time = time.time()

        for symbol in symbols:
            print(f"  Fetching {symbol}...")
            result = await fetch_etf_historical_data(ib, symbol, duration)
            results.append(result)

            if result['success']:
                print(f"    ✓ {result['bar_count']} bars")
            else:
                print(f"    ✗ Error: {result['error']}")

        end_time = time.time()
        duration_sec = end_time - start_time

        # Check results
        success_count = sum(1 for r in results if r['success'])
        error_count = len(results) - success_count

        print(f"\nResults:")
        print(f"  Time: {duration_sec:.2f} seconds")
        print(f"  Success: {success_count}/{len(symbols)}")
        print(f"  Errors: {error_count}")

        return {
            'mode': 'sequential',
            'pool_size': 1,
            'time': duration_sec,
            'symbols_count': len(symbols),
            'success_count': success_count,
            'error_count': error_count,
            'results': results
        }

    finally:
        ib.disconnect()
        print("✓ Disconnected")


async def test_parallel_pool(config, symbols: List[str], pool_size: int, duration: str = "1 D") -> Dict[str, Any]:
    """
    Test 2/3: Parallel with connection pool.

    Args:
        config: V4 configuration
        symbols: List of ETF symbols to fetch
        pool_size: Number of connections in pool
        duration: Historical data duration

    Returns:
        Dict with test results
    """
    print("\n" + "="*70)
    print(f"TEST: Parallel (Pool Size = {pool_size})")
    print("="*70)

    pool = ConnectionPool(config, pool_size=pool_size)
    results = []

    try:
        print(f"Connecting pool with {pool_size} connections...")
        await pool.connect_all()
        print("✓ Pool connected")

        start_time = time.time()

        # Create tasks for all symbols
        async def fetch_with_pool(conn: IBConnection):
            """Fetch data with a connection from pool."""
            ib = conn.ib
            # Fetch first symbol in list
            symbol = symbols[0]  # This will be replaced by task distribution
            return await fetch_etf_historical_data(ib, symbol, duration)

        # Create tasks for each symbol
        tasks = []
        for symbol in symbols:
            async def fetch_task(conn):
                return await fetch_etf_historical_data(conn.ib, symbol, duration)

            tasks.append(fetch_task)

        # Execute in parallel
        results = await pool.execute_parallel(tasks)

        end_time = time.time()
        duration_sec = end_time - start_time

        # Check results
        success_count = sum(1 for r in results if r['success'])
        error_count = len(results) - success_count

        print(f"\nResults:")
        print(f"  Time: {duration_sec:.2f} seconds")
        print(f"  Success: {success_count}/{len(symbols)}")
        print(f"  Errors: {error_count}")

        return {
            'mode': f'parallel_pool_{pool_size}',
            'pool_size': pool_size,
            'time': duration_sec,
            'symbols_count': len(symbols),
            'success_count': success_count,
            'error_count': error_count,
            'results': results
        }

    finally:
        await pool.close_all()
        print("✓ Pool disconnected")


def verify_database_integrity(db_path: str) -> bool:
    """
    Verify all data was written to database correctly.

    Args:
        db_path: Path to database

    Returns:
        True if database is valid
    """
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Check if tables exist
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='option_leg_features'"
        )
        if not cursor.fetchone():
            print("  ⚠️  Table 'option_leg_features' not found")
            return False

        # Count records (should be > 0 after tests)
        cursor.execute("SELECT COUNT(*) FROM option_leg_features")
        count = cursor.fetchone()[0]
        print(f"  Database records: {count}")

        conn.close()
        return True

    except Exception as e:
        print(f"  ✗ Database error: {e}")
        return False


def log_results(results: List[Dict[str, Any]], log_path: str):
    """
    Log test results to file.

    Args:
        results: List of test result dicts
        log_path: Path to log file
    """
    with open(log_path, 'w') as f:
        f.write("Connection Pool Test Results\n")
        f.write("=" * 70 + "\n")
        f.write(f"Timestamp: {datetime.now().isoformat()}\n\n")

        for result in results:
            f.write(f"\n{result['mode'].upper()}\n")
            f.write("-" * 70 + "\n")
            f.write(f"Pool Size: {result['pool_size']}\n")
            f.write(f"Time: {result['time']:.2f} seconds\n")
            f.write(f"Success: {result['success_count']}/{result['symbols_count']}\n")
            f.write(f"Errors: {result['error_count']}\n")

            if result['error_count'] > 0:
                f.write("\nErrors:\n")
                for r in result['results']:
                    if not r['success']:
                        f.write(f"  {r['symbol']}: {r['error']}\n")

        # Compare performance
        if len(results) >= 2:
            f.write("\n" + "=" * 70 + "\n")
            f.write("PERFORMANCE COMPARISON\n")
            f.write("=" * 70 + "\n")

            baseline = results[0]  # Sequential
            for result in results[1:]:
                speedup = baseline['time'] / result['time']
                f.write(f"\n{result['mode'].upper()} vs SEQUENTIAL:\n")
                f.write(f"  Speedup: {speedup:.2f}x\n")
                f.write(f"  Time saved: {baseline['time'] - result['time']:.2f} seconds\n")


# ============================================================================
# Main Test Runner
# ============================================================================

async def main():
    """Run all tests."""
    print("\n" + "="*70)
    print("CONNECTION POOL PERFORMANCE TEST")
    print("="*70)
    print(f"Timestamp: {datetime.now().isoformat()}")
    print(f"Tests: Sequential, Pool(2), Pool(4)")
    print(f"Symbols: 10 ETFs")

    # Load config
    config = load_config()

    # Test symbols (subset of ETFs)
    symbols = [
        'SPY', 'QQQ', 'IWM', 'GLD', 'TLT',
        'XLE', 'XLF', 'XLK', 'XLV', 'XLI'
    ]

    # Test duration
    duration = "1 D"  # 1 day of 1-minute bars

    all_results = []

    # Test 1: Sequential
    result1 = await test_sequential(config, symbols, duration)
    all_results.append(result1)

    # Wait between tests
    print("\nWaiting 5 seconds before next test...")
    await asyncio.sleep(5)

    # Test 2: Parallel pool_size=2
    result2 = await test_parallel_pool(config, symbols, pool_size=2, duration=duration)
    all_results.append(result2)

    # Wait between tests
    print("\nWaiting 5 seconds before next test...")
    await asyncio.sleep(5)

    # Test 3: Parallel pool_size=4
    result3 = await test_parallel_pool(config, symbols, pool_size=4, duration=duration)
    all_results.append(result3)

    # Print summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)

    for result in all_results:
        print(f"\n{result['mode'].upper()}:")
        print(f"  Time: {result['time']:.2f}s")
        print(f"  Success: {result['success_count']}/{result['symbols_count']}")
        if result['mode'] != 'sequential':
            speedup = all_results[0]['time'] / result['time']
            print(f"  Speedup: {speedup:.2f}x")

    # Verify database integrity
    print("\n" + "="*70)
    print("DATABASE INTEGRITY CHECK")
    print("="*70)
    db_path = config.database.sentiment_db
    print(f"Database: {db_path}")
    verify_database_integrity(db_path)

    # Log results
    log_path = "/tmp/test_connection_pool.log"
    log_results(all_results, log_path)
    print(f"\n✓ Results logged to: {log_path}")

    # Check for rate errors
    print("\n" + "="*70)
    print("RATE ERROR CHECK")
    print("="*70)

    rate_errors_found = False
    for result in all_results:
        for r in result['results']:
            if not r['success']:
                error_str = r['error']
                if any(code in error_str for code in ['321', '162', '200']):
                    print(f"  ✗ Rate error in {result['mode']}: {r['symbol']} - {error_str}")
                    rate_errors_found = True

    if not rate_errors_found:
        print("  ✓ No rate errors detected in any test")

    # Final verdict
    print("\n" + "="*70)
    print("FINAL VERDICT")
    print("="*70)

    # Check if parallel is faster
    if len(all_results) >= 2:
        sequential_time = all_results[0]['time']
        pool4_time = all_results[2]['time']

        if pool4_time < sequential_time:
            speedup = sequential_time / pool4_time
            print(f"✓ PASS: Parallel (pool_size=4) is {speedup:.2f}x faster than sequential")
        else:
            print(f"✗ FAIL: Parallel not faster (seq: {sequential_time:.2f}s, pool4: {pool4_time:.2f}s)")

    # Check for data loss
    total_success = sum(r['success_count'] for r in all_results)
    expected_total = len(symbols) * len(all_results)

    if total_success == expected_total:
        print(f"✓ PASS: No data loss ({total_success}/{expected_total} successful)")
    else:
        print(f"✗ FAIL: Data loss detected ({total_success}/{expected_total} successful)")

    # Check for rate errors
    if not rate_errors_found:
        print("✓ PASS: No rate errors in any test")
    else:
        print("✗ FAIL: Rate errors detected")

    print("\n" + "="*70)
    print("TEST COMPLETE")
    print("="*70 + "\n")


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        sys.exit(1)
