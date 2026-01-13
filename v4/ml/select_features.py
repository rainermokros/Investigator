#!/usr/bin/env python3
"""
Feature Selection Script - Select top 100 features per asset using XGBoost feature importance.

This script loads features from database views, merges with targets from model_targets table,
trains XGBoost models per asset (SPY, QQQ, IWM), and saves top 100 features to database.

IV NaN issues are fixed with forward-fill strategy.

Usage:
    python v4/ml/select_features.py --symbols SPY,QQQ,IWM --top-n 100
    python v4/ml/select_features.py --symbols SPY
"""

import argparse
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from xgboost import XGBClassifier

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import DB_PATHS

# Get database path
DB_PATH = DB_PATHS.SENTIMENT_DB

# Setup logging
log_file = f"/tmp/select_features_{datetime.now().strftime('%Y%m%d')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def load_features_from_views(conn):
    """
    Load features from database views and merge them.

    Returns:
        pd.DataFrame: Merged features with columns [date, symbol, feature1, feature2, ...]
    """
    logger.info("Loading features from database views...")

    # Core indicator views
    views = [
        'trades_indicators',
        'bid_indicators',
        'ask_indicators',
        'iv_indicators'
    ]

    dfs = []
    for view in views:
        logger.info(f"  Loading {view}...")
        # Filter to only SPY, QQQ, IWM to avoid memory explosion
        df = pd.read_sql_query(
            f"SELECT * FROM {view} WHERE symbol IN ('SPY', 'QQQ', 'IWM')",
            conn
        )
        logger.info(f"    {len(df)} rows, {len(df.columns)} columns")

        # Only include views with 'symbol' column
        if 'symbol' in df.columns:
            # Normalize date format to match model_targets (YYYY-MM-DD)
            # trades_indicators has timestamp with timezone, others may have date
            if 'date' in df.columns:
                # Handle timezone offsets by parsing with ISO8601 format first
                df['date'] = pd.to_datetime(df['date'], utc=True, errors='coerce')
                df['date'] = df['date'].dt.strftime('%Y-%m-%d')
                logger.info(f"    Normalized dates to YYYY-MM-DD format")

            dfs.append(df)
        else:
            logger.warning(f"    Skipping {view} (no symbol column)")

    # Merge all views on date and symbol
    logger.info("Merging views on date and symbol...")
    merged = dfs[0]
    for i, df in enumerate(dfs[1:], 1):
        # Use inner join to avoid Cartesian product (only keep dates in all views)
        # Add suffixes to avoid duplicate column names
        merged = merged.merge(
            df,
            on=['date', 'symbol'],
            how='inner',
            suffixes=('', f'_{i}')
        )

    logger.info(f"Merged features: {len(merged)} rows, {len(merged.columns)} columns")

    return merged


def fix_iv_nan_issues(df):
    """
    Fix IV NaN issues with forward-fill strategy.

    Args:
        df (pd.DataFrame): Features DataFrame with potential NaN values

    Returns:
        pd.DataFrame: DataFrame with NaN values fixed
    """
    logger.info("Fixing IV NaN issues...")

    # Identify IV columns (all columns except date, symbol, and basic price columns)
    iv_columns = [col for col in df.columns if col not in [
        'date', 'symbol', 'open', 'high', 'low', 'close', 'average', 'volume', 'barCount'
    ]]

    # Count NaN before
    nan_before = df[iv_columns].isna().sum().sum()
    logger.info(f"  NaN values before forward-fill: {nan_before}")

    # Forward-fill IV NaN values (reasonable for same-day IV)
    df[iv_columns] = df.groupby('symbol')[iv_columns].fillna(method='ffill')

    # If still NaN (beginning of series), fill with 0
    df[iv_columns] = df[iv_columns].fillna(0)

    # Count NaN after
    nan_after = df[iv_columns].isna().sum().sum()
    logger.info(f"  NaN values after forward-fill: {nan_after}")

    return df


def load_targets(conn):
    """
    Load targets from model_targets table.

    Returns:
        pd.DataFrame: Targets with columns [date, symbol, target_value]
    """
    logger.info("Loading targets from model_targets table...")

    targets = pd.read_sql_query("""
        SELECT date, symbol, target_value
        FROM model_targets
        WHERE target_type = 'binary_forward_5d_zscore'
    """, conn)

    logger.info(f"  Loaded {len(targets)} targets")
    logger.info(f"  Per symbol: {targets.groupby('symbol').size().to_dict()}")

    return targets


