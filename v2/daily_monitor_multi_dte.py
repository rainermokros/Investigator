#!/usr/bin/env python3
"""
Multi-DTE Position Monitor

Monitors ALL open paper trading positions grouped by DTE.
Shows how each DTE range is performing separately.

Usage:
    # Check all positions
    python3 v2/daily_monitor_multi_dte.py

    # Close a specific position
    python3 v2/daily_monitor_multi_dte.py --close

    # Summary with DTE comparison
    python3 v2/daily_monitor_multi_dte.py --summary
"""

import sys
import os
import json
from datetime import datetime
from collections import defaultdict

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from v2.price_fetcher import get_current_qqq_price


def load_positions():
    """Load all open positions."""
    positions_file = 'v2/paper_trades/current_positions.json'

    if not os.path.exists(positions_file):
        return {}

    with open(positions_file, 'r') as f:
        return json.load(f)


def group_positions_by_dte(positions):
    """Group positions by DTE value."""
    dte_groups = defaultdict(list)

    for trade_id, trade in positions.items():
        dte = trade.get('dte', 'Unknown')
        dte_groups[dte].append({
            'trade_id': trade_id,
            'trade': trade
        })

    return dict(dte_groups)


def check_all_positions():
    """Check all open positions grouped by DTE."""
    positions = load_positions()

    if not positions:
        print("\n✓ No open positions")
        return

    current_price = get_current_qqq_price()
    if current_price is None:
        current_price = 500.00

    print(f"\n{'='*70}")
    print("OPEN POSITIONS - GROUPED BY DTE")
    print(f"{'='*70}")
    print(f"\nCurrent QQQ Price: ${current_price:.2f}")
    print(f"Total Open Positions: {len(positions)}")

    # Group by DTE
    dte_groups = group_positions_by_dte(positions)

    # Sort by DTE
    for dte in sorted(dte_groups.keys(), key=lambda x: (int(x) if x.isdigit() else 999)):
        positions_in_dte = dte_groups[dte]

        print(f"\n{'─'*70}")
        print(f"DTE {dte} DAYS - {len(positions_in_dte)} position(s)")
        print(f"{'─'*70}")

        for pos_info in positions_in_dte:
            trade = pos_info['trade']
            trade_id = pos_info['trade_id']

            print(f"\n{trade_id}")
            print(f"   Action: {trade['action']} | Zone: {trade['zone']}")
            print(f"   Entry: {trade['entry_date']} | DTE: {trade['dte']}")

            entry_price = trade['current_price']
            price_change = current_price - entry_price
            price_change_pct = (price_change / entry_price) * 100

            print(f"   Entry Price: ${entry_price:.2f}")
            print(f"   Current Price: ${current_price:.2f}")
            print(f"   Change: ${price_change:+.2f} ({price_change_pct:+.1f}%)")

            # Show strike details
            if trade['action'] == 'SELL_PUT':
                strikes = trade['strikes']
                print(f"   Strike: ${strikes['strike_price']:.2f}")
                print(f"   Breakeven: ${strikes['breakeven']:.2f}")
                print(f"   Delta: {strikes['expected_delta']}")

                # Check status
                if current_price < strikes['breakeven']:
                    print(f"   ⚠️ WARNING: Price below breakeven!")
                elif current_price < strikes['strike_price']:
                    print(f"   ⚠️ CAUTION: Price below strike (ITM risk)")
                else:
                    print(f"   ✓ Price above strike (good for PUT seller)")

            elif trade['action'] == 'SELL_CALL':
                strikes = trade['strikes']
                print(f"   Strike: ${strikes['strike_price']:.2f}")
                print(f"   Breakeven: ${strikes['breakeven']:.2f}")
                print(f"   Delta: {strikes['expected_delta']}")

                # Check status
                if current_price > strikes['breakeven']:
                    print(f"   ⚠️ WARNING: Price above breakeven!")
                elif current_price > strikes['strike_price']:
                    print(f"   ⚠️ CAUTION: Price above strike (ITM risk)")
                else:
                    print(f"   ✓ Price below strike (good for CALL seller)")

            elif trade['action'] == 'IRON_CONDOR':
                strikes = trade['strikes']
                range_lower, range_upper = strikes['expected_range']

                print(f"   Range: ${range_lower:.2f} - ${range_upper:.2f}")

                # Check status
                if current_price < range_lower:
                    print(f"   ⚠️ WARNING: Price below range (PUT side ITM!)")
                elif current_price > range_upper:
                    print(f"   ⚠️ WARNING: Price above range (CALL side ITM!)")
                else:
                    center_dist = ((current_price - entry_price) / entry_price) * 100
                    print(f"   ✓ Price in range (center: {center_dist:+.1f}%)")

            # Calculate days held
            entry_date = datetime.strptime(trade['entry_date'], '%Y-%m-%d')
            days_held = (datetime.now() - entry_date).days
            print(f"   Days Held: {days_held}")

            # Recommendation
            days_remaining = trade['dte'] - days_held
            if days_remaining <= 3:
                print(f"   🔔 Expiration soon ({days_remaining} days left)")


