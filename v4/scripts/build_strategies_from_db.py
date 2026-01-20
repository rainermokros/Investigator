#!/usr/bin/env python3
"""
Strategy builder using database option snapshots.
Reads latest option data and builds optimized strategies:
- Iron Condor
- Call Spread (Bullish)
- Put Spread (Bearish)

Optimizes for:
1. Delta requirements
2. Max return on risk
3. Appropriate risk/reward ratios
"""

import sqlite3
import sys
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Tuple

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Configuration
DB_PATH = '/home/bigballs/project/bot/db/sentiment_data.db'

# Strategy delta requirements
DELTA_RANGES = {
    'iron_condor': {
        'call_short': (0.20, 0.30),    # OTM call
        'call_long': (0.10, 0.20),      # Further OTM call
        'put_short': (-0.30, -0.20),    # OTM put
        'put_long': (-0.20, -0.10),     # Further OTM put
    },
    'call_spread': {
        'short': (0.20, 0.30),          # OTM call
        'long': (0.10, 0.20),           # Further OTM call
    },
    'put_spread': {
        'short': (-0.30, -0.20),        # OTM put
        'long': (-0.20, -0.10),         # Further OTM put
    }
}


def get_latest_options() -> Dict[str, List[Dict]]:
    """Get latest option snapshots from database grouped by symbol."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Get latest snapshot date
    cursor.execute("SELECT MAX(snapshot_date) FROM option_snapshots")
    row = cursor.fetchone()
    if not row or not row[0]:
        print("❌ No option data in database")
        return {}

    latest_date = row[0]
    print(f"Latest snapshot: {latest_date}")

    # Get all options for latest date
    cursor.execute("""
        SELECT symbol, expiration_date, dte, strike, right,
               bid, ask, mid, delta, gamma, theta, vega
        FROM option_snapshots
        WHERE snapshot_date = ?
        ORDER BY symbol, strike, right
    """, (latest_date,))

    rows = cursor.fetchall()
    conn.close()

    if not rows:
        print("❌ No options found for latest snapshot")
        return {}

    # Group by symbol
    options_by_symbol = {}

    for row in rows:
        symbol, exp, dte, strike, right, bid, ask, mid, delta, gamma, theta, vega = row

        if symbol not in options_by_symbol:
            options_by_symbol[symbol] = []

        options_by_symbol[symbol].append({
            'expiration': exp,
            'dte': dte,
            'strike': strike,
            'right': right,
            'bid': bid,
            'ask': ask,
            'mid': mid,
            'delta': delta,
            'gamma': gamma,
            'theta': theta,
            'vega': vega
        })

    return options_by_symbol


def find_best_delta_match(
    options: List[Dict],
    right: str,
    delta_min: float,
    delta_max: float
) -> Dict:
    """Find option with delta closest to target range."""
    candidates = []

    for opt in options:
        if opt['right'] != right:
            continue
        if opt['delta'] is None:
            continue

        delta = opt['delta']
        if delta_min <= delta <= delta_max:
            candidates.append(opt)

    if not candidates:
        return None

    # Return option with delta closest to middle of range
    target_delta = (delta_min + delta_max) / 2
    candidates.sort(key=lambda x: abs(x['delta'] - target_delta))

    return candidates[0]


def calculate_spread_metrics(short_leg: Dict, long_leg: Dict) -> Dict:
    """Calculate spread metrics."""
    width = abs(long_leg['strike'] - short_leg['strike'])
    credit = short_leg['mid'] - long_leg['mid']
    max_profit = credit * 100  # Per contract
    max_loss = (width - credit) * 100
    return_on_risk = (max_profit / max_loss * 100) if max_loss > 0 else 0

    return {
        'width': width,
        'credit': credit,
        'max_profit': max_profit,
        'max_loss': max_loss,
        'return_on_risk': return_on_risk
    }


def build_call_spread(options: List[Dict]) -> Dict:
    """Build call spread (bullish)."""
    ranges = DELTA_RANGES['call_spread']

    short_call = find_best_delta_match(options, 'CALL', ranges['short'][0], ranges['short'][1])
    long_call = find_best_delta_match(options, 'CALL', ranges['long'][0], ranges['long'][1])

    if not short_call or not long_call:
        return None

    if short_call['strike'] >= long_call['strike']:
        return None

    metrics = calculate_spread_metrics(short_call, long_call)

    return {
        'strategy_type': 'CALL_SPREAD',
        'short_strike': short_call['strike'],
        'long_strike': long_call['strike'],
        'short_delta': short_call['delta'],
        'long_delta': long_call['delta'],
        'short_premium': short_call['mid'],
        'long_premium': long_call['mid'],
        'expiration': short_call['expiration'],
        'dte': short_call['dte'],
        **metrics
    }


def build_put_spread(options: List[Dict]) -> Dict:
    """Build put spread (bearish)."""
    ranges = DELTA_RANGES['put_spread']

    short_put = find_best_delta_match(options, 'PUT', ranges['short'][0], ranges['short'][1])
    long_put = find_best_delta_match(options, 'PUT', ranges['long'][0], ranges['long'][1])

    if not short_put or not long_put:
        return None

    if short_put['strike'] <= long_put['strike']:
        return None

    metrics = calculate_spread_metrics(short_put, long_put)

    return {
        'strategy_type': 'PUT_SPREAD',
        'short_strike': short_put['strike'],
        'long_strike': long_put['strike'],
        'short_delta': short_put['delta'],
        'long_delta': long_put['delta'],
        'short_premium': short_put['mid'],
        'long_premium': long_put['mid'],
        'expiration': short_put['expiration'],
        'dte': short_put['dte'],
        **metrics
    }


def build_iron_condor(options: List[Dict]) -> Dict:
    """Build iron condor (range-bound)."""
    ranges = DELTA_RANGES['iron_condor']

    call_short = find_best_delta_match(options, 'CALL', ranges['call_short'][0], ranges['call_short'][1])
    call_long = find_best_delta_match(options, 'CALL', ranges['call_long'][0], ranges['call_long'][1])
    put_short = find_best_delta_match(options, 'PUT', ranges['put_short'][0], ranges['put_short'][1])
    put_long = find_best_delta_match(options, 'PUT', ranges['put_long'][0], ranges['put_long'][1])

    if not all([call_short, call_long, put_short, put_long]):
        return None

    if call_short['strike'] >= call_long['strike']:
        return None

    if put_short['strike'] <= put_long['strike']:
        return None

    # Calculate iron condor metrics
    total_credit = (call_short['mid'] + put_short['mid'] -
                    call_long['mid'] - put_long['mid'])

    call_width = call_long['strike'] - call_short['strike']
    put_width = put_short['strike'] - put_long['strike']
    max_loss = max(call_width, put_width) - total_credit

    max_profit = total_credit * 100
    max_loss = max_loss * 100
    return_on_risk = (max_profit / max_loss * 100) if max_loss > 0 else 0

    return {
        'strategy_type': 'IRON_CONDOR',
        'call_short_strike': call_short['strike'],
        'call_long_strike': call_long['strike'],
        'put_short_strike': put_short['strike'],
        'put_long_strike': put_long['strike'],
        'call_short_delta': call_short['delta'],
        'call_long_delta': call_long['delta'],
        'put_short_delta': put_short['delta'],
        'put_long_delta': put_long['delta'],
        'call_short_premium': call_short['mid'],
        'call_long_premium': call_long['mid'],
        'put_short_premium': put_short['mid'],
        'put_long_premium': put_long['mid'],
        'expiration': call_short['expiration'],
        'dte': call_short['dte'],
        'total_credit': total_credit,
        'max_profit': max_profit,
        'max_loss': max_loss,
        'return_on_risk': return_on_risk
    }


def build_all_strategies_for_symbol(symbol: str, options: List[Dict]) -> List[Dict]:
    """Build all possible strategies for a symbol."""
    print(f"\n{'='*80}")
    print(f"Building strategies for {symbol}")
    print(f"{'='*80}")

    strategies = []

    # Build Call Spread
    call_spread = build_call_spread(options)
    if call_spread:
        strategies.append(call_spread)
        print(f"\n✓ CALL_SPREAD:")
        print(f"  Short: ${call_spread['short_strike']} (delta: {call_spread['short_delta']:.4f})")
        print(f"  Long: ${call_spread['long_strike']} (delta: {call_spread['long_delta']:.4f})")
        print(f"  Credit: ${call_spread['credit']:.2f} | Max Profit: ${call_spread['max_profit']:.2f}")
        print(f"  Max Loss: ${call_spread['max_loss']:.2f} | Return on Risk: {call_spread['return_on_risk']:.1f}%")

    # Build Put Spread
    put_spread = build_put_spread(options)
    if put_spread:
        strategies.append(put_spread)
        print(f"\n✓ PUT_SPREAD:")
        print(f"  Short: ${put_spread['short_strike']} (delta: {put_spread['short_delta']:.4f})")
        print(f"  Long: ${put_spread['long_strike']} (delta: {put_spread['long_delta']:.4f})")
        print(f"  Credit: ${put_spread['credit']:.2f} | Max Profit: ${put_spread['max_profit']:.2f}")
        print(f"  Max Loss: ${put_spread['max_loss']:.2f} | Return on Risk: {put_spread['return_on_risk']:.1f}%")

    # Build Iron Condor
    iron_condor = build_iron_condor(options)
    if iron_condor:
        strategies.append(iron_condor)
        print(f"\n✓ IRON_CONDOR:")
        print(f"  CALL Short: ${iron_condor['call_short_strike']} (delta: {iron_condor['call_short_delta']:.4f})")
        print(f"  CALL Long: ${iron_condor['call_long_strike']} (delta: {iron_condor['call_long_delta']:.4f})")
        print(f"  PUT Short: ${iron_condor['put_short_strike']} (delta: {iron_condor['put_short_delta']:.4f})")
        print(f"  PUT Long: ${iron_condor['put_long_strike']} (delta: {iron_condor['put_long_delta']:.4f})")
        print(f"  Credit: ${iron_condor['total_credit']:.2f} | Max Profit: ${iron_condor['max_profit']:.2f}")
        print(f"  Max Loss: ${iron_condor['max_loss']:.2f} | Return on Risk: {iron_condor['return_on_risk']:.1f}%")

    return strategies


def main():
    print("="*80)
    print("STRATEGY BUILDER FROM DATABASE")
    print(f"DB: {DB_PATH}")
    print("="*80)

    # Get latest options
    options_by_symbol = get_latest_options()

    if not options_by_symbol:
        print("\n❌ No option data available")
        print("Run 'fetch_daily_option_snapshots.py' first")
        return 1

    print(f"\nFound data for {len(options_by_symbol)} symbols: {list(options_by_symbol.keys())}")

    # Build strategies for each symbol
    all_strategies = {}

    for symbol, options in options_by_symbol.items():
        strategies = build_all_strategies_for_symbol(symbol, options)
        if strategies:
            all_strategies[symbol] = strategies

    # Summary
    print(f"\n{'='*80}")
    print("SUMMARY")
    print(f"{'='*80}")

    for symbol, strategies in all_strategies.items():
        print(f"\n{symbol}: {len(strategies)} strategies")

        # Sort by return on risk
        sorted_strategies = sorted(strategies, key=lambda x: x['return_on_risk'], reverse=True)

        for i, strat in enumerate(sorted_strategies):
            print(f"  {i+1}. {strat['strategy_type']:15} - RoR: {strat['return_on_risk']:5.1f}%")

    print(f"\n{'='*80}")
    print("DONE")
    print(f"{'='*80}")

    return 0


if __name__ == '__main__':
    sys.exit(main())
