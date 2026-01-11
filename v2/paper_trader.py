#!/usr/bin/env python3
"""
V2 Paper Trading System

Logs real paper trades with live option prices for 3-6 month forward testing.
Collects actual market data to make production decisions.

Usage:
    # Monday morning - Execute new trade
    python3 v2/paper_trader.py --action execute

    # Tuesday-Thursday - Monitor positions
    python3 v2/paper_trader.py --action monitor

    # Friday - Close positions
    python3 v2/paper_trader.py --action close

    # View current status
    python3 v2/paper_trader.py --action status
"""

import sys
import os
import json
import argparse
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import pandas as pd

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from v2.price_fetcher import get_current_qqq_price
from v2.strike_selector import generate_strike_recommendation


class PaperTrader:
    """
    Paper trading system for V2 Binary Strategy.

    Logs real trades with live option prices for forward testing.
    """

    def __init__(self, data_dir='v2/paper_trades'):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

        self.trades_file = os.path.join(data_dir, 'trades.json')
        self.positions_file = os.path.join(data_dir, 'current_positions.json')
        self.log_file = os.path.join(data_dir, 'trading_log.txt')

    def load_trades(self) -> List[Dict]:
        """Load all historical trades."""
        if os.path.exists(self.trades_file):
            with open(self.trades_file, 'r') as f:
                return json.load(f)
        return []

    def save_trades(self, trades: List[Dict]):
        """Save trades to file."""
        with open(self.trades_file, 'w') as f:
            json.dump(trades, f, indent=2)

    def load_positions(self) -> Dict:
        """Load current open positions."""
        if os.path.exists(self.positions_file):
            with open(self.positions_file, 'r') as f:
                return json.load(f)
        return {}

    def save_positions(self, positions: Dict):
        """Save positions to file."""
        with open(self.positions_file, 'w') as f:
            json.dump(positions, f, indent=2)

    def log(self, message: str):
        """Append message to trading log."""
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        with open(self.log_file, 'a') as f:
            f.write(f"[{timestamp}] {message}\n")
        print(message)

    def execute_trade(
        self,
        prob_up: float,
        zone: str,
        action: str,
        dte: int = 21,
        manual_strikes: Dict = None
    ) -> Dict:
        """
        Execute a new paper trade.

        Args:
            prob_up: Model probability UP (0.0 to 1.0)
            zone: Trading zone (STRONG_UP, STRONG_DOWN, SIDEWAYS)
            action: Trading action (SELL_PUT, SELL_CALL, IRON_CONDOR)
            dte: Days to expiration (default: 21)
            manual_strikes: Optional manual strike prices from live market

        Returns:
            Trade details
        """
        current_price = get_current_qqq_price()
        if current_price is None:
            current_price = 500.00  # Fallback

        timestamp = datetime.now()
        trade_id = f"trade_{timestamp.strftime('%Y%m%d_%H%M%S')}"

        # Generate strikes
        strikes = generate_strike_recommendation(
            current_price=current_price,
            prob_up=prob_up,
            zone=zone,
            action=action,
            days_to_expiration=dte
        )

        # Calculate expiration date
        expiration_date = (datetime.now() + timedelta(days=dte)).strftime('%Y-%m-%d')

        # Create trade record
        trade = {
            'trade_id': trade_id,
            'entry_date': timestamp.strftime('%Y-%m-%d'),
            'entry_time': timestamp.strftime('%H:%M:%S'),
            'current_price': current_price,
            'prob_up': prob_up,
            'zone': zone,
            'action': action,
            'dte': dte,
            'expiration_date': expiration_date,
            'strikes': strikes,
            'status': 'OPEN',
            'exit_date': None,
            'exit_price': None,
            'days_held': 0,
            'profit_loss_pct': 0.0,
            'result': None,
            'notes': []
        }

        # Save trade
        trades = self.load_trades()
        trades.append(trade)
        self.save_trades(trades)

        # Update current positions
        positions = self.load_positions()
        positions[trade_id] = trade
        self.save_positions(positions)

        # Log trade
        self.log(f"NEW TRADE: {trade_id}")
        self.log(f"  Zone: {zone} | Action: {action} | DTE: {dte}")
        self.log(f"  Entry Price: ${current_price:.2f}")
        self.log(f"  Probability UP: {prob_up*100:.1f}%")

        if action == 'SELL_PUT':
            self.log(f"  Strike: ${strikes['strike_price']} | Delta: {strikes['expected_delta']}")
        elif action == 'SELL_CALL':
            self.log(f"  Strike: ${strikes['strike_price']} | Delta: {strikes['expected_delta']}")
        elif action == 'IRON_CONDOR':
            self.log(f"  Range: ${strikes['expected_range'][0]} - ${strikes['expected_range'][1]}")

        self.log(f"  Expiration: {expiration_date}")
        self.log("="*70)

        return trade

    def close_position(
        self,
        trade_id: str,
        exit_price: float,
        result: str,
        profit_loss_pct: float,
        notes: str = ""
    ):
        """
        Close an open position.

        Args:
            trade_id: Trade ID to close
            exit_price: Exit price of QQQ
            result: 'WIN' or 'LOSS'
            profit_loss_pct: Profit/loss percentage
            notes: Optional notes
        """
        positions = self.load_positions()

        if trade_id not in positions:
            print(f"Error: Trade {trade_id} not found")
            return

        trade = positions[trade_id]

        # Calculate days held
        entry_date = datetime.strptime(trade['entry_date'], '%Y-%m-%d')
        exit_date = datetime.now()
        days_held = (exit_date - entry_date).days

        # Update trade
        trade['status'] = 'CLOSED'
        trade['exit_date'] = exit_date.strftime('%Y-%m-%d')
        trade['exit_price'] = exit_price
        trade['days_held'] = days_held
        trade['profit_loss_pct'] = profit_loss_pct
        trade['result'] = result

        if notes:
            trade['notes'].append(notes)

        # Save trades
        trades = self.load_trades()
        for i, t in enumerate(trades):
            if t['trade_id'] == trade_id:
                trades[i] = trade
                break
        self.save_trades(trades)

        # Remove from positions
        del positions[trade_id]
        self.save_positions(positions)

        # Log exit
        self.log(f"CLOSE POSITION: {trade_id}")
        self.log(f"  Entry: ${trade['current_price']:.2f} | Exit: ${exit_price:.2f}")
        self.log(f"  Days Held: {days_held}")
        self.log(f"  Result: {result} | P/L: {profit_loss_pct:+.1f}%")
        if notes:
            self.log(f"  Notes: {notes}")
        self.log("="*70)

        print(f"✓ Closed {trade_id}: {result} ({profit_loss_pct:+.1f}%)")

    def get_status(self) -> Dict:
        """Get current paper trading status."""
        trades = self.load_trades()
        positions = self.load_positions()

        total_trades = len(trades)
        closed_trades = [t for t in trades if t['status'] == 'CLOSED']
        open_trades = [t for t in trades if t['status'] == 'OPEN']

        wins = [t for t in closed_trades if t['result'] == 'WIN']
        losses = [t for t in closed_trades if t['result'] == 'LOSS']

        win_rate = (len(wins) / len(closed_trades) * 100) if closed_trades else 0
        avg_profit = sum(t['profit_loss_pct'] for t in closed_trades) / len(closed_trades) if closed_trades else 0
        total_profit = sum(t['profit_loss_pct'] for t in closed_trades) if closed_trades else 0

        return {
            'total_trades': total_trades,
            'open_positions': len(open_trades),
            'closed_trades': len(closed_trades),
            'wins': len(wins),
            'losses': len(losses),
            'win_rate': win_rate,
            'avg_profit_pct': avg_profit,
            'total_profit_pct': total_profit,
            'open_trades_detail': open_trades,
            'start_date': trades[0]['entry_date'] if trades else None,
            'days_in_test': (datetime.now() - datetime.strptime(trades[0]['entry_date'], '%Y-%m-%d')).days if trades else 0
        }

    def print_status(self):
        """Print current status summary."""
        status = self.get_status()

        print(f"\n{'='*70}")
        print("PAPER TRADING STATUS")
        print(f"{'='*70}")

        print(f"\n📊 OVERALL STATISTICS")
        print(f"   Days in Test: {status['days_in_test']}")
        print(f"   Start Date: {status['start_date']}")
        print(f"   Total Trades: {status['total_trades']}")
        print(f"   Open Positions: {status['open_positions']}")
        print(f"   Closed Trades: {status['closed_trades']}")

        if status['closed_trades'] > 0:
            print(f"\n📈 PERFORMANCE")
            print(f"   Wins: {status['wins']} | Losses: {status['losses']}")
            print(f"   Win Rate: {status['win_rate']:.1f}%")
            print(f"   Avg Profit/Trade: {status['avg_profit_pct']:+.2f}%")
            print(f"   Total Profit: {status['total_profit_pct']:+.1f}%")

        if status['open_trades_detail']:
            print(f"\n🔓 OPEN POSITIONS")
            for trade in status['open_trades_detail']:
                print(f"\n   {trade['trade_id']}")
                print(f"   Action: {trade['action']} | Zone: {trade['zone']}")
                print(f"   Entry: ${trade['current_price']:.2f} | DTE: {trade['dte']}")
                print(f"   Entered: {trade['entry_date']}")

                if trade['action'] == 'SELL_PUT':
                    print(f"   Strike: ${trade['strikes']['strike_price']:.2f}")
                elif trade['action'] == 'SELL_CALL':
                    print(f"   Strike: ${trade['strikes']['strike_price']:.2f}")
                elif trade['action'] == 'IRON_CONDOR':
                    print(f"   Range: ${trade['strikes']['expected_range'][0]:.2f} - ${trade['strikes']['expected_range'][1]:.2f}")

        print(f"\n{'='*70}\n")


