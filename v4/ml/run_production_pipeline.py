#!/usr/bin/env python3
"""
Production Data Pipeline - Orchestrate data collection, WoE transformation, and inference

This script is the main entry point for production ML predictions. It orchestrates:
1. Data collection validation (ensure latest data exists)
2. WoE transformation (using pre-fitted transformers)
3. Model inference (using active models)
4. Prediction storage

Usage:
    # Run for all symbols
    python v4/ml/run_production_pipeline.py

    # Run for specific symbols
    python v4/ml/run_production_pipeline.py --symbols SPY,QQQ

    # Dry run (don't save predictions)
    python v4/ml/run_production_pipeline.py --dry-run
"""

import argparse
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import DB_PATHS

# Get database path
DB_PATH = DB_PATHS.SENTIMENT_DB

# Setup logging
log_file = f"/tmp/production_pipeline_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def validate_data_collection(symbol, conn):
    """
    Validate that recent data exists for the symbol.

    Args:
        symbol: Symbol name
        conn: SQLite connection

    Returns:
        bool: True if data is fresh, False otherwise
    """
    logger.info(f"{symbol}: Validating data collection...")

    cursor = conn.cursor()

    # Check most recent data in trades_indicators (main feature table)
    cursor.execute("""
        SELECT MAX(date) as latest_date
        FROM trades_indicators
        WHERE symbol = ?
    """, (symbol,))

    result = cursor.fetchone()
    if result is None or result[0] is None:
        logger.error(f"{symbol}: No data found in trades_indicators")
        return False

    # Parse date (handle various formats including timestamps)
    try:
        latest_date = pd.to_datetime(result[0], utc=True)
    except:
        # Fallback to string parsing
        latest_date_str = str(result[0])[:10]  # Extract YYYY-MM-DD
        latest_date = pd.to_datetime(latest_date_str)

    today = datetime.now().date()

    # Data should be from today or yesterday (allow weekends)
    days_old = (today - latest_date.date()).days

    if days_old <= 1:
        logger.info(f"{symbol}: Data is fresh (from {latest_date.date()}, {days_old} days old)")
        return True
    else:
        logger.warning(f"{symbol}: Data is stale (from {latest_date.date()}, {days_old} days old)")
        return False


def validate_model_availability(symbol, conn):
    """
    Validate that an active model exists for the symbol.

    Args:
        symbol: Symbol name
        conn: SQLite connection

    Returns:
        bool: True if model exists, False otherwise
    """
    logger.info(f"{symbol}: Validating model availability...")

    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) as count
        FROM hybrid_models
        WHERE model_name = ?
        AND is_active = 1
    """, (f"{symbol}_binary_model",))

    count = cursor.fetchone()[0]

    if count > 0:
        logger.info(f"{symbol}: Active model found")
        return True
    else:
        logger.error(f"{symbol}: No active model found")
        return False


def validate_woe_transformers(symbol, conn):
    """
    Validate that WoE transformers exist for the symbol.

    Args:
        symbol: Symbol name
        conn: SQLite connection

    Returns:
        bool: True if transformers exist, False otherwise
    """
    logger.info(f"{symbol}: Validating WoE transformers...")

    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) as count
        FROM woe_bins
        WHERE symbol = ?
    """, (symbol,))

    count = cursor.fetchone()[0]

    if count > 0:
        logger.info(f"{symbol}: WoE transformers found ({count} features)")
        return True
    else:
        logger.error(f"{symbol}: No WoE transformers found")
        return False


def run_production_pipeline(symbols, dry_run=False, conn=None):
    """
    Run the complete production pipeline.

    Args:
        symbols: List of symbols to process
        dry_run: If True, don't save predictions
        conn: SQLite connection (create new if None)

    Returns:
        dict: Results for each symbol
    """
    logger.info("=" * 80)
    logger.info("Production Data Pipeline")
    logger.info("=" * 80)
    logger.info(f"Symbols: {symbols}")
    logger.info(f"Dry run: {dry_run}")
    logger.info("")

    # Create connection if not provided
    close_conn = False
    if conn is None:
        conn = sqlite3.connect(DB_PATH)
        close_conn = True

    try:
        results = {}

        for symbol in symbols:
            logger.info("")
            logger.info("=" * 80)
            logger.info(f"Processing {symbol}")
            logger.info("=" * 80)

            # Step 1: Validate data collection
            if not validate_data_collection(symbol, conn):
                logger.error(f"{symbol}: Pipeline failed - data validation")
                results[symbol] = {'status': 'failed', 'reason': 'data_validation'}
                continue

            # Step 2: Validate model availability
            if not validate_model_availability(symbol, conn):
                logger.error(f"{symbol}: Pipeline failed - model validation")
                results[symbol] = {'status': 'failed', 'reason': 'model_validation'}
                continue

            # Step 3: Validate WoE transformers
            if not validate_woe_transformers(symbol, conn):
                logger.error(f"{symbol}: Pipeline failed - WoE validation")
                results[symbol] = {'status': 'failed', 'reason': 'woe_validation'}
                continue

            # Step 4: Run inference (import here to avoid circular dependency)
            if not dry_run:
                from v4.ml.production_inference import run_inference

                inference_results = run_inference([symbol], conn)

                if symbol in inference_results:
                    results[symbol] = {
                        'status': 'success',
                        'prediction': inference_results[symbol]['prediction'],
                        'probability': inference_results[symbol]['probability'],
                        'model_type': inference_results[symbol]['model_type']
                    }
                else:
                    results[symbol] = {'status': 'failed', 'reason': 'inference_failed'}
            else:
                # Dry run - just validate
                results[symbol] = {'status': 'dry_run_success', 'reason': 'all_validations_passed'}

        return results

    finally:
        if close_conn:
            conn.close()


def print_summary(results):
    """Print pipeline execution summary."""
    logger.info("")
    logger.info("=" * 80)
    logger.info("Pipeline Execution Summary")
    logger.info("=" * 80)
    logger.info("")

    success_count = 0
    failed_count = 0

    for symbol, result in results.items():
        status = result['status']

        if status == 'success':
            direction = "UP" if result['prediction'] == 1 else "DOWN"
            logger.info(f"✅ {symbol}:")
            logger.info(f"   Status: SUCCESS")
            logger.info(f"   Prediction: {direction}")
            logger.info(f"   Probability: {result['probability']:.4f}")
            logger.info(f"   Model: {result['model_type']}")
            success_count += 1
        elif status == 'dry_run_success':
            logger.info(f"✅ {symbol}:")
            logger.info(f"   Status: DRY RUN - All validations passed")
            success_count += 1
        else:
            logger.info(f"❌ {symbol}:")
            logger.info(f"   Status: FAILED")
            logger.info(f"   Reason: {result['reason']}")
            failed_count += 1

    logger.info("")
    logger.info(f"Total: {len(results)} | Success: {success_count} | Failed: {failed_count}")


def main():
    parser = argparse.ArgumentParser(description='Run production ML pipeline')
    parser.add_argument(
        '--symbols',
        type=str,
        default='SPY,QQQ,IWM',
        help='Comma-separated list of symbols to process'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Validate without saving predictions'
    )

    args = parser.parse_args()
    symbols = [s.strip().upper() for s in args.symbols.split(',')]

    # Run pipeline
    results = run_production_pipeline(symbols, dry_run=args.dry_run)

    # Print summary
    print_summary(results)

    logger.info("")
    logger.info(f"Log saved to: {log_file}")


if __name__ == '__main__':
    main()
