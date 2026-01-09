#!/usr/bin/env python3
"""
Merge Wheel Targets with Existing Features

This script:
1. Loads the existing features with old targets
2. Loads the new wheel_target for QQQ
3. Replaces old binary targets with wheel_target
4. Saves merged dataset for UMAP processing
"""

import pandas as pd
import numpy as np


def merge_wheel_targets(
    features_path='final_features_all_targets.parquet',
    wheel_targets_path='wheel_targets_qqq.parquet',
    output_path='features_with_wheel_targets.parquet'
):
    """
    Merge wheel targets with existing features.

    Args:
        features_path: Path to features with old targets
        wheel_targets_path: Path to wheel_target classifications
        output_path: Where to save merged dataset

    Returns:
        DataFrame with features + wheel_target
    """

    print("="*70)
    print("MERGE WHEEL TARGETS WITH FEATURES")
    print("="*70)

    # 1. Load existing features with old targets
    print(f"\n1. Loading existing features from {features_path}...")
    df_features = pd.read_parquet(features_path)

    print(f"   ✓ Loaded shape: {df_features.shape}")
    print(f"   ✓ Columns: {len(df_features.columns)}")
    print(f"   ✓ Date range: {df_features.index.min()} to {df_features.index.max()}")

    # Check if index is named
    if df_features.index.name:
        print(f"   ✓ Index name: {df_features.index.name}")

    # 2. Load wheel targets
    print(f"\n2. Loading wheel targets from {wheel_targets_path}...")
    df_wheel = pd.read_parquet(wheel_targets_path)

    print(f"   ✓ Loaded shape: {df_wheel.shape}")
    print(f"   ✓ Columns: {list(df_wheel.columns)}")
    print(f"   ✓ Date range: {df_wheel.index.min()} to {df_wheel.index.max()}")

    if df_wheel.index.name:
        print(f"   ✓ Index name: {df_wheel.index.name}")

    # 3. Check for old target columns
    print("\n3. Checking for old target columns...")
    old_target_cols = ['target_high', 'target_low', 'target_event']
    existing_targets = [col for col in old_target_cols if col in df_features.columns]

    if existing_targets:
        print(f"   ✓ Found old target columns: {existing_targets}")
    else:
        print(f"   ⚠ No old target columns found")

    # 4. Align indices (handle potential timezone issues)
    print("\n4. Aligning indices...")

    # Reset index names if they differ
    if df_features.index.name != df_wheel.index.name:
        print(f"   ⚠ Index names differ: '{df_features.index.name}' vs '{df_wheel.index.name}'")
        print(f"   → Resetting index names for merge")

    # Make sure both are DatetimeIndex
    if not isinstance(df_features.index, pd.DatetimeIndex):
        df_features.index = pd.to_datetime(df_features.index)
        print(f"   ✓ Converted features index to datetime")

    if not isinstance(df_wheel.index, pd.DatetimeIndex):
        df_wheel.index = pd.to_datetime(df_wheel.index)
        print(f"   ✓ Converted wheel targets index to datetime")

    # Normalize timezone info
    if df_features.index.tz is not None:
        df_features.index = df_features.index.tz_localize(None)
        print(f"   ✓ Removed timezone from features index")

    if df_wheel.index.tz is not None:
        df_wheel.index = df_wheel.index.tz_localize(None)
        print(f"   ✓ Removed timezone from wheel targets index")

    # 5. Find common dates (inner join)
    print("\n5. Finding common dates...")

    common_dates = df_features.index.intersection(df_wheel.index)
    print(f"   ✓ Common dates: {len(common_dates)}")
    print(f"   Features dates: {len(df_features.index)}")
    print(f"   Wheel dates: {len(df_wheel.index)}")

    if len(common_dates) == 0:
        print("   ✗ ERROR: No common dates found!")
        print(f"   Features sample dates: {df_features.index[:5].tolist()}")
        print(f"   Wheel sample dates: {df_wheel.index[:5].tolist()}")
        return None

    # 6. Merge on common dates
    print("\n6. Merging datasets...")

    # Select only common dates from features
    df_features_aligned = df_features.loc[common_dates]

    # Select only common dates from wheel targets
    df_wheel_aligned = df_wheel.loc[common_dates]

    # Drop old target columns
    if existing_targets:
        df_features_aligned = df_features_aligned.drop(columns=existing_targets)
        print(f"   ✓ Dropped old target columns: {existing_targets}")

    # Add wheel_target
    df_merged = df_features_aligned.copy()
    df_merged['wheel_target'] = df_wheel_aligned['wheel_target'].values

    print(f"   ✓ Merged shape: {df_merged.shape}")
    print(f"   ✓ Features: {len(df_features_aligned.columns)}")
    print(f"   ✓ wheel_target: 1")

    # 7. Analyze wheel_target distribution
    print("\n7. Wheel Target Distribution:")

    class_counts = df_merged['wheel_target'].value_counts().sort_index()
    total_rows = len(df_merged)

    for class_id, count in class_counts.items():
        percentage = count / total_rows * 100
        if class_id == -1:
            label = "Class -1 (UP)"
        elif class_id == 0:
            label = "Class 0 (SIDEWAYS)"
        else:
            label = "Class 1 (DOWN)"

        print(f"   {label:20} {count:4} rows ({percentage:5.1f}%)")

    # Calculate balance score
    p_up = class_counts.get(-1, 0) / total_rows
    p_sideways = class_counts.get(0, 0) / total_rows
    p_down = class_counts.get(1, 0) / total_rows
    balance_score = np.std([p_up, p_sideways, p_down])

    print(f"\n   Balance score: {balance_score:.4f} (lower is better)")
    print(f"   Ideal: 0.3333 each (perfect 1/3 distribution)")

    # 8. Save merged dataset
    print(f"\n8. Saving merged dataset to {output_path}...")

    df_merged.to_parquet(output_path)
    print(f"   ✓ Saved successfully")
    print(f"   Shape: {df_merged.shape}")
    print(f"   Size: {df_merged.shape[0]} rows × {df_merged.shape[1]} columns")

    # 9. Summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print(f"\n✓ Successfully merged wheel targets with features")
    print(f"\nInput files:")
    print(f"  1. {features_path}")
    print(f"  2. {wheel_targets_path}")
    print(f"\nOutput file:")
    print(f"  → {output_path}")
    print(f"\nDataset shape: {df_merged.shape}")
    print(f"  - Rows: {df_merged.shape[0]} (weekly data points)")
    print(f"  - Columns: {df_merged.shape[1]} (features + wheel_target)")
    print(f"\nClass distribution:")
    print(f"  - Class -1 (UP):       {class_counts.get(-1, 0):4} ({p_up*100:.1f}%)")
    print(f"  - Class 0 (SIDEWAYS):  {class_counts.get(0, 0):4} ({p_sideways*100:.1f}%)")
    print(f"  - Class 1 (DOWN):      {class_counts.get(1, 0):4} ({p_down*100:.1f}%)")
    print(f"\nNext step: Run UMAP dimensionality reduction")
    print(f"  python umap_production.py {output_path}")

    return df_merged


if __name__ == '__main__':
    import sys

    features_path = sys.argv[1] if len(sys.argv) > 1 else 'final_features_all_targets.parquet'
    wheel_path = sys.argv[2] if len(sys.argv) > 2 else 'wheel_targets_qqq.parquet'
    output_path = sys.argv[3] if len(sys.argv) > 3 else 'features_with_wheel_targets.parquet'

    result = merge_wheel_targets(
        features_path=features_path,
        wheel_targets_path=wheel_path,
        output_path=output_path
    )

    if result is not None:
        print("\n✓ Merge complete!")
    else:
        print("\n✗ Merge failed!")
