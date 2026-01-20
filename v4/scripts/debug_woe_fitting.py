#!/usr/bin/env python3
"""
Debug script to investigate why all WoE transformers are failing.
"""

import sys
import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

def debug_woe_fitting():
    """Debug why WoE fitting is failing for all features."""
    db_path = "db/sentiment_data.db"

    print("="*70)
    print("WOE FITTING DEBUG")
    print("="*70)

    conn = sqlite3.connect(db_path)

    # 1. Check target distribution for each symbol
    print("\n1. TARGET DISTRIBUTION")
    print("-"*70)
    for target_symbol in ['SPY', 'QQQ', 'IWM']:
        query = """
            SELECT date, target_value
            FROM model_targets
            WHERE symbol = ?
            AND target_value IS NOT NULL
            ORDER BY date
        """
        df_targets = pd.read_sql_query(query, conn, params=(target_symbol,))
        df_targets['date'] = pd.to_datetime(df_targets['date'])

        print(f"\n{target_symbol}:")
        print(f"  Total targets: {len(df_targets)}")
        print(f"  Distribution: {df_targets['target_value'].value_counts().to_dict()}")
        print(f"  Unique values: {df_targets['target_value'].nunique()}")
        print(f"  Date range: {df_targets['date'].min()} to {df_targets['date'].max()}")

    # 2. Load features and check data quality
    print("\n\n2. FEATURE DATA QUALITY")
    print("-"*70)

    # Load trades features
    query = """
        SELECT symbol, date,
               IntraBaStrength, WickBodyRatio, UpperWick, LowerWick,
               PriceEfficiencyRatio, AverageDeviation, VolumeConcentration
        FROM trades_features_daily
        ORDER BY symbol, date
        LIMIT 10000
    """
    df_trades = pd.read_sql_query(query, conn)
    df_trades['date'] = pd.to_datetime(df_trades['date'])

    trades_features = [c for c in df_trades.columns if c not in ['symbol', 'date']]
    df_trades_wide = df_trades.pivot(index='date', columns='symbol', values=trades_features)
    df_trades_wide.columns = [f"{feat}_{sym}" for sym, feat in df_trades_wide.columns]

    # Check a few sample features
    print(f"\nSample features (first 5 from trades_features_daily):")
    for feat in df_trades_wide.columns[:5]:
        non_null = df_trades_wide[feat].notna().sum()
        null_pct = 100 * (1 - non_null / len(df_trades_wide))
        print(f"  {feat}: {non_null}/{len(df_trades_wide)} non-null ({100-null_pct:.1f}%)")

    # 3. Merge features with targets and check sample size
    print("\n\n3. MERGED DATASET SIZE")
    print("-"*70)

    # Load a subset of all features
    query = """
        SELECT symbol, date,
               IntraBaStrength, WickBodyRatio, UpperWick, LowerWick,
               PriceEfficiencyRatio, AverageDeviation, VolumeConcentration
        FROM trades_features_daily
        ORDER BY symbol, date
    """
    df_trades = pd.read_sql_query(query, conn)
    df_trades['date'] = pd.to_datetime(df_trades['date'])

    trades_features = [c for c in df_trades.columns if c not in ['symbol', 'date']]
    df_trades_wide = df_trades.pivot(index='date', columns='symbol', values=trades_features)
    df_trades_wide.columns = [f"{feat}_{sym}" for sym, feat in df_trades_wide.columns]

    for target_symbol in ['SPY', 'QQQ', 'IWM']:
        # Load targets
        query = """
            SELECT date, target_value
            FROM model_targets
            WHERE symbol = ?
            AND target_value IS NOT NULL
            ORDER BY date
        """
        df_targets = pd.read_sql_query(query, conn, params=(target_symbol,))
        df_targets['date'] = pd.to_datetime(df_targets['date'])

        # Merge
        df_merged = pd.merge(df_trades_wide, df_targets, on='date', how='inner')

        print(f"\n{target_symbol}:")
        print(f"  Merged samples: {len(df_merged)}")
        print(f"  Features: {len([c for c in df_merged.columns if c not in ['date', 'target_value']])}")

        # Test a few features
        print(f"  Testing first 5 features:")
        for feat in df_merged.columns[:5]:
            if feat in ['date', 'target_value']:
                continue
            mask = ~(df_merged[feat].isna() | df_merged['target_value'].isna())
            X = df_merged[feat][mask]
            y = df_merged['target_value'][mask]

            print(f"    {feat}:")
            print(f"      Non-null samples: {len(X)}")
            print(f"      Unique target values: {y.nunique()}")
            print(f"      Would fit: {'YES' if len(X) >= 100 and y.nunique() >= 2 else 'NO'}")

    # 4. Check if there's a date alignment issue
    print("\n\n4. DATE ALIGNMENT CHECK")
    print("-"*70)

    # Get date ranges
    query = "SELECT MIN(date) as min_date, MAX(date) as max_date, COUNT(DISTINCT date) as n_dates FROM trades_features_daily"
    df_trades_dates = pd.read_sql_query(query, conn)
    print(f"\nTrades features:")
    print(f"  Date range: {df_trades_dates['min_date'].iloc[0]} to {df_trades_dates['max_date'].iloc[0]}")
    print(f"  Total dates: {df_trades_dates['n_dates'].iloc[0]}")

    query = "SELECT MIN(date) as min_date, MAX(date) as max_date, COUNT(DISTINCT date) as n_dates FROM iv_features_daily"
    df_iv_dates = pd.read_sql_query(query, conn)
    print(f"\nIV features:")
    print(f"  Date range: {df_iv_dates['min_date'].iloc[0]} to {df_iv_dates['max_date'].iloc[0]}")
    print(f"  Total dates: {df_iv_dates['n_dates'].iloc[0]}")

    query = "SELECT MIN(date) as min_date, MAX(date) as max_date, COUNT(DISTINCT date) as n_dates FROM hv_features_daily"
    df_hv_dates = pd.read_sql_query(query, conn)
    print(f"\nHV features:")
    print(f"  Date range: {df_hv_dates['min_date'].iloc[0]} to {df_hv_dates['max_date'].iloc[0]}")
    print(f"  Total dates: {df_hv_dates['n_dates'].iloc[0]}")

    for target_symbol in ['SPY', 'QQQ', 'IWM']:
        query = """
            SELECT MIN(date) as min_date, MAX(date) as max_date, COUNT(DISTINCT date) as n_dates
            FROM model_targets
            WHERE symbol = ? AND target_value IS NOT NULL
        """
        df_target_dates = pd.read_sql_query(query, conn, params=(target_symbol,))
        print(f"\n{target_symbol} targets:")
        print(f"  Date range: {df_target_dates['min_date'].iloc[0]} to {df_target_dates['max_date'].iloc[0]}")
        print(f"  Total dates: {df_target_dates['n_dates'].iloc[0]}")

    conn.close()

    print("\n" + "="*70)
    print("DEBUG COMPLETE")
    print("="*70)


if __name__ == '__main__':
    debug_woe_fitting()
