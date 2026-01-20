#!/usr/bin/env python3
"""
V4 Model Training Pipeline - Master Script

Runs the complete model training pipeline:
Step 1: Create WoE-transformed training datasets
Step 2: Train models (Logistic Regression + XGBoost)
Step 3: Evaluate with time-series cross-validation
Step 4: Deploy best models to production

Usage:
    python3 v4/scripts/run_model_training_pipeline.py
"""

import subprocess
import sys
from pathlib import Path
from datetime import datetime

project_root = Path(__file__).parent.parent.parent


def run_step(script_name: str, step_number: int, step_description: str):
    """Run a pipeline step."""
    script_path = project_root / script_name

    print(f"\n{'='*70}")
    print(f"STEP {step_number}: {step_description}")
    print(f"{'='*70}")

    if not script_path.exists():
        print(f"✗ Script not found: {script_path}")
        return False

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=project_root
    )

    if result.returncode != 0:
        print(f"✗ Step {step_number} failed with exit code {result.returncode}")
        return False

    print(f"✓ Step {step_number} completed")
    return True


def main():
    print("="*70)
    print("V4 MODEL TRAINING PIPELINE")
    print("="*70)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"\nThis pipeline will:")
    print(f"  Step 1: Create WoE-transformed training datasets")
    print(f"  Step 2: Train Logistic Regression and XGBoost models")
    print(f"  Step 3: Evaluate with 5-fold time-series cross-validation")
    print(f"  Step 4: Deploy best models to production")

    print(f"\nPrerequisites:")
    print(f"  ✓ Approved features selected (top 100 per target)")
    print(f"  ✓ Continuous WoE transformers fitted")
    print(f"  ✓ XGBoost installed: pip install xgboost scikit-learn")

    response = input("\nProceed? (yes/no): ").strip().lower()

    if response != 'yes':
        print("Pipeline cancelled.")
        return

    # Run steps
    steps = [
        ("v4/scripts/create_training_datasets.py", 1, "Create Training Datasets"),
        ("v4/scripts/train_models.py", 2, "Train Models"),
        ("v4/scripts/deploy_models.py", 3, "Deploy Best Models"),
    ]

    for script_name, step_number, step_description in steps:
        if not run_step(script_name, step_number, step_description):
            print(f"\n✗ Pipeline failed at step {step_number}")
            print(f"Please check the error and fix manually")
            return

    print("\n" + "="*70)
    print("PIPELINE COMPLETE")
    print("="*70)
    print("\n✓ All steps completed successfully")
    print("\nDeliverables:")
    print("  1. training_datasets table: WoE-transformed features")
    print("  2. trained_models table: Logistic Regression + XGBoost")
    print("  3. deployed_models table: Best models in production")
    print("  4. v4/data/deployment_report.txt: Deployment summary")
    print("\nNext steps:")
    print("  1. Set up daily inference pipeline")
    print("  2. Monitor model performance and feature drift")
    print("  3. Retrain models quarterly")
    print(f"\nFinished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")


if __name__ == '__main__':
    main()
