"""
Data validator for loading and validating Parquet files.

Provides DataValidator class for loading Parquet files, running quality checks,
and generating validation reports.
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Any
import pandas as pd

from src.utils.pandas_helpers import validate_daily_data


class DataValidator:
    """
    Validator for daily bar data stored in Parquet format.

    Loads Parquet files, runs quality checks, and generates reports
    for data completeness and quality issues.
    """

    def __init__(self, data_dir: str = 'data/raw/'):
        """
        Initialize validator with data directory path.

        Args:
            data_dir: Directory containing Parquet files (default 'data/raw/')
        """
        self.data_dir = Path(data_dir)
        # Create data directory if it doesn't exist
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def validate_symbol(self, symbol: str) -> Dict[str, Any]:
        """
        Validate a single symbol's Parquet file.

        Loads the Parquet file, runs all quality checks, and returns
        a comprehensive validation report.

        Args:
            symbol: Ticker symbol (e.g., 'SPY', 'QQQ', 'IWM', 'GLD')

        Returns:
            Validation report dictionary with keys:
                - symbol: Ticker symbol
                - total_bars: Number of bars in data
                - date_range: Tuple of (min_date, max_date)
                - checks: Dict of individual check results
                - issues: List of issue descriptions
                - passed: Boolean indicating overall pass/fail
        """
        # Construct file path
        parquet_path = self.data_dir / f"{symbol}_daily.parquet"

        # Check if file exists
        if not parquet_path.exists():
            return {
                'symbol': symbol,
                'total_bars': 0,
                'date_range': None,
                'checks': {},
                'issues': [f"Parquet file not found: {parquet_path}"],
                'passed': False
            }

        try:
            # Load Parquet file
            df = pd.read_parquet(parquet_path)

            # Run validation
            report = validate_daily_data(df, symbol)

            # Print summary
            status = 'PASSED' if report['passed'] else 'FAILED'
            print(f"{symbol}: Quality check: {status}")

            # Print any issues
            if report['issues']:
                for issue in report['issues']:
                    print(f"  - {issue}")

            return report

        except Exception as e:
            return {
                'symbol': symbol,
                'total_bars': 0,
                'date_range': None,
                'checks': {},
                'issues': [f"Error loading Parquet file: {str(e)}"],
                'passed': False
            }

    def validate_all(self, symbols: List[str] = None) -> Dict[str, Any]:
        """
        Validate multiple symbols and generate overall summary.

        Args:
            symbols: List of symbols to validate (default: ['SPY', 'QQQ', 'IWM', 'GLD'])

        Returns:
            Summary dictionary with:
                - symbols_valid: Number of symbols that passed validation
                - symbols_total: Total number of symbols validated
                - reports: Dict of individual reports keyed by symbol
        """
        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM', 'GLD']

        reports = {}
        symbols_valid = 0

        print(f"Validating {len(symbols)} symbols...")
        print("-" * 60)

        for symbol in symbols:
            report = self.validate_symbol(symbol)
            reports[symbol] = report

            if report['passed']:
                symbols_valid += 1

            print()  # Blank line between symbols

        # Print overall summary
        print("=" * 60)
        print(f"Validation complete: {symbols_valid}/{len(symbols)} symbols passed")
        print("=" * 60)

        return {
            'symbols_valid': symbols_valid,
            'symbols_total': len(symbols),
            'reports': reports
        }

    def save_report(self, report: Dict[str, Any], path: str = 'data/validation_report.json') -> None:
        """
        Save validation report to JSON file.

        Args:
            report: Report dictionary from validate_all()
            path: Output file path (default 'data/validation_report.json')
        """
        # Create output directory if needed
        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Convert any non-serializable objects (like timestamps)
        serializable_report = self._make_serializable(report)

        # Save to JSON
        with open(output_path, 'w') as f:
            json.dump(serializable_report, f, indent=2)

        print(f"\nValidation report saved to: {output_path}")

    def _make_serializable(self, obj: Any) -> Any:
        """
        Convert non-serializable objects to JSON-serializable format.

        Handles:
            - Timestamps -> ISO format strings
            - Period objects -> strings
            - Nested dictionaries

        Args:
            obj: Object to convert

        Returns:
            JSON-serializable version of obj
        """
        if isinstance(obj, dict):
            return {k: self._make_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._make_serializable(item) for item in obj]
        elif isinstance(obj, (pd.Timestamp, pd.Period)):
            return str(obj)
        elif hasattr(obj, 'item'):  # numpy types
            return obj.item()
        else:
            return obj
