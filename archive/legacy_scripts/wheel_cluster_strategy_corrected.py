#!/usr/bin/env python3
"""
Cluster-Based Wheel Strategy Analysis and Implementation (CORRECTED)

This script:
1. Analyzes cluster → wheel outcome relationships
2. Calculates probabilities and expected values
3. Generates actionable trading rules
4. Creates production-ready strategy configuration
5. Performs weekly backtest validation (one trade per week)
"""

import pandas as pd
import numpy as np
import json
from datetime import datetime


def analyze_wheel_strategy_weekly(
    clustered_data_path='hdbscan_wheel_clustered.parquet',
    output_json='wheel_strategy_rules.json',
    backtest_results_path='wheel_strategy_backtest.csv'
):
    """
    Analyze clusters and create wheel trading strategy (WEEKLY).

    Args:
        clustered_data_path: Path to clustered data
        output_json: Where to save strategy rules
        backtest_results_path: Where to save backtest results

    Returns:
        dict with strategy rules and backtest results
    """

    print("="*70)
    print("CLUSTER-BASED WHEEL STRATEGY ANALYSIS (WEEKLY)")
    print("="*70)

    # 1. Load clustered data
    print(f"\n1. Loading clustered data from {clustered_data_path}...")
    df = pd.read_parquet(clustered_data_path)

    print(f"   ✓ Loaded: {df.shape}")

    # 2. Aggregate to weekly level (one row per week)
    print(f"\n2. Aggregating to weekly level...")

    # Group by date (floor to date)
    df['date'] = df.index.floor('D')

    # For each date, get the cluster and wheel_target
    # (they should be the same for all rows on the same date)
    df_weekly = df.groupby('date').agg({
        'cluster': 'first',
        'wheel_target': 'first'
    })

    print(f"   ✓ Weekly data: {df_weekly.shape[0]} weeks")
    print(f"   Date range: {df_weekly.index.min()} to {df_weekly.index.max()}")

    # 3. Calculate cluster statistics (using weekly data)
    print(f"\n3. Calculating cluster statistics...")

    # Global distribution
    global_up = np.mean(df_weekly['wheel_target'] == -1)
    global_sideways = np.mean(df_weekly['wheel_target'] == 0)
    global_down = np.mean(df_weekly['wheel_target'] == 1)

    print(f"   Global Distribution:")
    print(f"     UP (PUT):       {global_up*100:.1f}%")
    print(f"     SIDEWAYS (IC):  {global_sideways*100:.1f}%")
    print(f"     DOWN (CALL):    {global_down*100:.1f}%")

    # Cluster statistics
    cluster_stats = []
    for cluster_id in sorted(df_weekly['cluster'].unique()):
        cluster_data = df_weekly[df_weekly['cluster'] == cluster_id]
        n_points = len(cluster_data)

        if cluster_id == -1:
            cluster_name = "Noise"
        else:
            cluster_name = f"Cluster_{cluster_id}"

        # Count each outcome
        n_up = int((cluster_data['wheel_target'] == -1).sum())
        n_sideways = int((cluster_data['wheel_target'] == 0).sum())
        n_down = int((cluster_data['wheel_target'] == 1).sum())

        # Probabilities
        p_up = n_up / n_points
        p_sideways = n_sideways / n_points
        p_down = n_down / n_points

        # Relative probabilities (vs global)
        rel_up = p_up / global_up if global_up > 0 else 0
        rel_sideways = p_sideways / global_sideways if global_sideways > 0 else 0
        rel_down = p_down / global_down if global_down > 0 else 0

        # Expected value calculation (simplified)
        # Assume:
        # - PUT win: +1 unit, PUT loss: -2 units
        # - IC win: +1 unit, IC loss: -2 units
        # - CALL win: +1 unit, CALL loss: -2 units

        ev_put = p_up * 1 + (1 - p_up) * (-2)
        ev_ic = p_sideways * 1 + (1 - p_sideways) * (-2)
        ev_call = p_down * 1 + (1 - p_down) * (-2)

        # Best action
        actions = {
            'SELL_PUT': ev_put,
            'IRON_CONDOR': ev_ic,
            'SELL_CALL': ev_call
        }
        best_action = max(actions, key=actions.get)
        best_ev = actions[best_action]

        cluster_stats.append({
            'cluster_id': int(cluster_id),
            'cluster_name': cluster_name,
            'n_points': n_points,
            'n_up': n_up,
            'n_sideways': n_sideways,
            'n_down': n_down,
            'p_up': p_up,
            'p_sideways': p_sideways,
            'p_down': p_down,
            'rel_up': rel_up,
            'rel_sideways': rel_sideways,
            'rel_down': rel_down,
            'ev_put': ev_put,
            'ev_ic': ev_ic,
            'ev_call': ev_call,
            'best_action': best_action,
            'best_ev': best_ev
        })

    df_stats = pd.DataFrame(cluster_stats)

    # 4. Analyze cluster quality
    print(f"\n4. Analyzing cluster quality...")

    # Sort by expected value
    df_stats_sorted = df_stats.sort_values('best_ev', ascending=False)

    print(f"\n   Cluster Ranking by Expected Value:")
    print(f"   {'Cluster':<12} {'Best Action':<15} {'EV':<6} {'UP%':<6} {'SW%':<6} {'DN%':<6} {'Wks':<5}")
    print(f"   {'-'*75}")
    for _, row in df_stats_sorted.iterrows():
        print(f"   {row['cluster_name']:<12} {row['best_action']:<15} {row['best_ev']:>5.2f} "
              f"{row['p_up']*100:>5.1f}% {row['p_sideways']*100:>5.1f}% {row['p_down']*100:>5.1f}% "
              f"{row['n_points']:>4}")

    # 5. Generate strategy rules
    print(f"\n5. Generating strategy rules...")

    strategy_rules = {}

    # Define thresholds
    MIN_CLUSTER_SIZE = 20  # Minimum weeks per cluster

    for _, row in df_stats.iterrows():
        cluster_id = row['cluster_id']
        cluster_name = row['cluster_name']

        # Skip small clusters
        if row['n_points'] < MIN_CLUSTER_SIZE:
            print(f"   ⚠ {cluster_name}: Too small ({row['n_points']} < {MIN_CLUSTER_SIZE})")
            continue

        # Determine action based on relative probabilities
        if row['rel_down'] > 1.3 and row['p_down'] > 0.40:
            # Strong DOWN signal
            action = 'SELL_CALL'
            confidence = 'HIGH'
            reason = f"DOWN probability: {row['p_down']*100:.1f}% ({row['rel_down']:.2f}x global)"

        elif row['rel_sideways'] > 1.3 and row['p_sideways'] > 0.35:
            # Strong SIDEWAYS signal
            action = 'IRON_CONDOR'
            confidence = 'HIGH'
            reason = f"SIDEWAYS probability: {row['p_sideways']*100:.1f}% ({row['rel_sideways']:.2f}x global)"

        elif row['rel_up'] > 1.2 and row['p_up'] > 0.45:
            # Strong UP signal
            action = 'SELL_PUT'
            confidence = 'HIGH'
            reason = f"UP probability: {row['p_up']*100:.1f}% ({row['rel_up']:.2f}x global)"

        elif row['rel_down'] > 1.15:
            # Moderate DOWN signal
            action = 'SELL_CALL'
            confidence = 'MODERATE'
            reason = f"DOWN probability: {row['p_down']*100:.1f}% ({row['rel_down']:.2f}x global)"

        elif row['rel_sideways'] > 1.15:
            # Moderate SIDEWAYS signal
            action = 'IRON_CONDOR'
            confidence = 'MODERATE'
            reason = f"SIDEWAYS probability: {row['p_sideways']*100:.1f}% ({row['rel_sideways']:.2f}x global)"

        elif row['rel_up'] > 1.1:
            # Moderate UP signal
            action = 'SELL_PUT'
            confidence = 'MODERATE'
            reason = f"UP probability: {row['p_up']*100:.1f}% ({row['rel_up']:.2f}x global)"

        else:
            # No clear signal - use default
            action = 'DEFAULT'
            confidence = 'LOW'
            reason = "No clear signal - use default strategy"

        strategy_rules[cluster_name] = {
            'cluster_id': int(cluster_id),
            'action': action,
            'confidence': confidence,
            'expected_value': float(row['best_ev']),
            'probabilities': {
                'up': float(row['p_up']),
                'sideways': float(row['p_sideways']),
                'down': float(row['p_down'])
            },
            'relative_probabilities': {
                'up': float(row['rel_up']),
                'sideways': float(row['rel_sideways']),
                'down': float(row['rel_down'])
            },
            'n_weeks': int(row['n_points']),
            'reason': reason
        }

        print(f"   ✓ {cluster_name}: {action} ({confidence}) - {reason}")

    # 6. Save strategy rules to JSON
    print(f"\n6. Saving strategy rules to {output_json}...")

    output_data = {
        'strategy_name': 'Cluster-Based Wheel Strategy for QQQ',
        'created_date': datetime.now().isoformat(),
        'parameters': {
            'min_cluster_size': MIN_CLUSTER_SIZE,
            'global_distribution': {
                'up': float(global_up),
                'sideways': float(global_sideways),
                'down': float(global_down)
            }
        },
        'rules': strategy_rules,
        'summary': {
            'total_rules': len(strategy_rules),
            'high_confidence': len([r for r in strategy_rules.values() if r['confidence'] == 'HIGH']),
            'moderate_confidence': len([r for r in strategy_rules.values() if r['confidence'] == 'MODERATE']),
            'low_confidence': len([r for r in strategy_rules.values() if r['confidence'] == 'LOW'])
        }
    }

    with open(output_json, 'w') as f:
        json.dump(output_data, f, indent=2)

    print(f"   ✓ Saved strategy rules")

    # 7. Backtest validation (weekly)
    print(f"\n7. Performing weekly backtest validation...")

    backtest_results = []

    for date, row in df_weekly.iterrows():
        cluster_id = row['cluster']
        actual_outcome = row['wheel_target']

        if cluster_id == -1:
            cluster_name = "Noise"
        else:
            cluster_name = f"Cluster_{cluster_id}"

        # Get strategy rule
        if cluster_name in strategy_rules:
            rule = strategy_rules[cluster_name]
            predicted_action = rule['action']

            # Determine if action would have won
            # Simplified: assume perfect execution at week boundaries
            if predicted_action == 'SELL_PUT':
                won = (actual_outcome == -1)  # UP
                outcome_name = 'UP'
            elif predicted_action == 'IRON_CONDOR':
                won = (actual_outcome == 0)  # SIDEWAYS
                outcome_name = 'SIDEWAYS'
            elif predicted_action == 'SELL_CALL':
                won = (actual_outcome == 1)  # DOWN
                outcome_name = 'DOWN'
            elif predicted_action == 'DEFAULT':
                # Use default: sell PUTs (most common outcome)
                won = (actual_outcome == -1)
                outcome_name = 'UP' if actual_outcome == -1 else 'SIDEWAYS' if actual_outcome == 0 else 'DOWN'
            else:
                won = None
                outcome_name = 'UNKNOWN'

            backtest_results.append({
                'date': date,
                'cluster': cluster_name,
                'action': predicted_action,
                'outcome': outcome_name,
                'won': won
            })

    df_backtest = pd.DataFrame(backtest_results)

    # Calculate win rate
    df_trades = df_backtest[df_backtest['won'].notna()]
    if len(df_trades) > 0:
        win_rate = np.mean(df_trades['won'])
        total_trades = len(df_trades)
        winning_trades = int(df_trades['won'].sum())

        print(f"   ✓ Backtest Results:")
        print(f"     Total weeks: {len(df_weekly)}")
        print(f"     Total trades: {total_trades}")
        print(f"     Winning trades: {winning_trades}")
        print(f"     Win rate: {win_rate*100:.1f}%")

        # Win rate by action
        print(f"\n   Win Rate by Action:")
        for action in ['SELL_PUT', 'SELL_CALL', 'IRON_CONDOR']:
            action_trades = df_trades[df_trades['action'] == action]
            if len(action_trades) > 0:
                action_win_rate = np.mean(action_trades['won'])
                print(f"     {action:15} {len(action_trades):4} trades, {action_win_rate*100:5.1f}% win")

        # Win rate by confidence
        print(f"\n   Win Rate by Confidence Level:")
        for confidence in ['HIGH', 'MODERATE', 'LOW']:
            conf_trades = df_trades[df_backtest['cluster'].map(
                lambda x: strategy_rules.get(x, {}).get('confidence', '') == confidence
            )]
            if len(conf_trades) > 0:
                conf_win_rate = np.mean(conf_trades['won'])
                print(f"     {confidence:12} {len(conf_trades):4} trades, {conf_win_rate*100:5.1f}% win")

    # Save backtest results
    df_backtest.to_csv(backtest_results_path, index=False)
    print(f"\n   ✓ Saved backtest results to {backtest_results_path}")

    # 8. Summary
    print(f"\n" + "="*70)
    print("STRATEGY SUMMARY")
    print("="*70)
    print(f"\n📊 Strategy Rules Created:")
    print(f"  Total rules: {len(strategy_rules)}")
    print(f"  HIGH confidence: {output_data['summary']['high_confidence']}")
    print(f"  MODERATE confidence: {output_data['summary']['moderate_confidence']}")
    print(f"  LOW confidence: {output_data['summary']['low_confidence']}")

    print(f"\n🎯 Backtest Performance:")
    print(f"  Win rate: {win_rate*100:.1f}% ({winning_trades}/{total_trades})")

    # Calculate baseline win rates
    baseline_up = global_up
    baseline_sideways = global_sideways
    baseline_down = global_down

    print(f"\n📈 Baseline Performance (no clustering):")
    print(f"  SELL_PUT baseline:  {baseline_up*100:.1f}%")
    print(f"  IRON_CONDOR baseline: {baseline_sideways*100:.1f}%")
    print(f"  SELL_CALL baseline: {baseline_down*100:.1f}%")

    print(f"\n📁 Files Created:")
    print(f"  1. {output_json} - Strategy rules (JSON)")
    print(f"  2. {backtest_results_path} - Backtest results (CSV)")

    print(f"\n🔧 Production Usage:")
    print(f"  1. Load strategy rules from {output_json}")
    print(f"  2. For new week, assign cluster using HDBSCAN")
    print(f"  3. Look up action based on cluster")
    print(f"  4. Execute trade on Monday, close on Friday")

    return {
        'strategy_rules': strategy_rules,
        'backtest_results': df_backtest,
        'win_rate': win_rate,
        'total_trades': total_trades,
        'winning_trades': winning_trades,
        'output_json': output_json,
        'backtest_results_path': backtest_results_path
    }


if __name__ == '__main__':
    import sys

    clustered_data_path = sys.argv[1] if len(sys.argv) > 1 else 'hdbscan_wheel_clustered.parquet'
    output_json = sys.argv[2] if len(sys.argv) > 2 else 'wheel_strategy_rules.json'
    backtest_path = sys.argv[3] if len(sys.argv) > 3 else 'wheel_strategy_backtest.csv'

    results = analyze_wheel_strategy_weekly(
        clustered_data_path=clustered_data_path,
        output_json=output_json,
        backtest_results_path=backtest_path
    )

    if results:
        print("\n" + "="*70)
        print("✓ WHEEL STRATEGY ANALYSIS COMPLETE!")
        print("="*70)
        print(f"\n🎯 Next Steps:")
        print(f"  1. Review {results['output_json']} for detailed rules")
        print(f"  2. Check {results['backtest_results_path']} for backtest details")
        print(f"  3. Implement in production trading system")
    else:
        print("\n✗ Strategy analysis failed!")
