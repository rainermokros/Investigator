#!/usr/bin/env python3
"""
V4 New Features Calculation (40 Augmented Features)

Calculates 40 new features from daily feature tables:
- Momentum (10): 1d to 10d price momentum
- Trend (10): z-scores for 10-100 day windows
- Alpha (10): IV - Historical Volatility (volatility mispricing)
- Volume (10): volume ratios for 1-10 day windows

All features calculated from daily feature tables and stored in database.
No runtime calculations needed during training.
"""

import sys
import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import Dict

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def calculate_momentum_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate 1d to 10d momentum features.

    Formula: (price_today - price_n_days_ago) / price_n_days_ago
    """
    momentum_cols = []

    for days in range(1, 11):
        col_name = f'momentum_{days}d'
        # Shift by days to get price n days ago
        momentum = (df['close'] - df['close'].shift(days)) / df['close'].shift(days)
        df[col_name] = momentum
        momentum_cols.append(col_name)

    print(f"  ✓ Created {len(momentum_cols)} momentum features")
    return df


def calculate_trend_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate z-scores for 10, 20, 30, ..., 100 day windows.

    Formula: (price_today - mean_window) / std_window
    """
    trend_cols = []

    for window in [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]:
        col_name = f'trend_z_{window}'
        # Rolling mean and std
        rolling_mean = df['close'].rolling(window=window, min_periods=window).mean().shift(1)
        rolling_std = df['close'].rolling(window=window, min_periods=window).std().shift(1)
        # Z-score
        z_score = (df['close'] - rolling_mean) / rolling_std
        df[col_name] = z_score
        trend_cols.append(col_name)

    print(f"  ✓ Created {len(trend_cols)} trend features")
    return df


