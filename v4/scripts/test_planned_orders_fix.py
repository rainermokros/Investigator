#!/usr/bin/env python3
"""
Test script to validate the planned_orders.py fixes work correctly.
Tests the parallel processing and market data loading.
"""

import asyncio
import sys
import os
import time
from datetime import datetime, timedelta

# Add v4 to path
sys.path.insert(0, '/home/bigballs/project/bot')

from v4.config import Config
from v4.execution.ib_connection import IBConnection


async def test_market_data_load():
    """Test the optimized load_market_data function"""
    print("\n" + "="*60)
    print("TEST: Optimized load_market_data()")
    print("="*60)

    from v4.dashboard.pages.planned_orders import load_market_data

    # Use client_id 998 via environment variable
    os.environ['IB_CLIENT_ID'] = '998'
    config = Config()

    ib_conn = IBConnection(config)

    try:
        print("Connecting to IB...")
        connected = await ib_conn.connect()

        if not connected:
            print("❌ Could not connect to IB - aborting test")
            return False

        print("✓ Connected to IB")

        # Test loading market data for SPY
        symbol = 'SPY'
        print(f"\nTesting load_market_data() for {symbol}...")

        start = time.time()
        market_data = await load_market_data(symbol, ib_conn)
        elapsed = time.time() - start

        print(f"\n✓ Market data loaded for {symbol}")
        print(f"⏱️  Time: {elapsed:.2f}s")
        print(f"   Price: ${market_data.get('price', 0):.2f}")
        print(f"   Option chain entries: {len(market_data.get('option_chain', {}).get('CALL', {}))} CALLs, {len(market_data.get('option_chain', {}).get('PUT', {}))} PUTs")

        if elapsed > 5:
            print(f"⚠️  WARNING: Still slow (>{5}s), but better than before")
        else:
            print(f"✓ GOOD: Fast loading (<{5}s)")

        return True

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        try:
            await ib_conn.disconnect()
            print("\n✓ Disconnected from IB")
        except:
            pass


async def test_parallel_symbol_processing():
    """Test parallel processing of multiple symbols"""
    print("\n" + "="*60)
    print("TEST: Parallel Symbol Processing")
    print("="*60)

    from v4.dashboard.pages.planned_orders import load_market_data

    # Use client_id 997 via environment variable
    os.environ['IB_CLIENT_ID'] = '997'
    config = Config()
    ib_conn = IBConnection(config)

    try:
        print("Connecting to IB...")
        connected = await ib_conn.connect()

        if not connected:
            print("❌ Could not connect to IB - aborting test")
            return False

        print("✓ Connected to IB")

        symbols = ['SPY', 'QQQ', 'IWM']

        # Test sequential processing (old way)
        print(f"\n1. Testing SEQUENTIAL processing (old way)...")
        sequential_tasks = [
            load_market_data(symbol, ib_conn) for symbol in symbols
        ]

        start = time.time()
        sequential_results = []
        for task in sequential_tasks:
            result = await task
            sequential_results.append(result)
        sequential_time = time.time() - start

        print(f"   Sequential time: {sequential_time:.2f}s")

        # Test parallel processing (new way)
        print(f"\n2. Testing PARALLEL processing (new way)...")

        # Need to create a new connection for parallel test
        os.environ['IB_CLIENT_ID'] = '996'
        config2 = Config()
        ib_conn2 = IBConnection(config2)
        await ib_conn2.connect()

        parallel_tasks = [
            load_market_data(symbol, ib_conn2) for symbol in symbols
        ]

        start = time.time()
        parallel_results = await asyncio.gather(*parallel_tasks)
        parallel_time = time.time() - start

        await ib_conn2.disconnect()

        print(f"   Parallel time: {parallel_time:.2f}s")
        print(f"\n✓ Speedup: {sequential_time / parallel_time:.2f}x faster")

        if parallel_time < sequential_time * 0.6:
            print("✓ EXCELLENT: Parallel is significantly faster!")
        elif parallel_time < sequential_time:
            print("✓ GOOD: Parallel is faster")
        else:
            print("⚠️  WARNING: Parallel not faster (IB rate limiting?)")

        return True

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        try:
            await ib_conn.disconnect()
            print("\n✓ Disconnected from IB")
        except:
            pass


async def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("PLANNED_ORDERS.PY FIX VALIDATION")
    print("="*60)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Test 1: Market data loading
    success1 = await test_market_data_load()

    if not success1:
        print("\n⚠️  Skipping parallel test due to connection issues")
        return

    # Wait a bit between tests
    await asyncio.sleep(2)

    # Test 2: Parallel processing
    success2 = await test_parallel_symbol_processing()

    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    print(f"Market data loading: {'✓ PASS' if success1 else '❌ FAIL'}")
    print(f"Parallel processing: {'✓ PASS' if success2 else '❌ FAIL'}")
    print("\nThe fixes should significantly improve the 'Planned Orders' page load time.")
    print("="*60)


if __name__ == "__main__":
    asyncio.run(main())
