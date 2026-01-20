#!/usr/bin/env python3
"""
Option chain test for all 3 assets (SPY, QQQ, IWM)
Uses random client ID between 4096-8192 to avoid conflicts.
"""

import asyncio
import random
import datetime
from ib_async import *

# Generate random client ID
CLIENT_ID = random.randint(4096, 8192)
PORT = 4002  # IB Gateway Paper Trading

def get_option_chain_for_symbol(ib, symbol):
    """Get option chain for a single symbol."""
    print(f"\n{'='*80}")
    print(f"SYMBOL: {symbol}")
    print(f"{'='*80}")

    # 1. Get the actual asset price
    stock = Stock(symbol, 'SMART', 'USD')
    ib.qualifyContracts(stock)

    print(f"Fetching current {symbol} market price...")
    [stock_ticker] = ib.reqTickers(stock)

    current_price = stock_ticker.marketPrice()

    # Handle cases where market data might be delayed or unavailable
    if current_price != current_price:  # Check for NaN
        if stock_ticker.close and stock_ticker.close > 0:
            current_price = stock_ticker.close
            print(f"Market appears closed. Using closing price: ${current_price:.2f}")
        else:
            print(f"Error: Could not fetch a valid price for {symbol}.")
            return None
    else:
        print(f"Current {symbol} Price: ${current_price:.2f}")

    # 2. Find the Option Chain
    print("Requesting option chains...")
    chains = ib.reqSecDefOptParams(stock.symbol, '', stock.secType, stock.conId)

    if not chains:
        print(f"Error: No option chains found for {symbol}.")
        return None

    # Filter for SMART exchange AND standard multiplier
    smart_chains = [c for c in chains if c.exchange == 'SMART' and c.multiplier == '100']

    if not smart_chains:
        print(f"Error: No standard (multiplier=100) option chains found for {symbol}.")
        return None

    # 3. Find the nearest DTE to 45 days
    target_dte = 45
    today = datetime.date.today()
    print(f"Targeting expiration with DTE closest to: {target_dte} days")

    all_expirations = set()
    for chain in smart_chains:
        for exp in chain.expirations:
            all_expirations.add(exp)

    if not all_expirations:
        print(f"Error: No expirations found for {symbol}.")
        return None

    candidates = []
    for exp_str in all_expirations:
        exp_date = datetime.datetime.strptime(exp_str, '%Y%m%d').date()
        dte = (exp_date - today).days
        diff = abs(dte - target_dte)
        if dte >= 0:
            candidates.append((exp_str, dte, diff))

    candidates.sort(key=lambda x: x[2])

    if not candidates:
        print(f"Error: No valid future expirations found for {symbol}.")
        return None

    print(f"\nTop 3 Expiration Candidates:")
    for i, (exp, dte, diff) in enumerate(candidates[:3]):
        print(f"  {i+1}. Date: {exp} | DTE: {dte} days | Diff from 45: {diff}")

    closest_expiration_str = candidates[0][0]
    closest_dte = candidates[0][1]

    print(f"\nSELECTED Expiration: {closest_expiration_str} (DTE: {closest_dte} days)")

    # 4. Find the ATM strike
    available_strikes = set()
    strike_to_class = {}

    for chain in smart_chains:
        if closest_expiration_str in chain.expirations:
            for s in chain.strikes:
                available_strikes.add(s)
                if s not in strike_to_class or chain.tradingClass == symbol:
                    strike_to_class[s] = chain.tradingClass

    if not available_strikes:
        print(f"Error: No strikes found for {symbol} {closest_expiration_str}")
        return None

    atm_strike = min(available_strikes, key=lambda x: abs(x - current_price))
    print(f"ATM Strike: {atm_strike}")

    # 5. Filter strikes: Select ONLY the nearest valid strike +/- 3% from ATM
    target_up = atm_strike * 1.03
    target_down = atm_strike * 0.97

    strike_up = min(available_strikes, key=lambda x: abs(x - target_up))
    strike_down = min(available_strikes, key=lambda x: abs(x - target_down))

    selected_strikes = sorted(list(set([strike_down, strike_up])))

    print(f"Selected strikes +/- 3% from ATM ({atm_strike}): {selected_strikes}")
    print(f"  Target range: ${target_down:.2f} - ${target_up:.2f}")

    # 6. Validate Strikes
    def error_handler(reqId, errorCode, errorString, contract):
        if errorCode == 200:
            return
        pass

    ib.errorEvent += error_handler

    print("Validating contracts...")
    valid_contracts = []

    for strike in selected_strikes:
        try:
            t_class = strike_to_class.get(strike, '')

            c_contract = Option(symbol, closest_expiration_str, strike, 'C', 'SMART', tradingClass=t_class)
            p_contract = Option(symbol, closest_expiration_str, strike, 'P', 'SMART', tradingClass=t_class)

            qualified = ib.qualifyContracts(c_contract, p_contract)

            if len(qualified) == 2 and all(c is not None for c in qualified):
                valid_contracts.extend(qualified)
        except Exception:
            continue

    ib.errorEvent -= error_handler

    valid_contracts = [c for c in valid_contracts if c is not None]

    if not valid_contracts:
        print("Error: No valid contracts found after validation.")
        return None

    # 7. Request Market Data and Deltas
    print("\nRequesting market data for valid options...")

    try:
        tickers = ib.reqTickers(*valid_contracts)
    except Exception as e:
        print(f"Error requesting tickers: {e}")
        return None

    print(f"\n{'='*80}")
    print(f"{'Symbol':<6} | {'Type':<5} | {'Strike':<8} | {'Bid':<8} | {'Ask':<8} | {'Last':<8} | {'Delta':<8} | {'Gamma':<8}")
    print(f"{'='*80}")

    results = []
    for ticker in tickers:
        contract = ticker.contract
        strike = contract.strike
        right = contract.right

        delta = ticker.modelGreeks.delta if ticker.modelGreeks else None
        gamma = ticker.modelGreeks.gamma if ticker.modelGreeks else None

        bid = ticker.bid
        ask = ticker.ask
        last = ticker.last

        symbol_display = symbol
        right_display = right

        # Format values, handle None
        bid_str = f"{bid:>7.2f}" if bid is not None else "N/A     "
        ask_str = f"{ask:>7.2f}" if ask is not None else "N/A     "
        last_str = f"{last:>7.2f}" if last is not None else "N/A     "
        delta_str = f"{delta:7.4f}" if delta is not None else "N/A    "
        gamma_str = f"{gamma:7.4f}" if gamma is not None else "N/A    "

        print(f"{symbol_display:<6} | {right_display:<5} | {strike:<8} | {bid_str} | {ask_str} | {last_str} | {delta_str} | {gamma_str}")

        results.append({
            'symbol': symbol,
            'right': right,
            'strike': strike,
            'bid': bid,
            'ask': ask,
            'last': last,
            'delta': delta,
            'gamma': gamma
        })

    print(f"{'='*80}")
    return results


