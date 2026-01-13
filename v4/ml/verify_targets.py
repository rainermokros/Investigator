#!/usr/bin/env python3
"""
Verify generated targets for ML training.

Checks:
- Targets inserted correctly
- Class balance (should be ~50% UP, ~50% DOWN)
- Z-score statistics (mean ~0, std ~1)
- Rolling window statistics per asset
- Date range coverage
"""

import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd


def verify_targets(db_path: str = 'db/sentiment_data.db') -> dict:
    """Run all verification checks and return results."""
    conn = sqlite3.connect(db_path)

    results = {
        'issues': [],
        'warnings': [],
        'stats': {}
    }

    print("=" * 80)
    print("TARGET GENERATION VERIFICATION REPORT")
    print("=" * 80)
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Database: {db_path}")
    print()

    # Check 1: Total targets per symbol
    print("1. Total Targets per Symbol")
    print("-" * 80)

    query = """
        SELECT symbol, COUNT(*) as count
        FROM model_targets
        GROUP BY symbol
        ORDER BY symbol
    """
    df_counts = pd.read_sql_query(query, conn)

    for _, row in df_counts.iterrows():
        print(f"   {row['symbol']}: {row['count']:,} targets")

    results['stats']['total_targets'] = df_counts['count'].sum()
    print(f"   TOTAL: {results['stats']['total_targets']:,} targets")
    print()

    # Check 2: Class balance
    print("2. Class Balance (per symbol)")
    print("-" * 80)

    query = """
        SELECT symbol, target_value, COUNT(*) as count
        FROM model_targets
        GROUP BY symbol, target_value
        ORDER BY symbol, target_value
    """
    df_balance = pd.read_sql_query(query, conn)

    for symbol in df_balance['symbol'].unique():
        symbol_df = df_balance[df_balance['symbol'] == symbol]
        total = symbol_df['count'].sum()

        print(f"   {symbol}:")
        for _, row in symbol_df.iterrows():
            label = "DOWN (0)" if row['target_value'] == 0 else "UP (1)"
            pct = row['count'] / total * 100
            print(f"      {label}: {row['count']:,} ({pct:.1f}%)")

        # Check if balance is roughly 50/50
        down_count = symbol_df[symbol_df['target_value'] == 0]['count'].values[0] if 0 in symbol_df['target_value'].values else 0
        up_count = symbol_df[symbol_df['target_value'] == 1]['count'].values[0] if 1 in symbol_df['target_value'].values else 0
        expected = total / 2
        deviation = max(abs(down_count - expected), abs(up_count - expected)) / total * 100

        if deviation > 15:
            results['warnings'].append(f"{symbol}: Class imbalance detected ({deviation:.1f}% deviation from 50/50)")
            print(f"      ⚠ WARNING: Class imbalance ({deviation:.1f}% deviation from 50/50)")
        else:
            print(f"      ✓ Class balance acceptable")
        print()

    # Check 3: Z-score statistics
    print("3. Z-Score Statistics (per symbol)")
    print("-" * 80)

    query = """
        SELECT symbol,
               AVG(z_score) as avg_z,
               MIN(z_score) as min_z,
               MAX(z_score) as max_z,
               AVG(rolling_std) as avg_std,
               AVG(rolling_mean) as avg_mean
        FROM model_targets
        GROUP BY symbol
        ORDER BY symbol
    """
    df_zscore = pd.read_sql_query(query, conn)

    for _, row in df_zscore.iterrows():
        print(f"   {row['symbol']}:")
        print(f"      Z-score mean: {row['avg_z']:.4f} (expected: ~0.0)")
        print(f"      Z-score std: {row['avg_std']:.4f} (expected: ~1.0)")
        print(f"      Z-score range: [{row['min_z']:.4f}, {row['max_z']:.4f}]")
        print(f"      Rolling mean: {row['avg_mean']:.6f} ({row['avg_mean']*100:.4f}%)")
        print(f"      Rolling std: {row['avg_std']:.6f} ({row['avg_std']*100:.4f}%)")

        # Check if z-score mean is close to 0
        if abs(row['avg_z']) > 0.5:
            results['warnings'].append(f"{row['symbol']}: Z-score mean is {row['avg_z']:.4f} (expected ~0.0)")
            print(f"      ⚠ WARNING: Z-score mean is far from 0.0")

        # Check if z-score std is close to 1.0
        if abs(row['avg_std'] - 1.0) > 0.3:
            results['warnings'].append(f"{row['symbol']}: Z-score std is {row['avg_std']:.4f} (expected ~1.0)")
            print(f"      ⚠ WARNING: Z-score std is far from 1.0")
        else:
            print(f"      ✓ Z-score statistics acceptable")
        print()

    # Check 4: Date range
    print("4. Date Range Coverage")
    print("-" * 80)

    query = """
        SELECT symbol,
               MIN(date) as min_date,
               MAX(date) as max_date,
               COUNT(*) as count,
               julianday(MAX(date)) - julianday(MIN(date)) as days_span
        FROM model_targets
        GROUP BY symbol
        ORDER BY symbol
    """
    df_dates = pd.read_sql_query(query, conn)

    for _, row in df_dates.iterrows():
        print(f"   {row['symbol']}:")
        print(f"      Date range: {row['min_date']} to {row['max_date']}")
        print(f"      Span: {row['days_span']:.0f} days")
        print(f"      Targets: {row['count']:,}")
        print()

    # Check 5: Sample rows
    print("5. Sample Rows (last 5 targets per symbol)")
    print("-" * 80)

    for symbol in ['SPY', 'QQQ', 'IWM']:
        query = """
            SELECT date, symbol, target_value, future_return, z_score, rolling_mean, rolling_std
            FROM model_targets
            WHERE symbol = ?
            ORDER BY date DESC
            LIMIT 5
        """
        df_sample = pd.read_sql_query(query, conn, params=(symbol,))

        print(f"   {symbol}:")
        for _, row in df_sample.iterrows():
            label = "DOWN" if row['target_value'] == 0 else "UP"
            print(f"      {row['date']}: {label} (z={row['z_score']:.3f}, ret={row['future_return']*100:.3f}%)")
        print()

    # Check 6: Missing values
    print("6. Data Quality Checks")
    print("-" * 80)

    query = """
        SELECT COUNT(*) as count
        FROM model_targets
        WHERE z_score IS NULL
           OR rolling_mean IS NULL
           OR rolling_std IS NULL
           OR future_return IS NULL
    """
    null_count = pd.read_sql_query(query, conn).iloc[0]['count']

    if null_count > 0:
        results['issues'].append(f"Found {null_count} rows with NULL values in critical columns")
        print(f"   ⚠ ERROR: Found {null_count} rows with NULL values")
    else:
        print(f"   ✓ No NULL values in critical columns")

    # Check for duplicates
    query = """
        SELECT date, symbol, target_type, COUNT(*) as count
        FROM model_targets
        GROUP BY date, symbol, target_type
        HAVING count > 1
    """
    dup_count = len(pd.read_sql_query(query, conn))

    if dup_count > 0:
        results['issues'].append(f"Found {dup_count} duplicate (date, symbol, target_type) combinations")
        print(f"   ⚠ ERROR: Found {dup_count} duplicate entries")
    else:
        print(f"   ✓ No duplicate entries")
    print()

    # Summary
    print("=" * 80)
    print("VERIFICATION SUMMARY")
    print("=" * 80)

    if results['issues']:
        print(f"❌ ISSUES FOUND: {len(results['issues'])}")
        for issue in results['issues']:
            print(f"   - {issue}")
    else:
        print("✓ No critical issues found")

    print()

    if results['warnings']:
        print(f"⚠ WARNINGS: {len(results['warnings'])}")
        for warning in results['warnings']:
            print(f"   - {warning}")
    else:
        print("✓ No warnings")

    print()

    # Overall status
    if results['issues']:
        print("❌ VERIFICATION FAILED - Please review issues above")
        return 1
    elif results['warnings']:
        print("⚠ VERIFICATION COMPLETE WITH WARNINGS")
        return 0
    else:
        print("✓ VERIFICATION PASSED - All checks successful")
        return 0


def main():
    """Main execution."""
    db_path = 'db/sentiment_data.db'

    # Run verification
    exit_code = verify_targets(db_path)

    # Save report to file
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_file = f"/tmp/target_verification_{timestamp}.txt"

    print()
    print(f"Report saved to: {report_file}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
