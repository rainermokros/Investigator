#!/usr/bin/env python3
"""
Step 2 & 3: Train and Evaluate Models

This script:
1. Loads WoE-transformed training datasets
2. Trains Logistic Regression and XGBoost models
3. Evaluates with 5-fold time-series cross-validation
4. Saves best models to database

Usage:
    python3 v4/scripts/train_models.py
"""

import sys
import sqlite3
import pandas as pd
import pickle
import json
import numpy as np
from pathlib import Path
from datetime import datetime

from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score, classification_report, confusion_matrix

try:
    import xgboost as xgb
    XGB_AVAILABLE = True
except ImportError:
    XGB_AVAILABLE = False
    print("Warning: XGBoost not installed. Install with: pip install xgboost")

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def load_training_data(conn, target_symbol: str) -> pd.DataFrame:
    """Load training dataset from database."""
    print(f"\nLoading training data for {target_symbol}...")

    query = """
        SELECT date, features, target_value
        FROM training_datasets
        WHERE symbol = ?
        ORDER BY date
    """
    df = pd.read_sql_query(query, conn, params=(target_symbol,))

    # Parse JSON features
    features_list = []
    for features_json in df['features']:
        features_dict = json.loads(features_json)
        features_list.append(features_dict)

    df_features = pd.DataFrame(features_list)
    df_features['date'] = df['date']
    df_features['target_value'] = df['target_value']
    df_features['date'] = pd.to_datetime(df_features['date'])

    print(f"  Loaded: {len(df_features)} samples × {len(df_features.columns)-2} features")

    return df_features


def evaluate_model(model, X_train, X_test, y_train, y_test, model_name: str) -> dict:
    """Train and evaluate a model."""
    # Train
    model.fit(X_train, y_train)

    # Predict
    y_pred = model.predict(X_test)

    # Get probabilities if available
    if hasattr(model, 'predict_proba'):
        y_pred_proba = model.predict_proba(X_test)[:, 1]
    else:
        y_pred_proba = y_pred

    # Metrics
    metrics = {
        'accuracy': accuracy_score(y_test, y_pred),
        'precision': precision_score(y_test, y_pred, zero_division=0),
        'recall': recall_score(y_test, y_pred, zero_division=0),
        'f1': f1_score(y_test, y_pred, zero_division=0),
        'auc': roc_auc_score(y_test, y_pred_proba) if len(np.unique(y_test)) > 1 else 0
    }

    print(f"\n    {model_name} Metrics:")
    print(f"      Accuracy: {metrics['accuracy']:.4f}")
    print(f"      Precision: {metrics['precision']:.4f}")
    print(f"      Recall: {metrics['recall']:.4f}")
    print(f"      F1: {metrics['f1']:.4f}")
    print(f"      AUC: {metrics['auc']:.4f}")

    return metrics


