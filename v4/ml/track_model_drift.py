#!/usr/bin/env python3
"""
Model Drift Tracking Script - Weekly analysis of model performance

This script performs weekly drift analysis by:
1. Loading recent predictions from database
2. Comparing with actual outcomes (from model_targets)
3. Calculating performance metrics (F1, precision, recall, AUC)
4. Detecting drift (performance degradation)
5. Generating alerts if retraining is needed

Usage:
    python v4/ml/track_model_drift.py --symbols SPY,QQQ,IWM
    python v4/ml/track_model_drift.py --symbols SPY --weeks 4
"""

import argparse
import json
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    confusion_matrix
)

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import DB_PATHS

# Get database path
DB_PATH = DB_PATHS.SENTIMENT_DB

# Setup logging
log_file = f"/tmp/track_model_drift_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# Drift thresholds
DRIFT_THRESHOLDS = {
    'f1_decline': 0.05,           # Alert if F1 drops by 0.05
    'precision_decline': 0.10,    # Alert if precision drops by 0.10
    'recall_decline': 0.10,       # Alert if recall drops by 0.10
    'auc_decline': 0.08,          # Alert if AUC drops by 0.08
    'min_samples': 20,             # Minimum samples for analysis
}


def load_recent_predictions(symbol, weeks_back=4, conn=None):
    """
    Load recent predictions from database.

    Args:
        symbol: Symbol name
        weeks_back: Number of weeks to look back
        conn: SQLite connection

    Returns:
        pd.DataFrame: Predictions with dates, predicted_class, probabilities
    """
    logger.info(f"{symbol}: Loading predictions from last {weeks_back} weeks...")

    close_conn = False
    if conn is None:
        conn = sqlite3.connect(DB_PATH)
        close_conn = True

    try:
        cutoff_date = (datetime.now() - timedelta(weeks=weeks_back)).strftime('%Y-%m-%d')

        query = """
            SELECT
                dp.date,
                dp.symbol,
                dp.predicted_class,
                dp.probabilities,
                dp.confidence,
                dp.created_at,
                hm.model_type,
                hm.trained_at
            FROM daily_predictions dp
            JOIN hybrid_models hm ON dp.model_id = hm.id
            WHERE dp.symbol = ?
            AND dp.date >= ?
            ORDER BY dp.date DESC
        """

        df = pd.read_sql_query(query, conn, params=(symbol, cutoff_date))

        if len(df) == 0:
            logger.warning(f"{symbol}: No predictions found in last {weeks_back} weeks")
            return None

        # Parse probabilities JSON
        df['prob_down'] = df['probabilities'].apply(lambda x: json.loads(x)[0])
        df['prob_up'] = df['probabilities'].apply(lambda x: json.loads(x)[1])

        logger.info(f"{symbol}: Loaded {len(df)} predictions")

        return df

    finally:
        if close_conn:
            conn.close()


def load_actual_outcomes(symbol, dates, conn=None):
    """
    Load actual outcomes from model_targets table.

    Args:
        symbol: Symbol name
        dates: List of dates to query
        conn: SQLite connection

    Returns:
        pd.DataFrame: Actual outcomes with target_value
    """
    logger.info(f"{symbol}: Loading actual outcomes...")

    close_conn = False
    if conn is None:
        conn = sqlite3.connect(DB_PATH)
        close_conn = True

    try:
        placeholders = ','.join(['?' for _ in dates])
        query = f"""
            SELECT date, target_value
            FROM model_targets
            WHERE symbol = ?
            AND date IN ({placeholders})
            AND target_type = 'binary_forward_5d_zscore'
        """

        df = pd.read_sql_query(query, conn, params=(symbol, *dates))

        if len(df) == 0:
            logger.warning(f"{symbol}: No actual outcomes found")
            return None

        logger.info(f"{symbol}: Loaded {len(df)} actual outcomes")

        return df

    finally:
        if close_conn:
            conn.close()


