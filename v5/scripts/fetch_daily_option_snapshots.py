#!/usr/bin/env python3
"""
V5 Daily option chain snapshot fetcher.
Runs once per day (e.g., 3:50 PM ET) to capture:
- Strikes 15 below, 30 above ATM (45 strikes total)
- Greeks (delta, gamma, theta, vega)
- Bid/ask prices
- DTE ~45 days target

Data stored in option_snapshots table for offline strategy modeling.
"""

import random
import datetime
import sys
import time as time_module
from pathlib import Path
from datetime import timezone, timedelta
from ib_async import *

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import NYSE calendar
from v5.utils.nyse_calendar import (
    is_trading_day,
    should_skip_today,
    wait_until_market_open
)

# Import database utility
from v5.utils.db import get_connection, execute_with_retry, commit_with_retry, DB_PATH
from v4.utils.db import mark_job_complete  # For job coordination

# Configuration
CLIENT_ID = 101  # Fixed ID for fetch daily option snapshots
PORT = 4002
TARGET_DTE = 45  # Target days to expiration

# Retry configuration
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds


def retry_ib_operation(operation, operation_name, max_retries=MAX_RETRIES, delay=RETRY_DELAY):
    """
    Retry IB operations with exponential backoff.

    Args:
        operation: Function to execute
        operation_name: Name of operation for logging
        max_retries: Maximum number of retry attempts
        delay: Initial delay between retries (seconds)

    Returns:
        Result of operation if successful

    Raises:
        Exception: The last exception if all retries fail
    """
    import time
    last_exception = None
    for attempt in range(max_retries):
        try:
            return operation()
        except Exception as e:
            last_exception = e
            if attempt < max_retries - 1:
                wait_time = delay * (2 ** attempt)  # Exponential backoff
                print(f"⚠️  {operation_name} failed (attempt {attempt + 1}/{max_retries}): {e}")
                print(f"    Waiting {wait_time}s before retry...")
                time.sleep(wait_time)
            else:
                print(f"❌ {operation_name} failed after {max_retries} attempts")
                # Re-raise the last exception instead of returning None
                raise

    # Should never reach here, but just in case
    if last_exception:
        raise last_exception
    raise RuntimeError(f"{operation_name} failed with unknown error")


