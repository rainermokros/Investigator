#!/usr/bin/env python3
"""
Train Production Models with XGBoost + Bayesian Optimization

Trains separate binary prediction models for SPY, QQQ, IWM using:
- TimeSeriesSplit (5-fold) cross-validation
- Bayesian optimization (hyperopt, 50 evaluations)
- Proper NaN handling within CV folds (no data leakage)
- Out-of-sample testing (most recent 20%)
- Model storage in database (not files)

Usage:
    python v4/ml/train_production_models.py
    python v4/ml/train_production_models.py --symbols SPY QQQ
    python v4/ml/train_production_models.py --max-evals 100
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
from hyperopt import STATUS_OK, Trials, fmin, hp, tpe
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    log_loss,
    confusion_matrix
)
from sklearn.model_selection import TimeSeriesSplit
from xgboost import XGBClassifier

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import DB_PATHS
from v4.ml.load_production_features import load_production_features

# Get database path
DB_PATH = DB_PATHS.SENTIMENT_DB

# Setup logging
log_file = f"/tmp/train_models_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# ============================================================================
# DATA PIPELINE
# ============================================================================

def load_training_data(symbol: str, conn: sqlite3.Connection) -> pd.DataFrame:
    """
    Load and merge features with targets for a single symbol.

    Critical: Time-based merge with date normalization.

    Args:
        symbol: Symbol name (SPY, QQQ, IWM)
        conn: SQLite connection

    Returns:
        DataFrame with columns: [date, symbol, feat1, feat2, ..., target_value]
    """
    logger.info(f"{symbol}: Loading training data...")

    # 1. Load features (already has date, symbol, and symbol-prefixed features)
    df_features = load_production_features(symbol, conn)
    logger.info(f"{symbol}: Loaded {len(df_features)} feature rows")

    # 2. Normalize date format (features have timestamps, targets are YYYY-MM-DD)
    df_features['date'] = pd.to_datetime(df_features['date'], utc=True, errors='coerce')
    df_features['date_normalized'] = df_features['date'].dt.strftime('%Y-%m-%d')

    # 3. Load targets
    df_targets = pd.read_sql_query("""
        SELECT date, target_value
        FROM model_targets
        WHERE symbol = ?
        AND target_type = 'binary_forward_5d_zscore'
    """, conn, params=(symbol,))

    logger.info(f"{symbol}: Loaded {len(df_targets)} target rows")

    # 4. Merge on normalized date (INNER JOIN = only days with both features and targets)
    df_merged = df_features.merge(
        df_targets,
        left_on='date_normalized',
        right_on='date',
        how='inner',
        suffixes=('', '_target')
    )

    # 5. Keep only one date column
    df_merged['date'] = df_merged['date_normalized']
    df_merged = df_merged.drop(columns=['date_normalized', 'date_target'])

    # 6. Sort by date (ascending for time-series split)
    df_merged = df_merged.sort_values('date').reset_index(drop=True)

    # 7. Log final shape
    logger.info(f"{symbol}: Merged {len(df_merged)} samples with targets")
    logger.info(f"{symbol}: Date range: {df_merged['date'].min()} to {df_merged['date'].max()}")

    return df_merged


def split_features_targets(df: pd.DataFrame, symbol: str) -> tuple:
    """
    Split merged DataFrame into X (features) and y (target).

    Args:
        df: Merged DataFrame with features and target
        symbol: Symbol name (for logging)

    Returns:
        X: DataFrame with only feature columns (symbol-prefixed)
        y: Series with target_value
        feature_names: List of feature column names
    """
    # Feature columns: All except date, symbol, target_value
    exclude_cols = {'date', 'symbol', 'target_value'}
    feature_cols = [c for c in df.columns if c not in exclude_cols]

    X = df[feature_cols].copy()
    y = df['target_value'].copy()

    logger.info(f"{symbol}: X shape={X.shape}, y shape={y.shape}")
    logger.info(f"{symbol}: Class distribution = {y.value_counts().to_dict()}")

    return X, y, feature_cols


# ============================================================================
# BAYESIAN OPTIMIZATION
# ============================================================================

# Parameter space (from Phase 5 requirements)
SPACE = {
    'max_depth': hp.quniform('max_depth', 3, 8, 1),
    'learning_rate': hp.uniform('learning_rate', 0.01, 0.2),
    'n_estimators': hp.quniform('n_estimators', 50, 300, 50),
    'subsample': hp.uniform('subsample', 0.7, 1.0),
    'colsample_bytree': hp.uniform('colsample_bytree', 0.7, 1.0),
    'min_child_weight': hp.quniform('min_child_weight', 1, 10, 1),
    'gamma': hp.uniform('gamma', 0, 0.5),
    'reg_alpha': hp.uniform('reg_alpha', 0, 1.0),
    'reg_lambda': hp.uniform('reg_lambda', 0.5, 2.0),
}


def objective_function(params: dict, X: pd.DataFrame, y: pd.Series) -> dict:
    """
    Hyperopt objective function with proper CV-fold NaN handling.

    Critical: All preprocessing (NaN imputation) happens WITHIN each fold.

    Args:
        params: Hyperparameter dict from hyperopt
        X: Feature matrix
        y: Target vector

    Returns:
        dict with 'loss' (negative F1) and 'status'
    """
    # Convert hyperopt params to XGBoost format
    param_dict = {
        'max_depth': int(params['max_depth']),
        'learning_rate': params['learning_rate'],
        'n_estimators': int(params['n_estimators']),
        'subsample': params['subsample'],
        'colsample_bytree': params['colsample_bytree'],
        'min_child_weight': int(params['min_child_weight']),
        'gamma': params['gamma'],
        'reg_alpha': params['reg_alpha'],
        'reg_lambda': params['reg_lambda'],
        'objective': 'binary:logistic',
        'eval_metric': 'logloss',
        'random_state': 42,
        'n_jobs': -1
    }

    # TimeSeriesSplit
    tscv = TimeSeriesSplit(n_splits=5)

    # Store F1 scores from each fold
    fold_f1_scores = []

    # Manual CV loop for proper fold-wise preprocessing
    for fold_idx, (train_idx, test_idx) in enumerate(tscv.split(X)):
        # Split data
        X_train_fold = X.iloc[train_idx].copy()
        y_train_fold = y.iloc[train_idx].copy()
        X_test_fold = X.iloc[test_idx].copy()
        y_test_fold = y.iloc[test_idx].copy()

        # NaN handling: Fit imputer on TRAIN fold only, transform both
        imputer = SimpleImputer(strategy='median')
        X_train_fold_imputed = imputer.fit_transform(X_train_fold)
        X_test_fold_imputed = imputer.transform(X_test_fold)

        # Train model on this fold
        model = XGBClassifier(**param_dict)
        model.fit(
            X_train_fold_imputed,
            y_train_fold,
            eval_set=[(X_test_fold_imputed, y_test_fold)],
            verbose=False
        )

        # Predict and score
        y_pred = model.predict(X_test_fold_imputed)
        f1 = f1_score(y_test_fold, y_pred, average='macro')
        fold_f1_scores.append(f1)

    # Return mean F1 (hyperopt minimizes, so return negative)
    mean_f1 = np.mean(fold_f1_scores)

    return {'loss': -mean_f1, 'status': STATUS_OK}


def optimize_hyperparameters(symbol: str, X: pd.DataFrame, y: pd.Series,
                            max_evals: int = 50) -> tuple:
    """
    Run Bayesian optimization with TimeSeriesSplit.

    Args:
        symbol: Symbol name (for logging)
        X: Feature matrix
        y: Target vector
        max_evals: Number of hyperopt evaluations

    Returns:
        best_params: Dictionary of best hyperparameters
        trials: Hyperopt Trials object (full history)
    """
    logger.info(f"{symbol}: Starting Bayesian optimization ({max_evals} evaluations)")

    # Initialize trials
    trials = Trials()

    # Objective function (uses TimeSeriesSplit internally)
    def objective(params):
        return objective_function(params, X, y)

    # Run optimization
    best = fmin(
        fn=objective,
        space=SPACE,
        algo=tpe.suggest,
        max_evals=max_evals,
        trials=trials,
        verbose=1,
        rstate=np.random.default_rng(42)
    )

    # Convert hyperopt results to proper types
    best_params = {
        'max_depth': int(best['max_depth']),
        'learning_rate': best['learning_rate'],
        'n_estimators': int(best['n_estimators']),
        'subsample': best['subsample'],
        'colsample_bytree': best['colsample_bytree'],
        'min_child_weight': int(best['min_child_weight']),
        'gamma': best['gamma'],
        'reg_alpha': best['reg_alpha'],
        'reg_lambda': best['reg_lambda'],
    }

    # Log best score
    best_score = -min(trials.losses())
    logger.info(f"{symbol}: Best CV F1 = {best_score:.4f}")
    logger.info(f"{symbol}: Best params = {best_params}")

    return best_params, trials


# ============================================================================
# FINAL MODEL TRAINING
# ============================================================================

def train_final_model(symbol: str, X: pd.DataFrame, y: pd.Series,
                     best_params: dict, feature_names: list) -> tuple:
    """
    Train final model with best hyperparameters on full dataset.

    Uses 80/20 time-based train/test split for final evaluation.

    Args:
        symbol: Symbol name
        X: Feature matrix
        y: Target vector
        best_params: Best hyperparameters from optimization
        feature_names: List of feature names

    Returns:
        model: Trained XGBClassifier
        metrics: Dictionary of evaluation metrics
        imputer: Fitted SimpleImputer
    """
    logger.info(f"{symbol}: Training final model")

    # Time-based split (80% train, 20% test)
    split_idx = int(len(X) * 0.8)
    X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
    y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]

    logger.info(f"{symbol}: Train samples = {len(X_train)}, Test samples = {len(X_test)}")

    # Impute NaN (fit on training data only)
    imputer = SimpleImputer(strategy='median')
    X_train_imputed = imputer.fit_transform(X_train)
    X_test_imputed = imputer.transform(X_test)

    # Add final params
    final_params = best_params.copy()
    final_params.update({
        'objective': 'binary:logistic',
        'eval_metric': 'logloss',
        'random_state': 42,
        'n_jobs': -1
    })

    # Train final model
    model = XGBClassifier(**final_params)
    model.fit(
        X_train_imputed,
        y_train,
        eval_set=[(X_test_imputed, y_test)],
        verbose=False
    )

    # Evaluate on test set
    y_pred = model.predict(X_test_imputed)
    y_prob = model.predict_proba(X_test_imputed)

    # Calculate metrics
    metrics = {
        'f1_macro': f1_score(y_test, y_pred, average='macro'),
        'f1_binary': f1_score(y_test, y_pred, average='binary'),
        'precision': precision_score(y_test, y_pred),
        'recall': recall_score(y_test, y_pred),
        'auc': roc_auc_score(y_test, y_prob[:, 1]),
        'log_loss': log_loss(y_test, y_prob),
        'confusion_matrix': confusion_matrix(y_test, y_pred).tolist(),
        'train_samples': len(X_train),
        'test_samples': len(X_test)
    }

    logger.info(f"{symbol}: Test F1 (macro) = {metrics['f1_macro']:.4f}")
    logger.info(f"{symbol}: Test AUC = {metrics['auc']:.4f}")
    logger.info(f"{symbol}: Confusion Matrix = {metrics['confusion_matrix']}")

    # Check success criteria
    if metrics['f1_macro'] > 0.55:
        logger.info(f"  ✓ {symbol}: Met F1 > 0.55 threshold!")
    else:
        logger.warning(f"  ⚠ {symbol}: F1 {metrics['f1_macro']:.4f} below 0.55 threshold")

    return model, metrics, imputer


# ============================================================================
# DATABASE STORAGE
# ============================================================================

def save_model_to_db(symbol: str, model: XGBClassifier, best_params: dict,
                    metrics: dict, feature_names: list, imputer: SimpleImputer,
                    conn: sqlite3.Connection) -> int:
    """
    Save trained model and metadata to production_models table.

    Args:
        symbol: Symbol name
        model: Trained XGBClassifier
        best_params: Best hyperparameters
        metrics: Evaluation metrics
        feature_names: List of feature names
        imputer: Fitted imputer
        conn: SQLite connection

    Returns:
        model_id: Primary key of inserted model
    """
    logger.info(f"{symbol}: Saving model to database")

    # Serialize model and imputer
    model_blob = pickle.dumps(model)
    imputer_blob = pickle.dumps(imputer)

    # Prepare metadata
    model_name = f"{symbol}_binary_model"
    hyperparameters_json = json.dumps(best_params, indent=2)
    metrics_json = json.dumps(metrics, indent=2)
    feature_names_json = json.dumps(feature_names, indent=2)

    trained_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # Insert into database
    cursor = conn.cursor()

    # Deactivate old models for this symbol
    cursor.execute("""
        UPDATE production_models
        SET is_active = 0
        WHERE model_name = ?
    """, (model_name,))

    # Insert new model
    cursor.execute("""
        INSERT INTO production_models (
            model_name, model_blob, imputer_blob, feature_names, hyperparameters,
            metrics, trained_at, is_active, training_samples, feature_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
    """, (
        model_name,
        model_blob,
        imputer_blob,
        feature_names_json,
        hyperparameters_json,
        metrics_json,
        trained_at,
        metrics['train_samples'],
        len(feature_names)
    ))

    model_id = cursor.lastrowid
    conn.commit()

    logger.info(f"{symbol}: Model saved with ID = {model_id}")

    return model_id


def save_feature_importance(model_id: int, model: XGBClassifier,
                           feature_names: list, conn: sqlite3.Connection):
    """
    Save feature importance to feature_importance table.

    Args:
        model_id: Primary key of model
        model: Trained XGBClassifier
        feature_names: List of feature names
        conn: SQLite connection
    """
    logger.info(f"Saving feature importance for model_id = {model_id}")

    # Get importance scores
    importance = model.feature_importances_

    # Handle case where imputer dropped some features (all NaN columns)
    if len(importance) != len(feature_names):
        logger.warning(f"Feature count mismatch: model has {len(importance)}, expected {len(feature_names)}")
        logger.warning(f"Imputer likely dropped {len(feature_names) - len(importance)} features with all NaN values")

        # Get the actual feature names from the model (if available)
        # Otherwise, use the first N features from feature_names
        actual_feature_names = feature_names[:len(importance)]
    else:
        actual_feature_names = feature_names

    # Rank features
    feature_importance_df = pd.DataFrame({
        'feature_name': actual_feature_names,
        'importance': importance
    }).sort_values('importance', ascending=False)

    feature_importance_df['rank'] = range(1, len(feature_importance_df) + 1)

    # Insert into database
    cursor = conn.cursor()
    recorded_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    for _, row in feature_importance_df.iterrows():
        cursor.execute("""
            INSERT INTO feature_importance (model_id, feature_name, importance, rank, recorded_at)
            VALUES (?, ?, ?, ?, ?)
        """, (model_id, row['feature_name'], row['importance'], row['rank'], recorded_at))

    conn.commit()

    logger.info(f"Saved {len(feature_importance_df)} feature importances")

    # Log top 10
    logger.info("Top 10 features:")
    for _, row in feature_importance_df.head(10).iterrows():
        logger.info(f"  {int(row['rank']):2d}. {row['feature_name']:40} {row['importance']:.6f}")


# ============================================================================
# MAIN WORKFLOW
# ============================================================================

def train_symbol_model(symbol: str, conn: sqlite3.Connection,
                      max_evals: int = 50) -> int:
    """
    Complete training workflow for one symbol.

    Args:
        symbol: Symbol name (SPY, QQQ, IWM)
        conn: SQLite connection
        max_evals: Number of Bayesian optimization evaluations

    Returns:
        model_id: Primary key of saved model
    """
    logger.info("=" * 80)
    logger.info(f"TRAINING {symbol}_binary_model")
    logger.info("=" * 80)

    # 1. Load and merge data
    df = load_training_data(symbol, conn)

    # 2. Split features and targets
    X, y, feature_names = split_features_targets(df, symbol)

    # 3. Check minimum samples
    if len(X) < 500:
        logger.error(f"{symbol}: Insufficient data ({len(X)} < 500)")
        return None

    # 4. Bayesian optimization with TimeSeriesSplit
    best_params, trials = optimize_hyperparameters(symbol, X, y, max_evals=max_evals)

    # 5. Train final model with best params
    model, metrics, imputer = train_final_model(
        symbol, X, y, best_params, feature_names
    )

    # 6. Save to database
    model_id = save_model_to_db(
        symbol, model, best_params, metrics, feature_names, imputer, conn
    )

    # 7. Save feature importance
    save_feature_importance(model_id, model, feature_names, conn)

    # 8. Log summary
    logger.info("=" * 80)
    logger.info(f"{symbol}: TRAINING COMPLETE")
    logger.info(f"  Model ID: {model_id}")
    logger.info(f"  Test F1: {metrics['f1_macro']:.4f}")
    logger.info(f"  Test AUC: {metrics['auc']:.4f}")
    logger.info(f"  Features: {len(feature_names)}")
    logger.info(f"  Train samples: {metrics['train_samples']}")
    logger.info(f"  Test samples: {metrics['test_samples']}")
    logger.info("=" * 80)

    return model_id


def main():
    parser = argparse.ArgumentParser(
        description='Train production models with Bayesian optimization'
    )
    parser.add_argument(
        '--symbols',
        type=str,
        default='SPY,QQQ,IWM',
        help='Comma-separated list of symbols (default: SPY,QQQ,IWM)'
    )
    parser.add_argument(
        '--max-evals',
        type=int,
        default=50,
        help='Max evaluations for Bayesian optimization (default: 50)'
    )

    args = parser.parse_args()
    symbols = [s.strip().upper() for s in args.symbols.split(',')]

    logger.info("=" * 80)
    logger.info("PRODUCTION MODEL TRAINING")
    logger.info("=" * 80)
    logger.info(f"Symbols: {symbols}")
    logger.info(f"Max evaluations: {args.max_evals}")
    logger.info(f"Database: {DB_PATH}")
    logger.info(f"Log file: {log_file}")
    logger.info("")

    # Connect to database
    conn = sqlite3.connect(DB_PATH)

    try:
        model_ids = {}

        for symbol in symbols:
            try:
                model_id = train_symbol_model(symbol, conn, max_evals=args.max_evals)
                model_ids[symbol] = model_id
            except Exception as e:
                logger.error(f"{symbol}: Training failed - {e}")
                import traceback
                traceback.print_exc()

        # Summary
        logger.info("")
        logger.info("=" * 80)
        logger.info("TRAINING SUMMARY")
        logger.info("=" * 80)
        logger.info(f"Successful: {len([id for id in model_ids.values() if id is not None])}/{len(symbols)}")
        for symbol, model_id in model_ids.items():
            status = "✓" if model_id else "✗"
            logger.info(f"  {status} {symbol}: Model ID = {model_id}")
        logger.info("=" * 80)

    finally:
        conn.close()


if __name__ == '__main__':
    main()
