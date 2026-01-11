#!/usr/bin/env python3
"""
V3 View Positions Script

Quick script to view current open positions and trading summary.

Usage:
    python3 v3/scripts/view_positions.py
"""

import sqlite3
import sys
from datetime import datetime
from pathlib import Path

# Add v3/src to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))


def view_open_positions():
    """View all open positions."""
    conn = sqlite3.connect('v3/database/trading.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM v_open_positions")
    positions = [dict(row) for row in cursor.fetchall()]
    conn.close()

    if not positions:
        print("\n✓ No open positions\n")
        return

    print("\n" + "="*70)
    print("OPEN POSITIONS")
    print("="*70 + "\n")

    for pos in positions:
        print(f"Trade ID: {pos['id']}")
        print(f"  Action: {pos['action']}")
        print(f"  Strike: ${pos['strike']}")
        print(f"  Entry Premium: ${pos['premium']:.2f}")
        print(f"  Entry Date: {pos['entry_date']}")
        print(f"  Entry DTE: {pos['dte_entry']}")
        print(f"  Current Price: ${pos['current_price']:.2f}")
        print(f"  Current DTE: {pos['current_dte']}")
        print(f"  Unrealized P/L: ${pos['unrealized_pnl']:.2f} ({pos['unrealized_pnl_percent']:.1f}%)")
        print(f"  Zone: {pos['zone']}")
        print(f"  Probability: {pos['probability']:.2f}")
        print()


def view_closed_trades(limit=10):
    """View recent closed trades."""
    conn = sqlite3.connect('v3/database/trading.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(f"""
        SELECT * FROM v_closed_trades
        ORDER BY exit_date DESC
        LIMIT {limit}
    """)
    trades = [dict(row) for row in cursor.fetchall()]
    conn.close()

    if not trades:
        print("\n✓ No closed trades\n")
        return

    print("\n" + "="*70)
    print(f"RECENT CLOSED TRADES (Last {len(trades)})")
    print("="*70 + "\n")

    for trade in trades:
        print(f"Trade ID: {trade['id']}")
        print(f"  Action: {trade['action']}")
        print(f"  Entry Date: {trade['entry_date']}")
        print(f"  Exit Date: {trade['exit_date']}")
        print(f"  Entry DTE: {trade['dte_entry']}")
        print(f"  Exit DTE: {trade['dte_exit']}")
        print(f"  Premium: ${trade['premium']:.2f}")
        print(f"  P/L: ${trade['profit_loss']:.2f}")
        print(f"  Result: {trade['win_loss']}")
        print(f"  Exit Reason: {trade['exit_reason']}")
        print()


def view_zone_performance():
    """View performance by zone."""
    conn = sqlite3.connect('v3/database/trading.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM v_zone_performance")
    zones = [dict(row) for row in cursor.fetchall()]
    conn.close()

    if not zones:
        print("\n✓ No zone data available\n")
        return

    print("\n" + "="*70)
    print("ZONE PERFORMANCE")
    print("="*70 + "\n")

    for zone in zones:
        print(f"Zone: {zone['zone']}")
        print(f"  Trades: {zone['total_trades']}")
        print(f"  Wins: {zone['wins']}")
        print(f"  Losses: {zone['losses']}")
        print(f"  Win Rate: {zone['win_rate_pct']}%")
        print(f"  Avg P/L: ${zone['avg_pnl']:.2f}")
        print(f"  Total P/L: ${zone['total_pnl']:.2f}")
        print()


def view_summary():
    """View overall summary."""
    conn = sqlite3.connect('v3/database/trading.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Get total trades
    cursor.execute("SELECT COUNT(*) as total FROM trades")
    total_trades = cursor.fetchone()['total']

    # Get open positions
    cursor.execute("SELECT COUNT(*) as total FROM trades WHERE status='OPEN'")
    open_positions = cursor.fetchone()['total']

    # Get closed trades
    cursor.execute("SELECT COUNT(*) as total FROM trades WHERE status='CLOSED'")
    closed_trades = cursor.fetchone()['total']

    # Get total P/L
    cursor.execute("SELECT SUM(profit_loss) as total FROM trades WHERE status='CLOSED'")
    total_pnl = cursor.fetchone()['total'] or 0

    # Get win rate
    cursor.execute("""
        SELECT
            SUM(CASE WHEN win_loss='WIN' THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as win_rate
        FROM trades
        WHERE status='CLOSED'
    """)
    win_rate = cursor.fetchone()['win_rate'] or 0

    conn.close()

    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70 + "\n")
    print(f"Total Trades: {total_trades}")
    print(f"Open Positions: {open_positions}")
    print(f"Closed Trades: {closed_trades}")
    print(f"Total P/L: ${total_pnl:.2f}")
    print(f"Win Rate: {win_rate:.1f}%")
    print()


def main():
    """Main entry point."""
    print("\n" + "="*70)
    print("V3 Position Viewer")
    print("="*70)
    print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    view_summary()
    view_open_positions()
    view_closed_trades(limit=5)
    view_zone_performance()


if __name__ == '__main__':
    main()
