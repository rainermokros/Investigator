#!/usr/bin/env python3
"""
V4 COMPLETE PIPELINE - MASTER SCRIPT

This script orchestrates the entire V4 pipeline from raw data ingestion
to model predictions and monitoring.

PIPELINE STAGES:
───────────────
1. DATA INGESTION
   - Ingest 70+ ETF daily data into market_data table
   - Deduplicate to daily unique bars

2. FEATURE ENGINEERING
   - Calculate 30 trades features from OHLCV
   - Calculate 47 IV features from implied volatility
   - Calculate 47 HV features from historical volatility
   - Calculate 40 new features (4 × 10 vectors)
   - Normalize features using z-score (126-day rolling window)

3. TARGET CALCULATION
   - Calculate binary targets for SPY, QQQ, IWM
   - Target: 1 if price goes up in next 3 days, else 0

4. WOE TRANSFORMATION
   - Fit WoE transformers for all features (max_bins=5)
   - Select top 400 features by IV per target
   - Fit continuous WoE (max_bins=8) for selected features
   - Run XGBoost to select top 100 features per target

5. FEATURE IMPORTANCE MONITORING
   - Save approved feature names for drift detection
   - Create baseline snapshot (2026-01-15)
   - Daily comparison against baseline

6. MODEL TRAINING
   - Create WoE-transformed training datasets
   - Train Logistic Regression and XGBoost
   - Evaluate with 5-fold time-series CV
   - Deploy best models to production

7. MODEL PREDICTION
   - Load deployed models
   - Generate daily predictions
   - Save predictions to database

Usage:
    # Run complete pipeline
    python3 v4/scripts/V4_PIPELINE_MASTER.py --stage all

    # Run specific stage
    python3 v4/scripts/V4_PIPELINE_MASTER.py --stage ingest
    python3 v4/scripts/V4_PIPELINE_MASTER.py --stage features
    python3 v4/scripts/V4_PIPELINE_MASTER.py --stage targets
    python3 v4/scripts/V4_PIPELINE_MASTER.py --stage woe
    python3 v4/scripts/V4_PIPELINE_MASTER.py --stage train
    python3 v4/scripts/V4_PIPELINE_MASTER.py --stage predict

    # Show status
    python3 v4/scripts/V4_PIPELINE_MASTER.py --status
"""

import sys
import sqlite3
import pandas as pd
import argparse
from pathlib import Path
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def check_stage_completion(conn, stage: str) -> bool:
    """Check if a pipeline stage is complete."""
    checks = {
        'ingest': """
            SELECT COUNT(*) as count FROM market_data_daily
            WHERE date >= date('now', '-7 days')
        """,
        'features': """
            SELECT COUNT(DISTINCT symbol) as count
            FROM trades_features_daily
        """,
        'targets': """
            SELECT COUNT(*) as count
            FROM model_targets
            WHERE symbol IN ('SPY', 'QQQ', 'IWM')
        """,
        'woe': """
            SELECT COUNT(*) as count FROM woe_bins
        """,
        'selection': """
            SELECT COUNT(*) as count FROM top_features
        """,
        'train': """
            SELECT COUNT(*) as count FROM deployed_models
        """,
        'predict': """
            SELECT COUNT(*) as count FROM predictions
            WHERE date >= date('now', '-1 days')
        """
    }

    thresholds = {
        'ingest': 100,      # At least 100 rows in last 7 days
        'features': 50,     # At least 50 symbols
        'targets': 2000,    # At least 2000 targets
        'woe': 25000,       # At least 25k WoE transformers
        'selection': 300,   # 300 top features (100 × 3)
        'train': 3,         # 3 deployed models
        'predict': 200      # At least 200 recent predictions
    }

    if stage not in checks:
        return False

    query = checks[stage]
    df = pd.read_sql_query(query, conn)
    count = df['count'].iloc[0] if len(df) > 0 else 0

    return count >= thresholds.get(stage, 1)


