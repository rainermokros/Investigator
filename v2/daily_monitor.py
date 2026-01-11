#!/usr/bin/env python3
"""
Daily Position Monitor

Monitors open paper trading positions and helps close them on Friday.

Usage:
    # Tuesday-Thursday: Check positions
    python3 v2/daily_monitor.py

    # Friday: Close positions
    python3 v2/daily_monitor.py --close

    # View all positions with details
    python3 v2/daily_monitor.py --verbose
"""

import sys
import os
from datetime import datetime, timedelta
import argparse

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from v2.paper_trader import PaperTrader
from v2.price_fetcher import get_current_qqq_price


def check_positions():
    """Check current open positions."""
    trader = PaperTrader()
    positions = trader.load_positions()

    if not positions:
        print("\n✓ No open positions")
        return

    current_price = get_current_qqq_price()
    if current_price is None:
        current_price = 500.00  # Fallback

    print(f"\n{'='*70}")
    print("OPEN POSITIONS")
    print(f"{'='*70}")
    print(f"\nCurrent QQQ Price: ${current_price:.2f}")
    print(f"Number of Open Positions: {len(positions)}")

    for trade_id, trade in positions.items():
        print(f"\n{'─'*70}")
        print(f"Trade ID: {trade_id}")
        print(f"Action: {trade['action']} | Zone: {trade['zone']}")
        print(f"Entry Date: {trade['entry_date']} | DTE: {trade['dte']}")

        entry_price = trade['current_price']
        price_change = current_price - entry_price
        price_change_pct = (price_change / entry_price) * 100

        print(f"Entry Price: ${entry_price:.2f}")
        print(f"Current Price: ${current_price:.2f}")
        print(f"Change: ${price_change:+.2f} ({price_change_pct:+.1f}%)")

        if trade['action'] == 'SELL_PUT':
            strikes = trade['strikes']
            print(f"Strike: ${strikes['strike_price']:.2f}")
            print(f"Breakeven: ${strikes['breakeven']:.2f}")

            # Check if in trouble
            if current_price < strikes['breakeven']:
                print(f"⚠️ WARNING: Price below breakeven!")
            elif current_price < strikes['strike_price']:
                print(f"⚠️ CAUTION: Price below strike (ITM risk)")

        elif trade['action'] == 'SELL_CALL':
            strikes = trade['strikes']
            print(f"Strike: ${strikes['strike_price']:.2f}")
            print(f"Breakeven: ${strikes['breakeven']:.2f}")

            # Check if in trouble
            if current_price > strikes['breakeven']:
                print(f"⚠️ WARNING: Price above breakeven!")
            elif current_price > strikes['strike_price']:
                print(f"⚠️ CAUTION: Price above strike (ITM risk)")

        elif trade['action'] == 'IRON_CONDOR':
            strikes = trade['strikes']
            range_lower, range_upper = strikes['expected_range']

            print(f"Range: ${range_lower:.2f} - ${range_upper:.2f}")

            # Check if in trouble
            if current_price < range_lower:
                print(f"⚠️ WARNING: Price below range (PUT side ITM!)")
            elif current_price > range_upper:
                print(f"⚠️ WARNING: Price above range (CALL side ITM!)")
            else:
                distance_from_middle = (current_price - (entry_price)) / entry_price * 100
                print(f"✓ Price in range (center: {distance_from_middle:+.1f}%)")

        # Calculate days held
        entry_date = datetime.strptime(trade['entry_date'], '%Y-%m-%d')
        days_held = (datetime.now() - entry_date).days
        print(f"Days Held: {days_held}")

        # Recommendation
        print(f"\nRecommendation:")
        if days_held >= 4:
            print(f"  • Consider closing soon (near 1 week mark)")

    print(f"\n{'='*70}\n")