def train_and_evaluate_models(conn, target_symbol: str):
    """Train and evaluate models for a target symbol."""
    print(f"\n{'='*70}")
    print(f"TRAINING MODELS FOR: {target_symbol}")
    print(f"{'='*70}")

    # Load training data
    df = load_training_data(conn, target_symbol)

    # Prepare X and y
    feature_cols = [c for c in df.columns if c not in ['date', 'target_value']]
    X = df[feature_cols].values
    y = df['target_value'].values
    dates = df['date'].values

    print(f"\nDataset:")
    print(f"  Features: {len(feature_cols)}")
    print(f"  Samples: {len(X)}")
    print(f"  Target distribution: {np.bincount(y.astype(int))}")

    # Time-series cross-validation
    tscv = TimeSeriesSplit(n_splits=5)

    # Results storage
    lr_metrics_list = []
    xgb_metrics_list = []

    print(f"\nRunning 5-fold time-series cross-validation...")

    for fold, (train_idx, test_idx) in enumerate(tscv.split(X)):
        print(f"\n  Fold {fold + 1}/5:")
        print(f"    Train: {dates[train_idx[0]]} to {dates[train_idx[-1]]} ({len(train_idx)} samples)")
        print(f"    Test:  {dates[test_idx[0]]} to {dates[test_idx[-1]]} ({len(test_idx)} samples)")

        X_train, X_test = X[train_idx], X[test_idx]
        y_train, y_test = y[train_idx], y[test_idx]

        # Logistic Regression
        lr_model = LogisticRegression(
            max_iter=1000,
            class_weight='balanced',
            random_state=42
        )
        lr_metrics = evaluate_model(lr_model, X_train, X_test, y_train, y_test, "Logistic Regression")
        lr_metrics_list.append(lr_metrics)

        # XGBoost
        if XGB_AVAILABLE:
            xgb_model = xgb.XGBClassifier(
                n_estimators=100,
                max_depth=6,
                learning_rate=0.1,
                subsample=0.8,
                colsample_bytree=0.8,
                random_state=42,
                use_label_encoder=False,
                eval_metric='logloss'
            )
            xgb_metrics = evaluate_model(xgb_model, X_train, X_test, y_train, y_test, "XGBoost")
            xgb_metrics_list.append(xgb_metrics)

    # Calculate average metrics
    lr_avg = {
        k: np.mean([m[k] for m in lr_metrics_list])
        for k in lr_metrics_list[0].keys()
    }

    xgb_avg = {
        k: np.mean([m[k] for m in xgb_metrics_list])
        for k in xgb_metrics_list[0].keys()
    } if xgb_metrics_list else {}

    print(f"\n{'='*70}")
    print(f"AVERAGE METRICS ACROSS FOLDS")
    print(f"{'='*70}")
    print(f"\nLogistic Regression:")
    print(f"  Accuracy: {lr_avg['accuracy']:.4f}")
    print(f"  Precision: {lr_avg['precision']:.4f}")
    print(f"  Recall: {lr_avg['recall']:.4f}")
    print(f"  F1: {lr_avg['f1']:.4f}")
    print(f"  AUC: {lr_avg['auc']:.4f}")

    if xgb_avg:
        print(f"\nXGBoost:")
        print(f"  Accuracy: {xgb_avg['accuracy']:.4f}")
        print(f"  Precision: {xgb_avg['precision']:.4f}")
        print(f"  Recall: {xgb_avg['recall']:.4f}")
        print(f"  F1: {xgb_avg['f1']:.4f}")
        print(f"  AUC: {xgb_avg['auc']:.4f}")

    # Train final models on all data
    print(f"\n{'='*70}")
    print(f"TRAINING FINAL MODELS ON ALL DATA")
    print(f"{'='*70}")

    # Final Logistic Regression
    lr_final = LogisticRegression(
        max_iter=1000,
        class_weight='balanced',
        random_state=42
    )
    lr_final.fit(X, y)

    # Final XGBoost
    xgb_final = None
    if XGB_AVAILABLE:
        xgb_final = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=6,
            learning_rate=0.1,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            use_label_encoder=False,
            eval_metric='logloss'
        )
        xgb_final.fit(X, y)

    # Save models to database
    print(f"\nSaving models to database...")

    # Clear old models
    conn.execute("DELETE FROM trained_models WHERE symbol = ?", (target_symbol,))

    # Save Logistic Regression
    lr_blob = pickle.dumps(lr_final)
    conn.execute("""
        INSERT INTO trained_models (symbol, model_type, model_data, metrics)
        VALUES (?, ?, ?, ?)
    """, [target_symbol, 'logistic_regression', lr_blob, json.dumps(lr_avg)])

    # Save XGBoost
    if xgb_final:
        xgb_blob = pickle.dumps(xgb_final)
        conn.execute("""
            INSERT INTO trained_models (symbol, model_type, model_data, metrics)
            VALUES (?, ?, ?, ?)
        """, [target_symbol, 'xgboost', xgb_blob, json.dumps(xgb_avg)])

    conn.commit()

    print(f"✓ Models saved for {target_symbol}")

    return lr_avg, xgb_avg


def main():
    db_path = "db/sentiment_data.db"

    print("="*70)
    print("TRAIN AND EVALUATE MODELS")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    conn = sqlite3.connect(db_path)

    try:
        # Create trained_models table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trained_models (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                model_type TEXT NOT NULL,
                model_data BLOB NOT NULL,
                metrics TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, model_type)
            )
        """)
        conn.commit()

        target_symbols = ['SPY', 'QQQ', 'IWM']
        all_results = {}

        for target_symbol in target_symbols:
            lr_avg, xgb_avg = train_and_evaluate_models(conn, target_symbol)
            all_results[target_symbol] = {
                'logistic_regression': lr_avg,
                'xgboost': xgb_avg
            }

        print("\n" + "="*70)
        print("MODEL TRAINING COMPLETE")
        print("="*70)

        # Summary
        print(f"\nSummary:")
        for target_symbol, results in all_results.items():
            print(f"\n{target_symbol}:")
            lr = results['logistic_regression']
            xgb = results['xgboost']
            print(f"  Logistic Regression: Acc={lr['accuracy']:.4f}, F1={lr['f1']:.4f}, AUC={lr['auc']:.4f}")
            if xgb:
                print(f"  XGBoost:             Acc={xgb['accuracy']:.4f}, F1={xgb['f1']:.4f}, AUC={xgb['auc']:.4f}")

        print(f"\n✓ Models saved to: trained_models table")
        print(f"\nNext: Step 4 - Deploy best models")
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