def calculate_metrics(predictions_df, actual_df):
    """
    Calculate performance metrics.

    Args:
        predictions_df: DataFrame with predictions
        actual_df: DataFrame with actual outcomes

    Returns:
        dict: Performance metrics
    """
    # Merge predictions with actual outcomes
    merged = predictions_df.merge(actual_df, on=['date', 'symbol'], how='inner')

    if len(merged) < DRIFT_THRESHOLDS['min_samples']:
        logger.warning(f"Insufficient samples for analysis: {len(merged)}")
        return None

    y_true = merged['target_value'].values
    y_pred = merged['predicted_class'].values
    y_prob = merged['prob_up'].values

    metrics = {
        'n_samples': len(merged),
        'f1_macro': f1_score(y_true, y_pred, average='macro'),
        'f1_binary': f1_score(y_true, y_pred, average='binary'),
        'precision': precision_score(y_true, y_pred, average='binary', zero_division=0),
        'recall': recall_score(y_true, y_pred, average='binary', zero_division=0),
        'auc': roc_auc_score(y_true, y_prob) if len(np.unique(y_true)) > 1 else 0.5,
        'confusion_matrix': confusion_matrix(y_true, y_pred).tolist(),
        'date_range': (merged['date'].min(), merged['date'].max())
    }

    return metrics


def detect_drift(symbol, current_metrics, baseline_metrics=None):
    """
    Detect model drift by comparing current vs baseline metrics.

    Args:
        symbol: Symbol name
        current_metrics: Current performance metrics
        baseline_metrics: Baseline metrics (from training)

    Returns:
        dict: Drift detection results
    """
    logger.info(f"{symbol}: Detecting drift...")

    # Use training metrics as baseline if not provided
    if baseline_metrics is None:
        # Get baseline from database (training metrics)
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        cursor.execute("""
            SELECT metrics, trained_at
            FROM hybrid_models
            WHERE model_name = ?
            AND is_active = 1
            ORDER BY trained_at DESC
            LIMIT 1
        """, (f"{symbol}_binary_model",))

        result = cursor.fetchone()
        conn.close()

        if result is None:
            logger.warning(f"{symbol}: No baseline metrics found")
            return None

        baseline_metrics = json.loads(result[0])

    drift_detected = False
    alerts = []

    # Compare F1 score
    baseline_f1 = baseline_metrics.get('f1_macro', 0)
    current_f1 = current_metrics.get('f1_macro', 0)
    f1_decline = baseline_f1 - current_f1

    if f1_decline > DRIFT_THRESHOLDS['f1_decline']:
        drift_detected = True
        alerts.append(f"F1 declined by {f1_decline:.4f} (baseline: {baseline_f1:.4f}, current: {current_f1:.4f})")

    # Compare precision
    baseline_precision = baseline_metrics.get('precision', 0)
    current_precision = current_metrics.get('precision', 0)
    precision_decline = baseline_precision - current_precision

    if precision_decline > DRIFT_THRESHOLDS['precision_decline']:
        drift_detected = True
        alerts.append(f"Precision declined by {precision_decline:.4f}")

    # Compare recall
    baseline_recall = baseline_metrics.get('recall', 0)
    current_recall = current_metrics.get('recall', 0)
    recall_decline = baseline_recall - current_recall

    if recall_decline > DRIFT_THRESHOLDS['recall_decline']:
        drift_detected = True
        alerts.append(f"Recall declined by {recall_decline:.4f}")

    # Compare AUC
    baseline_auc = baseline_metrics.get('auc', 0)
    current_auc = current_metrics.get('auc', 0)
    auc_decline = baseline_auc - current_auc

    if auc_decline > DRIFT_THRESHOLDS['auc_decline']:
        drift_detected = True
        alerts.append(f"AUC declined by {auc_decline:.4f}")

    drift_info = {
        'drift_detected': drift_detected,
        'alerts': alerts,
        'baseline_metrics': baseline_metrics,
        'current_metrics': current_metrics,
        'declines': {
            'f1': f1_decline,
            'precision': precision_decline,
            'recall': recall_decline,
            'auc': auc_decline
        }
    }

    if drift_detected:
        logger.warning(f"{symbol}: ⚠️  DRIFT DETECTED!")
        for alert in alerts:
            logger.warning(f"  - {alert}")
    else:
        logger.info(f"{symbol}: ✅ No drift detected")

    return drift_info