def show_dte_comparison():
    """Show performance comparison by DTE."""
    # Load all trades (both open and closed)
    trades_file = 'v2/paper_trades/trades.json'

    if not os.path.exists(trades_file):
        print("\n✓ No trades found")
        return

    with open(trades_file, 'r') as f:
        all_trades = json.load(f)

    # Group by DTE
    dte_stats = {}

    for trade in all_trades:
        dte = trade.get('dte', 'Unknown')

        if dte not in dte_stats:
            dte_stats[dte] = {
                'total': 0,
                'open': 0,
                'closed': 0,
                'wins': 0,
                'losses': 0,
                'total_profit': 0.0
            }

        dte_stats[dte]['total'] += 1

        if trade['status'] == 'OPEN':
            dte_stats[dte]['open'] += 1
        else:
            dte_stats[dte]['closed'] += 1

            if trade['result'] == 'WIN':
                dte_stats[dte]['wins'] += 1
                dte_stats[dte]['total_profit'] += trade['profit_loss_pct']
            elif trade['result'] == 'LOSS':
                dte_stats[dte]['losses'] += 1
                dte_stats[dte]['total_profit'] += trade['profit_loss_pct']

    # Print comparison
    print(f"\n{'='*70}")
    print("DTE PERFORMANCE COMPARISON")
    print(f"{'='*70}")

    if not dte_stats:
        print("\nNo trade data yet")
        return

    print(f"\n{'DTE':<6} {'Total':<6} {'Open':<6} {'Closed':<6} {'Wins':<6} {'Losses':<6} {'Win Rate':<10} {'Avg Profit':<12}")
    print("─"*70)

    for dte in sorted(dte_stats.keys(), key=lambda x: (int(x) if x.isdigit() else 999)):
        stats = dte_stats[dte]

        if stats['closed'] > 0:
            win_rate = (stats['wins'] / stats['closed']) * 100
            avg_profit = stats['total_profit'] / stats['closed']
            print(f"{dte:<6} {stats['total']:<6} {stats['open']:<6} {stats['closed']:<6} {stats['wins']:<6} {stats['losses']:<6} {win_rate:<9.1f}% {avg_profit:<+11.2f}%")
        else:
            print(f"{dte:<6} {stats['total']:<6} {stats['open']:<6} {stats['closed']:<6} {'-':<6} {'-':<6} {'-':<10} {'-':<12}")

    print(f"\n{'='*70}")


