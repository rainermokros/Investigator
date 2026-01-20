#!/usr/bin/env python3
"""
V4 Unified Training Dataset Creation

Combines:
- 40 new features (RAW) from new_features_daily
- 63 WoE features from trades_features_woe_daily and iv_features_woe_daily
- Targets from model_targets

Creates: training_features_unified table with ~103 features + target
For SPY, QQQ, IWM symbols only (as used in model_targets)
"""

import sys
import sqlite3
import pandas as pd
from pathlib import Path
from datetime import datetime

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def create_unified_training_view(conn):
    """
    Create unified training dataset combining all features and targets.
    """

    print("\n" + "="*70)
    print("CREATING UNIFIED TRAINING DATASET")
    print("="*70)

    # Get symbols from model_targets
    query = "SELECT DISTINCT symbol FROM model_targets"
    df_symbols = pd.read_sql_query(query, conn)
    symbols = df_symbols['symbol'].tolist()
    print(f"Found {len(symbols)} symbols in model_targets: {symbols}")

    all_training_dfs = []

    for symbol in symbols:
        print(f"\nProcessing {symbol}...")

        # 1. Load 40 new features (RAW)
        query = """
            SELECT *
            FROM new_features_daily
            WHERE symbol = ?
            ORDER BY date
        """
        df_new = pd.read_sql_query(query, conn, params=(symbol,))
        df_new['date'] = pd.to_datetime(df_new['date'])

        if len(df_new) == 0:
            print(f"  ⚠ No new features for {symbol}")
            continue

        print(f"  Loaded {len(df_new)} rows from new_features_daily")
        print(f"  New features (RAW): {len(df_new.columns) - 2}")

        # 2. Load WoE features from trades
        query = """
            SELECT *
            FROM trades_features_woe_daily
            WHERE symbol = ?
            ORDER BY date
        """
        df_woe_trades = pd.read_sql_query(query, conn, params=(symbol,))
        df_woe_trades['date'] = pd.to_datetime(df_woe_trades['date'])

        # Get only WoE columns (exclude metadata)
        woe_cols_trades = [c for c in df_woe_trades.columns if c.endswith('_woe')]
        df_woe_trades = df_woe_trades[['date', 'symbol'] + woe_cols_trades]

        print(f"  Loaded {len(df_woe_trades)} rows from trades_features_woe_daily")
        print(f"  WoE features (trades): {len(woe_cols_trades)}")

        # 3. Load WoE features from IV
        query = """
            SELECT *
            FROM iv_features_woe_daily
            WHERE symbol = ?
            ORDER BY date
        """
        df_woe_iv = pd.read_sql_query(query, conn, params=(symbol,))
        df_woe_iv['date'] = pd.to_datetime(df_woe_iv['date'])

        # Get only WoE columns (exclude metadata)
        woe_cols_iv = [c for c in df_woe_iv.columns if c.endswith('_woe')]
        df_woe_iv = df_woe_iv[['date'] + woe_cols_iv]

        print(f"  Loaded {len(df_woe_iv)} rows from iv_features_woe_daily")
        print(f"  WoE features (IV): {len(woe_cols_iv)}")

        # 4. Merge all features
        df_merged = pd.merge(df_new, df_woe_trades, on=['date', 'symbol'], how='inner')
        df_merged = pd.merge(df_merged, df_woe_iv, on='date', how='inner')

        print(f"  After merge: {len(df_merged)} rows")

        # 5. Load targets
        query = """
            SELECT date, target_value, target_type, z_score
            FROM model_targets
            WHERE symbol = ?
            AND target_value IS NOT NULL
            ORDER BY date
        """
        df_targets = pd.read_sql_query(query, conn, params=(symbol,))
        df_targets['date'] = pd.to_datetime(df_targets['date'])

        if len(df_targets) == 0:
            print(f"  ⚠ No targets for {symbol}")
            continue

        print(f"  Loaded {len(df_targets)} targets")

        # 6. Merge with targets
        df_final = pd.merge(df_merged, df_targets, on='date', how='inner')

        print(f"  Final dataset: {len(df_final)} rows")

        # Calculate feature counts
        new_feature_cols = [c for c in df_final.columns if c.startswith('momentum_') or c.startswith('trend_z_') or c.startswith('alpha_') or c.startswith('volume_ratio_')]
        woe_feature_cols = [c for c in df_final.columns if c.endswith('_woe')]

        print(f"  ✓ {symbol}: {len(df_final)} samples")
        print(f"    - New features (RAW): {len(new_feature_cols)}")
        print(f"    - WoE features: {len(woe_feature_cols)}")
        print(f"    - Total features: {len(new_feature_cols) + len(woe_feature_cols)}")

        all_training_dfs.append(df_final)

    # Combine all symbols
    if all_training_dfs:
        df_all = pd.concat(all_training_dfs, ignore_index=True)
        df_all['date'] = df_all['date'].dt.strftime('%Y-%m-%d')

        # Create table
        conn.execute("DROP TABLE IF EXISTS training_features_unified")
        df_all.to_sql('training_features_unified', conn, if_exists='replace', index=False)

        row_count = conn.execute("SELECT COUNT(*) FROM training_features_unified").fetchone()[0]
        col_count = len(df_all.columns)

        print(f"\n✓ training_features_unified: {row_count:,} rows, {col_count} columns")

        # Create index
        conn.execute("CREATE INDEX IF NOT EXISTS idx_training_unified_symbol_date ON training_features_unified(symbol, date)")
        conn.commit()

        return row_count
    else:
        print("\n✗ No training data created")
        return 0


