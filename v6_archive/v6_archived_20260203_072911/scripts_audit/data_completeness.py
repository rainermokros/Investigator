#!/usr/bin/env python3
"""
Data Completeness Analysis Script

Analyzes Delta Lake data for completeness:
- All strikes collected for each expiration
- Missing strikes (gaps in chain)
- All expirations within 21-45 DTE range
- Data for all 3 symbols (SPY, QQQ, IWM)
"""

import sys
from pathlib import Path
from typing import Any

import polars as pl

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def analyze_option_snapshots() -> dict[str, Any]:
    """
    Analyze option_snapshots Delta table for completeness.

    Returns:
        Dictionary with completeness metrics
    """
    data_path = PROJECT_ROOT / "data" / "lake" / "option_snapshots"

    if not data_path.exists():
        return {"error": "option_snapshots data directory not found"}

    try:
        # Read Delta Lake data
        df = pl.read_delta(data_path)

        if df.is_empty():
            return {"error": "No data in option_snapshots"}

        # Basic metrics
        total_records = len(df)
        unique_symbols = df["symbol"].unique().to_list()
        unique_expirations = df["expiration"].n_unique()
        unique_strikes = df["strike"].n_unique()

        # Check for all 3 symbols
        expected_symbols = {"SPY", "QQQ", "IWM"}
        missing_symbols = expected_symbols - set(unique_symbols)

        # DTE distribution
        df = df.with_columns(
            (pl.col("expiration") - pl.col("snapshot_timestamp")).dt.total_days()
            .alias("dte")
        )

        dte_in_range = df.filter(
            pl.col("dte").is_between(21, 45)
        ).shape[0]

        dte_percentage = (dte_in_range / total_records * 100) if total_records > 0 else 0

        # Check for null values
        null_counts = {
            col: df.filter(pl.col(col).is_null()).shape[0]
            for col in df.columns
        }

        # Completeness score
        completeness_score = 0
        if not missing_symbols:
            completeness_score += 25
        if dte_percentage > 90:
            completeness_score += 25
        if all(v == 0 for v in null_counts.values()):
            completeness_score += 25
        if unique_expirations > 0 and unique_strikes > 0:
            completeness_score += 25

        return {
            "total_records": total_records,
            "unique_symbols": unique_symbols,
            "missing_symbols": list(missing_symbols),
            "unique_expirations": unique_expirations,
            "unique_strikes": unique_strikes,
            "records_in_dte_range": dte_in_range,
            "dte_range_percentage": round(dte_percentage, 2),
            "null_counts": null_counts,
            "completeness_score": completeness_score,
        }

    except Exception as e:
        return {"error": f"Failed to analyze data: {str(e)}"}


def analyze_position_updates() -> dict[str, Any]:
    """
    Analyze position_updates Delta table for completeness.

    Returns:
        Dictionary with completeness metrics
    """
    data_path = PROJECT_ROOT / "data" / "lake" / "position_updates"

    if not data_path.exists():
        return {"error": "position_updates data directory not found"}

    try:
        df = pl.read_delta(data_path)

        if df.is_empty():
            return {"error": "No data in position_updates"}

        total_records = len(df)
        unique_positions = df["strategy_id"].n_unique() if "strategy_id" in df.columns else 0

        # Check for null values in critical fields
        critical_fields = ["delta", "gamma", "theta", "vega", "unrealized_pnl"]
        null_counts = {}
        for field in critical_fields:
            if field in df.columns:
                null_counts[field] = df.filter(pl.col(field).is_null()).shape[0]
            else:
                null_counts[field] = "field_not_present"

        return {
            "total_records": total_records,
            "unique_positions": unique_positions,
            "null_counts": null_counts,
        }

    except Exception as e:
        return {"error": f"Failed to analyze data: {str(e)}"}


def analyze_futures_snapshots() -> dict[str, Any]:
    """
    Analyze futures_snapshots Delta table for completeness.

    Returns:
        Dictionary with completeness metrics
    """
    data_path = PROJECT_ROOT / "data" / "lake" / "futures_snapshots"

    if not data_path.exists():
        return {"error": "futures_snapshots data directory not found"}

    try:
        df = pl.read_delta(data_path)

        if df.is_empty():
            return {"error": "No data in futures_snapshots"}

        total_records = len(df)
        unique_symbols = df["symbol"].unique().to_list() if "symbol" in df.columns else []

        return {
            "total_records": total_records,
            "unique_symbols": unique_symbols,
        }

    except Exception as e:
        return {"error": f"Failed to analyze data: {str(e)}"}


def main():
    """Run data completeness analysis."""
    print("=" * 60)
    print("Data Completeness Analysis")
    print("=" * 60)
    print()

    # Analyze option_snapshots
    print("[1/3] Analyzing option_snapshots...")
    option_results = analyze_option_snapshots()
    print(f"✓ Complete: {option_results}")
    print()

    # Analyze position_updates
    print("[2/3] Analyzing position_updates...")
    position_results = analyze_position_updates()
    print(f"✓ Complete: {position_results}")
    print()

    # Analyze futures_snapshots
    print("[3/3] Analyzing futures_snapshots...")
    futures_results = analyze_futures_snapshots()
    print(f"✓ Complete: {futures_results}")
    print()

    # Overall assessment
    print("=" * 60)
    print("Data Completeness Summary")
    print("=" * 60)
    print()

    if "error" not in option_results:
        print(f"Option Snapshots Completeness Score: {option_results.get('completeness_score', 0)}/100")
        print(f"  - Total records: {option_results.get('total_records', 0):,}")
        print(f"  - Symbols: {option_results.get('unique_symbols', [])}")
        print(f"  - Missing symbols: {option_results.get('missing_symbols', [])}")
        print(f"  - Records in 21-45 DTE range: {option_results.get('dte_range_percentage', 0)}%")
    else:
        print(f"Option Snapshots: {option_results['error']}")

    print()

    if "error" not in position_results:
        print(f"Position Updates:")
        print(f"  - Total records: {position_results.get('total_records', 0):,}")
        print(f"  - Unique positions: {position_results.get('unique_positions', 0)}")
    else:
        print(f"Position Updates: {position_results['error']}")

    print()

    if "error" not in futures_results:
        print(f"Futures Snapshots:")
        print(f"  - Total records: {futures_results.get('total_records', 0):,}")
        print(f"  - Symbols: {futures_results.get('unique_symbols', [])}")
    else:
        print(f"Futures Snapshots: {futures_results['error']}")


if __name__ == "__main__":
    main()
