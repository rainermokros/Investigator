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
import json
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

# Temporary JSON file for storing feature importance
IMPORTANCE_JSON = Path(f"/tmp/feature_importance_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")


def get_all_feature_columns(conn, symbols):
    """
    Get all feature column names from views without loading data.

    Args:
        conn: SQLite connection
        symbols (list): List of symbols to filter

    Returns:
        list: All feature column names (excluding date, symbol)
    """
    logger.info("Getting all feature column names from views...")

    views = [
        'trades_indicators',
        'bid_indicators',
        'ask_indicators',
        'iv_indicators'
    ]

    all_feature_cols = []
    for view in views:
        # Get column names from view schema
        cursor = conn.cursor()
        cursor.execute(f"PRAGMA table_info({view})")
        columns = [row[1] for row in cursor.fetchall()]

        # Exclude non-feature columns
        feature_cols = [c for c in columns if c not in ['date', 'symbol']]

        # Handle duplicates with suffixes (as would happen in merge)
        for col in feature_cols:
            suffix = f"_{view}" if col in all_feature_cols else ""
            all_feature_cols.append(f"{col}{suffix}")

    logger.info(f"  Total feature columns: {len(all_feature_cols)}")

    return all_feature_cols


def load_features_chunk(conn, symbols, feature_cols, chunk_size=50):
    """
    Load features in chunks to avoid memory issues.

    Args:
        conn: SQLite connection
        symbols (list): List of symbols
        feature_cols (list): All feature column names
        chunk_size (int): Features per chunk (default: 50)

    Yields:
        tuple: (chunk_num, chunk_df, chunk_features)
    """
    # Split features into chunks
    chunks = []
    for i in range(0, len(feature_cols), chunk_size):
        chunk_features = feature_cols[i:i + chunk_size]
        chunks.append(chunk_features)

    logger.info(f"Processing {len(feature_cols)} features in {len(chunks)} chunks (max {chunk_size} per chunk)")

    for chunk_num, chunk_features in enumerate(chunks, 1):
        logger.info(f"Loading chunk {chunk_num}/{len(chunks)} ({len(chunk_features)} features)...")

        # Build SQL to load only this chunk
        # We need to load from each view and select relevant columns
        views = [
            'trades_indicators',
            'bid_indicators',
            'ask_indicators',
            'iv_indicators'
        ]

        dfs = []
        for view_idx, view in enumerate(views):
            # Get columns from this view that are in our chunk
            cursor = conn.cursor()
            cursor.execute(f"PRAGMA table_info({view})")
            view_cols = [row[1] for row in cursor.fetchall()]

            # Match chunk features to view columns
            view_chunk_cols = []
            for cf in chunk_features:
                # Remove suffix if present
                base_col = cf.rsplit('_', 1)[0] if f"_{view}" in cf else cf
                if base_col in view_cols:
                    view_chunk_cols.append(base_col)

            if not view_chunk_cols:
                continue

            # Load only date, symbol, and chunk columns
            cols_str = ', '.join(['date', 'symbol'] + view_chunk_cols)
            df = pd.read_sql_query(
                f"SELECT {cols_str} FROM {view} WHERE symbol IN ({','.join([repr(s) for s in symbols])})",
                conn
            )

            # Normalize date format
            if 'date' in df.columns:
                df['date'] = pd.to_datetime(df['date'], utc=True, errors='coerce')
                df['date'] = df['date'].dt.strftime('%Y-%m-%d')

            # Add suffix to avoid conflicts
            if view_idx > 0:
                df = df.rename(columns={col: f"{col}_{view_idx}" for col in view_chunk_cols})

            dfs.append(df)
            logger.info(f"  {view}: {len(df)} rows, {len(view_chunk_cols)} features")

        # Merge this chunk's dataframes
        if not dfs:
            logger.warning(f"  Chunk {chunk_num} has no data, skipping")
            continue

        merged = dfs[0]
        for df in dfs[1:]:
            merged = merged.merge(df, on=['date', 'symbol'], how='inner')

        # Fix IV NaN for this chunk
        iv_cols = [c for c in merged.columns if c not in ['date', 'symbol']]
        merged[iv_cols] = merged.groupby('symbol')[iv_cols].fillna(method='ffill').fillna(0)

        logger.info(f"  Chunk {chunk_num} merged: {len(merged)} rows, {len(merged.columns)} columns")

        yield chunk_num, merged, chunk_features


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


def prepare_training_data_chunk(chunk_df, targets_df, symbol):
    """
    Prepare training data for a specific symbol from a chunk.

    Args:
        chunk_df (pd.DataFrame): Feature chunk
        targets_df (pd.DataFrame): Targets
        symbol (str): Symbol to prepare data for

    Returns:
        tuple: (X, y, feature_cols) or (None, None, []) if no data
    """
    # Filter by symbol
    symbol_features = chunk_df[chunk_df['symbol'] == symbol].copy()
    if len(symbol_features) == 0:
        return None, None, []

    symbol_targets = targets_df[targets_df['symbol'] == symbol].copy()

    # Merge features with targets
    df = symbol_features.merge(symbol_targets, on=['date', 'symbol'], how='inner')

    if len(df) == 0:
        return None, None, []

    # Identify feature columns (exclude date, symbol, target_value)
    exclude_cols = ['date', 'symbol', 'target_value']
    feature_cols = [c for c in df.columns if c not in exclude_cols]

    # Prepare X and y
    X = df[feature_cols].copy()
    y = df['target_value'].copy()

    # Remove columns with all NaN
    all_nan_cols = X.columns[X.isna().all()].tolist()
    if all_nan_cols:
        X = X.drop(columns=all_nan_cols)
        feature_cols = [c for c in feature_cols if c not in all_nan_cols]

    # Fill remaining NaN with 0
    X = X.fillna(0)

    # Check for infinite values
    X = X.replace([np.inf, -np.inf], 0)

    return X, y, feature_cols