def main():
    print("="*80)
    print("OPTION CHAIN TEST - SPY, QQQ, IWM")
    print(f"Port: {PORT} | Client ID: {CLIENT_ID}")
    print("="*80)

    # 1. Connect to IB
    print(f"\nConnecting to IB on port {PORT} (Client ID: {CLIENT_ID})...")
    ib = IB()
    try:
        ib.connect('127.0.0.1', PORT, clientId=CLIENT_ID)
    except Exception as e:
        print(f"Error connecting: {e}")
        print("Please ensure TWS or IB Gateway is running and API connections are enabled.")
        return

    print("Connected!")

    # Process all 3 symbols
    symbols = ['SPY', 'QQQ', 'IWM']
    all_results = {}

    for symbol in symbols:
        results = get_option_chain_for_symbol(ib, symbol)
        if results:
            all_results[symbol] = results

    # Summary
    print("\n" + "="*80)
    print("SUMMARY")
    print("="*80)
    for symbol, results in all_results.items():
        print(f"\n{symbol}: {len(results)} options with data")
        if results:
            print(f"  Best PUT strike: {min([r['strike'] for r in results if r['right'] == 'P'])}")
            print(f"  Best CALL strike: {min([r['strike'] for r in results if r['right'] == 'C'])}")

    print("\n" + "="*80)
    print("Done.")
    ib.disconnect()


if __name__ == '__main__':
    main()
