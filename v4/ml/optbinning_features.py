#!/usr/bin/env python3
"""
OptBinning Feature Selection Script - Apply WoE binning and select top features using Information Value.

This script processes each view independently:
1. For each view: Load → Deduplicate (latest per day) → Merge with targets → Apply OptBinning → Save WoE bins
2. Aggregate Information Values across all views
3. Select top 100 features per symbol by IV
4. Save binning transformers and IV scores to database

Usage:
    python v4/ml/optbinning_features.py --symbols SPY,QQQ,IWM --top-n 100
    python v4/ml/optbinning_features.py --symbols SPY
"""

import argparse
import json
import logging
import pickle
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from optbinning import OptimalBinning
from sklearn.model_selection import TimeSeriesSplit

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import DB_PATHS

# Get database path
DB_PATH = DB_PATHS.SENTIMENT_DB

# Setup logging
log_file = f"/tmp/optbinning_features_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# All 20 views to process
ALL_VIEWS = [
    'ask_indicators',
    'ask_spy_vix_ask_strength_spread',
    'bid_indicators',
    'bid_spy_vix_bid_strength_spread',
    'iv_indicators',
    'iv_spy_gld_premium_shift_spread',
    'iv_spy_tlt_momentum_spread',
    'iv_spy_tlt_premium_shift_spread',
    'iv_spy_vix_efficiency_spread',
    'iv_spy_vix_momentum_spread',
    'iv_spy_vix_premium_shift_spread',
    'v_ask_spy_vix_strength',
    'v_bid_spy_vix_strength',
    'v_spy_gld_ps',
    'v_spy_tlt_mom',
    'v_spy_tlt_ps',
    'v_spy_vix_eff',
    'v_spy_vix_mom',
    'v_spy_vix_ps',
    'trades_indicators'
]

# OptBinning configuration
OPTBINNING_PARAMS = {
    'max_n_bins': 10,          # Balance granularity vs overfitting
    'min_bin_size': 0.05,      # Minimum 5% per bin
    'solver': 'cp',            # Constraint programming (optimal)
    'prebinning_method': 'quantile',
    'cat_unknown': 0.0         # WoE=0 for unknown/new values (not 'ignore')
}

# IV thresholds
IV_THRESHOLDS = {
    'not_useful': 0.02,        # Exclude features with IV < 0.02
    'weak': 0.02,
    'medium': 0.1,
    'strong': 0.3
}


# ============================================================================
# DATA LOADING
# ============================================================================

def load_targets(conn, symbols):
    """Load targets for specific symbols."""
    logger.info(f"Loading targets for {symbols}...")

    symbols_str = ', '.join([repr(s) for s in symbols])
    targets = pd.read_sql_query(f"""
        SELECT date, symbol, target_value
        FROM model_targets
        WHERE target_type = 'binary_forward_5d_zscore'
        AND symbol IN ({symbols_str})
    """, conn)

    logger.info(f"  Loaded {len(targets)} targets")
    logger.info(f"  Per symbol: {targets.groupby('symbol').size().to_dict()}")

    return targets


def deduplicate_latest_per_day(df):
    """
    Keep only the latest record per day for each date-symbol-view combination.

    Args:
        df (pd.DataFrame): DataFrame with date column (may have timestamp)

    Returns:
        pd.DataFrame: Deduplicated DataFrame with latest record per day
    """
    # Ensure date is datetime for sorting
    if 'date' in df.columns:
        df['date'] = pd.to_datetime(df['date'], utc=True, errors='coerce')

    # Sort by date descending to get latest first
    df = df.sort_values('date', ascending=False)

    # Extract date part only for grouping
    df['date_only'] = df['date'].dt.date

    # Group by date_only and symbol if exists
    group_cols = ['date_only']
    if 'symbol' in df.columns:
        group_cols.append('symbol')

    df_dedup = df.drop_duplicates(subset=group_cols, keep='first')

    # Convert date back to YYYY-MM-DD format
    df_dedup = df_dedup.copy()  # Avoid SettingWithCopyWarning
    df_dedup['date'] = df_dedup['date'].dt.strftime('%Y-%m-%d')
    df_dedup = df_dedup.drop(columns=['date_only'])

    return df_dedup


# ============================================================================
# OPTBINNING PROCESSING
# ============================================================================

def safe_apply_optbinning(feature, target, feature_name, config):
    """
    Apply OptBinning with error handling.

    Args:
        feature (array-like): Feature values (numpy array or pandas Series)
        target (array-like): Target values (numpy array or pandas Series)
        feature_name (str): Feature name for logging
        config (dict): OptBinning parameters

    Returns:
        OptimalBinning: Fitted OptBinning object, or None if failed
    """
    try:
        # Convert to pandas Series if numpy array
        if not isinstance(feature, pd.Series):
            feature = pd.Series(feature)
        if not isinstance(target, pd.Series):
            target = pd.Series(target)

        # Check variance
        if feature.var() == 0 or feature.nunique() < 10:
            logger.debug(f"      Feature {feature_name}: low variance/unique values, skipping")
            return None

        # Drop NaN values for fitting
        mask = ~(feature.isna() | target.isna())
        feature_clean = feature[mask]
        target_clean = target[mask]

        if len(feature_clean) < 50:
            logger.debug(f"      Feature {feature_name}: insufficient data after NaN removal, skipping")
            return None

        # Fit OptBinning
        optb = OptimalBinning(**config)
        optb.fit(feature_clean, target_clean)

        # Build binning table and get IV
        binning_table = optb.binning_table.build()
        iv = binning_table['IV'].iloc[0] if 'IV' in binning_table.columns else 0

        if iv < 0.001:
            logger.debug(f"      Feature {feature_name}: IV < 0.001, not useful")
            return None

        return optb

    except Exception as e:
        logger.warning(f"      Feature {feature_name}: OptBinning failed - {e}")
        return None


