#!/usr/bin/env python3
"""
Load Production Features - Load top 100 features for model training.

This script loads the top 100 features for a symbol from the selected_features table
and creates a combined dataset with date + symbol-prefixed features.

Usage:
    python v4/ml/load_production_features.py --symbol SPY
    python v4/ml/load_production_features.py --symbol SPY --output v4/data/SPY_features.csv
"""

import argparse
import json
import logging
import pickle
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import DB_PATHS

# Get database path
DB_PATH = DB_PATHS.SENTIMENT_DB

# Setup logging
log_file = f"/tmp/load_features_{datetime.now().strftime('%Y%m%d')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# Map view columns to their original view names
# This helps us know which view to query for each feature
VIEW_COLUMNS = {
    # ask_indicators columns
    'AskOpenStrength': 'ask_indicators',
    'AskDefense': 'ask_indicators',
    'AskPressure': 'ask_indicators',
    'AskSizeImbalance': 'ask_indicators',
    # ... (all ask_indicators columns)

    # bid_indicators columns
    'BidOpenStrength': 'bid_indicators',
    'BidDefense': 'bid_indicators',
    'BidPressure': 'bid_indicators',
    'BidSizeImbalance': 'bid_indicators',
    # ... (all bid_indicators columns)

    # iv_indicators columns
    'IVMeanReversion': 'iv_indicators',
    'IVRichness': 'iv_indicators',
    'IVSkewDirection': 'iv_indicators',
    'IVExpansionRoom': 'iv_indicators',
    # ... (all iv_indicators columns)

    # trades_indicators columns
    'midpoint': 'trades_indicators',
    'oc_mid': 'trades_indicators',
    'max_open_close': 'trades_indicators',
    'min_open_close': 'trades_indicators',
    'high': 'trades_indicators',
    'low': 'trades_indicators',
    'close': 'trades_indicators',
    'open': 'trades_indicators',
    'average': 'trades_indicators',
    'volume': 'trades_indicators',
    # ... (all trades_indicators columns)

    # Spread features (view names match the feature name)
    'IVPremiumShift_Spread': 'iv_spy_vix_premium_shift_spread',
    'IVMomentum_Spread': 'iv_spy_vix_momentum_spread',
    'IVEfficiency_Spread': 'iv_spy_vix_efficiency_spread',
    # ... etc
}