def main():
    """Main entry point for paper trading CLI."""
    parser = argparse.ArgumentParser(description='V2 Paper Trading System')
    parser.add_argument('--action', required=True,
                       choices=['execute', 'monitor', 'close', 'status', 'summary'],
                       help='Action to perform')
    parser.add_argument('--prob-up', type=float, help='Probability UP (0.0 to 1.0)')
    parser.add_argument('--zone', type=str, help='Trading zone')
    parser.add_argument('--action-type', type=str, dest='action_type',
                       choices=['SELL_PUT', 'SELL_CALL', 'IRON_CONDOR'],
                       help='Trading action')
    parser.add_argument('--dte', type=int, default=21, help='Days to expiration')
    parser.add_argument('--trade-id', type=str, help='Trade ID to close')
    parser.add_argument('--exit-price', type=float, help='Exit price for closing trade')
    parser.add_argument('--result', type=str, choices=['WIN', 'LOSS'], help='Trade result')
    parser.add_argument('--profit', type=float, dest='profit_pct', help='Profit/loss %')

    args = parser.parse_args()

    trader = PaperTrader()

    if args.action == 'execute':
        # Execute new trade
        if not all([args.prob_up is not None, args.zone, args.action_type]):
            print("Error: --prob-up, --zone, and --action-type required for execute")
            return

        trade = trader.execute_trade(
            prob_up=args.prob_up,
            zone=args.zone,
            action=args.action_type,
            dte=args.dte
        )

        print(f"\n✓ Trade executed: {trade['trade_id']}")
        print(f"  Zone: {args.zone} | Action: {args.action_type} | DTE: {args.dte}")

    elif args.action == 'status':
        # Show current status
        trader.print_status()

    elif args.action == 'close':
        # Close a position
        if not all([args.trade_id, args.exit_price, args.result, args.profit_pct is not None]):
            print("Error: --trade-id, --exit-price, --result, and --profit required for close")
            return

        trader.close_position(
            trade_id=args.trade_id,
            exit_price=args.exit_price,
            result=args.result,
            profit_loss_pct=args.profit_pct
        )

    elif args.action == 'summary':
        # Show detailed summary
        trader.print_status()

        # Export to CSV for analysis
        trades = trader.load_trades()
        if trades:
            df = pd.DataFrame(trades)
            csv_file = f"v2/paper_trades/trades_summary_{datetime.now().strftime('%Y%m%d')}.csv"
            df.to_csv(csv_file, index=False)
            print(f"\n📄 Trades exported to: {csv_file}")


if __name__ == '__main__':
    main()
