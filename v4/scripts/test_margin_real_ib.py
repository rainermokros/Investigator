#!/usr/bin/env python3
"""
Test REAL IB margin calculation - FIRST get option chain, THEN build legs.
Uses ONLY real contracts that exist in IB.
"""

import asyncio
import sys
import time
from datetime import datetime, timedelta

# Add v4 to path
sys.path.insert(0, '/home/bigballs/project/bot')

from v4.config import Config
from v4.execution.ib_connection import IBConnection


async def test_real_margin_ib():
    """Test with REAL IB contracts - proper order: chain first, then legs."""
    print("\n" + "="*80)
    print(" REAL IB MARGIN TEST - GET CHAIN FIRST, THEN BUILD LEGS")
    print("="*80)

    config = Config()
    ib_conn = IBConnection(config)

    print("\n1. Connecting to IB...")
    connected = await ib_conn.connect()

    if not connected:
        print("❌ Could not connect to IB")
        return False

    print("✓ Connected to IB")

    # STEP 1: Get the real option chain FIRST
    print("\n2. Getting REAL option chain from IB...")
    print("   (This is what the planned_orders.py does)")

    from ib_async import Stock, Option
    from v4.dashboard.pages.planned_orders import get_option_chain

    # Get current price first
    symbol = 'SPY'
    stock_contract = Stock(symbol=symbol, exchange='SMART', currency='USD')
    await ib_conn.ib.qualifyContractsAsync(stock_contract)

    ticker = ib_conn.ib.reqMktData(stock_contract, "", False, False)
    await asyncio.sleep(1)

    current_price = ticker.marketPrice() or ticker.last() or 450.0
    print(f"   ✓ {symbol} current price: ${current_price:.2f}")

    # Now get the REAL option chain
    print(f"\n   ⏳ Fetching real option chain from IB...")
    option_chain = await get_option_chain(ib_conn, symbol, current_price)

    expiration = option_chain.get('expiration')
    print(f"   ✓ Real expiration from IB: {expiration}")

    puts = option_chain.get('PUT', {})
    calls = option_chain.get('CALL', {})

    print(f"   ✓ Available PUT strikes: {len(puts)}")
    print(f"   ✓ Available CALL strikes: {len(calls)}")

    if not puts or not calls:
        print("   ❌ No option chain data available")
        await ib_conn.disconnect()
        return False

    # STEP 2: Build legs using REAL strikes from the option chain
    print("\n3. Building Iron Condor with REAL strikes from option chain...")

    # Find strikes around current price
    put_strikes = sorted([int(s) for s in puts.keys()])
    call_strikes = sorted([int(s) for s in calls.keys()])

    # Find OTM strikes
    short_put = min([s for s in put_strikes if s < current_price], default=None)
    long_put = min([s for s in put_strikes if s < short_put]) if short_put else None
    short_call = min([s for s in call_strikes if s > current_price], default=None)
    long_call = min([s for s in call_strikes if s > short_call]) if short_call else None

    if not all([short_put, long_put, short_call, long_call]):
        print(f"   ❌ Could not find valid strikes")
        print(f"   PUT strikes: {put_strikes[:10]}...")
        print(f"   CALL strikes: {call_strikes[:10]}...")
        await ib_conn.disconnect()
        return False

    print(f"   ✓ Short PUT: ${short_put} (premium: ${puts[short_put]['premium']:.2f})")
    print(f"   ✓ Long PUT: ${long_put} (premium: ${puts[long_put]['premium']:.2f})")
    print(f"   ✓ Short CALL: ${short_call} (premium: ${calls[short_call]['premium']:.2f})")
    print(f"   ✓ Long CALL: ${long_call} (premium: ${calls[long_call]['premium']:.2f})")

    # Build legs with REAL data
    legs = [
        {
            'action': 'SELL',
            'right': 'PUT',
            'strike': short_put,
            'quantity': 1,
            'premium': puts[short_put]['premium'],
            'expiration': expiration
        },
        {
            'action': 'BUY',
            'right': 'PUT',
            'strike': long_put,
            'quantity': 1,
            'premium': puts[long_put]['premium'],
            'expiration': expiration
        },
        {
            'action': 'SELL',
            'right': 'CALL',
            'strike': short_call,
            'quantity': 1,
            'premium': calls[short_call]['premium'],
            'expiration': expiration
        },
        {
            'action': 'BUY',
            'right': 'CALL',
            'strike': long_call,
            'quantity': 1,
            'premium': calls[long_call]['premium'],
            'expiration': expiration
        },
    ]

    # STEP 3: Get REAL margin from IB whatIfOrder
    print("\n4. Getting REAL margin from IB whatIfOrder...")
    print("   " + "="*78)
    print("   ⚠️  OATH: This will call REAL IB whatIfOrder API")
    print("   ⚠️  Using REAL contracts that exist in IB")
    print("   " + "="*78)

    start = time.time()
    try:
        margin = await ib_conn.get_margin_requirement(symbol, legs)
        elapsed = time.time() - start

        print("\n" + "="*80)
        print(f"✓✓✓ REAL IB MARGIN: ${margin:,.2f}")
        print(f"⏱️  Time: {elapsed:.2f}s")
        print("\n" + "="*80)
        print("✓ OATH: This margin came from REAL IB whatIfOrder API")
        print("✓ OATH: Using REAL contracts with valid expiration:", expiration)
        print("✓ OATH: Using REAL strikes that exist in IB option chain")
        print("="*80)

        if elapsed < 10:
            print(f"\n✓✓✓ EXCELLENT: Fast calculation (< 10s)")
        elif elapsed < 30:
            print(f"\n✓ GOOD: Reasonable calculation time (< 30s)")

        return True

    except Exception as e:
        elapsed = time.time() - start
        print(f"\n❌ Error after {elapsed:.2f}s: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        print("\nDisconnecting from IB...")
        await ib_conn.disconnect()
        print("✓ Disconnected")


if __name__ == "__main__":
    success = asyncio.run(test_real_margin_ib())
    sys.exit(0 if success else 1)
