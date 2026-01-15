#!/usr/bin/env python3
"""
Production Inference Script - Generate predictions using trained hybrid models

This script:
1. Loads the active model for each symbol (from hybrid_models table)
2. Loads WoE binning transformers (from woe_bins table)
3. Collects current features from database views
4. Applies WoE transformation
5. Generates predictions
6. Stores predictions in daily_predictions table

Usage:
    python v4/ml/production_inference.py --symbols SPY,QQQ,IWM
    python v4/ml/production_inference.py --symbols SPY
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
from sklearn.impute import SimpleImputer

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import DB_PATHS

# Get database path
DB_PATH = DB_PATHS.SENTIMENT_DB

# Setup logging
log_file = f"/tmp/production_inference_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def load_active_model(symbol, conn):
    """
    Load the active model for a symbol from the database.

    Args:
        symbol: Symbol name (SPY, QQQ, IWM)
        conn: SQLite connection

    Returns:
        tuple: (model, model_type, feature_names, woe_bin_ids, imputer)
    """
    logger.info(f"{symbol}: Loading active model...")

    cursor = conn.cursor()
    cursor.execute("""
        SELECT model_blob, model_type, feature_names, woe_bin_ids, imputer_blob
        FROM hybrid_models
        WHERE model_name = ?
        AND is_active = 1
        ORDER BY trained_at DESC
        LIMIT 1
    """, (f"{symbol}_binary_model",))

    result = cursor.fetchone()

    if result is None:
        logger.error(f"{symbol}: No active model found in database")
        return None, None, None, None, None

    model_blob, model_type, feature_names_json, woe_bin_ids_json, imputer_blob = result

    # Deserialize model
    model = pickle.loads(model_blob)

    # Parse metadata
    feature_names = json.loads(feature_names_json)
    woe_bin_ids = json.loads(woe_bin_ids_json) if woe_bin_ids_json else []

    # Deserialize imputer (XGBoost models only)
    imputer = pickle.loads(imputer_blob) if imputer_blob else None

    logger.info(f"{symbol}: Loaded {model_type} model with {len(feature_names)} features")

    return model, model_type, feature_names, woe_bin_ids, imputer


def load_woe_transformers(symbol, feature_names, conn):
    """
    Load WoE binning transformers for a symbol.

    Args:
        symbol: Symbol name
        feature_names: List of feature names
        conn: SQLite connection

    Returns:
        dict: {feature_name: OptBinning transformer}
    """
    logger.info(f"{symbol}: Loading WoE transformers...")

    cursor = conn.cursor()

    # Create placeholders for IN clause
    placeholders = ','.join(['?' for _ in feature_names])
    cursor.execute(f"""
        SELECT feature_name, binning_transformer
        FROM woe_bins
        WHERE symbol = ? AND feature_name IN ({placeholders})
    """, [symbol] + feature_names)

    transformers = {}
    for feat_name, transformer_blob in cursor.fetchall():
        transformers[feat_name] = pickle.loads(transformer_blob)

    logger.info(f"{symbol}: Loaded {len(transformers)} WoE transformers")

    return transformers


def collect_current_features(symbol, conn):
    """
    Collect current features from database views.

    Args:
        symbol: Symbol name
        conn: SQLite connection

    Returns:
        pd.DataFrame: Features for the symbol (latest row)
    """
    logger.info(f"{symbol}: Collecting current features...")

    # This is a simplified version - in production, you'd collect real-time data
    # For now, we'll load the latest available data from the views

    from v4.ml.load_production_features import load_production_features

    # Load production features (returns date + symbol-prefixed features)
    df = load_production_features(symbol, conn)

    if len(df) == 0:
        logger.error(f"{symbol}: No features found")
        return None

    # Get the most recent row
    latest = df.iloc[-1:].copy()

    logger.info(f"{symbol}: Collected features for date {latest['date'].values[0]}")

    return latest


def apply_woe_transformation(symbol, df_raw, feature_names, woe_transformers):
    """
    Apply WoE transformation to features.

    Args:
        symbol: Symbol name
        df_raw: Raw features DataFrame
        feature_names: List of feature names
        woe_transformers: Dict of {feature_name: OptBinning transformer}

    Returns:
        pd.DataFrame: WoE-transformed features
    """
    logger.info(f"{symbol}: Applying WoE transformation...")

    X_woe = pd.DataFrame(index=df_raw.index)

    for feat_name in feature_names:
        if feat_name not in woe_transformers:
            logger.warning(f"{symbol}: WoE transformer not found for {feat_name}, skipping")
            continue

        transformer = woe_transformers[feat_name]

        # Try to find the feature in raw data (with or without symbol prefix)
        if feat_name in df_raw.columns:
            feature_to_transform = feat_name
        elif f"{symbol}-{feat_name}" in df_raw.columns:
            feature_to_transform = f"{symbol}-{feat_name}"
        else:
            logger.warning(f"{symbol}: Feature {feat_name} not found in raw data")
            continue

        # Apply WoE transformation
        try:
            X_woe[feat_name] = transformer.transform(df_raw[feature_to_transform].values)
        except Exception as e:
            logger.error(f"{symbol}: Failed to transform {feat_name}: {e}")
            # Fill with 0 (neutral WoE value)
            X_woe[feat_name] = 0.0

    logger.info(f"{symbol}: Transformed {len(X_woe.columns)} features")

    return X_woe


def generate_prediction(symbol, model, model_type, X_woe, imputer=None):
    """
    Generate prediction using the model.

    Args:
        symbol: Symbol name
        model: Trained model (LR or XGBoost)
        model_type: 'logistic_regression' or 'xgboost'
        X_woe: WoE-transformed features
        imputer: SimpleImputer for XGBoost (optional)

    Returns:
        tuple: (prediction, probability)
    """
    logger.info(f"{symbol}: Generating prediction...")

    # Prepare features
    X = X_woe.values

    # Impute for XGBoost
    if model_type == 'xgboost' and imputer is not None:
        X = imputer.transform(X)

    # Generate prediction
    prediction = model.predict(X)[0]
    probability = model.predict_proba(X)[0, 1]

    logger.info(f"{symbol}: Prediction={prediction}, Probability={probability:.4f}")

    return int(prediction), float(probability)


def save_prediction(symbol, date, prediction, probability, model_type, conn):
    """
    Save prediction to database.

    Args:
        symbol: Symbol name
        date: Date string (YYYY-MM-DD)
        prediction: Binary prediction (0 or 1)
        probability: Prediction probability
        model_type: Model type used
        conn: SQLite connection
    """
    logger.info(f"{symbol}: Saving prediction...")

    cursor = conn.cursor()

    # Get model_id from hybrid_models table
    cursor.execute("""
        SELECT id
        FROM hybrid_models
        WHERE model_name = ?
        AND model_type = ?
        AND is_active = 1
        ORDER BY trained_at DESC
        LIMIT 1
    """, (f"{symbol}_binary_model", model_type))

    result = cursor.fetchone()
    if result is None:
        logger.error(f"{symbol}: Could not find model_id in hybrid_models table")
        return

    model_id = result[0]

    # Save prediction with correct schema
    # probabilities: JSON array of probabilities for both classes
    probabilities_json = json.dumps([1 - probability, probability])

    cursor.execute("""
        INSERT OR REPLACE INTO daily_predictions
        (date, model_id, symbol, probabilities, predicted_class, confidence, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        date,
        model_id,
        symbol,
        probabilities_json,
        prediction,
        probability,
        datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    ))

    conn.commit()

    logger.info(f"{symbol}: Prediction saved (model_id={model_id})")