def get_existing_contracts(snapshot_date):
    """Query database to get existing contracts for a given snapshot date."""
    conn = get_connection(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT symbol, expiration_date, strike, right
        FROM option_snapshots
        WHERE snapshot_date = ?
    """, (snapshot_date,))

    existing = set()
    for row in cursor.fetchall():
        existing.add((row[0], row[1], row[2], row[3]))  # (symbol, expiration, strike, right)

    conn.close()
    return existing


def get_option_chain_for_symbol(ib, symbol, existing_contracts):
    """Get option chain data for a single symbol."""
    print(f"\n{'='*80}")
    print(f"SYMBOL: {symbol}")
    print(f"{'='*80}")

    # 1. Get current price
    stock = Stock(symbol, 'SMART', 'USD')
    ib.qualifyContracts(stock)

    print(f"Fetching current {symbol} price...")
    try:
        [stock_ticker] = ib.reqTickers(stock)

        # Try close price first (most reliable after market open)
        current_price = stock_ticker.close
        if not current_price or current_price != current_price:  # NaN check
            # Try marketPrice (property, not method)
            mp = stock_ticker.marketPrice
            if mp and mp == mp:
                current_price = mp
            else:
                # Fallback to bid/ask midpoint
                if stock_ticker.bid and stock_ticker.ask:
                    current_price = (stock_ticker.bid + stock_ticker.ask) / 2
                else:
                    print(f"❌ Could not get price for {symbol}")
                    return None

        print(f"Current price: ${current_price:.2f}")
    except Exception as e:
        print(f"❌ Error getting price: {e}")
        return None

    # 2. Get option chains
    print("Requesting option chains...")
    chains = ib.reqSecDefOptParams(stock.symbol, '', stock.secType, stock.conId)

    if not chains:
        print(f"❌ No chains for {symbol}")
        return None

    smart_chains = [c for c in chains if c.exchange == 'SMART' and c.multiplier == '100']

    # 3. Find expiration closest to TARGET_DTE with sufficient strikes
    # IMPORTANT: Use ET timezone for DTE calculation to avoid off-by-one errors
    # Server is in America/Bogota (GMT-5, no DST), but we need ET (EST/EDT, observes DST)
    et_tz = timezone(timedelta(hours=-5))  # ET timezone (UTC-5 / UTC-4 with DST)
    today_et = datetime.datetime.now(et_tz).date()
    all_expirations = set()

    for chain in smart_chains:
        for exp in chain.expirations:
            all_expirations.add(exp)

    candidates = []
    for exp_str in all_expirations:
        try:
            exp_date = datetime.datetime.strptime(exp_str, '%Y%m%d').date()
            dte = (exp_date - today_et).days
            diff = abs(dte - TARGET_DTE)
            if dte >= 0:
                # Count available strikes for this expiration
                strikes_for_exp = set()
                for chain in smart_chains:
                    if exp_str in chain.expirations:
                        strikes_for_exp.update(chain.strikes)

                # Only consider expirations with at least 20 strikes
                if len(strikes_for_exp) >= 20:
                    candidates.append((exp_str, dte, diff, len(strikes_for_exp)))
        except:
            continue

    # Sort by DTE difference, then by strike count (prefer more strikes)
    candidates.sort(key=lambda x: (x[2], -x[3]))

    if not candidates:
        print(f"❌ No valid expirations with sufficient strikes for {symbol}")
        return None

    best_exp = candidates[0][0]
    best_dte = candidates[0][1]

    print(f"Selected expiration: {best_exp} (DTE: {best_dte})")

    # 4. FOCUSED STRIKE SELECTION: Only capture what strategies NEED
    # INDEX-BASED STRIKE SELECTION: Use strike indexes, not percentages
    # This ensures we only use strikes that exist in the option chain
    available_strikes = set()
    for chain in smart_chains:
        if best_exp in chain.expirations:
            available_strikes.update(chain.strikes)

    available_strikes = sorted(available_strikes)

    # Find ATM strike index
    atm_strike_idx = min(range(len(available_strikes)),
                        key=lambda i: abs(available_strikes[i] - current_price))
    atm_strike = available_strikes[atm_strike_idx]

    # Start with ATM ±3 indexes (most liquid strikes)
    # This gives us 7 strikes total: [i-3, i-2, i-1, i, i+1, i+2, i+3]
    # After getting deltas, we can expand if needed
    index_range = 3  # Start small, expand based on actual deltas
    min_idx = max(0, atm_strike_idx - index_range)
    max_idx = min(len(available_strikes) - 1, atm_strike_idx + index_range)

    selected_strikes = available_strikes[min_idx:max_idx + 1]

    print(f"Selected strikes: {len(selected_strikes)} strikes (ATM ±{index_range} indexes)")
    print(f"Range: ${selected_strikes[0] if selected_strikes else 'N/A'} - ${selected_strikes[-1] if selected_strikes else 'N/A'}")
    print(f"ATM: ${atm_strike} (index {atm_strike_idx} of {len(available_strikes)})")
    print(f"Starting with most liquid strikes near ATM")

    # 5. Create contracts (focused range only)
    contracts = []
    for strike in selected_strikes:
        for right in ['C', 'P']:
            opt = Option(symbol, best_exp, strike, right, 'SMART')
            contracts.append(opt)

    print(f"Qualifying {len(contracts)} contracts...")

    # Qualify in batches to avoid Error 10197
    qualified = []
    batch_size = 20  # Can process more since we have fewer total contracts
    for i in range(0, len(contracts), batch_size):
        batch = contracts[i:i+batch_size]
        print(f"  Qualifying batch {i//batch_size + 1}/{(len(contracts) + batch_size - 1)//batch_size} ({len(batch)} contracts)...")
        try:
            batch_qualified = ib.qualifyContracts(*batch)
            # Filter out None values
            batch_qualified = [c for c in batch_qualified if c is not None]
            qualified.extend(batch_qualified)
            print(f"    ✓ Qualified {len(batch_qualified)}/{len(batch)}")
            # Add delay between batches to avoid rate limiting
            if i + batch_size < len(contracts):
                import time
                time.sleep(1)
        except Exception as e:
            print(f"    ❌ Error in batch: {e}")
            continue

    print(f"✓ Total qualified: {len(qualified)} contracts")

    if not qualified:
        print(f"❌ No qualified contracts for {symbol}")
        return None

    print(f"✓ Qualified {len(qualified)} contracts")

    # 6. Get market data with greeks (ONE CONTRACT AT A TIME)
    # Requesting one at a time avoids rate limiting vs batching
    print("Getting market data (one contract at a time to avoid rate limiting)...")
    tickers = []

    for idx, contract in enumerate(qualified):
        # Show progress
        right = 'CALL' if contract.right == 'C' else 'PUT'
        print(f"  [{idx+1}/{len(qualified)}] {symbol} ${contract.strike} {right}...", end=' ')

        # Request market data for single contract
        def fetch_single():
            return ib.reqTickers(contract)

        try:
            result = retry_ib_operation(fetch_single, f"Market data for {contract.strike}")
        except Exception as e:
            print(f"✗ ({e})")
            continue

        if not result or len(result) == 0:
            print("✗ (no data)")
            continue

        ticker = result[0]

        # Check if it has Greeks
        if hasattr(ticker, 'modelGreeks') and ticker.modelGreeks:
            tickers.append(ticker)
            delta = ticker.modelGreeks.delta if ticker.modelGreeks else 'N/A'
            print(f"✓ (Δ={delta:.4f})")
        else:
            print("✗ (no Greeks)")

        # Small delay between requests to avoid rate limiting
        # NOTE: This is blocking I/O (time.sleep). For production systems, consider
        # converting to async/await pattern with asyncio.sleep(). However, for this
        # daily batch processing script, blocking sleep is acceptable and simpler.
        if idx < len(qualified) - 1:
            import time
            time.sleep(0.3)  # 300ms between requests

    # 7. Extract data (filter out existing contracts)
    # Use ET timezone for snapshot_date to match DTE calculation
    snapshot_date = today_et.isoformat()
    option_data = []
    skipped_count = 0

    for ticker in tickers:
        if not ticker.contract:
            continue

        strike = ticker.contract.strike
        right = ticker.contract.right

        # Check if this contract already exists in database
        # Note: best_exp is a string, need to convert to int to match database storage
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

    # Print summary
    print(f"\n{'='*80}")
    print(f"Captured {len(option_data)} options (skipped {skipped_count} existing):")
    for opt in option_data:
        bid_str = f"{opt['bid']:6.2f}" if opt['bid'] is not None else "   N/A"
        ask_str = f"{opt['ask']:6.2f}" if opt['ask'] is not None else "   N/A"
        print(f"  {opt['right']:4} ${opt['strike']:7.1f} | "
              f"Delta: {opt['delta']:7.4f} | "
              f"Gamma: {opt['gamma']:7.4f} | "
              f"Theta: {opt['theta']:7.4f} | "
              f"Bid: {bid_str} | Ask: {ask_str}")

    return option_data


def health_check_captured(all_option_data, symbols_processed):
    """
    Health check: Validate sufficient data was captured.

    FOCUSED APPROACH: Only capturing ATM ±5% (what strategies actually use).
    Expected: 10-15 contracts per symbol (NOT 90).

    Args:
        all_option_data: List of captured option data
        symbols_processed: List of symbols that were processed

    Returns:
        bool: True if health check passes, False otherwise
    """
    # Focused requirements based on ATM ±3 indexes
    MIN_CONTRACTS_PER_SYMBOL = 8  # Minimum viable (7 strikes × 2 types ≈ 14, minus gaps)
    MIN_SYMBOLS = 2                 # At least 2 symbols with data

    total_captured = len(all_option_data)

    # Count by symbol
    by_symbol = {}
    for opt in all_option_data:
        sym = opt['symbol']
        by_symbol[sym] = by_symbol.get(sym, 0) + 1

    symbols_with_data = list(by_symbol.keys())

    print(f"\n{'='*80}")
    print("HEALTH CHECK: Data Capture Validation (Index-Based: ATM ±3)")
    print(f"{'='*80}")
    print(f"Symbols processed: {symbols_processed}")
    print(f"Total captured: {total_captured} contracts")

    if by_symbol:
        print(f"By symbol:")
        for sym, count in by_symbol.items():
            print(f"  {sym}: {count} contracts")

    # Check if we have enough symbols with data
    if len(symbols_with_data) < MIN_SYMBOLS:
        print(f"\n{'='*80}")
        print(f"❌ HEALTH CHECK FAILED: Only {len(symbols_with_data)} symbols with data")
        print(f"   Required: {MIN_SYMBOLS} symbols")
        print(f"   Impact: Cannot diversify across symbols")
        print(f"{'='*80}")
        return False

    # Check if each symbol has enough contracts
    insufficient_symbols = [s for s in symbols_with_data if by_symbol[s] < MIN_CONTRACTS_PER_SYMBOL]
    if insufficient_symbols:
        print(f"\n{'='*80}")
        print(f"⚠️  WARNING: Some symbols have insufficient data:")
        for s in insufficient_symbols:
            print(f"   {s}: {by_symbol[s]} contracts (need {MIN_CONTRACTS_PER_SYMBOL})")

        # Only fail if ALL symbols are insufficient
        if len(insufficient_symbols) == len(symbols_with_data):
            print(f"\n❌ HEALTH CHECK FAILED: All symbols below minimum")
            print(f"   Impact: Insufficient data for strategy building")
            print(f"{'='*80}")
            return False

    # Overall minimum check
    MIN_TOTAL = 24  # 12 contracts × 2 symbols minimum
    if total_captured < MIN_TOTAL:
        print(f"\n{'='*80}")
        print(f"❌ HEALTH CHECK FAILED: Only {total_captured} total contracts")
        print(f"   Required: {MIN_TOTAL} contracts minimum (focused capture)")
        print(f"   Impact: Insufficient data for strategy building")
        print(f"{'='*80}")
        return False

    print(f"\n✓ HEALTH CHECK PASSED: Sufficient focused data captured")
    print(f"   Total: {total_captured} contracts across {len(symbols_with_data)} symbols")
    print(f"   Strategy building can proceed")
    print(f"{'='*80}")
    return True


def save_to_database(option_data):
    """Save option data to database."""
    if not option_data:
        return 0

    conn = get_connection(DB_PATH)
    cursor = conn.cursor()

    inserted = 0
    for opt in option_data:
        try:
            cursor.execute("""
                INSERT INTO option_snapshots
                (snapshot_date, symbol, expiration_date, dte, strike, right,
                 bid, ask, mid, delta, gamma, theta, vega, implied_vol,
                 volume, open_int)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                opt['snapshot_date'], opt['symbol'], opt['expiration_date'],
                opt['dte'], opt['strike'], opt['right'], opt['bid'],
                opt['ask'], opt['mid'], opt['delta'], opt['gamma'],
                opt['theta'], opt['vega'], opt['implied_vol'],
                opt['volume'], opt['open_int']
            ))
            inserted += 1
        except Exception as e:
            print(f"Error inserting {opt['symbol']} {opt['right']} ${opt['strike']}: {e}")

    commit_with_retry(conn)
    conn.close()

    return inserted


