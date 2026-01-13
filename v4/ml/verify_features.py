#!/usr/bin/env python3
"""
Feature Selection Verification Script

This script verifies that feature selection was successful by:
1. Creating the selected_features table
2. Running feature selection
3. Verifying results (counts, statistics, overlaps)

Usage:
    python v4/ml/verify_features.py
"""

import logging
import sqlite3
import subprocess
from datetime import datetime

import pandas as pd

# Add project root to path
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import DB_PATHS

# Get database path
DB_PATH = DB_PATHS.SENTIMENT_DB

# Setup logging
log_file = f"/tmp/feature_verification_{datetime.now().strftime('%Y%m%d')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def init_database():
    """Initialize selected_features table."""
    logger.info("Initializing selected_features table...")

    sql_file = Path(__file__).parent.parent / 'sql' / 'init_selected_features.sql'

    with open(sql_file, 'r') as f:
        sql = f.read()

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Execute SQL
    cursor.executescript(sql)
    conn.commit()

    logger.info("  Table created successfully")

    conn.close()


def run_feature_selection():
    """Run feature selection for all symbols."""
    logger.info("Running feature selection...")

    result = subprocess.run(
        ['python3', 'v4/ml/select_features.py', '--symbols', 'SPY,QQQ,IWM', '--top-n', '100'],
        capture_output=True,
        text=True
    )

    logger.info(result.stdout)
    if result.stderr:
        logger.error(result.stderr)

    if result.returncode != 0:
        raise Exception(f"Feature selection failed with return code {result.returncode}")

    logger.info("Feature selection complete")


def verify_features():
    """Verify feature selection results."""
    logger.info("")
    logger.info("=" * 80)
    logger.info("Verifying Feature Selection Results")
    logger.info("=" * 80)

    conn = sqlite3.connect(DB_PATH)

    # 1. Verify feature counts per symbol
    logger.info("\n1. Feature Counts Per Symbol:")
    stats = pd.read_sql_query("""
        SELECT symbol, COUNT(*) as feature_count,
               MIN(importance) as min_importance,
               MAX(importance) as max_importance,
               AVG(importance) as avg_importance
        FROM selected_features
        GROUP BY symbol
        ORDER BY symbol
    """, conn)

    for _, row in stats.iterrows():
        logger.info(f"  {row['symbol']}: {row['feature_count']} features")
        logger.info(f"    Importance range: [{row['min_importance']:.6f}, {row['max_importance']:.6f}]")
        logger.info(f"    Average importance: {row['avg_importance']:.6f}")

    # 2. Check top 10 features per symbol
    logger.info("\n2. Top 10 Features Per Symbol:")
    for symbol in ['SPY', 'QQQ', 'IWM']:
        top_features = pd.read_sql_query("""
            SELECT feature_name, importance, rank
            FROM selected_features
            WHERE symbol = ?
            ORDER BY rank
            LIMIT 10
        """, conn, params=(symbol,))

        logger.info(f"  {symbol}:")
        for _, row in top_features.iterrows():
            logger.info(f"    {row['rank']}. {row['feature_name']} (importance: {row['importance']:.6f})")

    # 3. Check feature overlap between symbols
    logger.info("\n3. Feature Overlap Analysis:")

    # Features common to all 3 symbols
    common_all = pd.read_sql_query("""
        SELECT feature_name, COUNT(*) as symbol_count
        FROM selected_features
        GROUP BY feature_name
        HAVING symbol_count = 3
        ORDER BY feature_name
    """, conn)

    logger.info(f"  Features common to all 3 symbols: {len(common_all)}")

    # Features common to 2 symbols
    common_two = pd.read_sql_query("""
        SELECT feature_name, COUNT(*) as symbol_count
        FROM selected_features
        GROUP BY feature_name
        HAVING symbol_count = 2
        ORDER BY feature_name
    """, conn)

    logger.info(f"  Features common to 2 symbols: {len(common_two)}")

    # Features unique to each symbol
    logger.info("\n  Unique features per symbol:")
    for symbol in ['SPY', 'QQQ', 'IWM']:
        unique = pd.read_sql_query("""
            SELECT feature_name, rank
            FROM selected_features
            WHERE symbol = ?
              AND feature_name NOT IN (
                  SELECT feature_name FROM selected_features
                  GROUP BY feature_name
                  HAVING COUNT(*) > 1
              )
            ORDER BY rank
        """, conn, params=(symbol,))

        logger.info(f"    {symbol}: {len(unique)} unique features")

    # 4. Total features selected
    total = pd.read_sql_query("""
        SELECT symbol, COUNT(*) as count
        FROM selected_features
        GROUP BY symbol
    """, conn)

    logger.info(f"\n4. Total Features Selected: {total['count'].sum()} ({total['count'].sum() // 3} per symbol)")

    conn.close()

    # 5. Save summary report
    save_summary_report(stats, common_all, common_two)


def save_summary_report(stats, common_all, common_two):
    """Save summary report to file."""
    report_file = f"/tmp/feature_verification_{datetime.now().strftime('%Y%m%d')}.txt"

    with open(report_file, 'w') as f:
        f.write("Feature Selection Verification Report\n")
        f.write("=" * 80 + "\n\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

        f.write("Feature Counts Per Symbol:\n")
        f.write("-" * 80 + "\n")
        for _, row in stats.iterrows():
            f.write(f"{row['symbol']}: {row['feature_count']} features\n")
            f.write(f"  Importance range: [{row['min_importance']:.6f}, {row['max_importance']:.6f}]\n")
            f.write(f"  Average importance: {row['avg_importance']:.6f}\n\n")

        f.write(f"\nTotal Features Selected: {stats['feature_count'].sum()}\n")
        f.write(f"Features common to all 3 symbols: {len(common_all)}\n")
        f.write(f"Features common to 2 symbols: {len(common_two)}\n\n")

    logger.info(f"\nSummary report saved to: {report_file}")


def main():
    logger.info("=" * 80)
    logger.info("Feature Selection Verification")
    logger.info("=" * 80)
    logger.info(f"Database: {DB_PATH}")
    logger.info(f"Log file: {log_file}")
    logger.info("")

    try:
        # Step 1: Initialize database
        init_database()

        # Step 2: Run feature selection
        run_feature_selection()

        # Step 3: Verify results
        verify_features()

        logger.info("")
        logger.info("=" * 80)
        logger.info("Verification Complete!")
        logger.info("=" * 80)

    except Exception as e:
        logger.error(f"Verification failed: {e}")
        raise


if __name__ == '__main__':
    main()
