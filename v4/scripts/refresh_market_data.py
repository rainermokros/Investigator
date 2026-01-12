#!/usr/bin/env python3
"""
V4 Data Refresh - Orchestrates V3 Data Pipeline

This script runs the V3 data refresh pipeline to update the SQLite database
and generate features for model predictions.

V3 Pipeline:
1. tws_data_fetcher.py - Updates db/sentiment_data.db from IB
2. fgh.py - Generates final_features_all_targets.parquet
3. create_pca_features_all_targets.py - Generates PCA features

Usage:
    # Quick refresh (newest 100 rows)
    python3 v4/scripts/refresh_market_data.py

    # Full refresh (all data)
    python3 v4/scripts/refresh_market_data.py --full

    # Update database from IB
    python3 v4/scripts/refresh_market_data.py --update-db
"""

import sys
import subprocess
import argparse
from pathlib import Path
from datetime import datetime

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def run_script(script_name, description, full_mode=False, cwd=None):
    """Run a Python script and report success/failure."""
    print(f"\n{'='*70}")
    print(f"{description}")
    print(f"{'='*70}")
    print(f"Running: {script_name}")
    if full_mode:
        print(f"Mode: FULL (complete dataset)")
    else:
        print(f"Mode: QUICK (newest 100 rows only)")
    print(f"Started: {datetime.now().strftime('%H:%M:%S')}")

    try:
        cmd = [sys.executable, script_name]
        if full_mode and script_name in ['fgh.py', 'create_pca_features_all_targets.py']:
            cmd.append('--full')

        result = subprocess.run(
            cmd,
            check=True,
            capture_output=False,
            text=True,
            cwd=cwd
        )

        print(f"✓ {description} completed")
        print(f"Finished: {datetime.now().strftime('%H:%M:%S')}")
        return True

    except subprocess.CalledProcessError as e:
        print(f"✗ {description} failed with error code {e.returncode}")
        return False
    except FileNotFoundError:
        print(f"✗ Script not found: {script_name}")
        return False
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        return False


def check_database(db_path):
    """Check if the database exists and is accessible."""
    if not Path(db_path).exists():
        print(f"✗ Database not found: {db_path}")
        return False

    try:
        import sqlite3
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()
        conn.close()

        print(f"✓ Database found: {db_path}")
        print(f"  Tables: {', '.join([t[0] for t in tables])}")
        return True
    except Exception as e:
        print(f"✗ Error accessing database: {e}")
        return False


def check_output_file(file_path):
    """Check if output file exists."""
    if Path(file_path).exists():
        size_mb = Path(file_path).stat().st_size / (1024 * 1024)
        print(f"✓ Output file: {file_path} ({size_mb:.1f} MB)")
        return True
    else:
        print(f"✗ Output file not found: {file_path}")
        return False


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='V4 Data Refresh - Run V3 data pipeline'
    )

    parser.add_argument(
        '--update-db',
        action='store_true',
        help='Update database from IB Gateway (via tws_data_fetcher.py)'
    )

    parser.add_argument(
        '--full',
        action='store_true',
        help='Generate full dataset (default: quick mode with 100 rows)'
    )

    parser.add_argument(
        '--skip-pca',
        action='store_true',
        help='Skip PCA feature generation (quicker for testing)'
    )

    args = parser.parse_args()

    print("="*70)
    print("V4 DATA REFRESH - V3 Pipeline")
    print("="*70)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Configuration
    DB_PATH = "db/sentiment_data.db"
    CWD = project_root
    SCRIPTS = {
        'update_db': 'tws_data_fetcher.py',
        'generate_features': 'fgh.py',
        'generate_pca': 'create_pca_features_all_targets.py'
    }
    OUTPUT_FILES = {
        'final_features': 'final_features_all_targets.parquet',
        'pca_features': 'pca_features_all_targets.parquet'
    }

    # Step 0: Check database
    print(f"\n{'='*70}")
    print("STEP 0: Checking Database")
    print(f"{'='*70}")
    if not check_database(DB_PATH):
        print("✗ Cannot proceed without database")
        sys.exit(1)

    # Step 1: Update database (optional)
    if args.update_db:
        success = run_script(
            SCRIPTS['update_db'],
            "STEP 1: Updating db/sentiment_data.db from IB Gateway",
            full_mode=False,
            cwd=CWD
        )

        if not success:
            print("⚠ Database update failed, continuing with existing data")
    else:
        print(f"\n{'='*70}")
        print("STEP 1: Database Update Skipped")
        print(f"{'='*70}")
        print("Using existing data in database")
        print("Tip: Use --update-db to fetch fresh data from IB Gateway")

    # Step 2: Generate final features
    success = run_script(
        SCRIPTS['generate_features'],
        "STEP 2: Generating final_features_all_targets.parquet",
        full_mode=args.full,
        cwd=CWD
    )

    if not success:
        print("\n✗ Failed to generate final features")
        sys.exit(1)

    # Verify output
    if not check_output_file(OUTPUT_FILES['final_features']):
        print("\n✗ Final features file not created")
        sys.exit(1)

    # Step 3: Generate PCA features (optional)
    if not args.skip_pca:
        success = run_script(
            SCRIPTS['generate_pca'],
            "STEP 3: Generating pca_features_all_targets.parquet",
            full_mode=args.full,
            cwd=CWD
        )

        if not success:
            print("\n✗ Failed to generate PCA features")
            sys.exit(1)

        # Verify output
        if not check_output_file(OUTPUT_FILES['pca_features']):
            print("\n✗ PCA features file not created")
            sys.exit(1)
    else:
        print(f"\n{'='*70}")
        print("STEP 3: PCA Generation Skipped (--skip-pca)")
        print(f"{'='*70}")

    # Summary
    print("\n" + "="*70)
    print("V4 DATA REFRESH COMPLETE")
    print("="*70)
    print(f"✓ Database: {DB_PATH}")
    print(f"✓ Features: {OUTPUT_FILES['final_features']}")
    if not args.skip_pca:
        print(f"✓ PCA Features: {OUTPUT_FILES['pca_features']}")
    print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70)

    print("\n✓ Ready to run model predictions:")
    print("  python3 v4/scripts/run_model_predictions.py")


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
