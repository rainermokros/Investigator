#!/usr/bin/env python3
"""
Daily option chain snapshot fetcher - PARALLEL/ASYNC VERSION

⚠️  DEPRECATED - This script is NO LONGER MAINTAINED

**Status:** SUPERSEDED by v5/scripts/fetch_daily_option_snapshots.py

**Reason:**
- V5 version has better error handling
- V5 version integrates with job coordination system
- V5 version uses focused strike selection (ATM ±3 vs ATM ±15 to +30)
- V5 version has comprehensive health checks

**Migration Path:**
Use v5/scripts/fetch_daily_option_snapshots.py instead.

**Documentation:** See SNAPSHOT_SCRIPTS_ARCHITECTURE.md

---

Legacy documentation below (for reference only):

Runs once per day at 9:20 AM ET to capture:
- Strikes ATM -15 to +30 (46 strikes total) ← WIDE RANGE!
- Greeks (delta, gamma, theta, vega) for all strikes
- Bid/ask prices, volume, OI
- DTE ~45 days target

PARALLEL PROCESSING:
- Fetches all contracts concurrently using asyncio
- Completes in ~2-3 minutes instead of 10-15 minutes
- No artificial delays between requests

Data stored in option_snapshots table for offline strategy modeling.

Usage:
    python3 v4/scripts/fetch_daily_option_snapshots_parallel.py
    python3 v4/scripts/fetch_daily_option_snapshots_parallel.py --symbols SPY,QQQ
    python3 v4/scripts/fetch_daily_option_snapshots_parallel.py --test

Cron: 20 9 * * 1-5 (9:20 AM, Mon-Fri)
"""

import asyncio
import datetime
import sys
import time
from pathlib import Path
from typing import List, Dict, Set, Tuple
from ib_async import *

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import NYSE calendar
from v4.utils.nyse_calendar import (
    is_trading_day,
    should_skip_today,
)

# Import database utility
from v4.utils.db import get_connection, DB_PATH

# Configuration
CLIENT_ID = 101  # Fixed ID for fetch daily option snapshots
PORT = 4002
TARGET_DTE = 45  # Target days to expiration

# STRIKE SELECTION: Dynamic delta-based range
# Start from ATM and expand outward until |delta| > 0.7
# This adapts to market conditions and avoids collecting unnecessary data
MAX_DELTA_THRESHOLD = 0.70  # Stop when |delta| exceeds this

# Parallel processing
MAX_CONCURRENT_REQUESTS = 50  # Max parallel market data requests

# Target symbols
DEFAULT_SYMBOLS = ['SPY', 'QQQ', 'IWM']


async def check_holiday_skip() -> bool:
    """Check if we should skip due to market holiday."""
    should_skip, reason = should_skip_today()
    if should_skip:
        print("="*80)
        print(f"MARKET CLOSED: {reason}")
        print("Skipping snapshot collection")
        print("="*80)
        return True
    return False


