#!/usr/bin/env python3
"""
Generate Wheel Strategy Target from QQQ Historical Data

Creates a 3-class classification target for wheel strategy:
- Class -1: BULLISH (UP) → PUT sellers win
- Class 0: SIDEWAYS (NEUTRAL) → Iron condor wins
- Class 1: BEARISH (DOWN) → CALL sellers win

Threshold: ±1.0% (empirically determined for balanced distribution)
"""

import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta


def create_wheel_targets(
    db_path='db/sentiment_data.db',
    symbol='QQQ',
    what_to_show='TRADES',
    threshold=0.01,  # ±1.0%
    output_path='wheel_targets_qqq.parquet'
):
    """
    Calculate wheel_target for each week from QQQ price data.

    Args:
        db_path: Path to SQLite database
        symbol: Stock symbol (QQQ)
        what_to_show: Data type (TRADES)
        threshold: Price change threshold for classification
        output_path: Where to save the results

    Returns:
        DataFrame with wheel_target for each week
    """

    print("="*70)
    print("WHEEL TARGET GENERATOR")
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

    # 2. Filter for complete Monday-Friday weeks
    print(f"\n2. Identifying complete Monday-Friday weeks...")

    df['day_of_week'] = df.index.dayofweek  # 0 = Monday, 4 = Friday

    # Find all Mondays
    mondays = df[df['day_of_week'] == 0]

    weekly_data = []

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
            friday_bars = df[df.index.date == friday_date.date()]

            if len(friday_bars) > 0:
                # Get last available close price for Friday
                friday_close = friday_bars['close'].iloc[-1]

                # Calculate weekly return
                weekly_return = (friday_close - monday_open) / monday_open

                # Classify
                if weekly_return > threshold:
                    wheel_class = -1  # BULLISH (UP)
                    class_name = 'UP (PUT premium)'
                elif weekly_return < -threshold:
                    wheel_class = 1   # BEARISH (DOWN)
                    class_name = 'DOWN (CALL premium)'
                else:
                    wheel_class = 0   # SIDEWAYS (NEUTRAL)
                    class_name = 'SIDEWAYS (Iron Condor)'

                weekly_data.append({
                    'date': monday_date,
                    'monday_open': monday_open,
                    'friday_close': friday_close,
                    'weekly_return': weekly_return,
                    'weekly_return_pct': weekly_return * 100,
                    'wheel_target': wheel_class,
                    'class_name': class_name
                })

    df_weekly = pd.DataFrame(weekly_data)
    df_weekly = df_weekly.set_index('date')

    print(f"   ✓ Found {len(df_weekly)} complete weeks")

    # 3. Analyze distribution
    print(f"\n3. Wheel Target Distribution (threshold = ±{threshold*100:.1f}%):")

    class_counts = df_weekly['wheel_target'].value_counts().sort_index()
    total_weeks = len(df_weekly)

    for class_id, count in class_counts.items():
        percentage = count / total_weeks * 100
        if class_id == -1:
            label = "Class -1 (UP)"
        elif class_id == 0:
            label = "Class 0 (SIDEWAYS)"
        else:
            label = "Class 1 (DOWN)"

        print(f"   {label:20} {count:4} weeks ({percentage:5.1f}%)")

    # Calculate balance score
    p_up = class_counts.get(-1, 0) / total_weeks
    p_sideways = class_counts.get(0, 0) / total_weeks
    p_down = class_counts.get(1, 0) / total_weeks
    balance_score = np.std([p_up, p_sideways, p_down])

    print(f"\n   Balance score: {balance_score:.4f} (lower is better)")
    print(f"   Ideal: 0.3333 each (perfect 1/3 distribution)")

    # 4. Save results
    print(f"\n4. Saving wheel targets...")

    # Save just the target column
    df_output = df_weekly[['wheel_target']].copy()
    df_output.to_parquet(output_path)

    print(f"   ✓ Saved to {output_path}")
    print(f"   Shape: {df_output.shape}")

    # 5. Summary statistics
    print(f"\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print(f"Total weeks: {total_weeks}")
    print(f"Threshold: ±{threshold*100:.1f}%")
    print(f"\nClass Distribution:")
    print(f"  Class -1 (UP):      {class_counts.get(-1, 0):4} weeks ({p_up*100:.1f}%)")
    print(f"  Class 0 (SIDEWAYS): {class_counts.get(0, 0):4} weeks ({p_sideways*100:.1f}%)")
    print(f"  Class 1 (DOWN):    {class_counts.get(1, 0):4} weeks ({p_down*100:.1f}%)")
    print(f"\nOutput file: {output_path}")
    print(f"Next step: Merge with feature data")

    return df_weekly


if __name__ == '__main__':
    import sys

    db_path = sys.argv[1] if len(sys.argv) > 1 else 'db/sentiment_data.db'
    output_path = sys.argv[2] if len(sys.argv) > 2 else 'wheel_targets_qqq.parquet'

    result = create_wheel_targets(
        db_path=db_path,
        output_path=output_path
    )

    if result is not None:
        print("\n✓ Wheel target generation complete!")
    else:
        print("\n✗ Wheel target generation failed!")
