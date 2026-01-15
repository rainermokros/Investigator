#!/usr/bin/env python3
"""
Example: How to use load_production_features in Phase 5 (Model Training)

This shows how to load production features for model training.
"""

import sqlite3
import pandas as pd
from pathlib import Path
import sys

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.ml.load_production_features import load_production_features, load_all_production_features
from v4.config import DB_PATHS

# Example 1: Load features for a single symbol
def example_single_symbol():
    """Load features for SPY only."""
    conn = sqlite3.connect(DB_PATHS.SENTIMENT_DB)
    df = load_production_features('SPY', conn)
    conn.close()

    print(f"Loaded {len(df)} rows for SPY")
    print(f"Columns: {list(df.columns[:5])}... {len(df.columns)} total")
    return df


# Example 2: Load features for all 3 symbols
def example_all_symbols():
    """Load features for SPY, QQQ, and IWM."""
    df = load_all_production_features()

    print(f"Loaded {len(df)} total rows")
    print(f"Rows per symbol: {df.groupby('symbol').size().to_dict()}")
    return df


# Example 3: Load features and merge with targets for training
def example_with_targets():
    """Load features and merge with targets for model training."""
    conn = sqlite3.connect(DB_PATHS.SENTIMENT_DB)

    # Load features for all symbols
    features_df = load_all_production_features(conn=conn)

    # Load targets
    targets_df = pd.read_sql_query("""
        SELECT date, symbol, target_value
        FROM model_targets
        WHERE target_type = 'binary_forward_5d_zscore'
    """, conn)

    conn.close()

    # Merge features with targets
    # Need to normalize date format for merging
    features_df['date_normalized'] = pd.to_datetime(
        features_df['date'],
        utc=True,
        errors='coerce'
    ).dt.strftime('%Y-%m-%d')

    merged = features_df.merge(
        targets_df,
        left_on=['date_normalized', 'symbol'],
        right_on=['date', 'symbol'],
        how='inner'
    )

    merged = merged.drop(columns=['date_normalized', 'date_y'])
    merged = merged.rename(columns={'date_x': 'date'})

    print(f"Training dataset: {len(merged)} rows")
    print(f"Columns: date, symbol, target_value, + {len(merged.columns) - 3} features")

    return merged


# Example 4: Prepare X and y for XGBoost
def example_for_xgboost():
    """Prepare features and targets for XGBoost training."""
    # Load merged dataset
    df = example_with_targets()

    # Prepare feature columns (exclude date, symbol, target_value)
    feature_cols = [c for c in df.columns if c not in ['date', 'symbol', 'target_value']]

    # Prepare X and y
    X = df[feature_cols].copy()
    y = df['target_value'].copy()

    # Handle missing values
    X = X.fillna(0)
    X = X.replace([float('inf'), float('-inf')], 0)

    # Remove columns with no variance
    X = X.loc[:, X.var() > 0]

    print(f"X shape: {X.shape}")
    print(f"y shape: {y.shape}")
    print(f"Class balance: {y.value_counts().to_dict()}")

    return X, y, feature_cols


if __name__ == '__main__':
    print("=" * 80)
    print("Example 1: Load single symbol (SPY)")
    print("=" * 80)
    df_spy = example_single_symbol()
    print()

    print("=" * 80)
    print("Example 2: Load all symbols (SPY, QQQ, IWM)")
    print("=" * 80)
    df_all = example_all_symbols()
    print()

    print("=" * 80)
    print("Example 3: Load features + merge with targets")
    print("=" * 80)
    df_training = example_with_targets()
    print()

    print("=" * 80)
    print("Example 4: Prepare X and y for XGBoost")
    print("=" * 80)
    X, y, feature_cols = example_for_xgboost()
    print()
    print(f"Ready for XGBoost training!")
    print(f"Features: {len(feature_cols)}")
    print(f"Samples: {len(X)}")
