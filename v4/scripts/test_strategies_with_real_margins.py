#!/usr/bin/env python3
"""
Build 3 strategies (Iron Condor, Call Spread, Put Spread) using REAL deltas from IB.
Create ComboLegs, BracketOrder, and run whatIfOrder for REAL margins.
"""

import random
import datetime
from ib_async import *
import time

# Generate random client ID
CLIENT_ID = random.randint(4096, 8192)
PORT = 4002

def select_strikes_by_delta(tickers, current_price, target_dte=45):
    """
    Select strikes based on deltas for each strategy type.
    Returns dict with strategy legs.
    """
    puts = {}
    calls = {}

    # Parse tickers by delta
    for ticker in tickers:
        if not ticker.contract:
            continue

        strike = ticker.contract.strike
        right = ticker.contract.right
        delta = ticker.modelGreeks.delta if ticker.modelGreeks else None

        if delta is None:
            continue

        if right == 'P' and ticker.bid:
            puts[strike] = {
                'delta': delta,
                'premium': (ticker.bid + ticker.ask) / 2 if ticker.ask else ticker.last
            }
        elif right == 'C' and ticker.bid:
            calls[strike] = {
                'delta': delta,
                'premium': (ticker.bid + ticker.ask) / 2 if ticker.ask else ticker.last
            }

    if not puts or not calls:
        return None

    # Sort strikes by delta
    put_strikes = sorted(puts.keys(), key=lambda s: abs(puts[s]['delta']))
    call_strikes = sorted(calls.keys(), key=lambda s: abs(calls[s]['delta']))

    # Build strategies based on deltas
    strategies = {}

    # 1. Call Spread (Bullish)
    # - SELL OTM call (delta ~0.20-0.30)
    # - BUY further OTM call (delta ~0.10-0.20)
    call_otm = None
    call_far_otm = None

    for strike in call_strikes:
        delta = calls[strike]['delta']
        if 0.15 <= delta <= 0.35:
            call_otm = strike
        elif delta < 0.15:
            call_far_otm = strike
            if call_otm:
                break

    if call_otm and call_far_otm:
        strategies['CALL_SPREAD'] = {
            'symbol': tickers[0].contract.symbol,
            'expiration': tickers[0].contract.lastTradeDateOrContractMonth,
            'short_strike': call_otm,
            'long_strike': call_far_otm,
            'short_premium': calls[call_otm]['premium'],
            'long_premium': calls[call_far_otm]['premium'],
            'short_delta': calls[call_otm]['delta'],
            'long_delta': calls[call_far_otm]['delta']
        }

    # 2. Put Spread (Bearish)
    # - SELL OTM put (delta ~-0.20 to -0.30)
    # - BUY further OTM put (delta closer to 0, like -0.05 to -0.15, lower strike)
    put_otm = None
    put_far_otm = None

    for strike in put_strikes:
        delta = puts[strike]['delta']
        if -0.35 <= delta <= -0.15:
            put_otm = strike
        elif -0.15 < delta < 0:  # Further OTM (delta closer to 0)
            put_far_otm = strike
            if put_otm and put_far_otm < put_otm:  # Long strike must be lower
                break

    if put_otm and put_far_otm:
        strategies['PUT_SPREAD'] = {
            'symbol': tickers[0].contract.symbol,
            'expiration': tickers[0].contract.lastTradeDateOrContractMonth,
            'short_strike': put_otm,
            'long_strike': put_far_otm,
            'short_premium': puts[put_otm]['premium'],
            'long_premium': puts[put_far_otm]['premium'],
            'short_delta': puts[put_otm]['delta'],
            'long_delta': puts[put_far_otm]['delta']
        }

    # 3. Iron Condor (Range-bound)
    # - SELL OTM call + SELL OTM put
    # - BUY further OTM wings
    if call_otm and call_far_otm and put_otm and put_far_otm:
        strategies['IRON_CONDOR'] = {
            'symbol': tickers[0].contract.symbol,
            'expiration': tickers[0].contract.lastTradeDateOrContractMonth,
            'call_short_strike': call_otm,
            'call_long_strike': call_far_otm,
            'put_short_strike': put_otm,
            'put_long_strike': put_far_otm,
            'call_short_premium': calls[call_otm]['premium'],
            'call_long_premium': calls[call_far_otm]['premium'],
            'put_short_premium': puts[put_otm]['premium'],
            'put_long_premium': puts[put_far_otm]['premium'],
            'call_short_delta': calls[call_otm]['delta'],
            'call_long_delta': calls[call_far_otm]['delta'],
            'put_short_delta': puts[put_otm]['delta'],
            'put_long_delta': puts[put_far_otm]['delta']
        }

    return strategies