def prepare_training_data(features_df, targets_df, symbol):
    """
    Prepare training data for a specific symbol.

    Args:
        features_df (pd.DataFrame): Merged features
        targets_df (pd.DataFrame): Targets
        symbol (str): Symbol to prepare data for

    Returns:
        tuple: (X, y, feature_cols)
    """
    logger.info(f"Preparing training data for {symbol}...")

    # Filter by symbol
    symbol_features = features_df[features_df['symbol'] == symbol].copy()
    symbol_targets = targets_df[targets_df['symbol'] == symbol].copy()

    # Merge features with targets
    df = symbol_features.merge(symbol_targets, on=['date', 'symbol'], how='inner')

    logger.info(f"  Merged data: {len(df)} rows")

    # Identify feature columns (exclude date, symbol, target_value)
    exclude_cols = ['date', 'symbol', 'target_value']
    feature_cols = [c for c in df.columns if c not in exclude_cols]

    logger.info(f"  Total features: {len(feature_cols)}")

    # Prepare X and y
    X = df[feature_cols].copy()
    y = df['target_value'].copy()

    # Remove columns with all NaN
    all_nan_cols = X.columns[X.isna().all()].tolist()
    if all_nan_cols:
        logger.info(f"  Removing {len(all_nan_cols)} columns with all NaN")
        X = X.drop(columns=all_nan_cols)
        feature_cols = [c for c in feature_cols if c not in all_nan_cols]

    # Fill remaining NaN with 0
    remaining_nan = X.isna().sum().sum()
    if remaining_nan > 0:
        logger.info(f"  Filling {remaining_nan} remaining NaN values with 0")
        X = X.fillna(0)

    # Check for infinite values
    inf_count = np.isinf(X.select_dtypes(include=[np.number])).sum().sum()
    if inf_count > 0:
        logger.info(f"  Replacing {inf_count} infinite values with 0")
        X = X.replace([np.inf, -np.inf], 0)

    logger.info(f"  Final X shape: {X.shape}")
    logger.info(f"  Class distribution: {y.value_counts().to_dict()}")

    return X, y, feature_cols


def select_features_for_symbol(X, y, feature_cols, symbol, top_n=100):
    """
    Select top N features for a symbol using XGBoost feature importance.

    Args:
        X (pd.DataFrame): Feature matrix
        y (pd.Series): Target vector
        feature_cols (list): Feature column names
        symbol (str): Symbol name
        top_n (int): Number of top features to select

    Returns:
        pd.DataFrame: Top N features with importance scores
    """
    logger.info(f"Training XGBoost for {symbol}...")

    # Train XGBoost with default params
    model = XGBClassifier(
        n_estimators=100,
        max_depth=6,
        learning_rate=0.1,
        random_state=42,
        use_label_encoder=False,
        eval_metric='logloss'
    )

    model.fit(X, y)

    # Get feature importance
    importance = model.feature_importances_

    # Create feature importance DataFrame
    feature_importance = pd.DataFrame({
        'feature_name': feature_cols,
        'importance': importance
    }).sort_values('importance', ascending=False)

    # Select top N
    top_features = feature_importance.head(top_n).copy()
    top_features['rank'] = range(1, len(top_features) + 1)

    logger.info(f"  Top {top_n} features selected")
    logger.info(f"  Importance range: [{top_features['importance'].min():.6f}, {top_features['importance'].max():.6f}]")
    logger.info(f"  Average importance: {top_features['importance'].mean():.6f}")

    # Log top 10 features
    logger.info(f"  Top 10 features:")
    for idx, row in top_features.head(10).iterrows():
        logger.info(f"    {row['rank']}. {row['feature_name']} (importance: {row['importance']:.6f})")

    return top_features


def save_features_to_db(conn, symbol, feature_importance_df):
    """
    Save selected features to database.

    Args:
        conn: SQLite connection
        symbol (str): Symbol name
        feature_importance_df (pd.DataFrame): Feature importance DataFrame
    """
    logger.info(f"Saving features to database for {symbol}...")

    cursor = conn.cursor()

    # Clear existing features for this symbol
    cursor.execute("DELETE FROM selected_features WHERE symbol = ?", (symbol,))

    # Insert new features
    for _, row in feature_importance_df.iterrows():
        cursor.execute("""
            INSERT INTO selected_features (symbol, feature_name, importance, rank, selected_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (symbol, row['feature_name'], row['importance'], row['rank']))

    conn.commit()
    logger.info(f"  Saved {len(feature_importance_df)} features for {symbol}")


def main():
    parser = argparse.ArgumentParser(description='Select top features per asset using XGBoost')
    parser.add_argument(
        '--symbols',
        type=str,
        default='SPY,QQQ,IWM',
        help='Comma-separated list of symbols (default: SPY,QQQ,IWM)'
    )
    parser.add_argument(
        '--top-n',
        type=int,
        default=100,
        help='Number of top features to select per symbol (default: 100)'
    )

    args = parser.parse_args()
    symbols = [s.strip().upper() for s in args.symbols.split(',')]
    top_n = args.top_n

    logger.info("=" * 80)
    logger.info(f"Feature Selection - Top {top_n} features per symbol")
    logger.info("=" * 80)
    logger.info(f"Symbols: {symbols}")
    logger.info(f"Top N: {top_n}")
    logger.info(f"Database: {DB_PATH}")
    logger.info(f"Log file: {log_file}")
    logger.info("")

    # Connect to database
    conn = sqlite3.connect(DB_PATH)

    try:
        # Load features from views
        features_df = load_features_from_views(conn)

        # Fix IV NaN issues
        features_df = fix_iv_nan_issues(features_df)

        # Load targets
        targets_df = load_targets(conn)

        # Process each symbol
        for symbol in symbols:
            logger.info("")
            logger.info("=" * 80)
            logger.info(f"Processing {symbol}")
            logger.info("=" * 80)

            # Prepare training data
            X, y, feature_cols = prepare_training_data(features_df, targets_df, symbol)

            # Select features
            top_features = select_features_for_symbol(X, y, feature_cols, symbol, top_n)

            # Save to database
            save_features_to_db(conn, symbol, top_features)

        logger.info("")
        logger.info("=" * 80)
        logger.info("Feature selection complete!")
        logger.info("=" * 80)

    finally:
        conn.close()


if __name__ == '__main__':
    main()
