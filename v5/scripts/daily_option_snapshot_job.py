#!/usr/bin/env python3
"""
V5 Daily option snapshot job for tracking option lifecycle.
Runs Monday-Friday at 15:50 ET to capture:
- All options from 'monitor_options' view (21-45 DTE)
- Greeks, bid/ask, IV for modeling strategy performance

Uses PARALLEL processing with BATCH_SIZE=10 for ~200 API calls.
"""

import random
import datetime
import sqlite3
import sys
import asyncio
from pathlib import Path
from ib_async import *

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import NYSE calendar
from v5.utils.nyse_calendar import (
    is_trading_day,
    is_early_close,
    should_skip_today,
    wait_until_market_open
)

# Import database utility
from v5.utils.db import get_connection, execute_with_retry, commit_with_retry, DB_PATH

# Configuration
CLIENT_ID = 100  # Fixed ID for daily option snapshot job
PORT = 4002
BATCH_SIZE = 20  # Process 20 contracts at a time (increased from 10)


def get_options_to_monitor():
    """Get options from monitor_options view."""
    conn = get_connection(DB_PATH)
    cursor = conn.execute("""
        SELECT symbol, expiration_date, strike, right
        FROM monitor_options
        ORDER BY symbol, expiration_date, strike, right
    """)

    options = []
    for row in cursor.fetchall():
        symbol, exp, strike, right = row
        options.append({
            'symbol': symbol,
            'expiration': exp,
            'strike': strike,
            'right': right  # 'CALL' or 'PUT'
        })

    conn.close()
    return options


async def fetch_market_data_batch(ib, batch):
    """Fetch market data for a batch of contracts in parallel."""
    contracts = []
    for opt in batch:
        right_char = 'C' if opt['right'] == 'CALL' else 'P'
        contract = Option(opt['symbol'], opt['expiration'], opt['strike'], right_char, 'SMART')
        contracts.append(contract)

    # Qualify all contracts in parallel
    qualified = await ib.qualifyContractsAsync(*contracts)
    qualified = [c for c in qualified if c is not None]

    if not qualified:
        return []

    # Get market data for all in parallel
    try:
        tickers = await ib.reqTickersAsync(*qualified)
    except Exception as e:
        print(f"    Batch error: {e}")
        return []

    # Extract data
    snapshot_date = datetime.date.today().isoformat()
    option_data = []

    for ticker in tickers:
        if not ticker.contract:
            continue

        greeks = ticker.modelGreeks
        if not greeks:
            continue

        bid = ticker.bid
        ask = ticker.ask
        mid = (bid + ask) / 2 if (bid and ask) else None

        option_data.append({
            'snapshot_date': snapshot_date,
            'symbol': ticker.contract.symbol,
            'expiration_date': ticker.contract.lastTradeDateOrContractMonth,
            'strike': ticker.contract.strike,
            'right': 'CALL' if ticker.contract.right == 'C' else 'PUT',
            'bid': bid,
            'ask': ask,
            'mid': mid,
            'delta': greeks.delta,
            'gamma': greeks.gamma,
            'theta': greeks.theta,
            'vega': greeks.vega,
            'implied_vol': greeks.impliedVol if hasattr(greeks, 'impliedVol') else None,
            'volume': ticker.volume,
            'open_int': ticker.openInterest if hasattr(ticker, 'openInterest') else None
        })

    return option_data


