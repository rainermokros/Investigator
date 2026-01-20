#!/usr/bin/env python3
"""
Test OptBinning directly to see if it works with our data.
"""

import sys
import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path
from optbinning import OptimalBinning

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

def test_optbinning():
    """Test OptBinning with actual data."""
    db_path = "db/sentiment_data.db"
    conn = sqlite3.connect(db_path)

    print("="*70)
    print("TESTING OPTBINNING")
    print("="*70)

    # Load a small sample of data
    query = """
        SELECT symbol, date, IntraBaStrength
        FROM trades_features_daily
        WHERE symbol IN ('SPY', 'QQQ', 'IWM')
        ORDER BY symbol, date
    """
    df_features = pd.read_sql_query(query, conn)
    df_features['date'] = pd.to_datetime(df_features['date'])

    df_features_wide = df_features.pivot(index='date', columns='symbol', values='IntraBaStrength')
    df_features_wide.columns = [f"IntraBaStrength_{sym}" for sym in df_features_wide.columns]

    # Load SPY targets
    query = """
        SELECT date, target_value
        FROM model_targets
        WHERE symbol = 'SPY'
        AND target_value IS NOT NULL
        ORDER BY date
    """
    df_targets = pd.read_sql_query(query, conn)
    df_targets['date'] = pd.to_datetime(df_targets['date'])

    # Merge
    df = pd.merge(df_features_wide, df_targets, on='date', how='inner')

    print(f"\nMerged dataset: {len(df)} samples")
    print(f"Features: {list(df.columns[:-1])}")

    # Test fitting on SPY_IntraBaStrength
    feature_name = "IntraBaStrength_SPY"

    print(f"\n{'='*70}")
    print(f"Testing: {feature_name}")
    print(f"{'='*70}")

    feature_values = df[feature_name]
    target_values = df['target_value']

    # Remove NaN
    mask = ~(feature_values.isna() | target_values.isna())
    X = feature_values[mask].values
    y = target_values[mask].values

    print(f"Samples: {len(X)}")
    print(f"Unique target values: {np.unique(y)}")
    print(f"Target distribution: {np.bincount(y.astype(int))}")

    try:
        print(f"\nFitting OptBinning...")
        optb = OptimalBinning(
            name=feature_name,
            dtype='numerical',
            solver='mip',
            max_n_bins=5,
            min_bin_size=0.05,
            monotonic_trend='auto'
        )

        optb.fit(X, y)

        print(f"✓ Fit successful!")
        print(f"  n_bins: {optb.n_bins}")
        print(f"  IV: {optb.binning_table.iv:.4f}")
        print(f"  Splits: {optb.splits}")

        # Show binning table
        binning_table = optb.binning_table.build()
        print(f"\nBin table:")
        print(binning_table)

    except Exception as e:
        print(f"✗ Fit failed with error:")
        print(f"  {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()

    conn.close()
    print("\n" + "="*70)
    print("TEST COMPLETE")
    print("="*70)


if __name__ == '__main__':
    test_optbinning()