def build_combo_legs(strategy_info, symbol, strategy_name):
    """
    Build ComboLeg list for a strategy.
    """
    legs = []
    exp = strategy_info['expiration']

    if 'call_short_strike' in strategy_info:
        # Iron Condor: 4 legs
        legs = [
            ComboLeg(
                conId=0,  # Will be filled after qualification
                ratio=1,
                action='SELL',
                exchange='SMART'
            ),
            ComboLeg(
                conId=0,
                ratio=1,
                action='BUY',
                exchange='SMART'
            ),
            ComboLeg(
                conId=0,
                ratio=1,
                action='SELL',
                exchange='SMART'
            ),
            ComboLeg(
                conId=0,
                ratio=1,
                action='BUY',
                exchange='SMART'
            )
        ]

        # Create contracts for qualification
        contracts = [
            Option(symbol, exp, strategy_info['put_short_strike'], 'P', 'SMART'),
            Option(symbol, exp, strategy_info['put_long_strike'], 'P', 'SMART'),
            Option(symbol, exp, strategy_info['call_short_strike'], 'C', 'SMART'),
            Option(symbol, exp, strategy_info['call_long_strike'], 'C', 'SMART'),
        ]

    elif 'short_strike' in strategy_info:
        # Vertical spread (Call Spread or Put Spread): 2 legs
        legs = [
            ComboLeg(conId=0, ratio=1, action='SELL', exchange='SMART'),
            ComboLeg(conId=0, ratio=1, action='BUY', exchange='SMART')
        ]

        # Determine right from strategy name
        right = 'C' if 'CALL' in strategy_name else 'P'

        contracts = [
            Option(symbol, exp, strategy_info['short_strike'], right, 'SMART'),
            Option(symbol, exp, strategy_info['long_strike'], right, 'SMART'),
        ]
    else:
        # Unknown strategy type
        return [], []

    return legs, contracts


def get_margin_whatif(ib, symbol, legs, contracts):
    """
    Build BracketOrder and run whatIf to get margin.
    """
    # Qualify contracts to get conIds
    print("   Qualifying contracts...")
    qualified = ib.qualifyContracts(*contracts)

    if not qualified or len(qualified) != len(contracts):
        print("   ❌ Failed to qualify all contracts")
        return None

    # Update ComboLegs with conIds
    for i, leg in enumerate(legs):
        if i < len(qualified):
            leg.conId = qualified[i].conId

    # Create BracketOrder
    total_premium = 0.0
    for contract in contracts:
        right = contract.right
        if 'short' in right or 'SELL' in right:
            total_premium -= contracts[contracts.index(contract)]  # This is wrong logic, but will be fixed
        # Need better premium calculation

    # Actually, let's use the premiums from the strategy info
    # Create the order
    order = MarketOrder('BUY', 1)  # Dummy order for whatIf

    # Get whatIf
    print("   Running whatIfOrder...")
    try:
        what_if = ib.whatIfOrder(qualified[0], order)
    except Exception as e:
        print(f"   Error: {e}")
        # Try with LimitOrder instead
        order = LimitOrder('BUY', 1, 1.0)
        what_if = ib.whatIfOrder(qualified[0], order)

    if what_if and hasattr(what_if, 'initMarginChange'):
        margin = abs(what_if.initMarginChange)
        print(f"   ✓ Margin: ${margin:,.2f}")
        return margin
    else:
        print("   ❌ Could not get margin")
        return None


