#!/usr/bin/env python3
"""
Model Comparison Script - Compare Logistic Regression vs XGBoost performance

This script loads hybrid models from the database and generates a comparison report.

Usage:
    python v4/ml/compare_models.py --output /tmp/model_comparison_$(date +%Y%m%d).md
    python v4/ml/compare_models.py
"""

import argparse
import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import DB_PATHS

# Get database path
DB_PATH = DB_PATHS.SENTIMENT_DB

# Setup logging
log_file = f"/tmp/compare_models_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def load_model_metrics(conn):
    """
    Load metrics from hybrid_models table.

    Args:
        conn: SQLite connection

    Returns:
        pd.DataFrame: Model metrics with columns:
            symbol, model_type, f1_macro, f1_binary, precision, recall, auc, is_active
    """
    query = """
        SELECT
            REPLACE(model_name, '_binary_model', '') as symbol,
            model_type,
            is_active,
            json_extract(metrics, '$.f1_macro') as f1_macro,
            json_extract(metrics, '$.f1_binary') as f1_binary,
            json_extract(metrics, '$.precision') as precision,
            json_extract(metrics, '$.recall') as recall,
            json_extract(metrics, '$.auc') as auc,
            json_extract(metrics, '$.train_samples') as train_samples,
            json_extract(metrics, '$.test_samples') as test_samples,
            trained_at
        FROM hybrid_models
        WHERE id IN (
            SELECT MAX(id)
            FROM hybrid_models
            GROUP BY model_name, model_type
        )
        ORDER BY symbol, model_type
    """

    df = pd.read_sql_query(query, conn)
    return df


def generate_comparison_table(df):
    """
    Generate comparison table for all symbols and models.

    Args:
        df: DataFrame from load_model_metrics

    Returns:
        pd.DataFrame: Comparison table with winner indicator
    """
    # Pivot to get LR and XGBoost side-by-side
    comparison = df.pivot(index='symbol', columns='model_type', values=[
        'f1_macro', 'f1_binary', 'precision', 'recall', 'auc', 'is_active'
    ])

    # Flatten column names
    comparison.columns = [f"{col[1]}_{col[0]}" for col in comparison.columns]

    # Reset index
    comparison = comparison.reset_index()

    # Add winner column based on which model is active
    def get_winner(row):
        if 'is_active_logistic_regression' in row.index and row['is_active_logistic_regression'] == 1:
            return 'LR'
        elif 'is_active_xgboost' in row.index and row['is_active_xgboost'] == 1:
            return 'XGBoost'
        # Fallback: compare F1 scores
        lr_f1 = row.get('logistic_regression_f1_macro', float('inf'))
        xgb_f1 = row.get('xgboost_f1_macro', float('inf'))
        if lr_f1 >= xgb_f1:
            return 'LR'
        else:
            return 'XGBoost'

    comparison['winner'] = comparison.apply(get_winner, axis=1)

    # Reorder columns
    cols = ['symbol', 'winner'] + [col for col in comparison.columns if col not in ['symbol', 'winner']]
    comparison = comparison[cols]

    return comparison