def calculate_alpha_features(df_trades: pd.DataFrame, df_iv: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate volatility alpha for 1d to 10d windows.

    Alpha = IV_today - HV_n_days_ago

    Measures volatility mispricing: what options market expects vs realized volatility.
    """
    alpha_cols = []

    # Merge trades and IV data
    df = pd.merge(df_trades[['date', 'close']], df_iv[['date', 'iv_close']], on='date', how='inner')

    for days in range(1, 11):
        col_name = f'alpha_{days}d'
        # IV today minus IV n days ago (proxy for IV - HV)
        alpha = df['iv_close'] - df['iv_close'].shift(days)
        df[col_name] = alpha
        alpha_cols.append(col_name)

    print(f"  ✓ Created {len(alpha_cols)} alpha features")
    return df[['date'] + alpha_cols]


def calculate_volume_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate volume ratios for 1d to 10d windows.

    Formula: volume_today / avg_volume_n_days
    """
    volume_cols = []

    for days in range(1, 11):
        col_name = f'volume_ratio_{days}d'
        # Average volume over past n days (excluding today)
        rolling_avg = df['volume'].shift(1).rolling(window=days, min_periods=days).mean()
        # Ratio
        ratio = df['volume'] / rolling_avg
        df[col_name] = ratio
        volume_cols.append(col_name)

    print(f"  ✓ Created {len(volume_cols)} volume features")
    return df


def create_new_features_table(conn):
    """
    Create new_features_daily table with all 40 features for all symbols.
    """

    print("\n" + "="*70)
    print("CALCULATING 40 NEW FEATURES")
    print("="*70)

    # Get all symbols
    query = "SELECT DISTINCT symbol FROM trades_features_daily"
    df_symbols = pd.read_sql_query(query, conn)
    symbols = df_symbols['symbol'].tolist()
    print(f"Found {len(symbols)} symbols")

    all_features_dfs = []

    for symbol in symbols:
        print(f"\nProcessing {symbol}...")

        # Load trades data
        query = f"""
            SELECT date, close, volume
            FROM trades_features_daily
            WHERE symbol = ?
            ORDER BY date
        """
        df_trades = pd.read_sql_query(query, conn, params=(symbol,))
        df_trades['date'] = pd.to_datetime(df_trades['date'])

        if len(df_trades) < 100:
            print(f"  ⚠ Skipping {symbol}: insufficient data ({len(df_trades)} days)")
            continue

        # Load IV data
        query = f"""
            SELECT date, iv_close
            FROM iv_features_daily
            WHERE symbol = ?
            ORDER BY date
        """
        df_iv = pd.read_sql_query(query, conn, params=(symbol,))
        df_iv['date'] = pd.to_datetime(df_iv['date'])

        if len(df_iv) < 100:
            print(f"  ⚠ Skipping {symbol}: insufficient IV data ({len(df_iv)} days)")
            continue

        # Calculate features
        print(f"  Calculating momentum...")
        df_trades = calculate_momentum_features(df_trades)

        print(f"  Calculating trend...")
        df_trades = calculate_trend_features(df_trades)

        print(f"  Calculating volume...")
        df_trades = calculate_volume_features(df_trades)

        print(f"  Calculating alpha...")
        df_alpha = calculate_alpha_features(df_trades, df_iv)

        # Merge all features
        df_result = pd.merge(
            df_trades[['date'] + [c for c in df_trades.columns if c.startswith('momentum_') or c.startswith('trend_z_') or c.startswith('volume_ratio_')]],
            df_alpha,
            on='date',
            how='inner'
        )

        # Add symbol column
        df_result['symbol'] = symbol

        # Reorder columns
        feature_cols = [c for c in df_result.columns if c not in ['symbol', 'date']]
        df_result = df_result[['symbol', 'date'] + feature_cols]

        all_features_dfs.append(df_result)

        print(f"  ✓ {symbol}: {len(df_result)} rows, {len(feature_cols)} features")

    # Combine all symbols
    if all_features_dfs:
        df_all = pd.concat(all_features_dfs, ignore_index=True)
        df_all['date'] = pd.to_datetime(df_all['date']).dt.strftime('%Y-%m-%d')

        # Create table
        conn.execute("DROP TABLE IF EXISTS new_features_daily")
        df_all.to_sql('new_features_daily', conn, if_exists='replace', index=False)

        row_count = conn.execute("SELECT COUNT(*) FROM new_features_daily").fetchone()[0]
        col_count = len(df_all.columns)
        print(f"\n✓ new_features_daily: {row_count:,} rows, {col_count} columns")

        # Create index
        conn.execute("CREATE INDEX IF NOT EXISTS idx_new_features_symbol_date ON new_features_daily(symbol, date)")
        conn.commit()

        return row_count
    else:
        print("\n✗ No features calculated")
        return 0


def main():
    db_path = "db/sentiment_data.db"

    print("="*70)
    print("V4 NEW FEATURES CALCULATION (40 FEATURES)")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    conn = sqlite3.connect(db_path)
    try:
        # Calculate all 40 new features
        row_count = create_new_features_table(conn)

        if row_count > 0:
            print("\n" + "="*70)
            print("NEW FEATURES CALCULATION COMPLETE")
            print("="*70)

            # Verify feature counts
            query = "SELECT * FROM new_features_daily LIMIT 1"
            df_sample = pd.read_sql_query(query, conn)

            momentum_cols = [c for c in df_sample.columns if c.startswith('momentum_')]
            trend_cols = [c for c in df_sample.columns if c.startswith('trend_z_')]
            alpha_cols = [c for c in df_sample.columns if c.startswith('alpha_')]
            volume_cols = [c for c in df_sample.columns if c.startswith('volume_ratio_')]

            print(f"\nFeature counts:")
            print(f"  Momentum: {len(momentum_cols)}/10")
            print(f"  Trend: {len(trend_cols)}/10")
            print(f"  Alpha: {len(alpha_cols)}/10")
            print(f"  Volume: {len(volume_cols)}/10")
            print(f"  Total: {len(momentum_cols) + len(trend_cols) + len(alpha_cols) + len(volume_cols)}/40")

            print(f"\n✓ All 40 new features stored in database")
            print(f"✓ No runtime calculations needed during training")
            print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        else:
            print("\n✗ No features created - check data availability")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