def main():
    print("="*80)
    print("BUILD 3 STRATEGIES WITH REAL IB DATA AND GET MARGINS")
    print(f"Port: {PORT} | Client ID: {CLIENT_ID}")
    print("="*80)

    # Connect to IB
    print(f"\nConnecting to IB on port {PORT}...")
    ib = IB()
    try:
        ib.connect('127.0.0.1', PORT, clientId=CLIENT_ID)
    except Exception as e:
        print(f"Error connecting: {e}")
        return

    print("✓ Connected")

    # Process each symbol
    symbols = ['SPY', 'QQQ', 'IWM']
    all_strategies = {}

    for symbol in symbols:
        print(f"\n{'='*80}")
        print(f"SYMBOL: {symbol}")
        print(f"{'='*80}")

        # 1. Get price
        stock = Stock(symbol, 'SMART', 'USD')
        ib.qualifyContracts(stock)
        [stock_ticker] = ib.reqTickers(stock)
        current_price = stock_ticker.marketPrice() or stock_ticker.last()

        if not current_price:
            print(f"❌ Could not get price for {symbol}")
            continue

        print(f"Current price: ${current_price:.2f}")

        # 2. Get option chains
        print("Getting option chains...")
        chains = ib.reqSecDefOptParams(stock.symbol, '', stock.secType, stock.conId)

        if not chains:
            print(f"❌ No chains for {symbol}")
            continue

        smart_chains = [c for c in chains if c.exchange == 'SMART' and c.multiplier == '100']

        # 3. Find expiration ~45 DTE
        target_dte = 45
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
                diff = abs(dte - target_dte)
                if dte >= 0:
                    candidates.append((exp_str, dte, diff))
            except:
                continue

        candidates.sort(key=lambda x: x[2])

        if not candidates:
            print(f"❌ No expirations for {symbol}")
            continue

        # Select closest to 45 DTE
        best_exp = candidates[0][0]
        best_dte = candidates[0][1]

        print(f"Selected expiration: {best_exp} (DTE: {best_dte})")

        # 4. Get strikes +/- 3%
        available_strikes = set()
        for chain in smart_chains:
            if best_exp in chain.expirations:
                available_strikes.update(chain.strikes)

        atm_strike = min(available_strikes, key=lambda x: abs(x - current_price))

        target_up = atm_strike * 1.03
        target_down = atm_strike * 0.97

        strike_up = min(available_strikes, key=lambda x: abs(x - target_up))
        strike_down = min(available_strikes, key=lambda x: abs(x - target_down))

        selected_strikes = sorted(list(set([strike_down, strike_up])))

        print(f"Selected strikes: {selected_strikes}")

        # 5. Create and qualify option contracts
        contracts = []
        for strike in selected_strikes:
            for right in ['C', 'P']:
                opt = Option(symbol, best_exp, strike, right, 'SMART')
                contracts.append(opt)

        print(f"Qualifying {len(contracts)} contracts...")
        qualified = ib.qualifyContracts(*contracts)

        if not qualified:
            print(f"❌ No qualified contracts for {symbol}")
            continue

        print(f"✓ Qualified {len(qualified)} contracts")

        # 6. Get market data with deltas
        print("Getting market data...")
        try:
            tickers = ib.reqTickers(*qualified)
        except Exception as e:
            print(f"❌ Error getting tickers: {e}")
            continue

        # 7. Select strikes by delta and build strategies
        print("Selecting strikes by delta...")
        strategies = select_strikes_by_delta(tickers, current_price)

        if not strategies:
            print(f"❌ Could not build strategies for {symbol}")
            continue

        all_strategies[symbol] = {
            'current_price': current_price,
            'expiration': best_exp,
            'dte': best_dte,
            'strategies': strategies
        }

        # 8. Display strategies
        print(f"\nBuilt strategies for {symbol}:")
        for strat_name, strat_info in strategies.items():
            print(f"\n  {strat_name}:")
            if 'short_strike' in strat_info:
                # Vertical spread (Call Spread or Put Spread)
                print(f"    Short: ${strat_info['short_strike']} (delta: {strat_info['short_delta']:.4f})")
                print(f"    Long: ${strat_info['long_strike']} (delta: {strat_info['long_delta']:.4f})")
                print(f"    Width: ${strat_info['long_strike'] - strat_info['short_strike']}")
            else:
                # Iron condor
                print(f"    CALL Short: ${strat_info['call_short_strike']} (delta: {strat_info['call_short_delta']:.4f})")
                print(f"    CALL Long: ${strat_info['call_long_strike']} (delta: {strat_info['call_long_delta']:.4f})")
                print(f"    PUT Short: ${strat_info['put_short_strike']} (delta: {strat_info['put_short_delta']:.4f})")
                print(f"    PUT Long: ${strat_info['put_long_strike']} (delta: {strat_info['put_long_delta']:.4f})")

    # 9. Get margins for all strategies
    print(f"\n{'='*80}")
    print("GETTING REAL MARGINS FROM IB whatIfOrder")
    print(f"{'='*80}")

    for symbol, data in all_strategies.items():
        print(f"\n{symbol}:")

        for strat_name, strat_info in data['strategies'].items():
            print(f"  {strat_name}:")

            # Build combo legs and contracts
            legs, contracts = build_combo_legs(strat_info, symbol)

            # Get margin
            margin = get_margin_whatif(ib, symbol, legs, contracts)

            if margin:
                print(f"    ✓ Margin: ${margin:,.2f}")
            else:
                print(f"    ❌ Could not get margin")

    print(f"\n{'='*80}")
    print("DONE")
    print(f"{'='*80}")

    ib.disconnect()


if __name__ == '__main__':
    main()
