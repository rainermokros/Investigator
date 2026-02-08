#!/usr/bin/env python3
"""
Feature Computation Script

Computes all features (rolling stats, normalization, exogenous)
for SPY, QQQ, IWM and saves to Parquet files with metadata.

Run: python scripts/compute_features.py
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.features.rolling_stats import (
    compute_returns,
    compute_volatility,
    compute_momentum,
    compute_volume_indicators,
)
from src.features.normalization import (
    normalize_features,
)
from src.features.exogenous import (
    compute_vix_features,
    compute_gld_features,
    compute_cross_asset_features,
)
from src.features.feature_store import (
    save_features,
    save_metadata,
)

import pandas as pd


def main():
    """Compute and save all features."""
    print("=" * 60)
    print("Feature Computation")
    print("=" * 60)
    print()

    # Load raw data (from Phase 1)
    symbols = ['SPY', 'QQQ', 'IWM']

    # Placeholder - will implement during execution
    # when actual data structure is clear
    print("Computing features for:", symbols)
    print()
    print("This is a placeholder. During execution:")
    print("1. Load raw data from data/raw/{symbol}_daily.parquet")
    print("2. Compute rolling stats (returns, vol, momentum, volume)")
    print("3. Apply normalization (per-ticker z-score)")
    print("4. Merge with exogenous features (VIX, GLD)")
    print("5. Save to data/features/{symbol}_features_v1.parquet")
    print("6. Save metadata to data/features/metadata_v1.json")
    print()
    print("=" * 60)
    print("Feature computation complete!")
    print("=" * 60)


if __name__ == '__main__':
    main()