def save_drift_report(symbol, drift_info, conn):
    """
    Save drift report to database.

    Args:
        symbol: Symbol name
        drift_info: Drift detection results
        conn: SQLite connection
    """
    logger.info(f"{symbol}: Saving drift report...")

    cursor = conn.cursor()

    # Check if drift_tracking table exists, if not create it
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS model_drift_tracking (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            analysis_date TEXT NOT NULL,
            drift_detected BOOLEAN NOT NULL,
            alerts TEXT,
            baseline_metrics TEXT NOT NULL,
            current_metrics TEXT NOT NULL,
            n_samples INTEGER NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(symbol, analysis_date)
        )
    """)

    # Save report
    cursor.execute("""
        INSERT OR REPLACE INTO model_drift_tracking
        (symbol, analysis_date, drift_detected, alerts, baseline_metrics, current_metrics, n_samples)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        symbol,
        datetime.now().strftime('%Y-%m-%d'),
        drift_info['drift_detected'],
        json.dumps(drift_info['alerts']) if drift_info['alerts'] else None,
        json.dumps(drift_info['baseline_metrics']),
        json.dumps(drift_info['current_metrics']),
        drift_info['current_metrics']['n_samples']
    ))

    conn.commit()
    logger.info(f"{symbol}: Drift report saved")


def generate_summary_report(all_drift_info):
    """Generate summary report for all symbols."""
    logger.info("")
    logger.info("=" * 80)
    logger.info("Model Drift Analysis Summary")
    logger.info("=" * 80)
    logger.info("")

    for symbol, drift_info in all_drift_info.items():
        if drift_info is None:
            continue

        logger.info(f"{symbol}:")
        logger.info(f"  Samples: {drift_info['current_metrics']['n_samples']}")
        logger.info(f"  Current F1: {drift_info['current_metrics']['f1_macro']:.4f}")
        logger.info(f"  Baseline F1: {drift_info['baseline_metrics']['f1_macro']:.4f}")
        logger.info(f"  F1 Decline: {drift_info['declines']['f1']:.4f}")

        if drift_info['drift_detected']:
            logger.info(f"  Status: ⚠️  DRIFT DETECTED")
            logger.info("  Alerts:")
            for alert in drift_info['alerts']:
                logger.info(f"    - {alert}")
        else:
            logger.info(f"  Status: ✅ NO DRIFT")
        logger.info("")


def main():
    parser = argparse.ArgumentParser(description='Track model drift and generate alerts')
    parser.add_argument(
        '--symbols',
        type=str,
        default='SPY,QQQ,IWM',
        help='Comma-separated list of symbols to analyze'
    )
    parser.add_argument(
        '--weeks',
        type=int,
        default=4,
        help='Number of weeks to look back for analysis'
    )

    args = parser.parse_args()
    symbols = [s.strip().upper() for s in args.symbols.split(',')]

    logger.info("=" * 80)
    logger.info("Model Drift Tracking")
    logger.info("=" * 80)
    logger.info(f"Symbols: {symbols}")
    logger.info(f"Weeks back: {args.weeks}")
    logger.info("")

    conn = sqlite3.connect(DB_PATH)

    try:
        all_drift_info = {}

        for symbol in symbols:
            logger.info("")
            logger.info("=" * 80)
            logger.info(f"Analyzing {symbol}")
            logger.info("=" * 80)

            # Load predictions
            predictions_df = load_recent_predictions(symbol, args.weeks, conn)
            if predictions_df is None:
                logger.warning(f"{symbol}: Skipping - no predictions")
                continue

            # Load actual outcomes
            actual_df = load_actual_outcomes(symbol, predictions_df['date'].tolist(), conn)
            if actual_df is None:
                logger.warning(f"{symbol}: Skipping - no actual outcomes")
                logger.info(f"{symbol}: Note: Outcomes available 5 days after prediction date")
                continue

            # Calculate metrics
            current_metrics = calculate_metrics(predictions_df, actual_df)
            if current_metrics is None:
                logger.warning(f"{symbol}: Skipping - insufficient samples")
                continue

            # Detect drift
            drift_info = detect_drift(symbol, current_metrics)
            if drift_info is not None:
                all_drift_info[symbol] = drift_info

                # Save to database
                save_drift_report(symbol, drift_info, conn)

        # Generate summary
        generate_summary_report(all_drift_info)

        logger.info("")
        logger.info(f"Log saved to: {log_file}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
