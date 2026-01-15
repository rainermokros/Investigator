#!/usr/bin/env python3
"""
V4 Z-Score Feature Normalization

Pre-calculates z-score normalized features for all daily feature tables.
Uses 126-day rolling window (6 months) per symbol.

Creates:
- trades_features_z_daily
- iv_features_z_daily
- hv_features_z_daily
- spread_features_z_daily

All transformations stored in database - no runtime calculations needed.
"""

import sys
import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import List, Tuple

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def create_zscore_tables(conn):
    """
    Create z-score normalized feature tables.

    For each feature per symbol:
    - Calculate 126-day rolling mean
    - Calculate 126-day rolling std
    - z_score = (value - mean) / std
    """

    print("\n" + "="*70)
    print("Z-SCORE FEATURE NORMALIZATION")
    print("="*70)
    print("Window: 126 days (6 months)")
    print("Method: Per-symbol rolling statistics\n")

    # ========================================================================
    # 1. TRADES Features Z-Score
    # ========================================================================
    print("1. Normalizing trades_features_daily...")
    start = datetime.now()

    # Get all feature columns (exclude metadata)
    query = "SELECT * FROM trades_features_daily LIMIT 1"
    df_sample = pd.read_sql_query(query, conn)
    meta_cols = ['symbol', 'date', 'close', 'volume', 'open', 'high', 'low', 'average', 'barCount']
    feature_cols = [c for c in df_sample.columns if c not in meta_cols]

    print(f"   Features to normalize: {len(feature_cols)}")

    # Load all data
    query = "SELECT * FROM trades_features_daily ORDER BY symbol, date"
    df = pd.read_sql_query(query, conn)
    df['date'] = pd.to_datetime(df['date'])

    # Calculate z-scores per symbol
    zscore_dfs = []
    for symbol in df['symbol'].unique():
        symbol_df = df[df['symbol'] == symbol].copy()
        symbol_df = symbol_df.sort_values('date')

        for col in feature_cols:
            # Rolling statistics with 126-day window
            rolling_mean = symbol_df[col].rolling(window=126, min_periods=60).mean().shift(1)
            rolling_std = symbol_df[col].rolling(window=126, min_periods=60).std().shift(1)

            # Z-score
            symbol_df[f'{col}_z'] = (symbol_df[col] - rolling_mean) / rolling_std

            # Replace inf/nan with 0
            symbol_df[f'{col}_z'] = symbol_df[f'{col}_z'].replace([np.inf, -np.inf], 0).fillna(0)

        zscore_dfs.append(symbol_df)

    df_z = pd.concat(zscore_dfs, ignore_index=True)

    # Drop original feature columns, keep only z-scores + metadata
    cols_to_keep = meta_cols + [f'{c}_z' for c in feature_cols]
    df_z = df_z[cols_to_keep]

    # Create table
    conn.execute("DROP TABLE IF EXISTS trades_features_z_daily")

    # Insert data
    df_z.to_sql('trades_features_z_daily', conn, if_exists='replace', index=False)

    elapsed = (datetime.now() - start).total_seconds()
    row_count = conn.execute("SELECT COUNT(*) FROM trades_features_z_daily").fetchone()[0]
    print(f"   ✓ trades_features_z_daily: {row_count:,} rows in {elapsed:.1f}s")

    # Create index
    conn.execute("CREATE INDEX IF NOT EXISTS idx_trades_z_symbol_date ON trades_features_z_daily(symbol, date)")
    conn.commit()

    # ========================================================================
    # 2. IV Features Z-Score
    # ========================================================================
    print("\n2. Normalizing iv_features_daily...")
    start = datetime.now()

    query = "SELECT * FROM iv_features_daily LIMIT 1"
    df_sample = pd.read_sql_query(query, conn)
    meta_cols = ['symbol', 'date', 'iv_close', 'iv_open', 'iv_high', 'iv_low']
    feature_cols = [c for c in df_sample.columns if c not in meta_cols]

    print(f"   Features to normalize: {len(feature_cols)}")

    query = "SELECT * FROM iv_features_daily ORDER BY symbol, date"
    df = pd.read_sql_query(query, conn)
    df['date'] = pd.to_datetime(df['date'])

    zscore_dfs = []
    for symbol in df['symbol'].unique():
        symbol_df = df[df['symbol'] == symbol].copy()
        symbol_df = symbol_df.sort_values('date')

        for col in feature_cols:
            rolling_mean = symbol_df[col].rolling(window=126, min_periods=60).mean().shift(1)
            rolling_std = symbol_df[col].rolling(window=126, min_periods=60).std().shift(1)
            symbol_df[f'{col}_z'] = (symbol_df[col] - rolling_mean) / rolling_std
            symbol_df[f'{col}_z'] = symbol_df[f'{col}_z'].replace([np.inf, -np.inf], 0).fillna(0)

        zscore_dfs.append(symbol_df)

    df_z = pd.concat(zscore_dfs, ignore_index=True)
    cols_to_keep = meta_cols + [f'{c}_z' for c in feature_cols]
    df_z = df_z[cols_to_keep]

    conn.execute("DROP TABLE IF EXISTS iv_features_z_daily")
    df_z.to_sql('iv_features_z_daily', conn, if_exists='replace', index=False)

    elapsed = (datetime.now() - start).total_seconds()
    row_count = conn.execute("SELECT COUNT(*) FROM iv_features_z_daily").fetchone()[0]
    print(f"   ✓ iv_features_z_daily: {row_count:,} rows in {elapsed:.1f}s")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_iv_z_symbol_date ON iv_features_z_daily(symbol, date)")
    conn.commit()

    # ========================================================================
    # 3. HV Features Z-Score
    # ========================================================================
    print("\n3. Normalizing hv_features_daily...")
    start = datetime.now()

    query = "SELECT * FROM hv_features_daily LIMIT 1"
    df_sample = pd.read_sql_query(query, conn)
    meta_cols = ['symbol', 'date']
    feature_cols = [c for c in df_sample.columns if c not in meta_cols]

    print(f"   Features to normalize: {len(feature_cols)}")

    query = "SELECT * FROM hv_features_daily ORDER BY symbol, date"
    df = pd.read_sql_query(query, conn)
    df['date'] = pd.to_datetime(df['date'])

    zscore_dfs = []
    for symbol in df['symbol'].unique():
        symbol_df = df[df['symbol'] == symbol].copy()
        symbol_df = symbol_df.sort_values('date')

        for col in feature_cols:
            rolling_mean = symbol_df[col].rolling(window=126, min_periods=60).mean().shift(1)
            rolling_std = symbol_df[col].rolling(window=126, min_periods=60).std().shift(1)
            symbol_df[f'{col}_z'] = (symbol_df[col] - rolling_mean) / rolling_std
            symbol_df[f'{col}_z'] = symbol_df[f'{col}_z'].replace([np.inf, -np.inf], 0).fillna(0)

        zscore_dfs.append(symbol_df)

    df_z = pd.concat(zscore_dfs, ignore_index=True)
    cols_to_keep = meta_cols + [f'{c}_z' for c in feature_cols]
    df_z = df_z[cols_to_keep]

    conn.execute("DROP TABLE IF EXISTS hv_features_z_daily")
    df_z.to_sql('hv_features_z_daily', conn, if_exists='replace', index=False)

    elapsed = (datetime.now() - start).total_seconds()
    row_count = conn.execute("SELECT COUNT(*) FROM hv_features_z_daily").fetchone()[0]
    print(f"   ✓ hv_features_z_daily: {row_count:,} rows in {elapsed:.1f}s")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_hv_z_symbol_date ON hv_features_z_daily(symbol, date)")
    conn.commit()

    # ========================================================================
    # 4. SPREAD Features Z-Score
    # ========================================================================
    print("\n4. Normalizing spread_features_daily...")
    start = datetime.now()

    query = "SELECT * FROM spread_features_daily LIMIT 1"
    df_sample = pd.read_sql_query(query, conn)
    meta_cols = ['date']
    feature_cols = [c for c in df_sample.columns if c not in meta_cols]

    print(f"   Features to normalize: {len(feature_cols)}")
    print("   Note: Spreads are market-wide, not per-symbol")

    query = "SELECT * FROM spread_features_daily ORDER BY date"
    df = pd.read_sql_query(query, conn)
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date')

    for col in feature_cols:
        rolling_mean = df[col].rolling(window=126, min_periods=60).mean().shift(1)
        rolling_std = df[col].rolling(window=126, min_periods=60).std().shift(1)
        df[f'{col}_z'] = (df[col] - rolling_mean) / rolling_std
        df[f'{col}_z'] = df[f'{col}_z'].replace([np.inf, -np.inf], 0).fillna(0)

    cols_to_keep = meta_cols + [f'{c}_z' for c in feature_cols]
    df_z = df[cols_to_keep]

    conn.execute("DROP TABLE IF EXISTS spread_features_z_daily")
    df_z.to_sql('spread_features_z_daily', conn, if_exists='replace', index=False)

    elapsed = (datetime.now() - start).total_seconds()
    row_count = conn.execute("SELECT COUNT(*) FROM spread_features_z_daily").fetchone()[0]
    print(f"   ✓ spread_features_z_daily: {row_count:,} rows in {elapsed:.1f}s")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_spread_z_date ON spread_features_z_daily(date)")
    conn.commit()

    print("\n" + "="*70)
    print("Z-SCORE NORMALIZATION COMPLETE")
    print("="*70)

    # Print summary
    tables = [
        'trades_features_z_daily',
        'iv_features_z_daily',
        'hv_features_z_daily',
        'spread_features_z_daily'
    ]

    print("\nCreated tables:")
    for table in tables:
        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        cols = conn.execute(f"PRAGMA table_info({table})").fetchall()
        print(f"  {table}: {count:,} rows, {len(cols)} columns")


def main():
    db_path = "db/sentiment_data.db"

    print("="*70)
    print("V4 Z-SCORE FEATURE NORMALIZATION")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    conn = sqlite3.connect(db_path)
    try:
        create_zscore_tables(conn)

        print(f"\n✓ All z-score normalized features stored in database")
        print(f"✓ No runtime calculations needed during training")
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
