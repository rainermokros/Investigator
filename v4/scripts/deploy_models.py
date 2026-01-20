#!/usr/bin/env python3
"""
Step 4: Deploy Best Models to Production

This script:
1. Evaluates Logistic Regression vs XGBoost for each target
2. Selects the best model based on AUC score
3. Deploys to production by updating deployed_models table
4. Creates deployment summary report

Usage:
    python3 v4/scripts/deploy_models.py
"""

import sys
import sqlite3
import pandas as pd
import pickle
import json
from pathlib import Path
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def deploy_best_models(conn):
    """Deploy best models to production."""
    print("="*70)
    print("DEPLOYING BEST MODELS TO PRODUCTION")
    print("="*70)

    # Load all trained models
    query = """
        SELECT symbol, model_type, model_data, metrics, created_at
        FROM trained_models
        ORDER BY symbol, model_type
    """
    df_models = pd.read_sql_query(query, conn)

    if len(df_models) == 0:
        print("\n✗ No trained models found!")
        print("Run train_models.py first")
        return

    # Create deployed_models table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS deployed_models (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            model_type TEXT NOT NULL,
            model_data BLOB NOT NULL,
            metrics TEXT NOT NULL,
            deployed_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(symbol)
        )
    """)
    conn.commit()

    target_symbols = ['SPY', 'QQQ', 'IWM']
    deployed = []

    for target_symbol in target_symbols:
        print(f"\n{'='*70}")
        print(f"Evaluating models for: {target_symbol}")
        print(f"{'='*70}")

        # Get models for this target
        target_models = df_models[df_models['symbol'] == target_symbol]

        if len(target_models) == 0:
            print(f"  ✗ No models found for {target_symbol}")
            continue

        # Parse metrics
        best_model = None
        best_auc = -1
        best_type = None

        for _, row in target_models.iterrows():
            metrics = json.loads(row['metrics'])
            auc = metrics.get('auc', 0)

            print(f"\n  {row['model_type']}:")
            print(f"    AUC: {auc:.4f}")
            print(f"    Accuracy: {metrics.get('accuracy', 0):.4f}")
            print(f"    F1: {metrics.get('f1', 0):.4f}")
            print(f"    Precision: {metrics.get('precision', 0):.4f}")
            print(f"    Recall: {metrics.get('recall', 0):.4f}")

            if auc > best_auc:
                best_auc = auc
                best_model = row['model_data']
                best_type = row['model_type']

        # Deploy best model
        if best_model is not None:
            print(f"\n  ✓ Selected best model: {best_type} (AUC={best_auc:.4f})")

            # Clear old deployment
            conn.execute("DELETE FROM deployed_models WHERE symbol = ?", (target_symbol,))

            # Deploy new model
            metrics = json.loads(df_models[
                (df_models['symbol'] == target_symbol) &
                (df_models['model_type'] == best_type)
            ]['metrics'].iloc[0])

            conn.execute("""
                INSERT INTO deployed_models (symbol, model_type, model_data, metrics)
                VALUES (?, ?, ?, ?)
            """, [target_symbol, best_type, best_model, json.dumps(metrics)])

            conn.commit()

            deployed.append({
                'symbol': target_symbol,
                'model_type': best_type,
                'auc': best_auc,
                'accuracy': metrics.get('accuracy', 0),
                'f1': metrics.get('f1', 0)
            })

            print(f"  ✓ Deployed to production")

    # Summary
    print("\n" + "="*70)
    print("DEPLOYMENT SUMMARY")
    print("="*70)

    if deployed:
        print(f"\nDeployed {len(deployed)} models:")
        for model in deployed:
            print(f"\n{model['symbol']}:")
            print(f"  Model: {model['model_type']}")
            print(f"  AUC: {model['auc']:.4f}")
            print(f"  Accuracy: {model['accuracy']:.4f}")
            print(f"  F1: {model['f1']:.4f}")

        # Save deployment report
        report_dir = project_root / "v4" / "data"
        report_dir.mkdir(parents=True, exist_ok=True)

        report_file = report_dir / "deployment_report.txt"
        with open(report_file, 'w') as f:
            f.write("="*70 + "\n")
            f.write("MODEL DEPLOYMENT REPORT\n")
            f.write("="*70 + "\n")
            f.write(f"\nDeployment Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"\nDeployed {len(deployed)} models:\n")

            for model in deployed:
                f.write(f"\n{model['symbol']}:\n")
                f.write(f"  Model: {model['model_type']}\n")
                f.write(f"  AUC: {model['auc']:.4f}\n")
                f.write(f"  Accuracy: {model['accuracy']:.4f}\n")
                f.write(f"  F1: {model['f1']:.4f}\n")

            f.write("\n" + "="*70 + "\n")
            f.write("PRODUCTION READY\n")
            f.write("="*70 + "\n")

        print(f"\n✓ Deployment report saved to: {report_file}")
        print(f"\n{'='*70}")
        print("PRODUCTION DEPLOYMENT COMPLETE")
        print("="*70)
        print(f"\n✓ Models deployed to: deployed_models table")
        print(f"\nNext steps:")
        print(f"  1. Set up daily inference pipeline")
        print(f"  2. Monitor model performance")
        print(f"  3. Track feature importance drift")
        print(f"  4. Retrain models quarterly or when performance degrades")
        print(f"\nFinished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    else:
        print("\n✗ No models deployed")


def main():
    db_path = "db/sentiment_data.db"

    conn = sqlite3.connect(db_path)

    try:
        deploy_best_models(conn)
    finally:
        conn.close()


if __name__ == '__main__':
    main()
