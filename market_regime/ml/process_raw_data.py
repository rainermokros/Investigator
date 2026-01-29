"""
Data Processing Script for Market Regime Detection

Processes raw parquet files into features + labels for ML training.
"""

import polars as pl
from pathlib import Path
from market_regime.ml.feature_engineering import engineer_features
from market_regime.ml.label_regimes import label_regimes


def process_raw_data(
    raw_dir: str = "market_regime/data/raw/",
    output_dir: str = "market_regime/data/processed/",
    symbols: list = ["SPY", "QQQ", "IWM"]
) -> None:
    """
    Process raw parquet files into features + labels.

    Steps:
    1. Load raw parquet files for each symbol
    2. Calculate 50+ features using feature_engineering
    3. Generate regime labels using label_regimes
    4. Save to processed parquet files

    Args:
        raw_dir: Directory containing raw parquet files
        output_dir: Directory to save processed files
        symbols: List of symbols to process
    """
    raw_path = Path(raw_dir)
    output_path = Path(output_dir)
    
    # Create output directory if needed
    output_path.mkdir(parents=True, exist_ok=True)
    
    print("=" * 60)
    print("Processing Raw Data for Market Regime Detection")
    print("=" * 60)
    
    for symbol in symbols:
        print(f"\n{'=' * 60}")
        print(f"Processing {symbol}")
        print(f"{'=' * 60}")
        
        # Load raw data
        input_file = raw_path / f"{symbol}_daily.parquet"
        if not input_file.exists():
            print(f"✗ File not found: {input_file}")
            continue
        
        print(f"Loading data from {input_file}...")
        df = pl.read_parquet(input_file)
        print(f"  ✓ Loaded {len(df)} rows")
        
        # Engineer features
        print(f"\nEngineering features...")
        df = engineer_features(df, symbol)
        
        # Label regimes
        print(f"\nLabeling regimes...")
        df = label_regimes(df)
        
        # Save processed data
        output_file = output_path / f"{symbol}_processed.parquet"
        print(f"\nSaving to {output_file}...")
        df.write_parquet(output_file)
        
        # Print summary
        feature_cols = [c for c in df.columns if c.startswith(("price_", "volume_", "vol_", "time_"))]
        print(f"\n{'=' * 60}")
        print(f"Summary for {symbol}")
        print(f"{'=' * 60}")
        print(f"  Rows: {len(df)}")
        print(f"  Columns: {len(df.columns)}")
        print(f"  Features: {len(feature_cols)}")
        print(f"  Date range: {df['date'].min()} to {df['date'].max()}")
        print(f"  Missing values (regime_class): {df['regime_class'].null_count()}")
        
        print(f"\nRegime distribution:")
        regime_counts = df.group_by("regime_name").count().sort("regime_name")
        for row in regime_counts.iter_rows(named=True):
            pct = row['count'] / len(df) * 100
            print(f"  - {row['regime_name']}: {row['count']} ({pct:.1f}%)")
        
        print(f"\n✓ Saved to {output_file}")
    
    print(f"\n{'=' * 60}")
    print("Processing Complete!")
    print(f"{'=' * 60}")
    print(f"\nProcessed files saved to: {output_path}")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Process raw market data into features and labels for ML training"
    )
    parser.add_argument(
        "--raw-dir",
        default="market_regime/data/raw/",
        help="Directory containing raw parquet files"
    )
    parser.add_argument(
        "--output-dir",
        default="market_regime/data/processed/",
        help="Directory to save processed files"
    )
    parser.add_argument(
        "--symbols",
        nargs="+",
        default=["SPY", "QQQ", "IWM"],
        help="List of symbols to process"
    )
    
    args = parser.parse_args()
    
    process_raw_data(
        raw_dir=args.raw_dir,
        output_dir=args.output_dir,
        symbols=args.symbols
    )
