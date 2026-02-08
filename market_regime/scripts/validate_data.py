#!/usr/bin/env python3
"""
Data validation script for daily bar Parquet files.

Runs quality checks on all symbol data files and generates validation report.
Exits with status code 1 if any symbol fails validation.
"""

import sys
from pathlib import Path

# Add project root to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.ingestion.data_validator import DataValidator


def main():
    """Main validation routine."""
    print("=" * 60)
    print("Market Regime Data Validation")
    print("=" * 60)
    print()

    # Instantiate validator
    validator = DataValidator(data_dir='data/raw/')

    # Run validation on all symbols
    result = validator.validate_all(symbols=['SPY', 'QQQ', 'IWM', 'GLD'])

    # Save report
    validator.save_report(result, path='data/validation_report.json')

    # Exit with error code if any symbol failed
    symbols_failed = result['symbols_total'] - result['symbols_valid']
    if symbols_failed > 0:
        print(f"\n⚠ {symbols_failed} symbol(s) failed validation")
        sys.exit(1)
    else:
        print(f"\n✓ All {result['symbols_total']} symbols passed validation")
        sys.exit(0)


if __name__ == '__main__':
    main()