def close_positions_interactive():
    """Interactively close positions."""
    trader = PaperTrader()
    positions = trader.load_positions()

    if not positions:
        print("\n✓ No open positions to close")
        return

    current_price = get_current_qqq_price()
    if current_price is None:
        current_price = 500.00

    print(f"\n{'='*70}")
    print("CLOSE POSITIONS")
    print(f"{'='*70}")
    print(f"\nCurrent QQQ Price: ${current_price:.2f}")
    print(f"Open Positions: {len(positions)}\n")

    # List positions
    trade_list = list(positions.items())
    for i, (trade_id, trade) in enumerate(trade_list, 1):
        entry_price = trade['current_price']
        price_change_pct = ((current_price - entry_price) / entry_price) * 100

        print(f"{i}. {trade_id}")
        print(f"   {trade['action']} | Entry: ${entry_price:.2f} | Change: {price_change_pct:+.1f}%")

    # Ask which to close
    print(f"\nWhich position to close?")
    print(f"Enter number (1-{len(trade_list)}) or 'all' to close all: ")

    choice = input("> ").strip()

    if choice.lower() == 'all':
        # Close all
        for trade_id, trade in trade_list:
            close_single_position(trader, trade_id, trade, current_price)
    else:
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(trade_list):
                trade_id, trade = trade_list[idx]
                close_single_position(trader, trade_id, trade, current_price)
            else:
                print("Invalid selection")
        except ValueError:
            print("Invalid input")

    # Show updated status
    trader.print_status()


def close_single_position(trader, trade_id, trade, current_price):
    """Close a single position with user input for result."""
    print(f"\n{'─'*70}")
    print(f"Closing: {trade_id}")
    print(f"Action: {trade['action']}")
    print(f"Entry Price: ${trade['current_price']:.2f}")
    print(f"Current Price: ${current_price:.2f}")

    entry_price = trade['current_price']
    price_change_pct = ((current_price - entry_price) / entry_price) * 100

    # Determine result based on action and price movement
    if trade['action'] == 'SELL_PUT':
        # Profit if price stays flat or rises
        if current_price >= trade['strikes']['strike_price']:
            result = 'WIN'
            # Estimate profit: 80% of premium
            profit_pct = 80.0
        else:
            # Loss if price dropped below strike
            result = 'LOSS'
            # Estimate loss based on how far below
            otm_pct = (trade['strikes']['strike_price'] - current_price) / trade['strikes']['strike_price']
            if otm_pct < 0.01:
                profit_pct = 50.0  # Small loss
                result = 'WIN'
            elif otm_pct < 0.02:
                profit_pct = -20.0
            else:
                profit_pct = -100.0

    elif trade['action'] == 'SELL_CALL':
        # Profit if price stays flat or drops
        if current_price <= trade['strikes']['strike_price']:
            result = 'WIN'
            profit_pct = 80.0
        else:
            result = 'LOSS'
            otm_pct = (current_price - trade['strikes']['strike_price']) / trade['strikes']['strike_price']
            if otm_pct < 0.01:
                profit_pct = 50.0
                result = 'WIN'
            elif otm_pct < 0.02:
                profit_pct = -20.0
            else:
                profit_pct = -100.0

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

    # Allow user to adjust
    print(f"\nAccept estimated result? (Y/N): ")
    accept = input("> ").strip().upper()

    if accept == 'Y':
        trader.close_position(
            trade_id=trade_id,
            exit_price=current_price,
            result=result,
            profit_loss_pct=profit_pct,
            notes=f"Price change: {price_change_pct:+.1f}%"
        )
    else:
        print("Skipped")


def show_summary():
    """Show trading summary and export to CSV."""
    import pandas as pd

    trader = PaperTrader()
    trader.print_status()

    # Export to CSV
    trades = trader.load_trades()
    if trades:
        df = pd.DataFrame(trades)
        csv_file = f"v2/paper_trades/trades_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        df.to_csv(csv_file, index=False)
        print(f"📄 Trades exported to: {csv_file}")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description='Daily Position Monitor')
    parser.add_argument('--close', action='store_true',
                       help='Close positions interactively')
    parser.add_argument('--verbose', action='store_true',
                       help='Show detailed position information')
    parser.add_argument('--summary', action='store_true',
                       help='Show trading summary and export')

    args = parser.parse_args()

    if args.summary:
        show_summary()
    elif args.close:
        close_positions_interactive()
    else:
        check_positions()


if __name__ == '__main__':
    main()