def print_summary_statistics(conn):
    """Print summary statistics for the unified training dataset."""

    print("\n" + "="*70)
    print("TRAINING DATASET SUMMARY")
    print("="*70)

    # Total samples
    query = "SELECT COUNT(*) as count FROM training_features_unified"
    df = pd.read_sql_query(query, conn)
    total_samples = df['count'].iloc[0]
    print(f"\nTotal samples: {total_samples:,}")

    # Samples per symbol
    query = """
        SELECT symbol, COUNT(*) as count
        FROM training_features_unified
        GROUP BY symbol
        ORDER BY symbol
    """
    df = pd.read_sql_query(query, conn)
    print("\nSamples per symbol:")
    for _, row in df.iterrows():
        print(f"  {row['symbol']}: {row['count']:,}")

    # Target distribution
    query = """
        SELECT target_type, COUNT(*) as count
        FROM training_features_unified
        GROUP BY target_type
        ORDER BY target_type
    """
    df = pd.read_sql_query(query, conn)
    print("\nTarget distribution:")
    for _, row in df.iterrows():
        pct = (row['count'] / total_samples) * 100
        print(f"  {row['target_type']}: {row['count']:,} ({pct:.1f}%)")

    # Feature counts
    query = "SELECT * FROM training_features_unified LIMIT 1"
    df_sample = pd.read_sql_query(query, conn)

    new_features = [c for c in df_sample.columns if c.startswith('momentum_') or c.startswith('trend_z_') or c.startswith('alpha_') or c.startswith('volume_ratio_')]
    woe_features = [c for c in df_sample.columns if c.endswith('_woe')]

    print("\nFeature breakdown:")
    print(f"  New features (RAW): {len(new_features)}")
    print(f"  WoE features: {len(woe_features)}")
    print(f"  Total features: {len(new_features) + len(woe_features)}")

    # Date range
    query = """
        SELECT
            MIN(date) as min_date,
            MAX(date) as max_date
        FROM training_features_unified
    """
    df = pd.read_sql_query(query, conn)
    print(f"\nDate range: {df['min_date'].iloc[0]} to {df['max_date'].iloc[0]}")


def main():
    db_path = "db/sentiment_data.db"

    print("="*70)
    print("V4 UNIFIED TRAINING DATASET CREATION")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    conn = sqlite3.connect(db_path)
    try:
        # Create unified training dataset
        row_count = create_unified_training_view(conn)

        if row_count > 0:
            # Print summary statistics
            print_summary_statistics(conn)

            print("\n" + "="*70)
            print("UNIFIED TRAINING DATASET CREATED")
            print("="*70)

            print(f"\n✓ training_features_unified table created")
            print(f"✓ All features pre-calculated in database")
            print(f"✓ No runtime calculations needed during training")
            print(f"✓ Ready for model training")
            print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        else:
            print("\n✗ No training data created - check data availability")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
