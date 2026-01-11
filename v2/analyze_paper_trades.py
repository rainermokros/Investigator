#!/usr/bin/env python3
"""
Paper Trading Analysis Tool

Analyze 3-6 months of paper trading data to make production decisions.

Usage:
    # Quick summary
    python3 v2/analyze_paper_trades.py

    # Detailed analysis by zone
    python3 v2/analyze_paper_trades.py --by-zone

    # Detailed analysis by DTE
    python3 v2/analyze_paper_trades.py --by-dte

    # Production readiness assessment
    python3 v2/analyze_paper_trades.py --production
"""

import sys
import os
import json
import pandas as pd
import numpy as np
from datetime import datetime
from typing import Dict, List

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class PaperTradingAnalyzer:
    """Analyze paper trading results."""

    def __init__(self, data_dir='v2/paper_trades'):
        self.data_dir = data_dir
        self.trades_file = os.path.join(data_dir, 'trades.json')

    def load_trades(self) -> List[Dict]:
        """Load all trades."""
        if os.path.exists(self.trades_file):
            with open(self.trades_file, 'r') as f:
                return json.load(f)
        return []

    def calculate_metrics(self, trades: List[Dict]) -> Dict:
        """Calculate performance metrics."""
        if not trades:
            return {}

        closed_trades = [t for t in trades if t['status'] == 'CLOSED']
        if not closed_trades:
            return {'error': 'No closed trades yet'}

        wins = [t for t in closed_trades if t['result'] == 'WIN']
        losses = [t for t in closed_trades if t['result'] == 'LOSS']

        total_trades = len(closed_trades)
        win_count = len(wins)
        loss_count = len(losses)

        win_rate = (win_count / total_trades * 100) if total_trades > 0 else 0

        profits = [t['profit_loss_pct'] for t in closed_trades]
        avg_profit = np.mean(profits) if profits else 0
        total_profit = np.sum(profits) if profits else 0

        profit_std = np.std(profits) if len(profits) > 1 else 0

        # Calculate max drawdown
        cumulative_returns = np.cumsum(profits)
        max_drawdown = np.min(cumulative_returns - np.maximum.accumulate(cumulative_returns))

        # Calculate Sharpe ratio (simplified)
        if profit_std > 0:
            sharpe_ratio = (avg_profit / profit_std) * np.sqrt(52)  # Annualized (weekly trades)
        else:
            sharpe_ratio = 0

        # Days in test
        if trades:
            start_date = datetime.strptime(trades[0]['entry_date'], '%Y-%m-%d')
            days_in_test = (datetime.now() - start_date).days
        else:
            days_in_test = 0

        return {
            'total_trades': total_trades,
            'wins': win_count,
            'losses': loss_count,
            'win_rate': win_rate,
            'avg_profit_pct': avg_profit,
            'total_profit_pct': total_profit,
            'profit_std': profit_std,
            'max_drawdown_pct': max_drawdown,
            'sharpe_ratio': sharpe_ratio,
            'days_in_test': days_in_test,
            'start_date': trades[0]['entry_date'] if trades else None
        }

    def analyze_by_zone(self, trades: List[Dict]) -> Dict:
        """Analyze performance by trading zone."""
        closed_trades = [t for t in trades if t['status'] == 'CLOSED']

        zones = {}
        for zone in ['STRONG_UP', 'STRONG_DOWN', 'SIDEWAYS']:
            zone_trades = [t for t in closed_trades if t['zone'] == zone]
            if zone_trades:
                zones[zone] = self.calculate_metrics(zone_trades)
                zones[zone]['trades'] = len(zone_trades)

        return zones

    def analyze_by_dte(self, trades: List[Dict]) -> Dict:
        """Analyze performance by DTE."""
        closed_trades = [t for t in trades if t['status'] == 'CLOSED']

        dte_groups = {}
        for dte in [5, 10, 21, 30, 45, 60]:
            dte_trades = [t for t in closed_trades if t['dte'] == dte]
            if dte_trades:
                dte_groups[dte] = self.calculate_metrics(dte_trades)
                dte_groups[dte]['trades'] = len(dte_trades)

        return dte_groups

    def assess_production_readiness(self, metrics: Dict, zone_metrics: Dict) -> Dict:
        """
        Assess if strategy is ready for production trading.

        Criteria:
        1. Minimum 50 closed trades
        2. Minimum 3 months of data
        3. Win rate > 55%
        4. Positive total return
        5. Sharpe ratio > 1.0
        """
        issues = []
        warnings = []
        score = 100

        # Check minimum trades
        if metrics.get('total_trades', 0) < 50:
            issues.append(f"Only {metrics.get('total_trades', 0)} closed trades (need 50+)")
            score -= 30

        # Check minimum days
        if metrics.get('days_in_test', 0) < 90:
            issues.append(f"Only {metrics.get('days_in_test', 0)} days of data (need 90+)")
            score -= 20

        # Check win rate
        win_rate = metrics.get('win_rate', 0)
        if win_rate < 55:
            issues.append(f"Win rate {win_rate:.1f}% is below 55% threshold")
            score -= 20
        elif win_rate < 60:
            warnings.append(f"Win rate {win_rate:.1f}% is marginal (aim for 60%+)")

        # Check total profit
        total_profit = metrics.get('total_profit_pct', 0)
        if total_profit <= 0:
            issues.append(f"Total return is {total_profit:.1f}% (need positive)")
            score -= 25
        elif total_profit < 100:
            warnings.append(f"Total return {total_profit:.1f}% is low (aim for 100%+)")

        # Check Sharpe ratio
        sharpe = metrics.get('sharpe_ratio', 0)
        if sharpe < 1.0:
            issues.append(f"Sharpe ratio {sharpe:.2f} is below 1.0 threshold")
            score -= 20
        elif sharpe < 1.5:
            warnings.append(f"Sharpe ratio {sharpe:.2f} could be better (aim for 1.5+)")

        # Check zone performance
        if zone_metrics:
            sideways_metrics = zone_metrics.get('SIDEWAYS', {})
            if sideways_metrics.get('total_trades', 0) > 10:
                sideways_win_rate = sideways_metrics.get('win_rate', 0)
                if sideways_win_rate < 65:
                    warnings.append(f"SIDEWAYS zone win rate {sideways_win_rate:.1f}% is below expected 72%")

        # Determine readiness
        if score >= 80:
            readiness = 'READY'
        elif score >= 60:
            readiness = 'NEEDS IMPROVEMENT'
        else:
            readiness = 'NOT READY'

        return {
            'score': max(0, score),
            'readiness': readiness,
            'issues': issues,
            'warnings': warnings
        }