def run_inference(symbols, conn):
    """
    Run inference for all symbols.

    Args:
        symbols: List of symbols
        conn: SQLite connection
    """
    logger.info("=" * 80)
    logger.info("Production Inference")
    logger.info("=" * 80)
    logger.info(f"Symbols: {symbols}")
    logger.info("")

    results = {}

    for symbol in symbols:
        logger.info("")
        logger.info("=" * 80)
        logger.info(f"Processing {symbol}")
        logger.info("=" * 80)

        # 1. Load active model
        model, model_type, feature_names, woe_bin_ids, imputer = load_active_model(symbol, conn)

        if model is None:
            logger.error(f"{symbol}: Skipping due to missing model")
            continue

        # 2. Load WoE transformers
        woe_transformers = load_woe_transformers(symbol, feature_names, conn)

        # 3. Collect current features
        df_features = collect_current_features(symbol, conn)

        if df_features is None:
            logger.error(f"{symbol}: Skipping due to missing features")
            continue

        # 4. Apply WoE transformation
        X_woe = apply_woe_transformation(symbol, df_features, feature_names, woe_transformers)

        # 5. Generate prediction
        prediction, probability = generate_prediction(symbol, model, model_type, X_woe, imputer)

        # 6. Save prediction
        current_date = datetime.now().strftime('%Y-%m-%d')
        save_prediction(symbol, current_date, prediction, probability, model_type, conn)

        results[symbol] = {
            'prediction': prediction,
            'probability': probability,
            'model_type': model_type,
            'date': current_date
        }

    return results


def main():
    parser = argparse.ArgumentParser(description='Generate predictions using production models')
    parser.add_argument(
        '--symbols',
        type=str,
        default='SPY,QQQ,IWM',
        help='Comma-separated list of symbols to process'
    )

    args = parser.parse_args()
    symbols = [s.strip().upper() for s in args.symbols.split(',')]

    # Connect to database
    conn = sqlite3.connect(DB_PATH)

    try:
        # Run inference
        results = run_inference(symbols, conn)

        # Print summary
        logger.info("")
        logger.info("=" * 80)
        logger.info("Inference Complete!")
        logger.info("=" * 80)
        logger.info("")
        logger.info("Summary:")
        for symbol, result in results.items():
            direction = "UP" if result['prediction'] == 1 else "DOWN"
            logger.info(f"  {symbol}:")
            logger.info(f"    Prediction: {direction} ({result['prediction']})")
            logger.info(f"    Probability: {result['probability']:.4f}")
            logger.info(f"    Model: {result['model_type']}")

        logger.info("")
        logger.info(f"Log saved to: {log_file}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
