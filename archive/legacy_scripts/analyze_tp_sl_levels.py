#!/usr/bin/env python3
"""
Calculate Take-Profit and Stop-Loss Levels for Wheel Strategy

This script analyzes QQQ historical price data to determine optimal
TP/SL percentages based on weekly high/low ranges.
"""

import sqlite3
import pandas as pd
import numpy as np
from datetime import timedelta
import json


def calculate_tp_sl_levels(
    db_path='db/sentiment_data.db',
    symbol='QQQ',
    what_to_show='TRADES',
    percentiles=[50, 60, 70, 75, 80, 85, 90, 95]
):
    """
    Calculate TP/SL levels from historical weekly high/low data.

    Args:
        db_path: Path to SQLite database
        symbol: Stock symbol (QQQ)
        what_to_show: Data type (TRADES)
        percentiles: Percentiles to analyze

    Returns:
        dict with TP/SL recommendations
    """

    print("="*70)
    print("QQQ TAKE-PROFIT & STOP-LOSS LEVEL CALCULATOR")
    print("="*70)

    # 1. Load QQQ data from database
    print(f"\n1. Loading {symbol} data from database...")

    conn = sqlite3.connect(db_path)

    query = """
    SELECT date, open, high, low, close, volume
    FROM market_data
    WHERE symbol = ?
      AND what_to_show = ?
    ORDER BY date
    """

    df = pd.read_sql_query(query, conn, params=[symbol, what_to_show])
    conn.close()

    # Convert to datetime
    df['date'] = pd.to_datetime(df['date'])
    df = df.set_index('date')

    print(f"   ✓ Loaded {len(df)} daily bars")
    print(f"   Date range: {df.index.min()} to {df.index.max()}")

    # 2. Aggregate to weekly data (Monday open to Friday close)
    print(f"\n2. Aggregating to weekly data...")

    df['day_of_week'] = df.index.dayofweek  # 0 = Monday, 4 = Friday

    # Find all Mondays
    mondays = df[df['day_of_week'] == 0]

    weekly_ranges = []

    for monday_date in mondays.index:
        # Get Monday open (first available bar)
        monday_bars = df[df.index.date == monday_date.date()]

        if len(monday_bars) == 0:
            continue

        monday_open = monday_bars['open'].iloc[0]

        # Find Friday of same week
        friday_date = monday_date + timedelta(days=4)

        # Check if Friday exists in data
        if friday_date in df.index:
            # Get entire week's data (Mon-Fri)
            week_data = df[(df.index >= monday_date) & (df.index <= friday_date)]

            if len(week_data) > 0:
                week_high = week_data['high'].max()
                week_low = week_data['low'].min()
                week_close = week_data['close'].iloc[-1]  # Friday close

                # Calculate ranges as percentage of Monday open
                high_pct = (week_high - monday_open) / monday_open * 100
                low_pct = (week_low - monday_open) / monday_open * 100
                close_pct = (week_close - monday_open) / monday_open * 100

                weekly_ranges.append({
                    'date': monday_date,
                    'monday_open': monday_open,
                    'week_high': week_high,
                    'week_low': week_low,
                    'week_close': week_close,
                    'high_pct': high_pct,
                    'low_pct': low_pct,
                    'close_pct': close_pct,
                    'range_pct': high_pct - low_pct  # Total weekly range
                })

    df_weekly = pd.DataFrame(weekly_ranges)

    print(f"   ✓ Found {len(df_weekly)} complete weeks")

    # 3. Analyze weekly ranges
    print(f"\n3. Analyzing weekly price ranges...")

    print(f"\n   Weekly High % (from Monday open):")
    print(f"   Mean:  {df_weekly['high_pct'].mean():.2f}%")
    print(f"   Std:   {df_weekly['high_pct'].std():.2f}%")
    print(f"   Min:   {df_weekly['high_pct'].min():.2f}%")
    print(f"   Max:   {df_weekly['high_pct'].max():.2f}%")

    print(f"\n   Weekly Low % (from Monday open):")
    print(f"   Mean:  {df_weekly['low_pct'].mean():.2f}%")
    print(f"   Std:   {df_weekly['low_pct'].std():.2f}%")
    print(f"   Min:   {df_weekly['low_pct'].min():.2f}%")
    print(f"   Max:   {df_weekly['low_pct'].max():.2f}%")

    print(f"\n   Weekly Total Range % (High - Low):")
    print(f"   Mean:  {df_weekly['range_pct'].mean():.2f}%")
    print(f"   Std:   {df_weekly['range_pct'].std():.2f}%")
    print(f"   Min:   {df_weekly['range_pct'].min():.2f}%")
    print(f"   Max:   {df_weekly['range_pct'].max():.2f}%")

    # 4. Calculate percentiles
    print(f"\n4. Calculating percentile levels...")

    print(f"\n   {'Percentile':<12} {'High%':<10} {'Low%':<10} {'Range%':<10}")
    print(f"   {'-'*45}")

    percentile_data = {}
    for p in percentiles:
        high_p = np.percentile(df_weekly['high_pct'], p)
        low_p = np.percentile(df_weekly['low_pct'], p)
        range_p = np.percentile(df_weekly['range_pct'], p)

        percentile_data[p] = {
            'high_pct': high_p,
            'low_pct': low_p,
            'range_pct': range_p
        }

        print(f"   {p:>3}th percentile:  {high_p:>7.2f}%  {low_p:>7.2f}%  {range_p:>7.2f}%")

    # 5. Analyze by wheel outcome
    print(f"\n5. Analyzing ranges by wheel outcome...")

    # Load wheel targets
    df_wheel = pd.read_parquet('wheel_targets_qqq.parquet')

    # Merge with weekly ranges
    df_weekly_indexed = df_weekly.set_index('date')
    df_analysis = df_weekly_indexed.join(df_wheel, how='inner')

    print(f"\n   Weeks with wheel targets: {len(df_analysis)}")

    # Analyze by class
    for class_id, class_name in [(-1, 'UP (PUT)'), (0, 'SIDEWAYS (IC)'), (1, 'DOWN (CALL)')]:
        class_data = df_analysis[df_analysis['wheel_target'] == class_id]

        if len(class_data) > 0:
            print(f"\n   {class_name} weeks ({len(class_data)} weeks):")
            print(f"     High%:  mean={class_data['high_pct'].mean():.2f}%, "
                  f"median={class_data['high_pct'].median():.2f}%, "
                  f"max={class_data['high_pct'].max():.2f}%")
            print(f"     Low%:   mean={class_data['low_pct'].mean():.2f}%, "
                  f"median={class_data['low_pct'].median():.2f}%, "
                  f"min={class_data['low_pct'].min():.2f}%")
            print(f"     Range%: mean={class_data['range_pct'].mean():.2f}%, "
                  f"median={class_data['range_pct'].median():.2f}%")

    # 6. Recommend TP/SL levels
    print(f"\n6. Recommending TP/SL levels...")

    # Calculate recommendations based on statistics
    avg_range = df_weekly['range_pct'].mean()
    median_range = df_weekly['range_pct'].median()
    std_range = df_weekly['range_pct'].std()

    # For wheel strategy, we need:
    # - TAKE_PROFIT: Price move that captures most of the weekly range
    # - STOP_LOSS: Price move that indicates we're wrong

    # Conservative: 50% of median range
    tp_conservative = median_range * 0.5
    # Moderate: 75% of median range
    tp_moderate = median_range * 0.75
    # Aggressive: 100% of median range
    tp_aggressive = median_range

    # Stop loss should be tighter than TP for positive expectancy
    # Use 1 std of downside move
    sl_conservative = abs(df_weekly['low_pct'].mean() - df_weekly['low_pct'].std()) * 0.5
    sl_moderate = abs(df_weekly['low_pct'].mean() - df_weekly['low_pct'].std()) * 0.75
    sl_aggressive = abs(df_weekly['low_pct'].mean() - df_weekly['low_pct'].std())

    print(f"\n   TAKE-PROFIT Recommendations (% from entry):")
    print(f"     Conservative: {tp_conservative:.2f}% (50% of median weekly range)")
    print(f"     Moderate:     {tp_moderate:.2f}% (75% of median weekly range)")
    print(f"     Aggressive:   {tp_aggressive:.2f}% (100% of median weekly range)")

    print(f"\n   STOP-LOSS Recommendations (% from entry):")
    print(f"     Conservative: {sl_conservative:.2f}% (0.5x adverse move)")
    print(f"     Moderate:     {sl_moderate:.2f}% (0.75x adverse move)")
    print(f"     Aggressive:   {sl_aggressive:.2f}% (1.0x adverse move)")

    # Calculate win rates at different TP/SL combinations
    print(f"\n7. Simulating win rates at different TP/SL combinations...")

    simulation_results = []

    for tp_name, tp_pct in [('Conservative', tp_conservative),
                            ('Moderate', tp_moderate),
                            ('Aggressive', tp_aggressive)]:
        for sl_name, sl_pct in [('Conservative', sl_conservative),
                                ('Moderate', sl_moderate),
                                ('Aggressive', sl_aggressive)]:

            # Simulate for each action
            for action, target_class in [('SELL_PUT', -1),
                                         ('IRON_CONDOR', 0),
                                         ('SELL_CALL', 1)]:
                # Get weeks for this target class
                class_weeks = df_analysis[df_analysis['wheel_target'] == target_class]

                if len(class_weeks) == 0:
                    continue

                wins = 0
                total = len(class_weeks)

                for _, week in class_weeks.iterrows():
                    if action == 'SELL_PUT':
                        # Win if price goes UP (we sold puts)
                        # TP: high_pct reaches tp_pct
                        # SL: low_pct reaches -sl_pct
                        if week['high_pct'] >= tp_pct:
                            wins += 1  # Hit TP
                        elif week['low_pct'] <= -sl_pct:
                            wins += 0  # Hit SL (loss)
                        else:
                            # Neither hit - check Friday close
                            if week['close_pct'] > 0:
                                wins += 1  # Profit at close

                    elif action == 'SELL_CALL':
                        # Win if price goes DOWN (we sold calls)
                        # TP: low_pct reaches -tp_pct
                        # SL: high_pct reaches sl_pct
                        if week['low_pct'] <= -tp_pct:
                            wins += 1  # Hit TP
                        elif week['high_pct'] >= sl_pct:
                            wins += 0  # Hit SL (loss)
                        else:
                            # Neither hit - check Friday close
                            if week['close_pct'] < 0:
                                wins += 1  # Profit at close

                    elif action == 'IRON_CONDOR':
                        # Win if price stays SIDEWAYS
                        # TP: close within range (no TP hit, just collect premium)
                        # SL: price moves too far in either direction
                        if week['high_pct'] >= sl_pct or week['low_pct'] <= -sl_pct:
                            wins += 0  # Hit SL (loss)
                        else:
                            wins += 1  # Within range, collect premium

                win_rate = wins / total * 100
                simulation_results.append({
                    'tp_level': tp_name,
                    'sl_level': sl_name,
                    'tp_pct': tp_pct,
                    'sl_pct': sl_pct,
                    'action': action,
                    'wins': wins,
                    'total': total,
                    'win_rate': win_rate
                })

    df_sim = pd.DataFrame(simulation_results)

    print(f"\n   Win Rate Simulation Results:")
    print(f"   {'TP':<12} {'SL':<12} {'Action':<15} {'Win Rate':<10} {'Wins':<8}")
    print(f"   {'-'*60}")

    # Find best configuration for each action
    best_configs = {}
    for action in ['SELL_PUT', 'IRON_CONDOR', 'SELL_CALL']:
        action_data = df_sim[df_sim['action'] == action].copy()
        if len(action_data) > 0:
            best_row = action_data.loc[action_data['win_rate'].idxmax()]
            best_configs[action] = best_row
            print(f"   {best_row['tp_level']:<12} {best_row['sl_level']:<12} "
                  f"{best_row['action']:<15} {best_row['win_rate']:>5.1f}%     "
                  f"{best_row['wins']:>3}/{best_row['total']:>3}")

    # 8. Final recommendations
    print(f"\n8. Final TP/SL Recommendations...")

    # Use moderate-aggressive combo based on simulation
    recommended_tp = tp_moderate
    recommended_sl = sl_moderate

    print(f"\n   RECOMMENDED LEVELS:")
    print(f"   Take-Profit:  {recommended_tp:.2f}%")
    print(f"   Stop-Loss:    {recommended_sl:.2f}%")
    print(f"   Risk/Reward:  1:{recommended_tp/recommended_sl:.2f}")

    # Calculate expected hit rates
    print(f"\n   Expected Hit Rates (historical):")

    # TP hit rate
    tp_hit_rate = (df_weekly['high_pct'] >= recommended_tp).sum() / len(df_weekly) * 100
    print(f"   PUT TP hit rate:  {tp_hit_rate:.1f}% (weeks where high >= {recommended_tp:.2f}%)")

    sl_hit_rate = (df_weekly['low_pct'] <= -recommended_sl).sum() / len(df_weekly) * 100
    print(f"   PUT SL hit rate:  {sl_hit_rate:.1f}% (weeks where low <= -{recommended_sl:.2f}%)")

    # 9. Save to file
    print(f"\n9. Saving TP/SL configuration...")

    config = {
        'symbol': symbol,
        'data_period': {
            'start': str(df.index.min().date()),
            'end': str(df.index.max().date()),
            'total_weeks': len(df_weekly)
        },
        'statistics': {
            'avg_weekly_range_pct': float(avg_range),
            'median_weekly_range_pct': float(median_range),
            'std_weekly_range_pct': float(std_range)
        },
        'recommended_levels': {
            'take_profit_pct': float(recommended_tp),
            'stop_loss_pct': float(recommended_sl),
            'risk_reward_ratio': float(recommended_tp / recommended_sl)
        },
        'alternative_levels': {
            'conservative': {
                'take_profit_pct': float(tp_conservative),
                'stop_loss_pct': float(sl_conservative)
            },
            'moderate': {
                'take_profit_pct': float(tp_moderate),
                'stop_loss_pct': float(sl_moderate)
            },
            'aggressive': {
                'take_profit_pct': float(tp_aggressive),
                'stop_loss_pct': float(sl_aggressive)
            }
        },
        'percentiles': {str(p): {
            'high_pct': float(v['high_pct']),
            'low_pct': float(v['low_pct']),
            'range_pct': float(v['range_pct'])
        } for p, v in percentile_data.items()},
        'best_configurations': {
            action: {
                'tp_level': str(row['tp_level']),
                'sl_level': str(row['sl_level']),
                'tp_pct': float(row['tp_pct']),
                'sl_pct': float(row['sl_pct']),
                'win_rate': float(row['win_rate']),
                'wins': int(row['wins']),
                'total': int(row['total'])
            } for action, row in best_configs.items()
        }
    }

    output_path = 'wheel_tp_sl_config.json'
    with open(output_path, 'w') as f:
        json.dump(config, f, indent=2)

    print(f"   ✓ Saved to {output_path}")

    # 10. Summary
    print(f"\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print(f"\n📊 Analysis based on {len(df_weekly)} weeks of {symbol} data")
    print(f"\n🎯 Recommended Levels:")
    print(f"  Take-Profit:  {recommended_tp:.2f}%")
    print(f"  Stop-Loss:    {recommended_sl:.2f}%")
    print(f"  R/R Ratio:    1:{recommended_tp/recommended_sl:.2f}")
    print(f"\n📁 Configuration saved to: {output_path}")
    print(f"\n✅ Ready for paper trading!")

    return config


if __name__ == '__main__':
    import sys

    db_path = sys.argv[1] if len(sys.argv) > 1 else 'db/sentiment_data.db'

    result = calculate_tp_sl_levels(db_path=db_path)

    if result:
        print("\n✓ TP/SL calculation complete!")
    else:
        print("\n✗ TP/SL calculation failed!")
