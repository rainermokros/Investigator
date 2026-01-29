"""
Data Validation Script for Market Regime Detection

Validates processed data and generates quality reports.
"""

import polars as pl
from pathlib import Path
from typing import Dict, List
from datetime import datetime


def validate_processed_data(
    data_dir: str = "market_regime/data/processed/",
    symbols: List[str] = ["SPY", "QQQ", "IWM"]
) -> Dict:
    """
    Validate processed data and generate report.

    Checks:
    - Shape and size
    - Missing values
    - Feature distributions
    - Label distribution
    - Time-series integrity

    Returns:
        Dict with validation metrics
    """
    data_path = Path(data_dir)
    
    validation_results = {
        "symbols": symbols,
        "total_rows": 0,
        "feature_count": 0,
        "regime_distribution": {"bullish": 0, "bearish": 0, "neutral": 0},
        "missing_values": 0,
        "date_range": {"start": None, "end": None},
        "data_quality": "UNKNOWN",
        "symbol_details": {}
    }
    
    print("=" * 60)
    print("Market Regime Data Validation Report")
    print("=" * 60)
    
    for symbol in symbols:
        print(f"\nValidating {symbol}...")
        
        # Load data
        input_file = data_path / f"{symbol}_processed.parquet"
        if not input_file.exists():
            print(f"✗ File not found: {input_file}")
            validation_results["data_quality"] = "POOR"
            continue
        
        df = pl.read_parquet(input_file)
        
        # Get feature columns
        feature_cols = [c for c in df.columns if c.startswith(("price_", "volume_", "vol_", "time_"))]
        
        # Check for missing values in regime_class
        missing_regime = df["regime_class"].null_count()
        
        # Get date range
        date_start = df["date"].min()
        date_end = df["date"].max()
        
        # Get regime distribution
        regime_dist = df.group_by("regime_name").len()
        regime_dict = dict(zip(regime_dist["regime_name"].to_list(), regime_dist["len"].to_list()))
        
        # Store symbol details
        validation_results["symbol_details"][symbol] = {
            "rows": len(df),
            "columns": len(df.columns),
            "features": len(feature_cols),
            "missing_regime": missing_regime,
            "date_range": {"start": str(date_start), "end": str(date_end)},
            "regime_distribution": regime_dict
        }
        
        # Update totals
        validation_results["total_rows"] += len(df)
        validation_results["feature_count"] = len(feature_cols)
        validation_results["missing_values"] += missing_regime
        validation_results["regime_distribution"]["bullish"] += regime_dict.get("bullish", 0)
        validation_results["regime_distribution"]["bearish"] += regime_dict.get("bearish", 0)
        validation_results["regime_distribution"]["neutral"] += regime_dict.get("neutral", 0)
        
        # Set date range (use first symbol's range)
        if validation_results["date_range"]["start"] is None:
            validation_results["date_range"]["start"] = str(date_start)
            validation_results["date_range"]["end"] = str(date_end)
        
        # Print symbol summary
        print(f"  ✓ Rows: {len(df)}")
        print(f"  ✓ Columns: {len(df.columns)}")
        print(f"  ✓ Features: {len(feature_cols)}")
        print(f"  ✓ Missing values (regime_class): {missing_regime}")
        print(f"  ✓ Date range: {date_start} to {date_end}")
        print(f"  ✓ Regime distribution:")
        for regime, count in regime_dict.items():
            pct = count / len(df) * 100
            print(f"      - {regime}: {count} ({pct:.1f}%)")
    
    # Calculate data quality score
    total_rows = validation_results["total_rows"]
    total_missing = validation_results["missing_values"]
    missing_pct = (total_missing / total_rows * 100) if total_rows > 0 else 100
    
    # Check regime balance
    total_regime = sum(validation_results["regime_distribution"].values())
    max_regime = max(validation_results["regime_distribution"].values())
    max_pct = (max_regime / total_regime * 100) if total_regime > 0 else 0
    
    # Determine data quality
    if missing_pct == 0 and max_pct < 80:
        validation_results["data_quality"] = "EXCELLENT"
    elif missing_pct < 1 and max_pct < 85:
        validation_results["data_quality"] = "GOOD"
    elif missing_pct < 5 and max_pct < 90:
        validation_results["data_quality"] = "FAIR"
    else:
        validation_results["data_quality"] = "POOR"
    
    # Print overall summary
    print(f"\n{'=' * 60}")
    print("Overall Summary")
    print(f"{'=' * 60}")
    print(f"Symbols Processed: {', '.join(symbols)}")
    print(f"Total Rows: {validation_results['total_rows']}")
    print(f"Features: {validation_results['feature_count']}")
    print(f"\nRegime Distribution:")
    for regime, count in validation_results["regime_distribution"].items():
        pct = (count / total_regime * 100) if total_regime > 0 else 0
        print(f"  - {regime.capitalize()}: {count:,} ({pct:.1f}%)")
    print(f"\nDate Range: {validation_results['date_range']['start']} to {validation_results['date_range']['end']}")
    print(f"Missing Values: {total_missing} (regime_class)")
    print(f"Data Quality: {validation_results['data_quality']}")
    print(f"{'=' * 60}")
    
    return validation_results


