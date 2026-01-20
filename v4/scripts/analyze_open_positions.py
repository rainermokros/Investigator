#!/usr/bin/env python3
"""
Daily Post-Trade Analysis - Open Positions Monitor (Database Only)

Shows all OPEN strategies with UPL, Greeks, Take Profit, and Stop Loss levels.

This script uses CACHED data from the database (no live IB connection required).
It's designed to run after market hours when live data is unavailable.

Data source:
- option_legs table: current_premium, delta, gamma, theta, vega (updated by caretaker)
- strategy_executions table: entry_premium, margin_used

Calculates:
- UPL (Unrealized Profit/Loss) in dollars and percent
- Net Greeks (delta, gamma, theta, vega) for the entire position
- Take Profit level (80% of max profit)
- Stop Loss level (200% of premium received)

Only works with multi-leg strategies (Iron Condor, Call Spread, Put Spread).

Usage:
    python3 v4/scripts/analyze_open_positions.py
    python3 v4/scripts/analyze_open_positions.py --symbol SPY
    python3 v4/scripts/analyze_open_positions.py --verbose
"""

import sys
import argparse
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.utils.db import get_connection, DB_PATH
from v4.data.strategy_logger import StrategyLogger

try:
    from tabulate import tabulate
    TABULATE_AVAILABLE = True
except ImportError:
    TABULATE_AVAILABLE = False


# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class PositionData:
    """Position data from database."""
    strategy_id: int
    symbol: str
    strategy_type: str
    entry_date: str
    total_premium_entry: float
    margin_used: Optional[float]

    # Cached data from database (last update by caretaker)
    current_premium_net: float
    upl: float
    upl_percent: float

    # Greeks (aggregated for entire position)
    net_delta: float
    net_gamma: float
    net_theta: float
    net_vega: float
    iv_avg: float

    # DTE
    dte_current: int

    # Legs data
    legs: List[Dict[str, Any]]

    # Last update timestamp
    last_update: Optional[str] = None


# =============================================================================
# Database Functions
# =============================================================================

def get_open_positions_with_legs() -> List[Dict[str, Any]]:
    """
    Get all open strategies with their legs from database.

    Returns:
        List of strategy dictionaries with legs
    """
    conn = get_connection(DB_PATH)
    cursor = conn.cursor()

    # Get all open strategies
    cursor.execute('''
        SELECT
            id, execution_date, symbol, ml_probability, strategy_type,
            oca_group, total_premium, margin_used, status, created_at
        FROM strategy_executions
        WHERE status = 'OPEN'
        ORDER BY execution_date DESC
    ''')

    rows = cursor.fetchall()

    columns = [
        'id', 'execution_date', 'symbol', 'ml_probability', 'strategy_type',
        'oca_group', 'total_premium', 'margin_used', 'status', 'created_at'
    ]

    strategies = []
    for row in rows:
        strategy = dict(zip(columns, row))

        # Get legs for this strategy
        cursor.execute('''
            SELECT
                id, leg_number, action, right, strike, expiration,
                dte_entry, entry_price, premium, current_premium,
                quantity, delta, gamma, theta, vega, status,
                created_at, updated_at
            FROM option_legs
            WHERE strategy_execution_id = ?
            ORDER BY leg_number
        ''', (strategy['id'],))

        leg_rows = cursor.fetchall()
        leg_columns = [
            'id', 'leg_number', 'action', 'right', 'strike', 'expiration',
            'dte_entry', 'entry_price', 'premium', 'current_premium',
            'quantity', 'delta', 'gamma', 'theta', 'vega', 'status',
            'created_at', 'updated_at'
        ]

        legs = [dict(zip(leg_columns, leg_row)) for leg_row in leg_rows]
        strategy['legs'] = legs

        strategies.append(strategy)

    conn.close()
    return strategies