def train_chunk_and_save_importance(X, y, feature_cols, symbol, chunk_num, json_path):
    """
    Train XGBoost on a chunk and save feature importance to JSON.

    Args:
        X (pd.DataFrame): Feature matrix
        y (pd.Series): Target vector
        feature_cols (list): Feature column names
        symbol (str): Symbol name
        chunk_num (int): Chunk number
        json_path (Path): Path to JSON file for storing importance
    """
    if X is None or len(X) == 0:
        logger.warning(f"  No data for {symbol} chunk {chunk_num}, skipping")
        return

    logger.info(f"  Training {symbol} chunk {chunk_num} ({len(feature_cols)} features)...")

    # Train XGBoost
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

    # Save to JSON
    chunk_importance = {
        'symbol': symbol,
        'chunk': chunk_num,
        'features': {
            col: float(imp) for col, imp in zip(feature_cols, importance)
        }
    }

    # Append to JSON file (create if not exists)
    if json_path.exists():
        with open(json_path, 'r') as f:
            data = json.load(f)
    else:
        data = {'chunks': []}

    data['chunks'].append(chunk_importance)

    with open(json_path, 'w') as f:
        json.dump(data, f, indent=2)

    logger.info(f"  Saved {len(feature_cols)} feature importances to {json_path.name}")


def aggregate_and_select_top_features(json_path, symbol, top_n=100):
    """
    Aggregate feature importance from all chunks and select top N.

    Args:
        json_path (Path): Path to JSON file with importance scores
        symbol (str): Symbol name
        top_n (int): Number of top features to select

    Returns:
        pd.DataFrame: Top N features with importance scores
    """
    logger.info(f"Aggregating feature importance for {symbol}...")

    # Load JSON
    with open(json_path, 'r') as f:
        data = json.load(f)

    # Aggregate importance for this symbol
    feature_importance = {}

    for chunk_data in data['chunks']:
        if chunk_data['symbol'] != symbol:
            continue

        for feat, imp in chunk_data['features'].items():
            # Take max importance across chunks if feature appears multiple times
            if feat not in feature_importance or imp > feature_importance[feat]:
                feature_importance[feat] = imp

    # Convert to DataFrame and sort
    df = pd.DataFrame([
        {'feature_name': feat, 'importance': imp}
        for feat, imp in feature_importance.items()
    ]).sort_values('importance', ascending=False)

    # Select top N
    top_features = df.head(top_n).copy()
    top_features['rank'] = range(1, len(top_features) + 1)

    logger.info(f"  Selected top {top_n} features from {len(df)} total features")
    logger.info(f"  Importance range: [{top_features['importance'].min():.6f}, {top_features['importance'].max():.6f}]")

    # Log top 10
    logger.info(f"  Top 10 features:")
    for _, row in top_features.head(10).iterrows():
        logger.info(f"    {int(row['rank'])}. {row['feature_name']} (importance: {row['importance']:.6f})")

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
    parser = argparse.ArgumentParser(description='Select top features per asset using XGBoost (chunked processing)')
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
    parser.add_argument(
        '--chunk-size',
        type=int,
        default=50,
        help='Features per chunk (default: 50)'
    )

    args = parser.parse_args()
    symbols = [s.strip().upper() for s in args.symbols.split(',')]
    top_n = args.top_n
    chunk_size = args.chunk_size

    logger.info("=" * 80)
    logger.info(f"Feature Selection - Top {top_n} features per symbol (CHUNKED)")
    logger.info("=" * 80)
    logger.info(f"Symbols: {symbols}")
    logger.info(f"Top N: {top_n}")
    logger.info(f"Chunk size: {chunk_size}")
    logger.info(f"Database: {DB_PATH}")
    logger.info(f"Log file: {log_file}")
    logger.info(f"Importance JSON: {IMPORTANCE_JSON}")
    logger.info("")

    # Connect to database
    conn = sqlite3.connect(DB_PATH)

    try:
        # Load targets (we need these for training)
        targets_df = load_targets(conn)

        # Get all feature columns
        all_feature_cols = get_all_feature_columns(conn, symbols)

        # Process features in chunks
        logger.info("")
        logger.info("=" * 80)
        logger.info("Processing features in chunks")
        logger.info("=" * 80)

        for chunk_num, chunk_df, chunk_features in load_features_chunk(conn, symbols, all_feature_cols, chunk_size):
            # Train each symbol on this chunk
            for symbol in symbols:
                X, y, feature_cols = prepare_training_data_chunk(chunk_df, targets_df, symbol)
                if X is not None:
                    train_chunk_and_save_importance(X, y, feature_cols, symbol, chunk_num, IMPORTANCE_JSON)

        logger.info("")
        logger.info("=" * 80)
        logger.info("Aggregating and selecting top features")
        logger.info("=" * 80)

        # Process each symbol: aggregate and select top N
        for symbol in symbols:
            logger.info("")
            logger.info(f"Processing {symbol}...")
            logger.info("-" * 80)

            # Aggregate from JSON and select top N
            top_features = aggregate_and_select_top_features(IMPORTANCE_JSON, symbol, top_n)

            # Save to database
            save_features_to_db(conn, symbol, top_features)

        logger.info("")
        logger.info("=" * 80)
        logger.info("Feature selection complete!")
        logger.info(f"Temporary importance file: {IMPORTANCE_JSON}")
        logger.info("=" * 80)

    finally:
        conn.close()


if __name__ == '__main__':
    main()
