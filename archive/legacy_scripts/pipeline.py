#!/usr/bin/env python3
"""
Main pipeline script for updating the database and generating PCA features.

This script orchestrates the following steps:
1. Updates the SQLite database with new data (optional)
2. Generates final_features_all_targets.parquet from the database
3. Generates pca_features_all_targets.parquet using PCA transformation

Usage:
    python pipeline.py [--update-db] [--skip-fetch] [--full]

Options:
    --update-db      Fetch new data from TWS before generating features
    --skip-fetch     Skip data fetching, only regenerate features from existing data
    --full           Generate complete dataset (default: only newest 100 rows for quick prediction)
"""

import argparse
import os
import sys
import subprocess
from datetime import datetime


def run_script(script_path: str, description: str, full_mode: bool = False) -> bool:
    """
    Run a Python script and report success/failure.

    Args:
        script_path: Path to the Python script to run
        description: Description of what the script does
        full_mode: Whether to generate full dataset or quick mode (100 rows)

    Returns:
        True if successful, False otherwise
    """
    print(f"\n{'='*60}")
    print(f"{description}")
    print(f"{'='*60}")
    print(f"Running: {script_path}")
    if full_mode:
        print(f"Mode: FULL (complete dataset)")
    else:
        print(f"Mode: QUICK (newest 100 rows only)")
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    try:
        cmd = [sys.executable, script_path]
        if full_mode:
            cmd.append('--full')
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=False,
            text=True
        )
        print(f"✓ {description} completed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ {description} failed with error code {e.returncode}")
        return False
    except FileNotFoundError:
        print(f"✗ Script not found: {script_path}")
        return False
    except Exception as e:
        print(f"✗ Unexpected error running {script_path}: {e}")
        return False


def check_database(db_path: str) -> bool:
    """Check if the database exists and is accessible."""
    if not os.path.exists(db_path):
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


def check_input_file(file_path: str) -> bool:
    """Check if the input file exists."""
    if os.path.exists(file_path):
        size_mb = os.path.getsize(file_path) / (1024 * 1024)
        print(f"✓ Input file found: {file_path} ({size_mb:.1f} MB)")
        return True
    else:
        print(f"✗ Input file not found: {file_path}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description='Pipeline for updating database and generating PCA features'
    )
    parser.add_argument(
        '--update-db',
        action='store_true',
        help='Fetch new data from TWS before generating features'
    )
    parser.add_argument(
        '--skip-fetch',
        action='store_true',
        help='Skip data fetching, only regenerate features from existing data'
    )
    parser.add_argument(
        '--full',
        action='store_true',
        help='Generate complete dataset (default: quick mode with newest 100 rows)'
    )

    args = parser.parse_args()

    print("=" * 60)
    print("SENTIMENT DATA PIPELINE")
    print("=" * 60)
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Configuration
    DB_PATH = "db/sentiment_data.db"
    SCRIPTS = {
        'update_db': 'tws_data_fetcher.py',
        'generate_features': 'fgh.py',
        'generate_pca': 'create_pca_features_all_targets.py'
    }
    FILES = {
        'final_features': 'final_features_all_targets.parquet',
        'pca_features': 'pca_features_all_targets.parquet'
    }

    # Step 0: Check database
    print(f"\n{'='*60}")
    print("STEP 0: Checking database")
    print(f"{'='*60}")
    if not check_database(DB_PATH):
        print("✗ Cannot proceed without a valid database")
        sys.exit(1)

    # Step 1: Update database (optional)
    if args.update_db and not args.skip_fetch:
        if not run_script(
            SCRIPTS['update_db'],
            "STEP 1: Updating database with new data from TWS"
        ):
            print("Warning: Database update failed, but continuing with existing data...")
    else:
        print(f"\n{'='*60}")
        print("STEP 1: Database update skipped")
        print(f"{'='*60}")
        print("Using existing data in database")

    # Step 2: Generate final features
    success = run_script(
        SCRIPTS['generate_features'],
        "STEP 2: Generating final_features_all_targets.parquet",
        full_mode=args.full
    )

    if not success:
        print("\n✗ Failed to generate final features. Cannot continue.")
        sys.exit(1)

    # Verify output file was created
    if not check_input_file(FILES['final_features']):
        print("\n✗ Final features file was not created. Cannot continue.")
        sys.exit(1)

    # Step 3: Generate PCA features
    success = run_script(
        SCRIPTS['generate_pca'],
        "STEP 3: Generating pca_features_all_targets.parquet",
        full_mode=args.full
    )

    if not success:
        print("\n✗ Failed to generate PCA features.")
        sys.exit(1)

    # Verify output file was created
    if not check_input_file(FILES['pca_features']):
        print("\n✗ PCA features file was not created.")
        sys.exit(1)

    # Summary
    print(f"\n{'='*60}")
    print("PIPELINE COMPLETED SUCCESSFULLY")
    print(f"{'='*60}")
    print(f"Finished at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"\nOutput files:")
    print(f"  • {FILES['final_features']}")
    print(f"  • {FILES['pca_features']}")
    print(f"\nDatabase: {DB_PATH}")
    print("\n✓ Ready for the next step!")


if __name__ == "__main__":
    main()