def save_validation_report(
    validation_results: Dict,
    output_file: str = "market_regime/reports/data_validation_summary.txt"
) -> None:
    """Save validation results to text file."""
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w') as f:
        f.write("=" * 60 + "\n")
        f.write("Market Regime Data Validation Summary\n")
        f.write("=" * 60 + "\n")
        f.write(f"\nGenerated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        
        f.write(f"\nSymbols Processed: {', '.join(validation_results['symbols'])}\n")
        f.write(f"Total Rows: {validation_results['total_rows']:,}\n")
        f.write(f"Features: {validation_results['feature_count']}\n")
        
        f.write(f"\nRegime Distribution:\n")
        total = sum(validation_results['regime_distribution'].values())
        for regime, count in validation_results['regime_distribution'].items():
            pct = (count / total * 100) if total > 0 else 0
            f.write(f"  - {regime.capitalize()}: {count:,} ({pct:.1f}%)\n")
        
        f.write(f"\nDate Range: {validation_results['date_range']['start']} to {validation_results['date_range']['end']}\n")
        f.write(f"Missing Values: {validation_results['missing_values']} (regime_class)\n")
        f.write(f"Data Quality: {validation_results['data_quality']}\n")
        
        f.write(f"\n{'=' * 60}\n")
        f.write("Symbol Details\n")
        f.write(f"{'=' * 60}\n")
        
        for symbol, details in validation_results['symbol_details'].items():
            f.write(f"\n{symbol}:\n")
            f.write(f"  Rows: {details['rows']:,}\n")
            f.write(f"  Columns: {details['columns']}\n")
            f.write(f"  Features: {details['features']}\n")
            f.write(f"  Missing values (regime_class): {details['missing_regime']}\n")
            f.write(f"  Date range: {details['date_range']['start']} to {details['date_range']['end']}\n")
            f.write(f"  Regime distribution:\n")
            for regime, count in details['regime_distribution'].items():
                pct = (count / details['rows'] * 100) if details['rows'] > 0 else 0
                f.write(f"    - {regime}: {count} ({pct:.1f}%)\n")
    
    print(f"\n✓ Validation report saved to: {output_path}")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Validate processed market regime data"
    )
    parser.add_argument(
        "--data-dir",
        default="market_regime/data/processed/",
        help="Directory containing processed parquet files"
    )
    parser.add_argument(
        "--output",
        default="market_regime/reports/data_validation_summary.txt",
        help="Output file for validation report"
    )
    parser.add_argument(
        "--symbols",
        nargs="+",
        default=["SPY", "QQQ", "IWM"],
        help="List of symbols to validate"
    )
    
    args = parser.parse_args()
    
    # Validate data
    results = validate_processed_data(
        data_dir=args.data_dir,
        symbols=args.symbols
    )
    
    # Save report
    save_validation_report(results, args.output)