def close_position_interactive():
    """Interactively close a specific position."""
    from v2.paper_trader import PaperTrader

    trader = PaperTrader()
    positions = load_positions()

    if not positions:
        print("\n✓ No open positions to close")
        return

    current_price = get_current_qqq_price()
    if current_price is None:
        current_price = 500.00

    print(f"\n{'='*70}")
    print("CLOSE POSITION - SELECT BY DTE")
    print(f"{'='*70}")
    print(f"\nCurrent QQQ Price: ${current_price:.2f}")

    # Group by DTE
    dte_groups = group_positions_by_dte(positions)

    # Show all positions numbered
    position_list = []
    counter = 1

    for dte in sorted(dte_groups.keys(), key=lambda x: (int(x) if x.isdigit() else 999)):
        positions_in_dte = dte_groups[dte]

        print(f"\nDTE {dte}:")

        for pos_info in positions_in_dte:
            trade = pos_info['trade']
            trade_id = pos_info['trade_id']

            entry_price = trade['current_price']
            price_change_pct = ((current_price - entry_price) / entry_price) * 100

            print(f"  {counter}. {trade_id}")
            print(f"     {trade['action']} | Entry: ${entry_price:.2f} | Change: {price_change_pct:+.1f}%")

            position_list.append((trade_id, trade))
            counter += 1

    # Ask which to close
    print(f"\nWhich position to close? (1-{len(position_list)})")
    choice = input("> ").strip()

    try:
        idx = int(choice) - 1
        if 0 <= idx < len(position_list):
            trade_id, trade = position_list[idx]
            close_single_position(trader, trade_id, trade, current_price)
        else:
            print("Invalid selection")
    except ValueError:
        print("Invalid input")


def close_single_position(trader, trade_id, trade, current_price):
    """Close a single position and estimate result."""
    print(f"\n{'─'*70}")
    print(f"Closing: {trade_id}")
    print(f"   DTE: {trade['dte']}")
    print(f"   Action: {trade['action']}")
    print(f"   Entry Price: ${trade['current_price']:.2f}")
    print(f"   Current Price: ${current_price:.2f}")

    entry_price = trade['current_price']
    price_change_pct = ((current_price - entry_price) / entry_price) * 100

    # Estimate result based on action and price movement
    if trade['action'] == 'SELL_PUT':
        if current_price >= trade['strikes']['strike_price']:
            result = 'WIN'
            profit_pct = 80.0
        else:
            otm_pct = (trade['strikes']['strike_price'] - current_price) / trade['strikes']['strike_price']
            if otm_pct < 0.01:
                profit_pct = 50.0
                result = 'WIN'
            elif otm_pct < 0.02:
                profit_pct = -20.0
            else:
                profit_pct = -100.0
                result = 'LOSS'

    elif trade['action'] == 'SELL_CALL':
        if current_price <= trade['strikes']['strike_price']:
            result = 'WIN'
            profit_pct = 80.0
        else:
            otm_pct = (current_price - trade['strikes']['strike_price']) / trade['strikes']['strike_price']
            if otm_pct < 0.01:
                profit_pct = 50.0
                result = 'WIN'
            elif otm_pct < 0.02:
                profit_pct = -20.0
            else:
                profit_pct = -100.0
                result = 'LOSS'

    elif trade['action'] == 'IRON_CONDOR':
        range_lower, range_upper = trade['strikes']['expected_range']
        if range_lower <= current_price <= range_upper:
            result = 'WIN'
            profit_pct = 70.0
        else:
            result = 'LOSS'
            profit_pct = -100.0

    print(f"\nEstimated Result: {result}")
    print(f"Estimated P/L: {profit_pct:+.1f}%")

    # Allow adjustment
    print(f"\nAccept estimated result? (Y/N): ")
    accept = input("> ").strip().upper()

    if accept == 'Y':
        trader.close_position(
            trade_id=trade_id,
            exit_price=current_price,
            result=result,
            profit_loss_pct=profit_pct,
            notes=f"DTE {trade['dte']} | Price change: {price_change_pct:+.1f}%"
        )
        print(f"\n✓ Closed {trade_id}")

        # Show updated DTE comparison
        show_dte_comparison()
    else:
        print("Skipped")


def show_summary():
    """Show overall summary with DTE comparison."""
    from v2.paper_trader import PaperTrader

    trader = PaperTrader()

    # Show standard status
    trader.print_status()

    # Show DTE comparison
    show_dte_comparison()


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description='Multi-DTE Position Monitor')
    parser.add_argument('--close', action='store_true',
                       help='Close a position interactively')
    parser.add_argument('--summary', action='store_true',
                       help='Show summary with DTE comparison')

    args = parser.parse_args()

    if args.summary:
        show_summary()
    elif args.close:
        close_position_interactive()
    else:
        check_all_positions()
        show_dte_comparison()


if __name__ == '__main__':
    main()