def process_view(conn, view_name, targets_df, symbol):
    """
    Process a single view for one symbol:
    1. Load view data (with or without symbol column)
    2. Deduplicate (latest per day)
    3. Merge with targets
    4. Apply OptBinning to each feature
    5. Save WoE bins and IV scores to database

    Args:
        conn: SQLite connection
        view_name (str): View name
        targets_df (pd.DataFrame): Targets
        symbol (str): Symbol to process

    Returns:
        int: Number of features processed
    """
    logger.info(f"  Processing {view_name} for {symbol}...")

    # Load view data
    try:
        # Check if view has symbol column
        cursor = conn.cursor()
        cursor.execute(f"PRAGMA table_info({view_name})")
        columns = [row[1] for row in cursor.fetchall()]
        has_symbol = 'symbol' in columns

        if has_symbol:
            # View has symbol column - filter by symbol
            df = pd.read_sql_query(
                f"SELECT * FROM {view_name} WHERE symbol = ?",
                conn,
                params=(symbol,)
            )
        else:
            # View doesn't have symbol column (spread views) - load all data
            df = pd.read_sql_query(f"SELECT * FROM {view_name}", conn)
            # Add symbol column for merging
            df['symbol'] = symbol

    except Exception as e:
        logger.warning(f"    View {view_name} error: {e}")
        return 0

    if len(df) == 0:
        logger.warning(f"    No data for {symbol} in {view_name}")
        return 0

    logger.info(f"    Loaded {len(df)} rows, {len(df.columns)} columns")

    # Deduplicate: keep latest record per day
    df = deduplicate_latest_per_day(df)

    # Normalize date format to YYYY-MM-DD
    if 'date' in df.columns:
        df['date'] = pd.to_datetime(df['date'], utc=True, errors='coerce')
        df['date'] = df['date'].dt.strftime('%Y-%m-%d')

    # Merge with targets
    df_targets = targets_df[targets_df['symbol'] == symbol]
    df = df.merge(df_targets, on=['date', 'symbol'], how='inner')

    if len(df) == 0:
        logger.warning(f"    No matching dates for {symbol} in {view_name}")
        return 0

    logger.info(f"    Merged with targets: {len(df)} rows")

    # Get feature columns (exclude date, symbol, target_value)
    exclude_cols = {'date', 'symbol', 'target_value'}
    feature_cols = [col for col in df.columns if col not in exclude_cols]

    logger.info(f"    Processing {len(feature_cols)} features...")

    # Apply OptBinning to each feature
    features_processed = 0

    for feature_name in feature_cols:
        # Skip if too many NaN values
        if df[feature_name].isna().sum() / len(df) > 0.5:
            logger.debug(f"      Feature {feature_name}: >50% NaN, skipping")
            continue

        # Prepare feature and target (drop NaN for fitting)
        feat_values = df[feature_name].values
        target_values = df['target_value'].values

        # Apply OptBinning
        optb = safe_apply_optbinning(
            feat_values,
            target_values,
            feature_name,
            OPTBINNING_PARAMS
        )

        if optb is None:
            continue

        # Extract IV (build binning table first)
        binning_table = optb.binning_table.build()
        iv = binning_table['IV'].iloc[0] if 'IV' in binning_table.columns else 0

        # Classify strength
        if iv < IV_THRESHOLDS['weak']:
            strength = 'not_useful'
        elif iv < IV_THRESHOLDS['medium']:
            strength = 'weak'
        elif iv < IV_THRESHOLDS['strong']:
            strength = 'medium'
        else:
            strength = 'strong'

        # Save to database
        try:
            # Serialize OptBinning object
            transformer_blob = pickle.dumps(optb)

            # Extract binning table info (binning_table already built above)
            splits_json = json.dumps(optb.splits.tolist() if optb.splits is not None else [])

            # WoE stats (for inspection)
            woe_stats = {
                'n_bins': len(binning_table),
                'woe_values': binning_table.get('WoE', pd.Series()).tolist()
            }
            woe_stats_json = json.dumps(woe_stats)

            # Save to woe_bins table
            cursor.execute("""
                INSERT OR REPLACE INTO woe_bins
                (symbol, feature_name, binning_transformer, n_bins, splits, iv, woe_stats)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (symbol, feature_name, transformer_blob, len(binning_table), splits_json, iv, woe_stats_json))

            # Save to feature_information_value table
            cursor.execute("""
                INSERT OR REPLACE INTO feature_information_value
                (symbol, feature_name, information_value, strength)
                VALUES (?, ?, ?, ?)
            """, (symbol, feature_name, iv, strength))

            conn.commit()

            features_processed += 1
            logger.debug(f"      Feature {feature_name}: IV={iv:.4f} ({strength})")

        except Exception as e:
            logger.error(f"      Failed to save {feature_name}: {e}")
            continue

    logger.info(f"    Processed {features_processed} features from {view_name}")
    return features_processed


# ============================================================================
# FEATURE SELECTION
# ============================================================================

def select_features_by_iv(conn, symbol, top_n=100):
    """
    Select top N features per symbol by Information Value.

    Args:
        conn: SQLite connection
        symbol (str): Symbol name
        top_n (int): Number of features to select
    """
    logger.info(f"Selecting top {top_n} features for {symbol}...")

    cursor = conn.cursor()

    # Filter features with IV > 0.02 (useful)
    cursor.execute("""
        SELECT feature_name, information_value
        FROM feature_information_value
        WHERE symbol = ? AND information_value > ?
        ORDER BY information_value DESC
    """, (symbol, IV_THRESHOLDS['not_useful']))

    features = cursor.fetchall()

    if len(features) == 0:
        logger.warning(f"No useful features found for {symbol}")
        return

    # Select top N
    top_features = features[:top_n]

    # Update selected flag and rank
    for rank, (feature_name, iv) in enumerate(top_features, start=1):
        cursor.execute("""
            UPDATE feature_information_value
            SET selected = 1, rank = ?
            WHERE symbol = ? AND feature_name = ?
        """, (rank, symbol, feature_name))

    conn.commit()

    # Count by strength
    cursor.execute("""
        SELECT strength, COUNT(*) as count
        FROM feature_information_value
        WHERE symbol = ? AND selected = 1
        GROUP BY strength
        ORDER BY
            CASE strength
                WHEN 'strong' THEN 1
                WHEN 'medium' THEN 2
                WHEN 'weak' THEN 3
            END
    """, (symbol,))

    strength_counts = cursor.fetchall()

    logger.info(f"  Selected {len(top_features)} features:")
    for strength, count in strength_counts:
        logger.info(f"    {strength.capitalize()}: {count}")


# ============================================================================
# MAIN
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description='Apply OptBinning WoE transformation and select features by IV')
    parser.add_argument('--symbols', type=str, default='SPY,QQQ,IWM',
                        help='Comma-separated list of symbols to process')
    parser.add_argument('--top-n', type=int, default=100,
                        help='Number of top features to select per symbol')

    args = parser.parse_args()
    symbols = [s.strip().upper() for s in args.symbols.split(',')]

    logger.info("=" * 80)
    logger.info("OptBinning Feature Selection")
    logger.info("=" * 80)
    logger.info(f"Symbols: {symbols}")
    logger.info(f"Top N: {args.top_n}")
    logger.info(f"Max bins: {OPTBINNING_PARAMS['max_n_bins']}")
    logger.info(f"Min bin size: {OPTBINNING_PARAMS['min_bin_size']}")
    logger.info(f"IV threshold: {IV_THRESHOLDS['not_useful']}")
    logger.info("")

    # Connect to database
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Load targets for all symbols
    targets_df = load_targets(conn, symbols)

    # Process each symbol
    for symbol in symbols:
        logger.info("")
        logger.info(f"Processing {symbol}...")
        logger.info("-" * 80)

        total_features = 0

        # Process each view
        for view in ALL_VIEWS:
            features_count = process_view(conn, view, targets_df, symbol)
            total_features += features_count

        logger.info(f"Total features processed for {symbol}: {total_features}")

        # Select top N features by IV
        select_features_by_iv(conn, symbol, top_n=args.top_n)

        # Summary
        cursor.execute("""
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN information_value > 0.3 THEN 1 ELSE 0 END) as strong,
                SUM(CASE WHEN information_value BETWEEN 0.1 AND 0.3 THEN 1 ELSE 0 END) as medium,
                SUM(CASE WHEN information_value BETWEEN 0.02 AND 0.1 THEN 1 ELSE 0 END) as weak,
                SUM(CASE WHEN selected = 1 THEN 1 ELSE 0 END) as selected
            FROM feature_information_value
            WHERE symbol = ?
        """, (symbol,))

        stats = cursor.fetchone()
        logger.info("")
        logger.info(f"Summary for {symbol}:")
        logger.info(f"  Total features: {stats[0]}")
        logger.info(f"  Strong (IV > 0.3): {stats[1]}")
        logger.info(f"  Medium (IV 0.1-0.3): {stats[2]}")
        logger.info(f"  Weak (IV 0.02-0.1): {stats[3]}")
        logger.info(f"  Selected (top {args.top_n}): {stats[4]}")

    conn.close()

    logger.info("")
    logger.info("=" * 80)
    logger.info("OptBinning feature selection complete!")
    logger.info(f"Log saved to: {log_file}")
    logger.info("=" * 80)


if __name__ == '__main__':
    main()