def print_analysis():
    """Print comprehensive analysis."""
    analyzer = PaperTradingAnalyzer()
    trades = analyzer.load_trades()

    if not trades:
        print("\n✗ No trades found. Start paper trading first:")
        print("   python3 v2/monday_paper_trade.py")
        return

    print(f"\n{'='*70}")
    print("PAPER TRADING ANALYSIS")
    print(f"{'='*70}")

    # Overall metrics
    metrics = analyzer.calculate_metrics(trades)

    if 'error' in metrics:
        print(f"\n{metrics['error']}")
        print("No closed trades yet. Continue paper trading.")
        return

    print(f"\n📊 OVERALL PERFORMANCE")
    print(f"   Test Period: {metrics['days_in_test']} days ({metrics['start_date']} to present)")
    print(f"   Total Trades: {metrics['total_trades']}")
    print(f"   Wins: {metrics['wins']} | Losses: {metrics['losses']}")
    print(f"   Win Rate: {metrics['win_rate']:.1f}%")
    print(f"   Avg Profit/Trade: {metrics['avg_profit_pct']:+.2f}%")
    print(f"   Total Return: {metrics['total_profit_pct']:+.1f}%")
    print(f"   Std Dev: {metrics['profit_std']:.2f}%")
    print(f"   Max Drawdown: {metrics['max_drawdown_pct']:.2f}%")
    print(f"   Sharpe Ratio: {metrics['sharpe_ratio']:.2f}")

    # Zone analysis
    print(f"\n{'='*70}")
    print("PERFORMANCE BY ZONE")
    print(f"{'='*70}")

    zone_metrics = analyzer.analyze_by_zone(trades)

    for zone, data in zone_metrics.items():
        if 'error' not in data:
            print(f"\n{zone}:")
            print(f"   Trades: {data['trades']}")
            print(f"   Win Rate: {data['win_rate']:.1f}%")
            print(f"   Avg Profit: {data['avg_profit_pct']:+.2f}%")
            print(f"   Total Profit: {data['total_profit_pct']:+.1f}%")

    # DTE analysis
    print(f"\n{'='*70}")
    print("PERFORMANCE BY DTE")
    print(f"{'='*70}")

    dte_metrics = analyzer.analyze_by_dte(trades)

    for dte, data in sorted(dte_metrics.items()):
        if 'error' not in data:
            print(f"\nDTE {dte} days:")
            print(f"   Trades: {data['trades']}")
            print(f"   Win Rate: {data['win_rate']:.1f}%")
            print(f"   Avg Profit: {data['avg_profit_pct']:+.2f}%")

    # Production readiness
    print(f"\n{'='*70}")
    print("PRODUCTION READINESS ASSESSMENT")
    print(f"{'='*70}")

    readiness = analyzer.assess_production_readiness(metrics, zone_metrics)

    print(f"\nScore: {readiness['score']}/100")
    print(f"Status: {readiness['readiness']}")

    if readiness['issues']:
        print(f"\n❌ ISSUES:")
        for issue in readiness['issues']:
            print(f"   • {issue}")

    if readiness['warnings']:
        print(f"\n⚠️  WARNINGS:")
        for warning in readiness['warnings']:
            print(f"   • {warning}")

    if not readiness['issues'] and not readiness['warnings']:
        print(f"\n✅ All criteria met!")

    # Recommendations
    print(f"\n{'='*70}")
    print("RECOMMENDATIONS")
    print(f"{'='*70}")

    if readiness['readiness'] == 'READY':
        print(f"\n✅ Strategy is ready for production trading!")
        print(f"   Consider starting with small position sizes (0.5x)")
        print(f"   and gradually increasing as you gain confidence.")
    elif readiness['readiness'] == 'NEEDS IMPROVEMENT':
        print(f"\n⚠️  Strategy shows promise but needs improvement.")
        print(f"   Continue paper trading and address the issues above.")
    else:
        print(f"\n❌ Strategy is not ready for production.")
        print(f"   Continue paper trading and address all issues.")

    # Export to CSV
    df = pd.DataFrame(trades)
    csv_file = f"v2/paper_trades/analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    df.to_csv(csv_file, index=False)
    print(f"\n📄 Detailed data exported to: {csv_file}")

    print(f"\n{'='*70}\n")


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description='Paper Trading Analysis')
    parser.add_argument('--by-zone', action='store_true',
                       help='Show detailed analysis by zone')
    parser.add_argument('--by-dte', action='store_true',
                       help='Show detailed analysis by DTE')
    parser.add_argument('--production', action='store_true',
                       help='Assess production readiness')

    args = parser.parse_args()

    print_analysis()


if __name__ == '__main__':
    main()