def calculate_position_from_db(strategy: Dict[str, Any]) -> Optional[PositionData]:
    """
    Calculate position data from database cached values.

    Args:
        strategy: Strategy dict with legs from database

    Returns:
        PositionData or None if no valid legs
    """
    legs = strategy.get('legs', [])

    if not legs:
        return None

    strategy_id = strategy['id']
    symbol = strategy['symbol']
    strategy_type = strategy['strategy_type']
    entry_date = strategy.get('execution_date', '')
    entry_premium = strategy.get('total_premium', 0.0)
    margin_used = strategy.get('margin_used')

    # Calculate net current premium and Greeks from legs
    current_premium_net = 0.0
    net_delta = 0.0
    net_gamma = 0.0
    net_theta = 0.0
    net_vega = 0.0
    iv_values = []
    last_update = None

    for leg in legs:
        action = leg['action']
        quantity = leg.get('quantity', 1)

        # Use cached current_premium (updated by caretaker)
        current_premium = leg.get('current_premium', leg.get('premium', leg.get('entry_price', 0.0)))

        # Greeks from database
        delta = leg.get('delta', 0.0)
        gamma = leg.get('gamma', 0.0)
        theta = leg.get('theta', 0.0)
        vega = leg.get('vega', 0.0)

        # Track last update time
        leg_updated = leg.get('updated_at')
        if leg_updated:
            if last_update is None or leg_updated > last_update:
                last_update = leg_updated

        # Calculate contribution to net totals
        # SELL legs: we received premium, Greeks are positive (we benefit)
        # BUY legs: we paid premium, Greeks are negative (we lose)
        if action == 'SELL':
            current_premium_net -= current_premium * quantity
            net_delta += delta * quantity
            net_gamma += gamma * quantity
            net_theta += theta * quantity
            net_vega += vega * quantity
        else:  # BUY
            current_premium_net += current_premium * quantity
            net_delta -= delta * quantity
            net_gamma -= gamma * quantity
            net_theta -= theta * quantity
            net_vega -= vega * quantity

        # IV values (we'll average later)
        # Note: IV is per-leg, so we need to track it differently
        # For now, skip IV averaging or use a simple approach

    # Calculate UPL
    # For credit spreads: entry_premium is negative (we received money)
    # current_premium_net is also negative (cost to close)
    # UPL = entry_premium - current_premium_net
    upl = entry_premium - current_premium_net
    upl_percent = (upl / abs(entry_premium)) * 100 if entry_premium != 0 else 0.0

    # Calculate DTE from first leg's expiration
    if legs:
        first_leg_exp = legs[0]['expiration']
        try:
            exp_date = datetime.strptime(first_leg_exp, '%Y-%m-%d').date()
            dte_current = (exp_date - datetime.now().date()).days
        except:
            dte_current = legs[0].get('dte_entry', 0)
    else:
        dte_current = 0

    # Average IV (placeholder - not tracking per-leg IV in DB)
    iv_avg = 0.0

    return PositionData(
        strategy_id=strategy_id,
        symbol=symbol,
        strategy_type=strategy_type,
        entry_date=entry_date,
        total_premium_entry=entry_premium,
        margin_used=margin_used,
        current_premium_net=current_premium_net,
        upl=upl,
        upl_percent=upl_percent,
        net_delta=net_delta,
        net_gamma=net_gamma,
        net_theta=net_theta,
        net_vega=net_vega,
        iv_avg=iv_avg,
        dte_current=dte_current,
        legs=legs,
        last_update=last_update
    )


def calculate_tp_sl_levels(entry_premium: float, position: PositionData) -> Dict[str, float]:
    """
    Calculate Take Profit and Stop Loss levels.

    Args:
        entry_premium: Premium received at entry (negative for credit spreads)
        position: Position data

    Returns:
        Dict with TP/SL levels
    """
    max_profit = abs(entry_premium)  # Max profit = premium received
    max_loss = position.margin_used if position.margin_used else abs(entry_premium) * 2

    # Take Profit: 80% of max profit
    tp_target = max_profit * 0.80
    tp_price = entry_premium + tp_target  # Less negative

    # Stop Loss: 200% of premium (or real margin)
    sl_target = -max_loss  # Maximum loss we're willing to take
    sl_price = entry_premium - sl_target  # More negative

    # Current levels
    current_upl = position.upl
    current_upl_pct = position.upl_percent

    return {
        'max_profit': max_profit,
        'tp_target_dollars': tp_target,
        'tp_price': tp_price,
        'tp_current_pct': (current_upl / tp_target) * 100 if tp_target > 0 else 0,
        'max_loss': max_loss,
        'sl_target_dollars': sl_target,
        'sl_price': sl_price,
        'sl_current_pct': (current_upl / sl_target) * 100 if sl_target < 0 else 0,
        'upl': current_upl,
        'upl_pct': current_upl_pct,
    }


