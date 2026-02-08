"""
Pandas helper functions for data validation and quality checks.

Provides utilities for checking DataFrame completeness, gaps, duplicates,
and price sanity for daily bar data.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Any


def check_missing_values(df: pd.DataFrame) -> Dict[str, int]:
    """
    Check for missing values in DataFrame.

    Args:
        df: DataFrame to check

    Returns:
        Dictionary with column names as keys and null counts as values
    """
    missing = df.isnull().sum()
    # Return only columns with missing values
    return missing[missing > 0].to_dict()


def check_duplicate_dates(df: pd.DataFrame, date_column: str = 'date') -> int:
    """
    Count duplicate date entries in DataFrame.

    Args:
        df: DataFrame to check
        date_column: Name of date column (default 'date')

    Returns:
        Number of duplicate date entries
    """
    if date_column not in df.columns:
        return 0

    duplicates = df.duplicated(subset=[date_column], keep=False)
    return duplicates.sum()


def check_trading_day_gaps(df: pd.DataFrame, date_column: str = 'date') -> Dict[str, Any]:
    """
    Calculate trading day gap ratio to detect missing business days.

    Uses pandas business day range (pd.bdate_range) which excludes weekends
    and holidays. Allows for some gaps (market closures, holidays).

    Args:
        df: DataFrame with date column
        date_column: Name of date column (default 'date')

    Returns:
        Dictionary with:
            - expected_bdays: Total expected business days
            - actual_days: Actual days in data
            - missing_days: Number of missing business days
            - gap_ratio: Ratio of missing to expected days
            - excessive_gaps: True if gap_ratio > 0.15 (more than 15% missing)
    """
    if date_column not in df.columns or len(df) == 0:
        return {
            'expected_bdays': 0,
            'actual_days': 0,
            'missing_days': 0,
            'gap_ratio': 0.0,
            'excessive_gaps': False
        }

    # Set date as index for gap analysis
    df_indexed = df.set_index(date_column)

    # Generate expected business days
    expected_bdays = pd.bdate_range(start=df_indexed.index.min(), end=df_indexed.index.max())

    # Find missing days
    missing_days = expected_bdays.difference(df_indexed.index)

    # Calculate gap ratio
    gap_ratio = len(missing_days) / len(expected_bdays) if len(expected_bdays) > 0 else 0.0

    # Flag excessive gaps (> 15% missing)
    excessive_gaps = gap_ratio > 0.15

    return {
        'expected_bdays': int(len(expected_bdays)),
        'actual_days': int(len(df_indexed)),
        'missing_days': int(len(missing_days)),
        'gap_ratio': float(gap_ratio),
        'excessive_gaps': bool(excessive_gaps)
    }


def check_price_sanity(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Validate OHLC price data for basic sanity checks.

    Checks:
    - All OHLC values are positive
    - High >= Low for all rows

    Args:
        df: DataFrame with OHLC columns

    Returns:
        Dictionary with validation results for each check
    """
    results = {
        'non_positive_open': 0,
        'non_positive_high': 0,
        'non_positive_low': 0,
        'non_positive_close': 0,
        'high_less_than_low': 0,
        'passed': True
    }

    # Check for non-positive values in OHLC columns
    for col in ['open', 'high', 'low', 'close']:
        if col in df.columns:
            non_positive = (df[col] <= 0).sum()
            results[f'non_positive_{col}'] = int(non_positive)
            if non_positive > 0:
                results['passed'] = False

    # Check high >= low sanity
    if 'high' in df.columns and 'low' in df.columns:
        violations = (df['high'] < df['low']).sum()
        results['high_less_than_low'] = int(violations)
        if violations > 0:
            results['passed'] = False

    return results


def validate_daily_data(df: pd.DataFrame, symbol: str, date_column: str = 'date') -> Dict[str, Any]:
    """
    Run comprehensive validation on daily bar data.

    Performs all quality checks:
    - Missing values
    - Duplicate dates
    - Trading day gaps
    - Price sanity

    Args:
        df: DataFrame with daily bar data
        symbol: Ticker symbol for reporting
        date_column: Name of date column (default 'date')

    Returns:
        Dictionary with:
            - symbol: Ticker symbol
            - total_bars: Total number of bars
            - date_range: Tuple of (min_date, max_date)
            - checks: Dict of individual check results
            - issues: List of issue descriptions
            - passed: Boolean indicating overall pass/fail
    """
    report = {
        'symbol': symbol,
        'total_bars': len(df),
        'date_range': None,
        'checks': {},
        'issues': [],
        'passed': True
    }

    if len(df) == 0:
        report['issues'].append("Empty DataFrame - no data to validate")
        report['passed'] = False
        return report

    # Get date range
    if date_column in df.columns:
        report['date_range'] = (df[date_column].min(), df[date_column].max())

    # Check 1: Missing values
    missing = check_missing_values(df)
    report['checks']['missing_values'] = missing
    if missing:
        report['issues'].append(f"Missing values found: {missing}")
        report['passed'] = False

    # Check 2: Duplicate dates
    duplicates = check_duplicate_dates(df, date_column)
    report['checks']['duplicate_dates'] = duplicates
    if duplicates > 0:
        report['issues'].append(f"{duplicates} duplicate date entries found")
        report['passed'] = False

    # Check 3: Trading day gaps
    gaps = check_trading_day_gaps(df, date_column)
    report['checks']['trading_day_gaps'] = gaps
    if gaps['excessive_gaps']:
        report['issues'].append(
            f"Excessive trading day gaps: {gaps['missing_days']}/{gaps['expected_bdays']} "
            f"missing ({gaps['gap_ratio']:.1%})"
        )
        report['passed'] = False

    # Check 4: Price sanity
    price_checks = check_price_sanity(df)
    report['checks']['price_sanity'] = price_checks
    if not price_checks['passed']:
        report['issues'].append("Price sanity checks failed:")
        for col in ['open', 'high', 'low', 'close']:
            if price_checks.get(f'non_positive_{col}', 0) > 0:
                report['issues'].append(
                    f"  - {price_checks[f'non_positive_{col}']} rows with non-positive {col}"
                )
        if price_checks.get('high_less_than_low', 0) > 0:
            report['issues'].append(
                f"  - {price_checks['high_less_than_low']} rows with high < low"
            )
        report['passed'] = False

    return report