async def get_option_chain_for_symbol_async(
    ib: IB,
    symbol: str,
    existing_contracts: Set[Tuple]
) -> List[Dict]:
    """
    Get option chain data for a single symbol using async/parallel fetching.

    Args:
        ib: IB connection
        symbol: Underlying symbol
        existing_contracts: Set of contracts already in database

    Returns:
        List of option data dictionaries
    """
    print(f"\n{'='*80}")
    print(f"SYMBOL: {symbol}")
    print(f"{'='*80}")

    start_time = time.time()

    # 1. Get current price
    stock = Stock(symbol, 'SMART', 'USD')
    await ib.qualifyContractsAsync(stock)

    print(f"Fetching current {symbol} price...")
    try:
        stock_tickers = await ib.reqTickersAsync(stock)
        stock_ticker = stock_tickers[0]

        # Try close price first (most reliable after market open)
        current_price = stock_ticker.close
        if not current_price or current_price != current_price:  # NaN check
            mp = stock_ticker.marketPrice
            if mp and mp == mp:
                current_price = mp
            else:
                if stock_ticker.bid and stock_ticker.ask:
                    current_price = (stock_ticker.bid + stock_ticker.ask) / 2
                else:
                    print(f"❌ Could not get price for {symbol}")
                    return []

        print(f"Current price: ${current_price:.2f}")
    except Exception as e:
        print(f"❌ Error getting price: {e}")
        return []

    # 2. Get option chains
    print("Requesting option chains...")
    chains = await ib.reqSecDefOptParamsAsync(stock.symbol, '', stock.secType, stock.conId)

    if not chains:
        print(f"❌ No chains for {symbol}")
        return []

    smart_chains = [c for c in chains if c.exchange == 'SMART' and c.multiplier == '100']

    # 3. Find expiration closest to TARGET_DTE
    today = datetime.date.today()
    all_expirations = set()

    for chain in smart_chains:
        for exp in chain.expirations:
            all_expirations.add(exp)

    candidates = []
    for exp_str in all_expirations:
        try:
            exp_date = datetime.datetime.strptime(exp_str, '%Y%m%d').date()
            dte = (exp_date - today).days
            diff = abs(dte - TARGET_DTE)
            if dte >= 0:
                strikes_for_exp = set()
                for chain in smart_chains:
                    if exp_str in chain.expirations:
                        strikes_for_exp.update(chain.strikes)

                if len(strikes_for_exp) >= 20:
                    candidates.append((exp_str, dte, diff, len(strikes_for_exp)))
        except:
            continue

    candidates.sort(key=lambda x: (x[2], -x[3]))

    if not candidates:
        print(f"❌ No valid expirations with sufficient strikes for {symbol}")
        return []

    best_exp = candidates[0][0]
    best_dte = candidates[0][1]

    print(f"Selected expiration: {best_exp} (DTE: {best_dte})")

    # 4. DYNAMIC DELTA-BASED STRIKE SELECTION
    # Start from ATM and expand outward until |delta| > 0.7
    available_strikes = set()
    for chain in smart_chains:
        if best_exp in chain.expirations:
            available_strikes.update(chain.strikes)

    available_strikes = sorted(available_strikes)

    # Find ATM strike index
    atm_strike_idx = min(range(len(available_strikes)),
                        key=lambda i: abs(available_strikes[i] - current_price))
    atm_strike = available_strikes[atm_strike_idx]

    print(f"ATM: ${atm_strike} (index {atm_strike_idx} of {len(available_strikes)})")
    print(f"Starting dynamic strike selection (max |delta| = {MAX_DELTA_THRESHOLD})...")

    # DYNAMIC SELECTION: Expand outward from ATM, stopping at |delta| > 0.7
    selected_strikes = []
    selected_deltas = {}  # Track delta for each strike

    # We need to fetch deltas first to know where to stop
    # So fetch all strikes in parallel first, then filter
    print(f"Fetching deltas for {len(available_strikes)} strikes to determine range...")

    async def get_delta_for_strike(strike, right):
        """Get delta for a single strike/right combo."""
        try:
            opt = Option(symbol, best_exp, strike, right, 'SMART')
            await ib.qualifyContractsAsync(opt)
            tickers = await ib.reqTickersAsync(opt)
            if tickers and len(tickers) > 0:
                ticker = tickers[0]
                if ticker.modelGreeks and ticker.modelGreeks.delta:
                    return ticker.modelGreeks.delta
        except Exception as e:
            pass
        return None

    # Fetch deltas for all strikes (both calls and puts) in parallel
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

    async def fetch_delta(strike, right):
        async with semaphore:
            return await get_delta_for_strike(strike, right)

    # Fetch all deltas
    tasks = []
    for strike in available_strikes:
        tasks.append(fetch_delta(strike, 'C'))
        tasks.append(fetch_delta(strike, 'P'))

    results = await asyncio.gather(*tasks)

    # Organize deltas by strike
    strike_call_deltas = {}  # {strike: delta}
    strike_put_deltas = {}    # {strike: delta}

    for i, strike in enumerate(available_strikes):
        call_delta = results[i * 2]      # Even indices = calls
        put_delta = results[i * 2 + 1]    # Odd indices = puts

        if call_delta is not None:
            strike_call_deltas[strike] = call_delta
        if put_delta is not None:
            strike_put_deltas[strike] = put_delta

    # Now dynamically select strikes by expanding outward from ATM
    # Add strikes in both directions until |delta| > 0.7
    selected_strikes = [atm_strike]

    # Expand outward: alternating one below, one above ATM
    offset = 1
    calls_above_threshold = False
    puts_below_threshold = False

    while True:
        added_any = False

        # Check strike below ATM
        idx_below = atm_strike_idx - offset
        if idx_below >= 0 and not puts_below_threshold:
            strike_below = available_strikes[idx_below]
            put_delta = strike_put_deltas.get(strike_below)

            if put_delta is not None:
                if put_delta <= -MAX_DELTA_THRESHOLD:
                    # Delta too negative (deep ITM), stop adding puts
                    puts_below_threshold = True
                    print(f"  Put ${strike_below}: delta={put_delta:.4f} (STOP |delta| > {MAX_DELTA_THRESHOLD})")
                else:
                    # Within range, add it
                    selected_strikes.append(strike_below)
                    added_any = True
            else:
                # No delta data, add it anyway (might need it)
                selected_strikes.append(strike_below)
                added_any = True

        # Check strike above ATM
        idx_above = atm_strike_idx + offset
        if idx_above < len(available_strikes) and not calls_above_threshold:
            strike_above = available_strikes[idx_above]
            call_delta = strike_call_deltas.get(strike_above)

            if call_delta is not None:
                if call_delta >= MAX_DELTA_THRESHOLD:
                    # Delta too positive (deep ITM), stop adding calls
                    calls_above_threshold = True
                    print(f"  Call ${strike_above}: delta={call_delta:.4f} (STOP |delta| > {MAX_DELTA_THRESHOLD})")
                else:
                    # Within range, add it
                    selected_strikes.append(strike_above)
                    added_any = True
            else:
                # No delta data, add it anyway
                selected_strikes.append(strike_above)
                added_any = True

        # Check if both directions stopped
        if puts_below_threshold and calls_above_threshold:
            break

        # Stop if we've gone too far without adding anything
        if not added_any:
            break

        offset += 1

        # Safety limit: don't go beyond 50 strikes in each direction
        if offset > 50:
            print("  Safety limit reached (50 strikes from ATM)")
            break

    # Sort selected strikes
    selected_strikes = sorted(selected_strikes)

    print(f"\n✓ Selected {len(selected_strikes)} strikes (dynamic delta-based selection)")
    print(f"Range: ${selected_strikes[0]} - ${selected_strikes[-1]} (offset {offset} from ATM)")

    # Show delta range
    min_call_delta = min([d for d in strike_call_deltas.values() if d is not None], default=0)
    max_call_delta = max([d for d in strike_call_deltas.values() if d is not None], default=0)
    min_put_delta = min([d for d in strike_put_deltas.values() if d is not None], default=0)
    max_put_delta = max([d for d in strike_put_deltas.values() if d is not None], default=0)

    print(f"Delta range:")
    print(f"  Calls: {min_call_delta:.4f} to {max_call_delta:.4f}")
    print(f"  Puts:  {min_put_delta:.4f} to {max_put_delta:.4f}")

    # 5. Create contracts (all strikes, both calls and puts)
    contracts = []
    for strike in selected_strikes:
        for right in ['C', 'P']:  # Calls and Puts
            opt = Option(symbol, best_exp, strike, right, 'SMART')
            contracts.append(opt)

    print(f"Created {len(contracts)} contracts (qualifying...)")

    # 6. Qualify contracts in batches (async)
    qualified = []
    batch_size = 50  # Larger batches with async

    for i in range(0, len(contracts), batch_size):
        batch = contracts[i:i+batch_size]
        batch_num = i // batch_size + 1
        total_batches = (len(contracts) + batch_size - 1) // batch_size

        print(f"  Qualifying batch {batch_num}/{total_batches} ({len(batch)} contracts)...")

        try:
            batch_qualified = await ib.qualifyContractsAsync(*batch)
            # Filter out None values
            batch_qualified = [c for c in batch_qualified if c is not None]
            qualified.extend(batch_qualified)
            print(f"    ✓ Qualified {len(batch_qualified)}/{len(batch)}")
        except Exception as e:
            print(f"    ❌ Error in batch: {e}")
            continue

    print(f"✓ Total qualified: {len(qualified)} contracts")

    if not qualified:
        print(f"❌ No qualified contracts for {symbol}")
        return []

    # 7. PARALLEL MARKET DATA FETCHING
    print(f"\nFetching market data for {len(qualified)} contracts (PARALLEL)...")
    print(f"Max concurrent requests: {MAX_CONCURRENT_REQUESTS}")

    tickers = []
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

    async def fetch_single_ticker(contract):
        """Fetch ticker for single contract with semaphore limiting."""
        async with semaphore:
            try:
                result = await ib.reqTickersAsync(contract)
                if result and len(result) > 0:
                    return result[0]
            except Exception as e:
                return None
        return None

    # Fetch all tickers in parallel with semaphore limiting
    tasks = [fetch_single_ticker(c) for c in qualified]
    results = await asyncio.gather(*tasks)

    # Process results
    for idx, ticker in enumerate(results):
        if not ticker:
            continue

        # Check if it has Greeks
        if hasattr(ticker, 'modelGreeks') and ticker.modelGreeks:
            tickers.append(ticker)

            # Progress indicator
            if (idx + 1) % 20 == 0:
                delta = ticker.modelGreeks.delta if ticker.modelGreeks else 'N/A'
                print(f"  Processed {idx + 1}/{len(qualified)} contracts...")

    print(f"✓ Fetched market data for {len(tickers)} contracts")

    # 8. Extract data (filter out existing contracts)
    snapshot_date = today.isoformat()
    option_data = []
    skipped_count = 0

    for ticker in tickers:
        if not ticker.contract:
            continue

        strike = ticker.contract.strike
        right = ticker.contract.right

        # Check if this contract already exists in database
        contract_key = (symbol, int(best_exp), strike, 'CALL' if right == 'C' else 'PUT')
        if contract_key in existing_contracts:
            skipped_count += 1
            continue

        greeks = ticker.modelGreeks

        # Skip if no greeks
        if not greeks:
            continue

        bid = ticker.bid
        ask = ticker.ask
        mid = (bid + ask) / 2 if (bid and ask) else None

        option_data.append({
            'snapshot_date': snapshot_date,
            'symbol': symbol,
            'expiration_date': best_exp,
            'dte': best_dte,
            'strike': strike,
            'right': 'CALL' if right == 'C' else 'PUT',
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

    elapsed = time.time() - start_time

    # Print summary
    print(f"\n{'='*80}")
    print(f"✅ Captured {len(option_data)} options (skipped {skipped_count} existing)")
    print(f"⏱️  Time: {elapsed:.1f} seconds")
    print(f"{'='*80}")

    return option_data


def save_to_database(option_data: List[Dict]) -> None:
    """Save option snapshots to database."""
    if not option_data:
        return

    conn = get_connection(DB_PATH)
    cursor = conn.cursor()

    saved_count = 0
    for opt in option_data:
        try:
            cursor.execute("""
                INSERT INTO option_snapshots (
                    snapshot_date, symbol, expiration_date, dte,
                    strike, right, bid, ask, mid,
                    delta, gamma, theta, vega, implied_vol,
                    volume, open_int
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                opt['snapshot_date'], opt['symbol'], opt['expiration_date'],
                opt['dte'], opt['strike'], opt['right'],
                opt['bid'], opt['ask'], opt['mid'],
                opt['delta'], opt['gamma'], opt['theta'], opt['vega'],
                opt['implied_vol'], opt['volume'], opt['open_int']
            ))
            saved_count += 1
        except Exception as e:
            print(f"Error saving option data: {e}")

    conn.commit()
    conn.close()

    print(f"✓ Saved {saved_count} options to database")


async def main():
    """Main execution."""
    import argparse

    parser = argparse.ArgumentParser(description='Fetch daily option snapshots (parallel/async)')
    parser.add_argument('--symbols', type=str, default=','.join(DEFAULT_SYMBOLS),
                      help='Comma-separated list of symbols')
    parser.add_argument('--test', action='store_true',
                      help='Test mode - skip database save')

    args = parser.parse_args()
    symbols = [s.strip().upper() for s in args.symbols.split(',')]

    print("="*80)
    print("DAILY OPTION SNAPSHOT FETCHER - PARALLEL/ASYNC VERSION")
    print("="*80)
    print(f"Started: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Symbols: {', '.join(symbols)}")
    print(f"Strike range: ATM {INDEX_RANGE_LOW} to {INDEX_RANGE_HIGH} indexes")
    print(f"Max concurrent requests: {MAX_CONCURRENT_REQUESTS}")
    print("="*80)

    # Check for market holiday
    if await check_holiday_skip():
        return

    # Get existing contracts from database
    today = datetime.date.today().isoformat()
    existing_contracts = get_existing_contracts(today)
    print(f"Found {len(existing_contracts)} existing contracts for {today}")

    # Connect to IB
    ib = IB()
    try:
        await ib.connectAsync('127.0.0.1', PORT, clientId=CLIENT_ID)
        print(f"✓ Connected to IB Gateway (port {PORT})")
    except Exception as e:
        print(f"❌ Failed to connect to IB Gateway: {e}")
        return

    try:
        all_option_data = []

        # Fetch for each symbol
        for symbol in symbols:
            option_data = await get_option_chain_for_symbol_async(ib, symbol, existing_contracts)
            if option_data:
                all_option_data.extend(option_data)

        # Summary
        print(f"\n{'='*80}")
        print(f"TOTAL: Captured {len(all_option_data)} options across {len(symbols)} symbols")
        print(f"{'='*80}")

        # Save to database
        if not args.test and all_option_data:
            save_to_database(all_option_data)
        elif args.test:
            print("\n[TEST MODE] Skipping database save")

        print(f"\n✅ Completed at {datetime.datetime.now().strftime('%H:%M:%S')}")

    finally:
        ib.disconnect()
        print("Disconnected from IB Gateway")


if __name__ == "__main__":
    asyncio.run(main())