def print_position_summary(position: PositionData, tp_sl: Dict[str, float], verbose: bool = False):
    """
    Print position summary with TP/SL levels using nice tables.

    Args:
        position: Position data
        tp_sl: Take profit / stop loss levels
        verbose: Show detailed leg breakdown
    """
    symbol = position.symbol
    strategy_type = position.strategy_type
    entry_date = position.entry_date
    dte = position.dte_current

    # UPL formatting
    upl = tp_sl['upl']
    upl_pct = tp_sl['upl_pct']
    upl_str = f"+${upl:.2f} ({upl_pct:+.1f}%)" if upl >= 0 else f"-${abs(upl):.2f} ({upl_pct:+.1f}%)"

    # Data freshness warning
    freshness_note = ""
    if position.last_update:
        try:
            update_time = datetime.strptime(position.last_update, '%Y-%m-%d %H:%M:%S')
            hours_ago = (datetime.now() - update_time).total_seconds() / 3600
            if hours_ago > 24:
                freshness_note = f" ⚠️ Data {hours_ago:.0f}h old"
            else:
                freshness_note = f" ({hours_ago:.0f}h ago)"
        except:
            pass

    print(f"\n{'='*80}")
    print(f"  {symbol} {strategy_type}  |  DTE: {dte}  |  Entry: {entry_date}{freshness_note}")
    print(f"{'='*80}")

    # Premium info table
    premium_data = [
        ["Entry Premium", f"${position.total_premium_entry:.2f}", "Credit received"],
        ["Current Price", f"${position.current_premium_net:.2f}", "Cost to close"],
        ["UPL", upl_str, "Unrealized P&L"],
    ]
    if TABULATE_AVAILABLE:
        print(f"\n  📊 PREMIUM:")
        print(tabulate(premium_data, headers=["Metric", "Value", "Notes"],
                     tablefmt="grid", stralign="left", numalign="right"))
    else:
        print(f"\n  📊 PREMIUM:")
        for row in premium_data:
            print(f"     {row[0]:<15} {row[1]:>12}  {row[2]}")

    # TP/SL info table
    tp_progress = min(tp_sl['tp_current_pct'], 100)
    tp_hit = "✅ YES" if tp_sl['tp_current_pct'] >= 100 else "No"

    tp_sl_data = [
        ["Take Profit (80%)", f"${tp_sl['tp_target_dollars']:.2f}", f"{tp_progress:.0f}%", tp_hit],
        ["Stop Loss (200%)", f"-${abs(tp_sl['sl_target_dollars']):.2f}",
         f"${upl:.2f} / ${tp_sl['max_loss']:.2f}", "Active"],
        ["Max Profit", f"${tp_sl['max_profit']:.2f}", "-", "-"],
        ["Max Loss", f"-${tp_sl['max_loss']:.2f}", "-", "-"],
    ]

    if TABULATE_AVAILABLE:
        print(f"\n  🎯 TARGETS:")
        print(tabulate(tp_sl_data, headers=["Level", "Target", "Progress", "Hit?"],
                     tablefmt="grid", stralign="left", numalign="right"))
    else:
        print(f"\n  🎯 TARGETS:")
        for row in tp_sl_data:
            print(f"     {row[0]:<20} {row[1]:>12}  {row[2]:>10}  {row[3]}")

    # Greeks table
    greeks_data = [
        ["Delta", f"{position.net_delta:+.3f}", "Price exposure"],
        ["Gamma", f"{position.net_gamma:+.3f}", "Delta rate of change"],
        ["Theta", f"${position.net_theta:+.2f}", "Time decay/day"],
        ["Vega", f"${position.net_vega:+.2f}", "IV sensitivity"],
        ["IV Avg", f"{position.iv_avg:.2%}", "Implied volatility"],
    ]

    if TABULATE_AVAILABLE:
        print(f"\n  📉 GREEKS:")
        print(tabulate(greeks_data, headers=["Greek", "Value", "Description"],
                     tablefmt="grid", stralign="left", numalign="right"))
    else:
        print(f"\n  📉 GREEKS:")
        for row in greeks_data:
            print(f"     {row[0]:<10} {row[1]:>12}  {row[2]}")

    # Detailed leg breakdown
    if verbose and position.legs:
        legs_data = []
        for leg in position.legs:
            legs_data.append([
                leg['leg_number'],
                leg['action'],
                leg['right'],
                f"${leg['strike']:.0f}",
                f"${leg.get('entry_price', 0):.2f}",
                f"${leg.get('current_premium', 0):.2f}",
                f"{leg.get('delta', 0):+.3f}"
            ])

        if TABULATE_AVAILABLE:
            print(f"\n  📋 LEGS:")
            print(tabulate(legs_data, headers=["Leg", "Action", "Right", "Strike", "Entry", "Current", "Delta"],
                         tablefmt="grid", stralign="left", numalign="right"))
        else:
            print(f"\n  📋 LEGS:")
            print(f"     {'Leg':<4} {'Action':<6} {'Right':<4} {'Strike':>6} {'Entry':>6} {'Current':>6} {'Delta':>6}")
            print(f"     {'-'*4} {'-'*6} {'-'*4} {'-'*6} {'-'*6} {'-'*6} {'-'*6}")
            for leg in position.legs:
                print(f"     {leg['leg_number']:<4} {leg['action']:<6} {leg['right']:<4} ${leg['strike']:<5.0f} "
                      f"${leg.get('entry_price', 0):<5.2f} ${leg.get('current_premium', 0):<5.2f} {leg.get('delta', 0):+.3f}")


