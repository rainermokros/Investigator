"""
Demonstration of ticker-agnostic normalization using real SPY/QQQ/IWM data.

This script shows how the normalization module enables pooled training across
different ETFs by computing per-ticker rolling statistics.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import numpy as np
from src.features.rolling_stats import compute_returns, compute_volatility
from src.features.normalization import normalize_features


def main():
    print("="*70)
    print("Ticker-Agnostic Normalization Demo")
    print("="*70)
    print("\nThis demo shows how normalization enables pooled training across SPY/QQQ/IWM")
    print("by accounting for their different volatilities using per-ticker z-scores.\n")

    # Load data for all three ETFs
    etfs = ['SPY', 'QQQ', 'IWM']
    all_data = []

    print("Step 1: Loading market data from Phase 1...")
    for etf in etfs:
        df = pd.read_parquet(f'data/raw/{etf}_daily.parquet')
        df['ticker'] = etf
        all_data.append(df.tail(500))  # Last 500 trading days
        print(f"  ✓ Loaded {len(df.tail(500))} rows for {etf}")

    # Combine all ETFs
    combined = pd.concat(all_data, ignore_index=True)
    print(f"\nCombined dataset: {len(combined)} rows across {len(etfs)} ETFs\n")

    # Compute features
    print("Step 2: Computing rolling features...")
    combined = compute_returns(combined, windows=[5, 20, 60])
    combined = compute_volatility(combined, windows=[20, 60])
    print("  ✓ Computed returns: return_5d, return_20d, return_60d")
    print("  ✓ Computed volatility: volatility_20d, volatility_60d\n")

    # Select features to normalize
    feature_cols = ['return_5d', 'return_20d', 'return_60d',
                    'volatility_20d', 'volatility_60d']

    # Show pre-normalization statistics
    print("Step 3: Pre-normalization feature statistics (per ticker):")
    print("-"*70)
    for etf in etfs:
        etf_data = combined[combined['ticker'] == etf]
        print(f"\n{etf}:")
        for feat in feature_cols[:3]:  # Show first 3 features
            mean = etf_data[feat].mean()
            std = etf_data[feat].std()
            print(f"  {feat:20s}: μ={mean:7.4f}, σ={std:7.4f}")

    print("\n" + "="*70)
    print("Notice: Different ETFs have different volatilities!")
    print("This is why we need per-ticker normalization.\n")

    # Apply normalization
    print("Step 4: Applying per-ticker z-score normalization...")
    normalized, params = normalize_features(combined, feature_cols, window=252)
    print("  ✓ Computed normalization params (252-day rolling window)")
    print("  ✓ Applied z-score transformation\n")

    # Show normalization parameters
    print("Step 5: Normalization parameters (most recent rolling μ/σ):")
    print("-"*70)
    for etf in etfs:
        print(f"\n{etf}:")
        etf_params = params[etf]
        for feat in feature_cols[:3]:
            mean = etf_params[feat]['mean']
            std = etf_params[feat]['std']
            print(f"  {feat:20s}: μ={mean:7.4f}, σ={std:7.4f}")

    print("\n" + "="*70)
    print("Key insight: Each ticker has its own μ/σ for normalization.\n")

    # Show post-normalization statistics
    print("Step 6: Post-normalization feature statistics (per ticker):")
    print("-"*70)
    for etf in etfs:
        etf_data = normalized[normalized['ticker'] == etf]
        print(f"\n{etf}:")
        for feat in feature_cols[:3]:
            norm_col = f'{feat}_norm'
            mean = etf_data[norm_col].mean()
            std = etf_data[norm_col].std()
            print(f"  {feat:20s}: μ={mean:7.4f}, σ={std:7.4f}")

    print("\n" + "="*70)
    print("Result: All normalized features have ~0 mean and ~1 std!")
    print("This enables pooling all three ETFs into a single training dataset.\n")

    # Show pooled statistics
    print("Step 7: Pooled dataset statistics (all ETFs combined):")
    print("-"*70)
    for feat in feature_cols[:3]:
        norm_col = f'{feat}_norm'
        pooled_data = normalized[norm_col].dropna()
        mean = pooled_data.mean()
        std = pooled_data.std()
        print(f"  {feat:20s}: μ={mean:7.4f}, σ={std:7.4f}")

    print("\n" + "="*70)
    print("✓ Normalization complete!")
    print("="*70)
    print("\nBenefits:")
    print("  • Per-ticker params account for different volatilities")
    print("  • Z-score normalization enables cross-asset pooling")
    print("  • Rolling statistics prevent look-ahead bias")
    print("  • Params stored for inference consistency\n")


if __name__ == '__main__':
    main()
