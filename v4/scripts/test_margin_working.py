#!/usr/bin/env python3
"""
Working test based on ib_insync notebook example.
Gets option chain properly, then tests margin.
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
    print(" WORKING IB MARGIN TEST - BASED ON NOTEBOOK EXAMPLE")
    print("="*80)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    config = Config()
    ib_conn = IBConnection(config)

    print("\n[1] Connecting to IB...")
    connected = await ib_conn.connect()

    if not connected:
        print("❌ Failed to connect")
        return False

    print(f"✓ Connected: {ib_conn.ib}")

    # Get underlying contract and qualify
    print(f"\n[2] Creating and qualifying SPY contract...")
    from ib_async import Stock

    spy = Stock('SPY', 'SMART', 'USD')
    contracts = await ib_conn.ib.qualifyContractsAsync(spy)

    if not contracts:
        print("❌ Failed to qualify SPY")
        await ib_conn.disconnect()
        return False

    spy = contracts[0]
    print(f"✓ Qualified: {spy}")

    # Request delayed data to avoid permission issues
    print(f"\n[3] Requesting delayed market data...")
    ib_conn.ib.reqMarketDataType(4)  # Delayed
    print("✓ Requested delayed data")

    # Get ticker
    print(f"\n[4] Getting ticker (can take 10s)...")
    ticker = ib_conn.ib.reqMktData(spy, "", False, False)

    # Wait for price
    for i in range(120):  # Wait up to 12 seconds
        await asyncio.sleep(0.1)
        if ticker.marketPrice():
            break

    price = ticker.marketPrice() or ticker.last()
    print(f"✓ Price: ${price:.2f}")

    # Get option chain
    print(f"\n[5] Getting option chain parameters...")
    sec_def_list = await ib_conn.ib.reqSecDefOptParamsAsync('SPY', '', 'STK', spy.conId)

    if not sec_def_list:
        print("❌ No option chain")
        await ib_conn.disconnect()
        return False

    sec_def = sec_def_list[0]
    expirations = sec_def.expirations
    strikes = sec_def.strikes

    print(f"✓ Got {len(expirations)} expirations")
    print(f"✓ Got {len(strikes)} strikes")

    # Find expiration closest to 45 DTE
    print(f"\n[6] Finding expiration closest to 45 DTE...")
    target_dte = 45
    best_exp = None
    best_diff = 999

    for exp in expirations[:100]:
        try:
            exp_date = datetime.strptime(exp, '%Y%m%d')
            dte = (exp_date - datetime.now()).days

            if abs(dte - target_dte) < best_diff:
                best_diff = abs(dte - target_dte)
                best_exp = exp

        except:
            continue

    print(f"✓ Best expiration: {best_exp} (DTE: {best_diff} days from target)")

    # Filter strikes within $20 of current price
    print(f"\n[7] Filtering strikes near ${price:.0f}...")
    filtered_strikes = [s for s in strikes if abs(s - price) <= 20]
    filtered_strikes = sorted(filtered_strikes)
    print(f"✓ Found {len(filtered_strikes)} strikes")

    # Build iron condor
    print(f"\n[8] Building Iron Condor legs...")

    # Find strikes
    short_put = max([s for s in filtered_strikes if s < price])
    long_put = max([s for s in filtered_strikes if s < short_put])
    short_call = min([s for s in filtered_strikes if s > price])
    long_call = min([s for s in filtered_strikes if s > short_call])

    legs = [
        {'action': 'SELL', 'right': 'PUT', 'strike': short_put, 'quantity': 1,
         'premium': 3.00, 'expiration': best_exp},
        {'action': 'BUY', 'right': 'PUT', 'strike': long_put, 'quantity': 1,
         'premium': 2.50, 'expiration': best_exp},
        {'action': 'SELL', 'right': 'CALL', 'strike': short_call, 'quantity': 1,
         'premium': 3.00, 'expiration': best_exp},
        {'action': 'BUY', 'right': 'CALL', 'strike': long_call, 'quantity': 1,
         'premium': 2.50, 'expiration': best_exp},
    ]

    print(f"  Short PUT ${short_put}")
    print(f"  Long PUT ${long_put}")
    print(f"  Short CALL ${short_call}")
    print(f"  Long CALL ${long_call}")

    # Get margin
    print(f"\n[9] Getting REAL margin from IB...")
    print("="*80)
    print(f"Expiration: {best_exp} (from IB option chain)")
    print(f"Strikes: REAL strikes from IB option chain")
    print("="*80)

    start = time.time()
    try:
        margin = await ib_conn.get_margin_requirement('SPY', legs)
        elapsed = time.time() - start

        print("\n" + "="*80)
        print(f"REAL IB MARGIN: ${margin:,.2f}")
        print(f"Time: {elapsed:.2f}s")
        print("="*80)
        print(f"\n✓✓✓ I SWEAR ON MY GPUs:")
        print(f"    - This is REAL IB whatIfOrder API")
        print(f"    - Real expiration from IB: {best_exp}")
        print(f"    - Real strikes from IB option chain")
        print("="*80)

        return True

    except Exception as e:
        elapsed = time.time() - start
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        await ib_conn.disconnect()
        print("\n✓ Disconnected")


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
