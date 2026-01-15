#!/usr/bin/env python3
"""
Train Hybrid Models - Logistic Regression + XGBoost with WoE features

This script trains both Logistic Regression and XGBoost models on WoE-transformed features,
compares their performance, and selects the best model per symbol.

Usage:
    python v4/ml/train_hybrid_models.py --symbols SPY,QQQ,IWM --max-evals 50
    python v4/ml/train_hybrid_models.py --symbols SPY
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
from sklearn.linear_model import LogisticRegression
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    confusion_matrix
)
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit
from xgboost import XGBClassifier

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import DB_PATHS
from v4.ml.load_production_features import load_woe_features

# Get database path
DB_PATH = DB_PATHS.SENTIMENT_DB

# Setup logging
log_file = f"/tmp/train_hybrid_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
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
# LOGISTIC REGRESSION TRAINING
# ============================================================================

def train_logistic_regression(symbol, X, y):
    """
    Train Logistic Regression with GridSearchCV on WoE features.

    Args:
        symbol: Symbol name
        X: WoE-transformed features (DataFrame)
        y: Target values (Series)

    Returns:
        tuple: (best_model, best_params, metrics)
    """
    logger.info(f"{symbol}: Training Logistic Regression...")

    # Time-based split (80% train, 20% test)
    split_idx = int(len(X) * 0.8)
    X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
    y_train, y_test = y[:split_idx], y[split_idx:]

    logger.info(f"{symbol}: Train={len(X_train)}, Test={len(X_test)}")

    # Grid search for regularization
    param_grid = {'C': [0.001, 0.01, 0.1, 1, 10, 100]}
    lr = LogisticRegression(
        penalty='l2',
        class_weight='balanced',
        random_state=42,
        max_iter=1000,
        n_jobs=-1
    )

    grid_search = GridSearchCV(
        lr,
        param_grid,
        cv=TimeSeriesSplit(n_splits=5),
        scoring='f1_macro',
        n_jobs=-1
    )

    grid_search.fit(X_train, y_train)

    # Best model
    best_lr = grid_search.best_estimator_
    logger.info(f"{symbol}: Best C = {grid_search.best_params_['C']}")

    # Evaluate
    y_pred = best_lr.predict(X_test)
    y_prob = best_lr.predict_proba(X_test)

    metrics = {
        'f1_macro': f1_score(y_test, y_pred, average='macro'),
        'f1_binary': f1_score(y_test, y_pred, average='binary'),
        'precision': precision_score(y_test, y_pred, average='binary'),
        'recall': recall_score(y_test, y_pred, average='binary'),
        'auc': roc_auc_score(y_test, y_prob[:, 1]),
        'confusion_matrix': confusion_matrix(y_test, y_pred).tolist(),
        'train_samples': len(X_train),
        'test_samples': len(X_test)
    }

    logger.info(f"{symbol}: LR Test F1 = {metrics['f1_macro']:.4f}")
    logger.info(f"{symbol}: LR Test AUC = {metrics['auc']:.4f}")

    return best_lr, grid_search.best_params_, metrics


# ============================================================================
# XGBOOST TRAINING (reusing existing pattern)
# ============================================================================

# Parameter space for Bayesian optimization
XGB_SPACE = {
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


def xgb_objective_function(params, X, y):
    """Hyperopt objective function for XGBoost."""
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

    tscv = TimeSeriesSplit(n_splits=5)
    fold_f1_scores = []

    for train_idx, test_idx in tscv.split(X):
        # Handle both DataFrame and numpy arrays
        if isinstance(X, pd.DataFrame):
            X_train_fold = X.iloc[train_idx].copy()
            X_test_fold = X.iloc[test_idx].copy()
        else:
            X_train_fold = X[train_idx].copy()
            X_test_fold = X[test_idx].copy()

        if isinstance(y, pd.Series):
            y_train_fold = y.iloc[train_idx].copy()
            y_test_fold = y.iloc[test_idx].copy()
        else:
            y_train_fold = y[train_idx].copy()
            y_test_fold = y[test_idx].copy()

        # Note: WoE features should not have NaN (OptBinning handles this)
        # But we'll impute just in case
        imputer = SimpleImputer(strategy='median')
        X_train_fold_imputed = imputer.fit_transform(X_train_fold)
        X_test_fold_imputed = imputer.transform(X_test_fold)

        model = XGBClassifier(**param_dict)
        model.fit(
            X_train_fold_imputed,
            y_train_fold,
            eval_set=[(X_test_fold_imputed, y_test_fold)],
            verbose=False
        )

        y_pred = model.predict(X_test_fold_imputed)
        f1 = f1_score(y_test_fold, y_pred, average='macro')
        fold_f1_scores.append(f1)

    mean_f1 = np.mean(fold_f1_scores)
    return {'loss': -mean_f1, 'status': STATUS_OK}


def optimize_xgboost(symbol, X, y, max_evals=50):
    """
    Run Bayesian optimization for XGBoost.

    Args:
        symbol: Symbol name
        X: WoE-transformed features
        y: Target values
        max_evals: Number of evaluations

    Returns:
        tuple: (best_params, trials)
    """
    logger.info(f"{symbol}: Optimizing XGBoost hyperparameters ({max_evals} evaluations)")

    trials = Trials()

    def objective(params):
        return xgb_objective_function(params, X, y)

    best = fmin(
        fn=objective,
        space=XGB_SPACE,
        algo=tpe.suggest,
        max_evals=max_evals,
        trials=trials,
        verbose=1,
        rstate=np.random.default_rng(42)
    )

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

    best_score = -min(trials.losses())
    logger.info(f"{symbol}: Best XGBoost CV F1 = {best_score:.4f}")
    logger.info(f"{symbol}: Best params = {best_params}")

    return best_params, trials


def train_xgboost(symbol, X, y, best_params):
    """
    Train final XGBoost model with best hyperparameters.

    Args:
        symbol: Symbol name
        X: WoE-transformed features
        y: Target values
        best_params: Best hyperparameters from optimization

    Returns:
        tuple: (model, imputer, metrics)
    """
    logger.info(f"{symbol}: Training final XGBoost model...")

    # Time-based split (80% train, 20% test)
    split_idx = int(len(X) * 0.8)
    X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
    y_train, y_test = y[:split_idx], y[split_idx:]

    # Prepare parameters
    xgb_params = {
        **best_params,
        'objective': 'binary:logistic',
        'eval_metric': 'logloss',
        'random_state': 42,
        'n_jobs': -1
    }

    # Fit imputer on training data (for any remaining NaN)
    imputer = SimpleImputer(strategy='median')
    X_train_imputed = imputer.fit_transform(X_train)
    X_test_imputed = imputer.transform(X_test)

    # Train model
    model = XGBClassifier(**xgb_params)
    model.fit(
        X_train_imputed,
        y_train,
        eval_set=[(X_test_imputed, y_test)],
        verbose=False
    )

    # Evaluate
    y_pred = model.predict(X_test_imputed)
    y_prob = model.predict_proba(X_test_imputed)

    metrics = {
        'f1_macro': f1_score(y_test, y_pred, average='macro'),
        'f1_binary': f1_score(y_test, y_pred, average='binary'),
        'precision': precision_score(y_test, y_pred, average='binary'),
        'recall': recall_score(y_test, y_pred, average='binary'),
        'auc': roc_auc_score(y_test, y_prob[:, 1]),
        'confusion_matrix': confusion_matrix(y_test, y_pred).tolist(),
        'train_samples': len(X_train),
        'test_samples': len(X_test)
    }

    logger.info(f"{symbol}: XGBoost Test F1 = {metrics['f1_macro']:.4f}")
    logger.info(f"{symbol}: XGBoost Test AUC = {metrics['auc']:.4f}")

    return model, imputer, metrics


# ============================================================================
# MODEL COMPARISON & STORAGE
# ============================================================================

def compare_and_select_models(symbol, lr_model, lr_params, lr_metrics,
                              xgb_model, xgb_imputer, xgb_params, xgb_metrics,
                              feature_names, woe_bin_ids):
    """
    Compare LR and XGBoost models, select winner, save both to database.

    Args:
        symbol: Symbol name
        lr_model, lr_params, lr_metrics: Logistic Regression model and results
        xgb_model, xgb_imputer, xgb_params, xgb_metrics: XGBoost model and results
        feature_names: List of feature names
        woe_bin_ids: List of woe_bins.id used

    Returns:
        str: Winner model type ('logistic_regression' or 'xgboost')
    """
    logger.info("")
    logger.info(f"{symbol}: Model Comparison")
    logger.info("-" * 80)

    # Compare F1 scores
    lr_f1 = lr_metrics['f1_macro']
    xgb_f1 = xgb_metrics['f1_macro']

    logger.info(f"  Logistic Regression: F1={lr_f1:.4f}, AUC={lr_metrics['auc']:.4f}")
    logger.info(f"  XGBoost:            F1={xgb_f1:.4f}, AUC={xgb_metrics['auc']:.4f}")

    # Select winner (prefer LR if diff < 0.03 for simplicity)
    if lr_f1 >= xgb_f1 - 0.03:
        winner = 'logistic_regression'
        logger.info(f"  Winner: Logistic Regression (F1 diff: {xgb_f1 - lr_f1:.4f})")
    else:
        winner = 'xgboost'
        logger.info(f"  Winner: XGBoost (F1 diff: {xgb_f1 - lr_f1:.4f})")

    # Save both models to database
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    trained_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # Save Logistic Regression
    try:
        lr_blob = pickle.dumps(lr_model)
        cursor.execute("""
            INSERT INTO hybrid_models
            (model_name, model_type, model_blob, feature_names, hyperparameters,
             metrics, trained_at, is_active, training_samples, feature_count, woe_bin_ids)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            f"{symbol}_binary_model",
            'logistic_regression',
            lr_blob,
            json.dumps(feature_names),
            json.dumps(lr_params),
            json.dumps(lr_metrics),
            trained_at,
            1 if winner == 'logistic_regression' else 0,
            lr_metrics['train_samples'] + lr_metrics['test_samples'],
            len(feature_names),
            json.dumps(woe_bin_ids)
        ))
        logger.info(f"{symbol}: Saved Logistic Regression model")
    except Exception as e:
        logger.error(f"{symbol}: Failed to save LR model: {e}")

    # Save XGBoost
    try:
        xgb_blob = pickle.dumps(xgb_model)
        imputer_blob = pickle.dumps(xgb_imputer)
        cursor.execute("""
            INSERT INTO hybrid_models
            (model_name, model_type, model_blob, feature_names, hyperparameters,
             metrics, trained_at, is_active, training_samples, feature_count,
             imputer_blob, woe_bin_ids)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            f"{symbol}_binary_model",
            'xgboost',
            xgb_blob,
            json.dumps(feature_names),
            json.dumps(xgb_params),
            json.dumps(xgb_metrics),
            trained_at,
            1 if winner == 'xgboost' else 0,
            xgb_metrics['train_samples'] + xgb_metrics['test_samples'],
            len(feature_names),
            imputer_blob,
            json.dumps(woe_bin_ids)
        ))
        logger.info(f"{symbol}: Saved XGBoost model")
    except Exception as e:
        logger.error(f"{symbol}: Failed to save XGBoost model: {e}")

    conn.commit()
    conn.close()

    return winner


# ============================================================================
# MAIN
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description='Train hybrid models (LR + XGBoost) on WoE features')
    parser.add_argument('--symbols', type=str, default='SPY,QQQ,IWM',
                        help='Comma-separated list of symbols to process')
    parser.add_argument('--max-evals', type=int, default=50,
                        help='Number of Bayesian optimization evaluations for XGBoost')

    args = parser.parse_args()
    symbols = [s.strip().upper() for s in args.symbols.split(',')]

    logger.info("=" * 80)
    logger.info("Hybrid Model Training (Logistic Regression + XGBoost)")
    logger.info("=" * 80)
    logger.info(f"Symbols: {symbols}")
    logger.info(f"XGBoost evaluations: {args.max_evals}")
    logger.info("")

    # Connect to database
    conn = sqlite3.connect(DB_PATH)

    results = {}

    # Process each symbol
    for symbol in symbols:
        logger.info("")
        logger.info("=" * 80)
        logger.info(f"Processing {symbol}")
        logger.info("=" * 80)

        # Load WoE-transformed features
        X_woe, y, feature_names, woe_bin_ids = load_woe_features(symbol, conn)

        if X_woe is None:
            logger.error(f"{symbol}: Failed to load WoE features, skipping")
            continue

        # Train Logistic Regression
        lr_model, lr_params, lr_metrics = train_logistic_regression(symbol, X_woe, y)

        # Optimize and train XGBoost
        xgb_best_params, xgb_trials = optimize_xgboost(symbol, X_woe, y, args.max_evals)
        xgb_model, xgb_imputer, xgb_metrics = train_xgboost(symbol, X_woe, y, xgb_best_params)

        # Compare and select winner
        winner = compare_and_select_models(
            symbol, lr_model, lr_params, lr_metrics,
            xgb_model, xgb_imputer, xgb_best_params, xgb_metrics,
            feature_names, woe_bin_ids
        )

        results[symbol] = {
            'winner': winner,
            'lr_f1': lr_metrics['f1_macro'],
            'xgb_f1': xgb_metrics['f1_macro'],
            'winner_f1': lr_metrics['f1_macro'] if winner == 'logistic_regression' else xgb_metrics['f1_macro']
        }

    conn.close()

    # Summary
    logger.info("")
    logger.info("=" * 80)
    logger.info("Training Complete!")
    logger.info("=" * 80)
    logger.info("")
    logger.info("Summary:")
    for symbol, result in results.items():
        logger.info(f"  {symbol}:")
        logger.info(f"    Winner: {result['winner']}")
        logger.info(f"    Winner F1: {result['winner_f1']:.4f}")
        logger.info(f"    LR F1: {result['lr_f1']:.4f}")
        logger.info(f"    XGBoost F1: {result['xgb_f1']:.4f}")

    logger.info("")
    logger.info(f"Log saved to: {log_file}")


if __name__ == '__main__':
    main()