def load_production_features(symbol, conn):
    """
    Load top 100 features for a symbol from all views.

    Args:
        symbol (str): Symbol name (SPY, QQQ, IWM)
        conn: SQLite connection

    Returns:
        pd.DataFrame: Combined dataset with date + symbol-prefixed features
    """
    logger.info(f"Loading production features for {symbol}...")

    # Get selected features from database
    cursor = conn.cursor()
    cursor.execute("""
        SELECT feature_name
        FROM selected_features
        WHERE symbol = ?
        ORDER BY rank
    """, (symbol,))

    selected_features = [row[0] for row in cursor.fetchall()]
    logger.info(f"  Found {len(selected_features)} selected features")

    # Remove symbol prefix to get original feature names
    original_features = [feat.replace(f"{symbol}-", "") for feat in selected_features]

    # Group features by view
    from collections import defaultdict
    features_by_view = defaultdict(list)

    # Core indicator views
    core_views = ['ask_indicators', 'bid_indicators', 'iv_indicators', 'trades_indicators']

    # For each feature, determine which view it belongs to
    for prefixed_feat, original_feat in zip(selected_features, original_features):
        # Check if feature is in core views by querying
        found = False
        for view in core_views:
            try:
                cursor.execute(f"PRAGMA table_info({view})")
                columns = [row[1] for row in cursor.fetchall()]
                if original_feat in columns:
                    features_by_view[view].append((original_feat, prefixed_feat))
                    found = True
                    break
            except:
                pass

        # If not found in core views, check spread views
        if not found:
            # Spread features have specific view names
            if 'AskStrength_Spread' in original_feat:
                features_by_view['ask_spy_vix_ask_strength_spread'].append((original_feat, prefixed_feat))
            elif 'BidStrength_Spread' in original_feat:
                features_by_view['bid_spy_vix_bid_strength_spread'].append((original_feat, prefixed_feat))
            elif 'IVPremiumShift_Spread' in original_feat:
                features_by_view['iv_spy_vix_premium_shift_spread'].append((original_feat, prefixed_feat))
            elif 'IVMomentum_Spread' in original_feat:
                features_by_view['iv_spy_vix_momentum_spread'].append((original_feat, prefixed_feat))
            elif 'IVEfficiency_Spread' in original_feat:
                features_by_view['iv_spy_vix_efficiency_spread'].append((original_feat, prefixed_feat))
            elif 'PriceEfficiencyRatio_Spread' in original_feat:
                features_by_view['trades_ulty_spy_price_efficiency_ratio_spread'].append((original_feat, prefixed_feat))
            elif 'IntraBaStrength_Spread' in original_feat:
                features_by_view['trades_ulty_spy_intrabar_strength_spread'].append((original_feat, prefixed_feat))
            else:
                logger.warning(f"  Unknown view for feature: {original_feat}")

    # Log features by view
    logger.info(f"  Features by view:")
    for view, features in features_by_view.items():
        logger.info(f"    {view}: {len(features)} features")

    # Load data from each view
    all_data = []

    for view_name, features in features_by_view.items():
        logger.info(f"  Loading from {view_name}...")

        # Check if view has symbol column
        cursor.execute(f"PRAGMA table_info({view_name})")
        columns = [row[1] for row in cursor.fetchall()]
        has_symbol = 'symbol' in columns

        # Build query
        original_feat_names = [f[0] for f in features]
        prefixed_feat_names = [f[1] for f in features]

        if has_symbol:
            # View has symbol column
            cols_str = ', '.join(['date'] + original_feat_names)
            query = f"SELECT {cols_str} FROM {view_name} WHERE symbol = ?"
            df = pd.read_sql_query(query, conn, params=(symbol,))
        else:
            # Spread view (no symbol column)
            cols_str = ', '.join(['date'] + original_feat_names)
            query = f"SELECT {cols_str} FROM {view_name}"
            df = pd.read_sql_query(query, conn)

        # Rename columns with symbol prefix
        rename_map = {orig: pref for orig, pref in zip(original_feat_names, prefixed_feat_names)}
        df = df.rename(columns=rename_map)

        all_data.append(df)

    # Merge all dataframes
    logger.info(f"  Merging {len(all_data)} dataframes...")

    if not all_data:
        logger.error("  No data loaded!")
        return pd.DataFrame()

    # Start with first dataframe
    merged = all_data[0]

    # Merge with rest on date
    for df in all_data[1:]:
        merged = merged.merge(df, on='date', how='outer')

    # Add symbol column
    merged['symbol'] = symbol

    logger.info(f"  Before dedup: {len(merged)} rows")

    # Deduplicate: keep latest record per day
    # Parse date handling mixed formats (with/without timezone)
    merged['date_parsed'] = pd.to_datetime(merged['date'], utc=True, errors='coerce')
    failed_mask = merged['date_parsed'].isna()
    if failed_mask.any():
        # Try parsing without UTC for failed dates
        merged.loc[failed_mask, 'date_parsed'] = pd.to_datetime(
            merged.loc[failed_mask, 'date'],
            errors='coerce'
        )

    # Extract date only (naive datetime)
    merged['date_only'] = merged['date_parsed'].dt.tz_localize(None).dt.date

    # Sort by date_parsed descending to get latest first
    merged = merged.sort_values('date_parsed', ascending=False)

    # Drop duplicates keeping first (latest per day)
    merged = merged.drop_duplicates(subset=['date_only'], keep='first')
    merged = merged.drop(columns=['date_parsed', 'date_only'])

    # Sort by date ascending for output
    merged = merged.sort_values('date', ascending=True)

    logger.info(f"  Final dataset: {len(merged)} rows, {len(merged.columns)} columns")
    logger.info(f"  Columns: date, symbol, {', '.join(list(merged.columns[2:10]))}...")

    return merged


def load_all_production_features(symbols=None, conn=None):
    """
    Load production features for multiple symbols.

    Args:
        symbols (list): List of symbols to load (default: ['SPY', 'QQQ', 'IWM'])
        conn: SQLite connection (default: create new connection)

    Returns:
        pd.DataFrame: Combined dataset with date + symbol-prefixed features for all symbols
    """
    if symbols is None:
        symbols = ['SPY', 'QQQ', 'IWM']

    # Create connection if not provided
    close_conn = False
    if conn is None:
        conn = sqlite3.connect(DB_PATH)
        close_conn = True

    try:
        all_data = []
        for symbol in symbols:
            logger.info(f"Loading features for {symbol}...")
            df = load_production_features(symbol, conn)
            all_data.append(df)

        # Combine all symbols
        combined = pd.concat(all_data, ignore_index=True)
        logger.info(f"Combined dataset: {len(combined)} rows, {len(combined.columns)} columns")
        logger.info(f"  Rows per symbol: {combined.groupby('symbol').size().to_dict()}")

        return combined

    finally:
        if close_conn:
            conn.close()


