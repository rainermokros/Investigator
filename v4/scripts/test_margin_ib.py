#!/usr/bin/env python3
"""
Simple test for IB margin calculation using whatIfOrder.
Tests the optimized get_margin_requirement function.
"""

import asyncio
import sys
import time
from datetime import datetime

# Add v4 to path
sys.path.insert(0, '/home/bigballs/project/bot')

from v4.config import Config
from v4.execution.ib_connection import IBConnection


async def test_margin_calculation():
    """Test the margin calculation with IB whatIfOrder."""
    print("\n" + "="*80)
    print(" IB MARGIN CALCULATION TEST")
    print("="*80)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    config = Config()
    ib_conn = IBConnection(config)

    print("\n1. Connecting to IB...")
    connected = await ib_conn.connect()

    if not connected:
        print("❌ Could not connect to IB")
        return

    print("✓ Connected to IB")

    # Test with sample iron condor legs (4 legs)
    # Using expiration ~45 days out
    from datetime import timedelta
    exp_date = (datetime.now() + timedelta(days=45)).strftime('%Y%m%d')

    test_cases = [
        {
            'name': 'Iron Condor SPY',
            'symbol': 'SPY',
            'legs': [
                {'action': 'SELL', 'right': 'PUT', 'strike': 440, 'quantity': 1, 'premium': 3.50, 'expiration': exp_date},
                {'action': 'BUY', 'right': 'PUT', 'strike': 435, 'quantity': 1, 'premium': 2.80, 'expiration': exp_date},
                {'action': 'SELL', 'right': 'CALL', 'strike': 460, 'quantity': 1, 'premium': 3.20, 'expiration': exp_date},
                {'action': 'BUY', 'right': 'CALL', 'strike': 465, 'quantity': 1, 'premium': 2.60, 'expiration': exp_date},
            ]
        },
        {
            'name': 'Call Spread QQQ',
            'symbol': 'QQQ',
            'legs': [
                {'action': 'SELL', 'right': 'CALL', 'strike': 480, 'quantity': 1, 'premium': 5.00, 'expiration': exp_date},
                {'action': 'BUY', 'right': 'CALL', 'strike': 485, 'quantity': 1, 'premium': 3.50, 'expiration': exp_date},
            ]
        }
    ]

    print("\n" + "="*80)
    print(" TESTING MARGIN CALCULATIONS")
    print("="*80)

    for i, test in enumerate(test_cases, 1):
        print(f"\nTest {i}: {test['name']}")
        print(f"  Symbol: {test['symbol']}")
        print(f"  Legs: {len(test['legs'])}")

        for leg in test['legs']:
            print(f"    - {leg['action']} {leg['right']} @ ${leg['strike']} (premium: ${leg['premium']:.2f})")

        print(f"\n  ⏳ Getting margin from IB...")

        start = time.time()
        try:
            margin = await ib_conn.get_margin_requirement(test['symbol'], test['legs'])
            elapsed = time.time() - start

            print(f"  ✓ Margin: ${margin:,.2f}")
            print(f"  ⏱️  Time: {elapsed:.2f}s")

            if elapsed > 10:
                print(f"  ⚠️  WARNING: Still slow (>{10}s)")
            else:
                print(f"  ✓ GOOD: Fast calculation (<{10}s)")

        except Exception as e:
            elapsed = time.time() - start
            print(f"  ❌ Error after {elapsed:.2f}s: {e}")
            import traceback
            traceback.print_exc()

    print("\n" + "="*80)
    print(" SUMMARY")
    print("="*80)
    print("\nThe optimized function should:")
    print("  1. Create ONE Bag contract with all legs")
    print("  2. Call whatIfOrder ONCE for the entire strategy")
    print("  3. Return the margin in <10 seconds")

    # Disconnect
    print("\nDisconnecting from IB...")
    await ib_conn.disconnect()
    print("✓ Disconnected")
    print("="*80)


if __name__ == "__main__":
    asyncio.run(test_margin_calculation())