def analyze_positions(symbol: Optional[str] = None, verbose: bool = False):
    """
    Analyze all open positions from database.

    Args:
        symbol: Optional symbol filter
        verbose: Show detailed leg breakdown
    """
    print("="*80)
    print("  DAILY POST-TRADE ANALYSIS - OPEN POSITIONS (DATABASE ONLY)")
    print("="*80)
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*80)

    # Get open strategies from database
    print("\n📂 Fetching open strategies from database...")
    strategies = get_open_positions_with_legs()

    # Filter by symbol if specified
    if symbol:
        strategies = [s for s in strategies if s['symbol'] == symbol]
        print(f"   Filtering by symbol: {symbol}")

    if not strategies:
        print("\n✓ No open strategies found.")
        return

    print(f"   Found {len(strategies)} open strategies")

    # Calculate position data from database
    print(f"\n📊 Calculating position data from cached values...")
    positions_data = []

    for strategy in strategies:
        position = calculate_position_from_db(strategy)
        if position:
            positions_data.append(position)

    if not positions_data:
        print("\n✓ No valid position data available.")
        return

    print(f"✓ Analyzed {len(positions_data)} positions")

    # Calculate portfolio totals
    total_upl = sum(p.upl for p in positions_data)
    total_theta = sum(p.net_theta for p in positions_data)
    total_delta = sum(p.net_delta for p in positions_data)

    # Print each position
    for position in positions_data:
        tp_sl = calculate_tp_sl_levels(position.total_premium_entry, position)
        print_position_summary(position, tp_sl, verbose=verbose)

    # Print portfolio summary
    print(f"\n{'='*80}")
    print("  PORTFOLIO SUMMARY")
    print(f"{'='*80}")

    portfolio_data = [
        ["Total Positions", len(positions_data), "Active strategies"],
        ["Total UPL", f"${total_upl:+.2f}", "Unrealized P&L"],
        ["Net Delta", f"{total_delta:+.3f}", "Portfolio price exposure"],
        ["Net Theta", f"${total_theta:+.2f}", "Time decay per day"],
    ]

    if TABULATE_AVAILABLE:
        print(tabulate(portfolio_data, headers=["Metric", "Value", "Notes"],
                     tablefmt="grid", stralign="left", numalign="right"))
    else:
        for row in portfolio_data:
            print(f"  {row[0]:<20} {row[1]:>15}  {row[2]}")

    print(f"{'='*80}\n")


# =============================================================================
# Main
# =============================================================================

def main():
    """Main execution."""
    parser = argparse.ArgumentParser(
        description='Analyze open positions using cached database data (no IB connection required)'
    )
    parser.add_argument(
        '--symbol',
        type=str,
        help='Filter by symbol (SPY, QQQ, IWM)'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Show detailed leg breakdown'
    )

    args = parser.parse_args()

    analyze_positions(symbol=args.symbol, verbose=args.verbose)


if __name__ == "__main__":
    main()
