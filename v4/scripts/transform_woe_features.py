#!/usr/bin/env python3
"""
V4 WoE Feature Transformation

Pre-calculates WoE (Weight of Evidence) transformed features for all selected features.
Loads OptBinning transformers from woe_bins table and applies them to z-score normalized features.

Creates:
- trades_features_woe_daily (100 selected features with WoE transformation)
- iv_features_woe_daily
- hv_features_woe_daily
- spread_features_woe_daily

All transformations stored in database - no runtime calculations needed.
"""

import sys
import sqlite3
import pandas as pd
import pickle
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List
import numpy as np

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def load_woe_transformers(conn) -> Dict[str, Dict]:
    """
    Load WoE transformers from woe_bins table.

    Returns:
        Dict mapping (symbol, feature_name) -> transformer object
    """
    query = """
        SELECT symbol, feature_name, binning_transformer, splits
        FROM woe_bins
    """

    df = pd.read_sql_query(query, conn)
    transformers = {}

    for _, row in df.iterrows():
        key = (row['symbol'], row['feature_name'])
        try:
            # Unpickle transformer
            transformer = pickle.loads(row['binning_transformer'])
            transformers[key] = {
                'transformer': transformer,
                'splits': json.loads(row['splits']) if row['splits'] else []
            }
        except Exception as e:
            print(f"    Warning: Could not load transformer for {key}: {e}")
            continue

    print(f"  Loaded {len(transformers)} WoE transformers")
    return transformers


def transform_features_to_woe(
    conn,
    table_name: str,
    woe_table_name: str,
    transformers: Dict,
    meta_cols: List[str]
):
    """
    Transform features to WoE using pre-fitted OptBinning transformers.

    Args:
        conn: Database connection
        table_name: Source table name (raw features)
        woe_table_name: Output WoE table name
        transformers: Dict of (symbol, feature) -> transformer
        meta_cols: Metadata columns to keep (symbol, date, etc.)
    """

    print(f"\nProcessing {table_name}...")

    # Load RAW features (not z-score) - WoE works on raw values
    query = f"SELECT * FROM {table_name}"
    df_raw = pd.read_sql_query(query, conn)
    df_raw['date'] = pd.to_datetime(df_raw['date'])

    # Get feature columns (exclude metadata)
    feature_cols = [c for c in df_raw.columns if c not in meta_cols]
    print(f"  Total raw features in {table_name}: {len(feature_cols)}")

    # Transform all features that have WoE transformers
    # (Don't filter by selected_features - that includes old features from obsolete views)
    selected_cols = feature_cols
    print(f"  Features to transform: {len(selected_cols)}")

    # Transform to WoE per symbol
    woe_dfs = []

    for symbol in df_raw['symbol'].unique():
        print(f"    Symbol: {symbol}")
        symbol_df = df_raw[df_raw['symbol'] == symbol].copy()

        # Create WoE columns
        woe_cols = {}
        for col in selected_cols:
            # Check if we have a transformer for this (symbol, feature)
            key = (symbol, col)
            if key not in transformers:
                continue

            transformer = transformers[key]['transformer']

            # Transform to WoE
            try:
                # Handle NaN values - fill with median for this symbol
                feature_values = symbol_df[col].copy()
                median_val = feature_values.median()
                feature_values = feature_values.fillna(median_val)

                # Apply WoE transformation
                woe_values = transformer.transform(feature_values.values)

                # Store in dict
                woe_cols[f'{col}_woe'] = woe_values

            except Exception as e:
                print(f"      Warning: Could not transform {col}: {e}")
                # Fill with 0 if transformation fails
                woe_cols[f'{col}_woe'] = 0

        # Create DataFrame for this symbol
        symbol_woe = pd.DataFrame({
            'symbol': symbol,
            'date': symbol_df['date'],
            **woe_cols
        })

        woe_dfs.append(symbol_woe)

    # Combine all symbols
    if woe_dfs:
        df_woe = pd.concat(woe_dfs, ignore_index=True)
        df_woe['date'] = pd.to_datetime(df_woe['date']).dt.strftime('%Y-%m-%d')

        # Create table
        conn.execute(f"DROP TABLE IF EXISTS {woe_table_name}")
        df_woe.to_sql(woe_table_name, conn, if_exists='replace', index=False)

        row_count = conn.execute(f"SELECT COUNT(*) FROM {woe_table_name}").fetchone()[0]
        col_count = len(df_woe.columns)
        print(f"  ✓ {woe_table_name}: {row_count:,} rows, {col_count} columns")

        # Create index
        conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{woe_table_name.replace('_daily', '')}_symbol_date ON {woe_table_name}(symbol, date)")
        conn.commit()

        return row_count
    else:
        print(f"  ✗ No data for {table_name}")
        return 0


def main():
    db_path = "db/sentiment_data.db"

    print("="*70)
    print("V4 WOE FEATURE TRANSFORMATION")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    conn = sqlite3.connect(db_path)
    try:
        # Load WoE transformers
        print("\nLoading WoE transformers from woe_bins...")
        transformers = load_woe_transformers(conn)

        if not transformers:
            print("✗ No WoE transformers found. Run optbinning_features.py first.")
            return

        # Transform each feature table
        print("\n" + "="*70)
        print("TRANSFORMING FEATURES TO WOE")
        print("="*70)

        # 1. TRADES features
        meta_cols = ['symbol', 'date', 'close', 'volume', 'open', 'high', 'low', 'average', 'barCount']
        transform_features_to_woe(
            conn,
            'trades_features_daily',
            'trades_features_woe_daily',
            transformers,
            meta_cols
        )

        # 2. IV features
        meta_cols = ['symbol', 'date', 'iv_close', 'iv_open', 'iv_high', 'iv_low']
        transform_features_to_woe(
            conn,
            'iv_features_daily',
            'iv_features_woe_daily',
            transformers,
            meta_cols
        )

        # 3. HV features
        meta_cols = ['symbol', 'date', 'hv_low', 'hv_high', 'hv_close', 'hv_open']
        transform_features_to_woe(
            conn,
            'hv_features_daily',
            'hv_features_woe_daily',
            transformers,
            meta_cols
        )

        print("\n" + "="*70)
        print("WOE TRANSFORMATION COMPLETE")
        print("="*70)

        # Print summary
        print("\nCreated WoE tables:")
        woe_tables = [
            'trades_features_woe_daily',
            'iv_features_woe_daily',
            'hv_features_woe_daily'
        ]

        for table in woe_tables:
            try:
                count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                symbols = conn.execute(f"SELECT COUNT(DISTINCT symbol) FROM {table}").fetchone()[0]
                print(f"  {table}: {count:,} rows, {symbols} symbols")
            except:
                print(f"  {table}: NOT CREATED")

        print(f"\n✓ All WoE transformed features stored in database")
        print(f"✓ No runtime calculations needed during training")
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
