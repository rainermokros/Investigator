#!/usr/bin/env python3
"""
Test OptBinning API to understand correct attributes.
"""

import sys
import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path
from optbinning import OptimalBinning

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

def test_optbinning_api():
    """Test OptBinning API."""
    db_path = "db/sentiment_data.db"
    conn = sqlite3.connect(db_path)

    # Load sample data
    query = """
        SELECT symbol, date, IntraBaStrength
        FROM trades_features_daily
        WHERE symbol = 'SPY'
        ORDER BY symbol, date
    """
    df_features = pd.read_sql_query(query, conn)
    df_features['date'] = pd.to_datetime(df_features['date'])

    df_features_wide = df_features.pivot(index='date', columns='symbol', values='IntraBaStrength')
    df_features_wide.columns = [f"IntraBaStrength_{sym}" for sym in df_features_wide.columns]

    query = """
        SELECT date, target_value
        FROM model_targets
        WHERE symbol = 'SPY'
        AND target_value IS NOT NULL
        ORDER BY date
    """
    df_targets = pd.read_sql_query(query, conn)
    df_targets['date'] = pd.to_datetime(df_targets['date'])

    df = pd.merge(df_features_wide, df_targets, on='date', how='inner')

    feature_name = "IntraBaStrength_SPY"
    feature_values = df[feature_name]
    target_values = df['target_value']

    mask = ~(feature_values.isna() | target_values.isna())
    X = feature_values[mask].values
    y = target_values[mask].values

    print(f"Testing OptBinning API")
    print(f"Samples: {len(X)}")

    optb = OptimalBinning(
        name=feature_name,
        dtype='numerical',
        solver='mip',
        max_n_bins=5,
        min_bin_size=0.05,
        monotonic_trend='auto'
    )

    optb.fit(X, y)

    print(f"\n✓ Fit successful")
    print(f"\nOptBinning object attributes:")
    print(f"  splits: {optb.splits}")
    print(f"  type(optb.splits): {type(optb.splits)}")

    # Build binning table to get DataFrame
    binning_table_df = optb.binning_table.build()
    print(f"\nBinning table (built):")
    print(binning_table_df)

    print(f"\nBinning table attributes:")
    print(f"  iv (from property): {optb.binning_table.iv}")
    print(f"  type: {type(optb.binning_table)}")

    # Get number of bins from splits
    n_bins = len(optb.splits) + 1 if optb.splits is not None else 1
    print(f"\n✓ n_bins (from splits): {n_bins}")

    # Test all attributes we need
    print(f"\nAll needed attributes:")
    print(f"  ✓ splits: {optb.splits}")
    print(f"  ✓ iv: {optb.binning_table.iv}")
    print(f"  ✓ n_bins: {n_bins}")

    # Test building WoE stats
    woe_stats = binning_table_df.to_json()
    print(f"\n✓ WoE stats (JSON): {len(woe_stats)} chars")

    conn.close()


if __name__ == '__main__':
    test_optbinning_api()