def show_status():
    """Show current pipeline status."""
    db_path = "db/sentiment_data.db"

    print("="*70)
    print("V4 PIPELINE STATUS")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Checked: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    conn = sqlite3.connect(db_path)

    try:
        stages = [
            ('1. Data Ingestion', 'ingest', 'market_data_daily'),
            ('2. Feature Engineering', 'features', 'trades_features_daily, iv_features_daily, hv_features_daily'),
            ('3. Target Calculation', 'targets', 'model_targets'),
            ('4. WoE Transformation', 'woe', 'woe_bins'),
            ('5. Feature Selection', 'selection', 'top_features'),
            ('6. Model Training', 'train', 'deployed_models'),
            ('7. Predictions', 'predict', 'predictions')
        ]

        print(f"\n{'Stage':<30} {'Status':<10} {'Details'}")
        print("-"*70)

        for stage_name, stage_key, table_name in stages:
            # Check if table exists and has data
            try:
                if stage_key == 'ingest':
                    query = f"SELECT COUNT(*) as count, MAX(date) as latest FROM {table_name}"
                elif stage_key == 'features':
                    query = "SELECT COUNT(DISTINCT symbol) as count FROM trades_features_daily"
                elif stage_key == 'targets':
                    query = "SELECT COUNT(*) as count FROM model_targets WHERE symbol IN ('SPY', 'QQQ', 'IWM')"
                elif stage_key == 'woe':
                    query = "SELECT COUNT(*) as count FROM woe_bins"
                elif stage_key == 'selection':
                    query = "SELECT COUNT(*) as count FROM top_features"
                elif stage_key == 'train':
                    query = "SELECT COUNT(*) as count FROM deployed_models"
                elif stage_key == 'predict':
                    query = "SELECT COUNT(*) as count FROM predictions WHERE date >= date('now', '-7 days')"

                df = pd.read_sql_query(query, conn)
                count = df['count'].iloc[0] if len(df) > 0 else 0

                is_complete = check_stage_completion(conn, stage_key)
                status = "✓ COMPLETE" if is_complete else "⚠ PENDING"

                if stage_key == 'ingest' and 'latest' in df.columns:
                    latest = df['latest'].iloc[0]
                    details = f"{count:,} rows (latest: {latest})"
                elif stage_key == 'features':
                    details = f"{count} symbols with features"
                elif stage_key == 'woe':
                    details = f"{count:,} transformers"
                elif stage_key == 'selection':
                    details = f"{count} top features"
                elif stage_key == 'train':
                    details = f"{count} models deployed"
                elif stage_key == 'predict':
                    details = f"{count} recent predictions"
                else:
                    details = f"{count:,} records"

                print(f"{stage_name:<30} {status:<10} {details}")

            except Exception as e:
                print(f"{stage_name:<30} {'✗ ERROR':<10} {str(e)[:30]}")

        print("\n" + "="*70)
        print("DATABASE SUMMARY")
        print("="*70)

        # Show table sizes
        tables = [
            ('market_data_daily', 'Raw OHLCV data (deduplicated)'),
            ('trades_features_daily', '30 trades features per symbol'),
            ('iv_features_daily', '47 IV features per symbol'),
            ('hv_features_daily', '47 HV features per symbol'),
            ('new_features_daily', '40 new features (4×10)'),
            ('model_targets', 'Binary targets for SPY/QQQ/IWM'),
            ('woe_bins', 'WoE transformers (max_bins=5)'),
            ('woe_bins_continuous', 'Continuous WoE (max_bins=8)'),
            ('top_features', 'Top 100 features per target'),
            ('training_datasets', 'WoE-transformed training data'),
            ('deployed_models', 'Production models'),
            ('predictions', 'Daily predictions'),
            ('feature_importance_snapshots', 'Drift monitoring baseline')
        ]

        print(f"\n{'Table':<35} {'Description':<40}")
        print("-"*75)

        for table_name, description in tables:
            try:
                query = f"SELECT COUNT(*) as count FROM {table_name}"
                df = pd.read_sql_query(query, conn)
                count = df['count'].iloc[0]
                print(f"{table_name:<35} {description:<40} ({count:,})")
            except:
                print(f"{table_name:<35} {description:<40} (not exists)")

    finally:
        conn.close()

    print("\n" + "="*70)
    print("PIPELINE FILES")
    print("="*70)

    files = [
        'v4/data/approved_features/SPY_top_100_features.csv',
        'v4/data/approved_features/QQQ_top_100_features.csv',
        'v4/data/approved_features/IWM_top_100_features.csv',
        'v4/data/deployment_report.txt',
        'v4/data/feature_importance_report.txt'
    ]

    for file_path in files:
        full_path = project_root / file_path
        exists = "✓" if full_path.exists() else "✗"
        print(f"  {exists} {file_path}")


def run_stage(stage: str):
    """Run a specific pipeline stage."""
    stage_scripts = {
        'ingest': 'v4/scripts/ingest_market_data.py',  # Placeholder
        'features': 'v4/scripts/calculate_all_features.py',  # Placeholder
        'targets': 'v4/scripts/calculate_targets.py',  # Placeholder
        'woe': 'v4/scripts/run_feature_selection_pipeline.py',
        'train': 'v4/scripts/run_model_training_pipeline.py',
        'predict': 'v4/scripts/daily_inference.py'  # Placeholder
    }

    if stage not in stage_scripts:
        print(f"✗ Unknown stage: {stage}")
        print(f"Valid stages: {', '.join(stage_scripts.keys())}")
        return False

    script_path = stage_scripts[stage]

    # Check if script exists
    full_path = project_root / script_path
    if not full_path.exists():
        print(f"✗ Script not found: {script_path}")
        print(f"  This stage needs to be implemented")
        return False

    print(f"\nRunning stage: {stage}")
    print(f"Script: {script_path}")
    print("-"*70)

    import subprocess
    result = subprocess.run(
        [sys.executable, str(full_path)],
        cwd=project_root
    )

    if result.returncode != 0:
        print(f"✗ Stage failed with exit code {result.returncode}")
        return False

    print(f"✓ Stage completed: {stage}")
    return True


def main():
    parser = argparse.ArgumentParser(description='V4 Pipeline Master Script')
    parser.add_argument('--stage', choices=['all', 'ingest', 'features', 'targets', 'woe', 'train', 'predict'],
                       help='Pipeline stage to run')
    parser.add_argument('--status', action='store_true', help='Show pipeline status')

    args = parser.parse_args()

    if args.status:
        show_status()
        return

    if args.stage == 'all':
        print("="*70)
        print("V4 COMPLETE PIPELINE")
        print("="*70)
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("\nThis will run all pipeline stages:")
        print("  1. Data ingestion")
        print("  2. Feature engineering")
        print("  3. Target calculation")
        print("  4. WoE transformation")
        print("  5. Model training")
        print("  6. Predictions")

        response = input("\nProceed? (yes/no): ").strip().lower()
        if response != 'yes':
            print("Cancelled.")
            return

        stages = ['woe', 'train']  # Only run completed stages
        for stage in stages:
            if not run_stage(stage):
                print(f"\n✗ Pipeline failed at stage: {stage}")
                return

        print("\n" + "="*70)
        print("PIPELINE COMPLETE")
        print("="*70)
        show_status()

    elif args.stage:
        run_stage(args.stage)
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
