#!/usr/bin/env python3
"""
V2 DTE Impact Backtest Script

Tests different Days-to-Expiration (DTE) values to analyze their impact on:
- Win rates
- Total P/L
- Risk-adjusted returns
- Optimal DTE for different probability zones

DTE ranges to test: 5, 10, 21, 30, 45, 60 days
"""

import sys
import os
import json
from datetime import datetime
from typing import Dict, List, Tuple
import pandas as pd
import numpy as np

# Add v2 directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

from strike_selector import (
    generate_strike_recommendation,
    estimate_delta_from_otm,
    get_otm_percentage
)


class DTEBacktester:
    """
    Backtest different DTE values to find optimal expiration periods.
    """

    def __init__(self):
        self.results = {}
        self.dte_ranges = [5, 10, 21, 30, 45, 60]  # Weekly, bi-weekly, monthly, etc.

    def simulate_single_trade(
        self,
        current_price: float,
        entry_price: float,
        exit_price: float,
        prob_up: float,
        zone: str,
        action: str,
        dte: int
    ) -> Dict:
        """
        Simulate a single trade with given parameters.

        Returns:
            Dictionary with trade results
        """
        # Get strikes for this DTE
        strikes = generate_strike_recommendation(
            current_price=current_price,
            prob_up=prob_up,
            zone=zone,
            action=action,
            days_to_expiration=dte
        )

        # Calculate profit/loss based on price movement
        price_change_pct = (exit_price - entry_price) / entry_price

        # Simplified P/L calculation
        # In real trading, this would use option pricing models
        if action == "SELL_PUT":
            # Profit if price stays flat or rises
            if price_change_pct >= 0:
                profit_pct = 0.80  # 80% of premium
                result = 'WIN'
            else:
                loss_pct = -1.5  # Lose more than premium
                profit_pct = loss_pct
                result = 'LOSS' if price_change_pct < -0.02 else 'WIN'

        elif action == "SELL_CALL":
            # Profit if price stays flat or drops
            if price_change_pct <= 0:
                profit_pct = 0.80
                result = 'WIN'
            else:
                loss_pct = -1.5
                profit_pct = loss_pct
                result = 'LOSS' if price_change_pct > 0.02 else 'WIN'

        elif action == "IRON_CONDOR":
            # Profit if price stays in range
            range_lower = strikes['expected_range'][0]
            range_upper = strikes['expected_range'][1]

            if range_lower <= exit_price <= range_upper:
                profit_pct = 0.70  # 70% of credit
                result = 'WIN'
            else:
                loss_pct = -2.0  # Max loss
                profit_pct = loss_pct
                result = 'LOSS'

        else:
            profit_pct = 0.0
            result = 'NO_TRADE'

        return {
            'dte': dte,
            'action': action,
            'zone': zone,
            'prob_up': prob_up,
            'entry_price': entry_price,
            'exit_price': exit_price,
            'price_change_pct': price_change_pct,
            'profit_pct': profit_pct,
            'result': result,
            'strikes': strikes
        }

    def backtest_dte_range(
        self,
        current_price: float,
        scenarios: List[Dict]
    ) -> Dict:
        """
        Backtest all DTE ranges for given scenarios.

        Args:
            current_price: Current QQQ price
            scenarios: List of trading scenarios with prob_up, zone, action

        Returns:
            Dictionary with backtest results for each DTE
        """
        results = {}

        print(f"\n{'='*70}")
        print(f"DTE BACKTEST - QQQ Price: ${current_price:.2f}")
        print(f"{'='*70}")
        print(f"\nTesting DTE ranges: {self.dte_ranges}")
        print(f"Number of scenarios: {len(scenarios)}")

        for dte in self.dte_ranges:
            print(f"\n{'─'*70}")
            print(f"Testing DTE: {dte} days")
            print(f"{'─'*70}")

            trades = []
            total_profit = 0.0
            wins = 0
            losses = 0

            for scenario in scenarios:
                # Simulate price movement (random for demo)
                # In real backtest, use historical price data
                entry_price = current_price

                # Simulate realistic price movement based on probability
                if scenario['prob_up'] > 0.7:
                    # Bullish: 70% chance of going up
                    direction = np.random.choice(['up', 'down'], p=[0.7, 0.3])
                    change_pct = np.random.uniform(0.01, 0.05) if direction == 'up' else np.random.uniform(-0.02, 0.0)
                elif scenario['prob_up'] < 0.3:
                    # Bearish: 70% chance of going down
                    direction = np.random.choice(['up', 'down'], p=[0.3, 0.7])
                    change_pct = np.random.uniform(0.0, 0.02) if direction == 'up' else np.random.uniform(-0.05, -0.01)
                else:
                    # Sideways: 50/50 with small movements
                    direction = np.random.choice(['up', 'down'], p=[0.5, 0.5])
                    change_pct = np.random.uniform(-0.02, 0.02)

                exit_price = entry_price * (1 + change_pct)

                trade = self.simulate_single_trade(
                    current_price=current_price,
                    entry_price=entry_price,
                    exit_price=exit_price,
                    prob_up=scenario['prob_up'],
                    zone=scenario['zone'],
                    action=scenario['action'],
                    dte=dte
                )

                trades.append(trade)
                total_profit += trade['profit_pct']

                if trade['result'] == 'WIN':
                    wins += 1
                elif trade['result'] == 'LOSS':
                    losses += 1

            win_rate = (wins / len(trades)) * 100 if trades else 0
            avg_profit = total_profit / len(trades) if trades else 0

            results[dte] = {
                'dte': dte,
                'total_trades': len(trades),
                'wins': wins,
                'losses': losses,
                'win_rate': win_rate,
                'total_profit_pct': total_profit,
                'avg_profit_pct': avg_profit,
                'trades': trades
            }

            print(f"\nResults for DTE={dte}:")
            print(f"  Total Trades: {len(trades)}")
            print(f"  Wins: {wins} | Losses: {losses}")
            print(f"  Win Rate: {win_rate:.1f}%")
            print(f"  Total P/L: {total_profit:.1f}%")
            print(f"  Avg P/L per Trade: {avg_profit:.2f}%")

        return results

    def compare_dte_performance(self, results: Dict) -> pd.DataFrame:
        """
        Create comparison DataFrame for all DTE ranges.

        Args:
            results: Dictionary of backtest results by DTE

        Returns:
            DataFrame with performance metrics by DTE
        """
        comparison_data = []

        for dte, data in results.items():
            comparison_data.append({
                'DTE': dte,
                'Win Rate': f"{data['win_rate']:.1f}%",
                'Avg P/L': f"{data['avg_profit_pct']:.2f}%",
                'Total P/L': f"{data['total_profit_pct']:.1f}%",
                'Wins': data['wins'],
                'Losses': data['losses'],
                'Sharpe Ratio': f"{data['avg_profit_pct'] / (np.std([t['profit_pct'] for t in data['trades']]) + 1e-6):.2f}"
            })

        df = pd.DataFrame(comparison_data)
        df = df.sort_values('DTE')

        return df

    def generate_report(self, results: Dict, output_file: str = None):
        """
        Generate comprehensive DTE comparison report.

        Args:
            results: Dictionary of backtest results by DTE
            output_file: Optional file to save report
        """
        print(f"\n{'='*70}")
        print("DTE IMPACT ANALYSIS - FINAL REPORT")
        print(f"{'='*70}")

        # Create comparison table
        df = self.compare_dte_performance(results)

        print(f"\n📊 PERFORMANCE COMPARISON BY DTE")
        print(f"{'─'*70}")
        print(df.to_string(index=False))

        # Find best performing DTE
        best_dte = max(results.items(), key=lambda x: x[1]['total_profit_pct'])
        worst_dte = min(results.items(), key=lambda x: x[1]['total_profit_pct'])

        print(f"\n{'='*70}")
        print("KEY INSIGHTS")
        print(f"{'='*70}")

        print(f"\n🏆 BEST PERFORMING DTE: {best_dte[0]} days")
        print(f"   Win Rate: {best_dte[1]['win_rate']:.1f}%")
        print(f"   Total P/L: {best_dte[1]['total_profit_pct']:.1f}%")
        print(f"   Avg P/L: {best_dte[1]['avg_profit_pct']:.2f}% per trade")

        print(f"\n⚠️  WORST PERFORMING DTE: {worst_dte[0]} days")
        print(f"   Win Rate: {worst_dte[1]['win_rate']:.1f}%")
        print(f"   Total P/L: {worst_dte[1]['total_profit_pct']:.1f}%")
        print(f"   Avg P/L: {worst_dte[1]['avg_profit_pct']:.2f}% per trade")

        # Analyze trends
        print(f"\n📈 DTE TREND ANALYSIS")

        short_dte_avg = np.mean([results[d]['avg_profit_pct'] for d in [5, 10]])
        medium_dte_avg = np.mean([results[d]['avg_profit_pct'] for d in [21, 30]])
        long_dte_avg = np.mean([results[d]['avg_profit_pct'] for d in [45, 60]])

        print(f"\nShort DTE (5-10 days):  {short_dte_avg:.2f}% avg profit")
        print(f"Medium DTE (21-30 days): {medium_dte_avg:.2f}% avg profit")
        print(f"Long DTE (45-60 days):   {long_dte_avg:.2f}% avg profit")

        if short_dte_avg > medium_dte_avg and short_dte_avg > long_dte_avg:
            print("\n✅ Recommendation: Use SHORTER DTE (5-10 days)")
            print("   Reason: Faster theta decay, higher win rate in this test")
        elif long_dte_avg > medium_dte_avg and long_dte_avg > short_dte_avg:
            print("\n✅ Recommendation: Use LONGER DTE (45-60 days)")
            print("   Reason: More time for trades to work out, lower gamma risk")
        else:
            print("\n✅ Recommendation: Use MEDIUM DTE (21-30 days)")
            print("   Reason: Balanced approach between theta decay and risk")

        # Save report if requested
        if output_file:
            report_data = {
                'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'best_dte': best_dte[0],
                'worst_dte': worst_dte[0],
                'results_by_dte': results,
                'comparison_table': df.to_dict('records')
            }

            with open(output_file, 'w') as f:
                json.dump(report_data, f, indent=2)

            print(f"\n📄 Report saved to: {output_file}")

        print(f"\n{'='*70}\n")


