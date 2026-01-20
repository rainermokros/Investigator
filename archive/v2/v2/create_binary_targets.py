#!/usr/bin/env python3
"""
Create Binary Wheel Target (UP vs DOWN only)

This script:
1. Loads features with 3-class wheel targets
2. Removes SIDEWAYS (class 0) weeks
3. Creates binary target: 0=DOWN, 1=UP
4. Balances classes if needed

Output:
  - features_with_binary_targets.parquet (UP vs DOWN only)
  - binary_target_stats.txt (class distribution)

Usage:
  python3 create_binary_targets.py
"""

import pandas as pd
import numpy as np
from datetime import datetime


def create_binary_targets(
    features_path='features_with_wheel_targets.parquet',
    output_path='features_with_binary_targets.parquet',
    balance=True
):
    """
    Create binary classification target (UP vs DOWN only, no SIDEWAYS).

    Args:
        features_path: Path to features with 3-class wheel targets
        output_path: Path to save binary targets
        balance: Whether to balance UP/DOWN classes

    Returns:
        DataFrame with binary targets
    """

    print("="*70)
    print("CREATE BINARY WHEEL TARGET (UP vs DOWN)")
    print("="*70)

    # 1. Load data
    print(f"\n1. Loading data from {features_path}...")

    df = pd.read_parquet(features_path)

    print(f"   ✓ Loaded shape: {df.shape}")
    print(f"   Original samples: {len(df)}")

    # 2. Check original distribution
    print(f"\n2. Original 3-class distribution:")

    original_counts = df['wheel_target'].value_counts().sort_index()
    total_original = len(df)

    for class_id, count in original_counts.items():
        if class_id == -1:
            label = "UP (PUT)"
        elif class_id == 0:
            label = "SIDEWAYS (IC)"
        else:
            label = "DOWN (CALL)"
        print(f"     {label:20} {count:4} ({count/total_original*100:5.1f}%)")

    # 3. Remove SIDEWAYS
    print(f"\n3. Removing SIDEWAYS class (0)...")

    df_binary = df[df['wheel_target'] != 0].copy()

    print(f"   ✓ Removed {len(df) - len(df_binary)} SIDEWAYS samples")
    print(f"   ✓ Remaining: {len(df_binary)} samples")

    # 4. Convert to binary (0=DOWN, 1=UP)
    print(f"\n4. Converting to binary target...")

    # Map: -1 (UP) → 1, 1 (DOWN) → 0
    df_binary['binary_target'] = df_binary['wheel_target'].map({-1: 1, 1: 0})

    # Drop old wheel_target
    df_binary = df_binary.drop(columns=['wheel_target'])

    # Rename binary_target to wheel_target for consistency
    df_binary = df_binary.rename(columns={'binary_target': 'wheel_target'})

    print(f"   ✓ Binary target created")
    print(f"     0 = DOWN (CALL)")
    print(f"     1 = UP (PUT)")

    # 5. Check binary distribution
    print(f"\n5. Binary distribution:")

    binary_counts = df_binary['wheel_target'].value_counts().sort_index()
    total_binary = len(df_binary)

    for class_id, count in binary_counts.items():
        label = "DOWN (CALL)" if class_id == 0 else "UP (PUT)"
        print(f"     {label:20} {count:4} ({count/total_binary*100:5.1f}%)")

    # 6. Balance classes if needed
    if balance:
        print(f"\n6. Balancing classes...")

        # Get counts
        count_0 = binary_counts.get(0, 0)
        count_1 = binary_counts.get(1, 0)

        if abs(count_0 - count_1) > 0.1 * total_binary:
            # Imbalance > 10%, need to balance
            target_count = min(count_0, count_1)

            df_balanced_0 = df_binary[df_binary['wheel_target'] == 0].sample(
                n=target_count, random_state=42
            )
            df_balanced_1 = df_binary[df_binary['wheel_target'] == 1].sample(
                n=target_count, random_state=42
            )

            df_binary = pd.concat([df_balanced_0, df_balanced_1]).sort_index()

            print(f"   ✓ Balanced to {target_count} samples per class")
            print(f"   ✓ Total: {len(df_binary)} samples")
        else:
            print(f"   ✓ Classes already balanced (±10%)")

    # 7. Final distribution
    print(f"\n7. Final distribution:")

    final_counts = df_binary['wheel_target'].value_counts().sort_index()
    total_final = len(df_binary)

    for class_id, count in final_counts.items():
        label = "DOWN (CALL)" if class_id == 0 else "UP (PUT)"
        print(f"     {label:20} {count:4} ({count/total_final*100:5.1f}%)")

    # 8. Save
    print(f"\n8. Saving to {output_path}...")

    df_binary.to_parquet(output_path)

    print(f"   ✓ Saved shape: {df_binary.shape}")
    print(f"   ✓ Features: {df_binary.shape[1] - 1}")
    print(f"   ✓ Samples: {len(df_binary)}")

    # 9. Save stats
    stats_path = 'binary_target_stats.txt'
    with open(stats_path, 'w') as f:
        f.write("BINARY WHEEL TARGET STATISTICS\n")
        f.write("="*70 + "\n\n")
        f.write(f"Created: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Source: {features_path}\n")
        f.write(f"Output: {output_path}\n\n")

        f.write("Original 3-class Distribution:\n")
        for class_id, count in original_counts.items():
            if class_id == -1:
                label = "UP (PUT)"
            elif class_id == 0:
                label = "SIDEWAYS (IC)"
            else:
                label = "DOWN (CALL)"
            f.write(f"  {label:20} {count:4} ({count/total_original*100:5.1f}%)\n")

        f.write(f"\nRemoved: {len(df) - len(df_binary_original) if 'df_binary_original' in locals() else total_original - total_binary} SIDEWAYS samples\n\n")

        f.write("Final Binary Distribution:\n")
        for class_id, count in final_counts.items():
            label = "DOWN (CALL)" if class_id == 0 else "UP (PUT)"
            f.write(f"  {label:20} {count:4} ({count/total_final*100:5.1f}%)\n")

        f.write(f"\nTotal Samples: {len(df_binary)}\n")
        f.write(f"Features: {df_binary.shape[1] - 1}\n")

        f.write("\nBinary Target Mapping:\n")
        f.write("  0 = DOWN (sell CALLs)\n")
        f.write("  1 = UP (sell PUTs)\n")

    print(f"   ✓ Saved stats to {stats_path}")

    # 10. Summary
    print(f"\n" + "="*70)
    print("SUMMARY")
    print("="*70)

    print(f"\nOriginal 3-class: {len(df)} samples")
    print(f"Removed SIDEWAYS: {len(df) - len(df_binary)} samples")
    print(f"Final binary:     {len(df_binary)} samples")
    print(f"  - DOWN:  {final_counts.get(0, 0)} ({final_counts.get(0, 0)/total_final*100:.1f}%)")
    print(f"  - UP:    {final_counts.get(1, 0)} ({final_counts.get(1, 0)/total_final*100:.1f}%)")

    print(f"\nFiles created:")
    print(f"  1. {output_path}")
    print(f"  2. {stats_path}")

    print(f"\nNext steps:")
    print(f"  1. Train binary model: python3 v2/train_xgboost_binary.py")
    print(f"  2. Make predictions: python3 v2/predict_binary_v2.py")

    return df_binary


if __name__ == '__main__':
    import sys

    features_path = sys.argv[1] if len(sys.argv) > 1 else 'features_with_wheel_targets.parquet'
    output_path = sys.argv[2] if len(sys.argv) > 2 else 'features_with_binary_targets.parquet'

    result = create_binary_targets(
        features_path=features_path,
        output_path=output_path,
        balance=True
    )

    if result is not None:
        print("\n" + "="*70)
        print("✓ BINARY TARGET CREATION COMPLETE!")
        print("="*70)
    else:
        print("\n✗ Failed!")