def load_woe_features(symbol, conn, feature_names=None):
    """
    Load features and apply WoE transformation for hybrid model training.

    This function:
    1. Loads raw features (using load_production_features)
    2. Loads targets from model_targets table
    3. Loads top 100 feature names from feature_information_value table (if not provided)
    4. Loads WoE binning transformers from woe_bins table
    5. Applies WoE transformation to features
    6. Returns X_woe, y, feature_names, woe_bin_ids

    Args:
        symbol (str): Symbol name (SPY, QQQ, IWM)
        conn: SQLite connection
        feature_names (list): List of feature names (optional, uses top 100 if None)

    Returns:
        tuple: (X_woe, y, feature_names, woe_bin_ids)
            - X_woe: WoE-transformed features (DataFrame)
            - y: Target values (Series)
            - feature_names: List of feature names used
            - woe_bin_ids: List of woe_bins.id used (for model storage)
    """
    logger.info(f"Loading WoE features for {symbol}...")

    cursor = conn.cursor()

    # 1. Load feature names (top 100 by IV)
    if feature_names is None:
        cursor.execute("""
            SELECT feature_name
            FROM feature_information_value
            WHERE symbol = ? AND selected = 1
            ORDER BY rank
        """, (symbol,))
        feature_names = [row[0] for row in cursor.fetchall()]

    if not feature_names:
        logger.error(f"No WoE features found for {symbol}")
        return None, None, None, None

    logger.info(f"  Found {len(feature_names)} WoE features")

    # 2. Load raw features
    df_raw = load_production_features(symbol, conn)
    logger.info(f"  Loaded {len(df_raw)} raw feature rows")

    # 3. Load targets
    df_targets = pd.read_sql_query("""
        SELECT date, target_value
        FROM model_targets
        WHERE symbol = ? AND target_type = 'binary_forward_5d_zscore'
    """, conn, params=(symbol,))

    logger.info(f"  Loaded {len(df_targets)} target rows")

    # 4. Merge features and targets (normalize both to YYYY-MM-DD format)
    df_raw['date_normalized'] = pd.to_datetime(df_raw['date'], utc=True, errors='coerce')
    df_raw['date_normalized'] = df_raw['date_normalized'].dt.strftime('%Y-%m-%d')

    # Also normalize target dates
    df_targets['date_normalized'] = pd.to_datetime(df_targets['date'], utc=True, errors='coerce').dt.strftime('%Y-%m-%d')

    # Merge on normalized date
    df = df_raw.merge(df_targets[['date_normalized', 'target_value']], on='date_normalized', how='inner')
    df = df.drop(columns=['date_normalized'])

    logger.info(f"  Merged dataset: {len(df)} rows")

    # 5. Load WoE binning transformers
    placeholders = ','.join(['?' for _ in feature_names])
    cursor.execute(f"""
        SELECT feature_name, binning_transformer, id
        FROM woe_bins
        WHERE symbol = ? AND feature_name IN ({placeholders})
    """, [symbol] + feature_names)

    transformers_data = cursor.fetchall()
    logger.info(f"  Loaded {len(transformers_data)} WoE transformers")

    # 6. Apply WoE transformation
    X_woe = pd.DataFrame(index=df.index)
    woe_bin_ids = []

    for feat_name, transformer_blob, bin_id in transformers_data:
        try:
            # Deserialize transformer
            transformer = pickle.loads(transformer_blob)

            # Get original feature name (from WoE table, no prefix)
            original_feat = feat_name

            # Try to find the feature in raw data (with or without symbol prefix)
            if original_feat in df.columns:
                # Feature exists without prefix (e.g., trades_indicators columns)
                feature_to_transform = original_feat
            elif f"{symbol}-{original_feat}" in df.columns:
                # Feature exists with prefix (e.g., iv_indicators columns)
                feature_to_transform = f"{symbol}-{original_feat}"
            else:
                logger.warning(f"    Feature {original_feat} not found in raw data")
                continue

            # Apply WoE transformation
            X_woe[feat_name] = transformer.transform(df[feature_to_transform].values)
            woe_bin_ids.append(bin_id)

        except Exception as e:
            logger.error(f"    Failed to transform {feat_name}: {e}")
            continue

    logger.info(f"  Transformed {len(X_woe.columns)} features")

    # 7. Prepare output
    y = df['target_value'].values

    logger.info(f"  Final WoE dataset: {X_woe.shape}")
    logger.info(f"  Target distribution: {pd.Series(y).value_counts().to_dict()}")

    return X_woe, y, feature_names, woe_bin_ids


def main():
    parser = argparse.ArgumentParser(description='Load production features for model training')
    parser.add_argument(
        '--symbol',
        type=str,
        help='Symbol to load (SPY, QQQ, IWM). If not specified, loads all 3 symbols.'
    )
    parser.add_argument(
        '--output',
        type=str,
        help='Output CSV file path (optional)'
    )
    parser.add_argument(
        '--all',
        action='store_true',
        help='Load all 3 symbols (SPY, QQQ, IWM)'
    )

    args = parser.parse_args()

    logger.info("=" * 80)
    logger.info("Loading Production Features")
    logger.info("=" * 80)

    # Connect to database
    conn = sqlite3.connect(DB_PATH)

    try:
        # Load features
        if args.all or args.symbol is None:
            df = load_all_production_features(conn=conn)
        else:
            symbol = args.symbol.upper()
            df = load_production_features(symbol, conn)

        # Save to CSV if requested
        if args.output:
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            df.to_csv(output_path, index=False)
            logger.info(f"Saved to {output_path}")

        # Show sample
        logger.info("\nSample data (first 5 rows):")
        print(df.head())

        logger.info("\nDataset info:")
        print(f"  Total rows: {len(df)}")
        print(f"  Rows per symbol:")
        for symbol, count in df.groupby('symbol').size().items():
            print(f"    {symbol}: {count} rows")

        feature_cols = [c for c in df.columns if c not in ['date', 'symbol']]
        logger.info(f"\nTotal features: {len(feature_cols)}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