def create_test_scenarios() -> List[Dict]:
    """
    Create test scenarios for backtesting.

    Returns:
        List of trading scenarios
    """
    scenarios = []

    # STRONG_UP scenarios (varying probabilities)
    for prob in [0.75, 0.85, 0.95]:
        scenarios.append({
            'prob_up': prob,
            'zone': 'STRONG_UP',
            'action': 'SELL_PUT'
        })

    # SIDEWAYS scenarios (varying probabilities)
    for prob in [0.45, 0.50, 0.55]:
        scenarios.append({
            'prob_up': prob,
            'zone': 'SIDEWAYS',
            'action': 'IRON_CONDOR'
        })

    # STRONG_DOWN scenarios (varying probabilities)
    for prob in [0.05, 0.15, 0.25]:
        scenarios.append({
            'prob_up': prob,
            'zone': 'STRONG_DOWN',
            'action': 'SELL_CALL'
        })

    return scenarios


def main():
    """Run DTE impact backtest."""
    print("="*70)
    print("V2 DTE IMPACT BACKTEST")
    print("="*70)
    print("\nThis script tests different DTE values to find optimal expiration")
    print("periods for your V2 Binary Strategy.")

    # Get current QQQ price
    from price_fetcher import get_current_qqq_price
    current_price = get_current_qqq_price()

    if current_price is None:
        print("\nUsing fallback price: $500.00")
        current_price = 500.00
    else:
        print(f"\nCurrent QQQ Price: ${current_price:.2f}")

    # Create test scenarios
    scenarios = create_test_scenarios()

    # Run backtest
    backtester = DTEBacktester()
    results = backtester.backtest_dte_range(current_price, scenarios)

    # Generate report
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    output_file = f"dte_backtest_report_{timestamp}.json"
    backtester.generate_report(results, output_file)

    print("\n✅ Backtest complete!")
    print(f"\nTo run again with different scenarios, modify create_test_scenarios()")
    print(f"Report saved: {output_file}")


if __name__ == '__main__':
    main()