async def main_async():
    """Async main function."""
    print("="*80)
    print("V5 DAILY OPTION SNAPSHOT JOB")
    print(f"Port: {PORT} | Client ID: {CLIENT_ID}")
    print(f"Batch Size: {BATCH_SIZE}")
    print(f"Time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"DB: {DB_PATH}")
    print(f"Target run time: 15:35 ET (3:35 PM ET)")
    print(f"Batch size: {BATCH_SIZE} (estimated ~20-25 min processing time)")
    print("="*80)

    # Check if today is a trading day
    should_skip, skip_reason = should_skip_today()
    if should_skip:
        print(f"\n⚠️  SKIP: {skip_reason} - Not a trading day")
        print("Exiting...")
        return 0

    # Check if today is an early close day
    # Early close = market closes at 1:00 PM ET
    # Our script runs at 3:50 PM ET, which is AFTER early close
    # So we skip early close days entirely
    today = datetime.date.today()
    if is_early_close(today):
        print(f"\n⚠️  SKIP: Early close day (market closes at 1:00 PM ET)")
        print("Script scheduled for 3:50 PM ET, which is after market close")
        print("Exiting...")
        return 0

    # Wait until 15:35 ET (3:35 PM ET)
    print(f"\n{'='*80}")
    print("WAIT LOGIC: Waiting until 15:35 ET (3:35 PM ET)...")
    print(f"{'='*80}")

    wait_time = wait_until_market_open(15, 35)
    if wait_time.total_seconds() > 0:
        wait_seconds = int(wait_time.total_seconds())
        wait_minutes = wait_seconds // 60
        print(f"Current time is before 15:35 ET")
        print(f"Waiting {wait_minutes} minutes ({wait_seconds} seconds)...")
        await asyncio.sleep(wait_seconds)
        print("✓ Reached 15:35 ET")
    else:
        print("✓ Already past 15:35 ET, proceeding immediately")

    print("="*80)

    # Get options to monitor from view
    print("\n[1] Getting options from monitor_options view...")
    options = get_options_to_monitor()

    if not options:
        print("❌ No options to monitor")
        return 1

    print(f"✓ Found {len(options)} options to monitor")

    # Connect to IB
    print(f"\n[2] Connecting to IB on port {PORT}...")
    ib = IB()
    try:
        await ib.connectAsync('127.0.0.1', PORT, clientId=CLIENT_ID)
    except Exception as e:
        print(f"❌ Error connecting: {e}")
        return 1

    print("✓ Connected")

    # Process in batches
    print(f"\n[3] Fetching market data in {len(options) // BATCH_SIZE + 1} batches...")

    all_option_data = []
    for i in range(0, len(options), BATCH_SIZE):
        batch = options[i:i+BATCH_SIZE]
        batch_num = i // BATCH_SIZE + 1
        total_batches = (len(options) + BATCH_SIZE - 1) // BATCH_SIZE

        print(f"  Batch {batch_num}/{total_batches} ({len(batch)} contracts)...")

        data = await fetch_market_data_batch(ib, batch)
        if data:
            all_option_data.extend(data)
            print(f"    ✓ Captured {len(data)} options")
        else:
            print(f"    ❌ No data captured")

    # Disconnect
    await ib.disconnectAsync()
    print("\n✓ Disconnected from IB")

    # Save to database
    print(f"\n[4] Saving {len(all_option_data)} records to database...")

    conn = get_connection(DB_PATH)
    cursor = conn.cursor()

    inserted = 0
    for opt in all_option_data:
        try:
            cursor.execute("""
                INSERT OR REPLACE INTO option_snapshots
                (snapshot_date, symbol, expiration_date, dte, strike, right,
                 bid, ask, mid, delta, gamma, theta, vega, implied_vol,
                 volume, open_int)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                opt['snapshot_date'], opt['symbol'], opt['expiration_date'],
                opt.get('dte', 0), opt['strike'], opt['right'], opt['bid'],
                opt['ask'], opt['mid'], opt['delta'], opt['gamma'],
                opt['theta'], opt['vega'], opt['implied_vol'],
                opt['volume'], opt['open_int']
            ))
            inserted += 1
        except Exception as e:
            print(f"    Error inserting {opt['symbol']} {opt['right']} ${opt['strike']}: {e}")

    commit_with_retry(conn)
    conn.close()

    print(f"✓ Saved {inserted} records")

    print(f"\n{'='*80}")
    print(f"✓ DONE at {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*80}")

    return 0


def main():
    """Main entry point."""
    return asyncio.run(main_async())


if __name__ == '__main__':
    sys.exit(main())
