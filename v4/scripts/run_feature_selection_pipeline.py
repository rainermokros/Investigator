#!/usr/bin/env python3
"""
V4 Feature Selection Pipeline - Master Script

Runs the complete feature selection pipeline:
Step 1: Select top 400 features by IV
Step 2: Fit continuous WoE for selected features (max_bins=8)
Step 3: XGBoost feature selection to find top 100 features
PAUSE: Show report for user approval

Usage:
    python3 v4/scripts/run_feature_selection_pipeline.py
"""

import subprocess
import sys
from pathlib import Path
from datetime import datetime

project_root = Path(__file__).parent.parent.parent


def run_step(script_name: str, step_number: int):
    """Run a pipeline step."""
    script_path = project_root / script_name

    print(f"\n{'='*70}")
    print(f"STEP {step_number}: {script_name}")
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
    print("V4 FEATURE SELECTION PIPELINE")
    print("="*70)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"\nThis pipeline will:")
    print(f"  Step 1: Select top 400 features per target by IV")
    print(f"  Step 2: Fit continuous WoE (max_bins=8) for selected features")
    print(f"  Step 3: Run XGBoost to find top 100 features per target")
    print(f"  PAUSE:  Show feature importance report for approval")

    print(f"\nPrerequisites:")
    print(f"  ✓ WoE fitting must be complete (27,156 transformers)")
    print(f"  ✓ XGBoost installed: pip install xgboost scikit-learn")

    response = input("\nProceed? (yes/no): ").strip().lower()

    if response != 'yes':
        print("Pipeline cancelled.")
        return

    # Run steps
    steps = [
        ("v4/scripts/step1_select_top_400_features.py", 1),
        ("v4/scripts/step2_fit_continuous_woe.py", 2),
        ("v4/scripts/step3_xgboost_feature_selection.py", 3),
    ]

    for script_name, step_number in steps:
        if not run_step(script_name, step_number):
            print(f"\n✗ Pipeline failed at step {step_number}")
            print(f"Please check the error and fix manually")
            return

    print("\n" + "="*70)
    print("PIPELINE COMPLETE")
    print("="*70)
    print("\n✓ All steps completed successfully")
    print("✓ Feature importance report: v4/data/feature_importance_report.txt")
    print("\nNext steps:")
    print("  1. Review the feature importance report")
    print("  2. Approve the top 100 features for each target")
    print("  3. Or manually adjust and re-run if needed")
    print(f"\nFinished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")


if __name__ == '__main__':
    main()
