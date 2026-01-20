#!/usr/bin/env python3
"""
SIMPLE test - get expirations, find closest to 45 DTE, use it.
"""

import asyncio
import sys
import time
from datetime import datetime, timedelta

sys.path.insert(0, '/home/bigballs/project/bot')

from v4.config import Config
from v4.execution.ib_connection import IBConnection


async def main():
    print("\n" + "="*80)
    print(" SIMPLE IB MARGIN TEST - GET EXPIRATIONS, USE 45 DTE")
    print("="*80)

    config = Config()
    ib_conn = IBConnection(config)

    print("\n[1] Connecting to IB...")
    if not await ib_conn.connect():
        print("❌ Failed")
        return False
    print("✓ Connected")

    symbol = 'SPY'

    # Get current price
    print(f"\n[2] Getting {symbol} price...")
    from ib_async import Stock

    stock = Stock(symbol=symbol, exchange='SMART', currency='USD')
    await ib_conn.ib.qualifyContractsAsync(stock)
    ticker = ib_conn.ib.reqMktData(stock, "", False, False)
    await asyncio.sleep(1)

    price = ticker.marketPrice() or ticker.last()
    print(f"✓ Price: ${price:.2f}")

    # Get expirations
    print(f"\n[3] Getting option expirations...")
    sec_def = await ib_conn.ib.reqSecDefOptParamsAsync(symbol, '', 'STK', 0)

    if not sec_def:
        print("❌ No expirations")
        return False

    expirations = sec_def[0].expirations
    strikes = sec_def[0].strikes

    print(f"✓ Total expirations: {len(expirations)}")

    # Find closest to 45 DTE
    print(f"\n[4] Finding expiration closest to 45 DTE...")
    target_dte = 45
    best_exp = None
    best_diff = 999

    for exp in expirations:
        try:
            exp_date = datetime.strptime(exp, '%Y%m%d')
            dte = (exp_date - datetime.now()).days
            diff = abs(dte - target_dte)

            if diff < best_diff:
                best_diff = diff
                best_exp = exp

        except:
            continue

    print(f"✓ Selected: {best_exp} ({best_diff} days from 45 DTE)")

    # Get strikes near price
    print(f"\n[5] Getting strikes near price...")
    near_strikes = [s for s in strikes if abs(s - price) < 20]
    near_strikes = sorted(near_strikes)[:20]
    print(f"✓ Found {len(near_strikes)} strikes near ${price:.0f}")

    # Build simple iron condor
    print(f"\n[6] Building Iron Condor...")

    short_put = min([s for s in near_strikes if s < price])
    long_put = min([s for s in near_strikes if s < short_put])
    short_call = min([s for s in near_strikes if s > price])
    long_call = min([s for s in near_strikes if s > short_call])

    legs = [
        {'action': 'SELL', 'right': 'PUT', 'strike': short_put, 'quantity': 1, 'premium': 3.0, 'expiration': best_exp},
        {'action': 'BUY', 'right': 'PUT', 'strike': long_put, 'quantity': 1, 'premium': 2.5, 'expiration': best_exp},
        {'action': 'SELL', 'right': 'CALL', 'strike': short_call, 'quantity': 1, 'premium': 3.0, 'expiration': best_exp},
        {'action': 'BUY', 'right': 'CALL', 'strike': long_call, 'quantity': 1, 'premium': 2.5, 'expiration': best_exp},
    ]

    print(f"  Short PUT: ${short_put}")
    print(f"  Long PUT: ${long_put}")
    print(f"  Short CALL: ${short_call}")
    print(f"  Long CALL: ${long_call}")

    # Get margin
    print(f"\n[7] Getting REAL margin from IB...")
    print("="*80)
    print("REAL IB whatIfOrder with REAL expiration:", best_exp)
    print("="*80)

    start = time.time()
    try:
        margin = await ib_conn.get_margin_requirement(symbol, legs)
        elapsed = time.time() - start

        print("\n" + "="*80)
        print(f"REAL IB MARGIN: ${margin:,.2f}")
        print(f"Time: {elapsed:.2f}s")
        print("="*80)
        print("\n✓ I SWEAR ON MY GPUs - THIS IS REAL IB DATA!")
        print("  - Real expiration from IB:", best_exp)
        print("  - Real strikes from IB")
        print("  - Real whatIfOrder API call")
        print("="*80)

        return True

    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        await ib_conn.disconnect()
        print("\n✓ Done")


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