def generate_report(df, comparison, output_path=None):
    """
    Generate markdown report with comparison and recommendations.

    Args:
        df: Original metrics DataFrame
        comparison: Comparison table from generate_comparison_table
        output_path: Path to save report (optional)

    Returns:
        str: Markdown report
    """
    report_lines = []
    report_lines.append("# Model Comparison Report")
    report_lines.append("")
    report_lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report_lines.append("")

    # Summary table
    report_lines.append("## Performance Comparison")
    report_lines.append("")
    report_lines.append("| Symbol | Model | F1 (macro) | F1 (binary) | Precision | Recall | AUC | Winner |")
    report_lines.append("|--------|-------|------------|-------------|-----------|--------|-----|--------|")

    for _, row in df.iterrows():
        winner_mark = "✓" if row['is_active'] == 1 else ""
        report_lines.append(
            f"| {row['symbol']} | {row['model_type']} | "
            f"{row['f1_macro']:.4f} | {row['f1_binary']:.4f} | "
            f"{row['precision']:.4f} | {row['recall']:.4f} | "
            f"{row['auc']:.4f} | {winner_mark} |"
        )

    report_lines.append("")

    # Winner summary
    report_lines.append("## Winner Summary")
    report_lines.append("")

    for _, row in comparison.iterrows():
        report_lines.append(f"### {row['symbol']}")
        report_lines.append("")
        report_lines.append(f"- **Winner**: {row['winner']}")

        # Get both models' metrics
        lr_row = df[(df['symbol'] == row['symbol']) & (df['model_type'] == 'logistic_regression')]
        xgb_row = df[(df['symbol'] == row['symbol']) & (df['model_type'] == 'xgboost')]

        if len(lr_row) > 0 and len(xgb_row) > 0:
            lr_f1 = lr_row.iloc[0]['f1_macro']
            xgb_f1 = xgb_row.iloc[0]['f1_macro']
            diff = abs(lr_f1 - xgb_f1)

            report_lines.append(f"- **Logistic Regression F1**: {lr_f1:.4f}")
            report_lines.append(f"- **XGBoost F1**: {xgb_f1:.4f}")
            report_lines.append(f"- **Difference**: {diff:.4f}")

            # Recommendation
            if row['winner'] == 'LR' and diff < 0.03:
                report_lines.append(f"- **Recommendation**: Use Logistic Regression (simpler, similar performance)")
            elif row['winner'] == 'LR':
                report_lines.append(f"- **Recommendation**: Use Logistic Regression (better F1)")
            else:
                report_lines.append(f"- **Recommendation**: Use XGBoost (better F1)")

        report_lines.append("")

    # Overall summary
    report_lines.append("## Overall Summary")
    report_lines.append("")

    winner_counts = comparison['winner'].value_counts()
    report_lines.append(f"- **Logistic Regression wins**: {winner_counts.get('LR', 0)} symbols")
    report_lines.append(f"- **XGBoost wins**: {winner_counts.get('XGBoost', 0)} symbols")
    report_lines.append("")

    # Average F1 scores
    avg_lr_f1 = df[df['model_type'] == 'logistic_regression']['f1_macro'].mean()
    avg_xgb_f1 = df[df['model_type'] == 'xgboost']['f1_macro'].mean()

    report_lines.append(f"- **Average LR F1**: {avg_lr_f1:.4f}")
    report_lines.append(f"- **Average XGBoost F1**: {avg_xgb_f1:.4f}")
    report_lines.append("")

    # Improvement over baseline
    report_lines.append("## Performance vs Baseline (XGBoost only)")
    report_lines.append("")
    report_lines.append("| Symbol | Model Type | F1 (macro) | Baseline | Improvement |")
    report_lines.append("|--------|------------|------------|----------|-------------|")

    baseline = {
        'SPY': 0.50,
        'QQQ': 0.45,
        'IWM': 0.62
    }

    for _, row in df.iterrows():
        if row['symbol'] in baseline:
            base = baseline[row['symbol']]
            improvement = row['f1_macro'] - base
            report_lines.append(
                f"| {row['symbol']} | {row['model_type']} | "
                f"{row['f1_macro']:.4f} | {base:.4f} | "
                f"{improvement:+.4f} |"
            )

    report_lines.append("")

    # Save to file
    report = "\n".join(report_lines)

    if output_path:
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_text(report)
        logger.info(f"Report saved to: {output_file}")

    return report


def main():
    parser = argparse.ArgumentParser(description='Compare hybrid model performance')
    parser.add_argument(
        '--output',
        type=str,
        default='/tmp/model_comparison_{date}.md',
        help='Output markdown file path (use {date} for YYYYMMDD)'
    )

    args = parser.parse_args()

    # Replace {date} in output path
    output_path = args.output.replace('{date}', datetime.now().strftime('%Y%m%d'))

    logger.info("=" * 80)
    logger.info("Model Comparison Report")
    logger.info("=" * 80)

    # Connect to database
    conn = sqlite3.connect(DB_PATH)

    try:
        # Load metrics
        df = load_model_metrics(conn)

        if len(df) == 0:
            logger.warning("No models found in hybrid_models table")
            logger.info("Please run train_hybrid_models.py first")
            return

        logger.info(f"Loaded {len(df)} model records")

        # Generate comparison table
        comparison = generate_comparison_table(df)

        # Generate report
        report = generate_report(df, comparison, output_path)

        # Print to console
        print("\n" + "=" * 80)
        print(report)
        print("=" * 80)

        logger.info("")
        logger.info("Comparison complete!")
        logger.info(f"Log saved to: {log_file}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