def main():
    print("="*80)
    print("V5 DAILY OPTION SNAPSHOT FETCHER")
    print(f"Port: {PORT} | Client ID: {CLIENT_ID}")
    print(f"Target DTE: {TARGET_DTE} | Strike range: 15 down, 30 up from ATM")
    print(f"DB: {DB_PATH}")
    print(f"Target run time: 9:40 AM ET")
    print("="*80)

    # Check if today is a trading day
    should_skip, skip_reason = should_skip_today()
    if should_skip:
        print(f"\n⚠️  SKIP: {skip_reason} - Not a trading day")
        print("Exiting...")
        return 0

    # Wait until 9:40 AM ET
    print(f"\n{'='*80}")
    print("WAIT LOGIC: Waiting until 9:40 AM ET...")
    print(f"{'='*80}")

    wait_time = wait_until_market_open(9, 40)
    if wait_time.total_seconds() > 0:
        wait_seconds = int(wait_time.total_seconds())
        wait_minutes = wait_seconds // 60
        print(f"Current time is before 9:40 AM ET")
        print(f"Waiting {wait_minutes} minutes ({wait_seconds} seconds)...")
        time_module.sleep(wait_seconds)
        print("✓ Reached 9:40 AM ET")
    else:
        print("✓ Already past 9:40 AM ET, proceeding immediately")

    # Use ET timezone for snapshot_date to avoid off-by-one DTE errors
    et_tz = timezone(timedelta(hours=-5))  # ET timezone (UTC-5 / UTC-4 with DST)
    today_et = datetime.datetime.now(et_tz).date()
    snapshot_date = today_et.isoformat()

    # STEP 1: Check database FIRST for existing contracts
    print(f"\n{'='*80}")
    print("STEP 1: Checking database for existing contracts...")
    print(f"{'='*80}")

    existing_contracts = get_existing_contracts(snapshot_date)
    print(f"Found {len(existing_contracts)} existing contracts for {snapshot_date}")

    # Connect to IB
    print(f"\n{'='*80}")
    print("STEP 2: Connecting to IB...")
    print(f"{'='*80}")

    ib = IB()
    try:
        ib.connect('127.0.0.1', PORT, clientId=CLIENT_ID)
    except Exception as e:
        print(f"❌ Error connecting: {e}")
        return 1

    print("✓ Connected")

    # Process each symbol with retry
    symbols = ['SPY', 'QQQ', 'IWM']
    all_option_data = []

    for i, symbol in enumerate(symbols):
        print(f"\n{'='*80}")
        print(f"Processing symbol {i+1}/{len(symbols)}: {symbol}")
        print(f"{'='*80}")

        # Add delay between symbols to avoid overwhelming IB
        if i > 0:
            print("Waiting 5 seconds before next symbol...")
            import time
            time.sleep(5)

        # Try to fetch option chain with retry
        def fetch_symbol():
            return get_option_chain_for_symbol(ib, symbol, existing_contracts)

        try:
            option_data = retry_ib_operation(fetch_symbol, f"Fetch {symbol} option chain")
            if option_data:
                all_option_data.extend(option_data)
        except Exception as e:
            print(f"⚠️  Failed to fetch {symbol} after retries: {e}")
            print("   Continuing to next symbol...")

    # CREATIVE HOOK: Second pass for failed symbols
    if len(all_option_data) == 0:
        print(f"\n{'='*80}")
        print("⚠️  NO DATA CAPTURED - ATTEMPTING RECOVERY HOOK")
        print(f"{'='*80}")

        # Try again with longer delays
        for i, symbol in enumerate(symbols):
            print(f"\nRecovery attempt for {symbol}...")
            import time
            time.sleep(15)  # Longer delay before recovery attempt

            def fetch_symbol_recovery():
                return get_option_chain_for_symbol(ib, symbol, existing_contracts)

            try:
                option_data = retry_ib_operation(fetch_symbol_recovery, f"Recovery {symbol}")
                if option_data and len(option_data) > 0:
                    print(f"✓ Recovery successful for {symbol}: {len(option_data)} contracts")
                    all_option_data.extend(option_data)
                    break  # Success! Stop recovery attempts
            except Exception as e:
                print(f"⚠️  Recovery failed for {symbol}: {e}")
                continue  # Try next symbol

    # Disconnect from IB
    ib.disconnect()
    print("\n✓ Disconnected from IB")

    # Save to database FIRST (save what we got, even if incomplete)
    print(f"\n{'='*80}")
    print("STEP 3: Saving to database")
    print(f"{'='*80}")

    inserted = save_to_database(all_option_data)

    print(f"\n{'='*80}")
    print(f"✓ SAVED {inserted} option records to database")
    print(f"{'='*80}")

    if inserted == 0:
        print("\n❌ No data saved - exiting")
        return 1

    # HEALTH CHECK: Validate sufficient data was captured
    # This runs AFTER saving, so we don't lose good data
    symbols_with_data = [s for s in symbols if any(opt['symbol'] == s for opt in all_option_data)]
    health_passed = health_check_captured(all_option_data, symbols_with_data)

    if not health_passed:
        print("\n❌ FATAL: Health check failed - aborting pipeline")
        print("   Subsequent scripts (rule_based_entry, caretaker) should NOT run")
        print("   Note: Data was saved, but insufficient for strategy building")
        return 1  # Exit with error code

    # Health check passed - mark job as complete
    # This allows daily_rule_based_entry.py to proceed safely
    try:
        mark_job_complete(
            job_name='fetch_daily_option_snapshots',
            completion_date=snapshot_date,
            record_count=inserted
        )
        print(f"\n✓ Job completion marked for {snapshot_date}")
    except Exception as e:
        print(f"\n⚠️  Warning: Failed to mark job completion: {e}")
        print("   Continuing anyway (data was saved successfully)")

    # Health check passed
    print(f"\n✓ SUCCESS: Captured {inserted} option contracts")
    print("\nDONE")

    return 0


if __name__ == '__main__':
    sys.exit(main())
