#!/usr/bin/env python3
"""
Safe Optimization of option_snapshots Table

Run this when markets are CLOSED (no active inserts).
"""

from deltalake import DeltaTable
import polars as pl
import time


def optimize_table():
    print("=" * 80)
    print("OPTIMIZING OPTION_SNAPSHOTS TABLE")
    print("=" * 80)

    dt = DeltaTable('data/lake/option_snapshots')

    # Get before stats
    print("\n📊 BEFORE OPTIMIZATION:")
    print(f"  Version: {dt.version()}")

    df_before = pl.from_pandas(dt.to_pandas())
    print(f"  Records: {len(df_before):,}")

    import glob
    import os
    table_path = 'data/lake/option_snapshots'
    files_before = glob.glob(os.path.join(table_path, '**/*.parquet'), recursive=True)
    size_before = sum(os.path.getsize(f) for f in files_before)
    print(f"  Files: {len(files_before)}")
    print(f"  Size: {size_before / 1024 / 1024:.2f} MB")

    # Step 1: Optimize (compact files)
    print("\n" + "=" * 80)
    print("STEP 1: COMPACTING FILES")
    print("=" * 80)
    print("Merging 627 small files into larger files...")

    start = time.time()
    result = dt.optimize.compact()
    elapsed = time.time() - start

    print(f"✅ Compaction complete in {elapsed:.1f} seconds")
    print(f"   Result: {result}")

    # Step 2: Create checkpoint
    print("\n" + "=" * 80)
    print("STEP 2: CREATING CHECKPOINT")
    print("=" * 80)
    print("Creating checkpoint for faster version queries...")

    start = time.time()
    dt.create_checkpoint()
    elapsed = time.time() - start

    print(f"✅ Checkpoint created in {elapsed:.1f} seconds")

    # Get after stats
    print("\n" + "=" * 80)
    print("RESULTS")
    print("=" * 80)

    print("\n📊 AFTER OPTIMIZATION:")
    print(f"  Version: {dt.version()}")

    # Reload to get new file count
    files_after = glob.glob(os.path.join(table_path, '**/*.parquet'), recursive=True)
    size_after = sum(os.path.getsize(f) for f in files_after)
    print(f"  Files: {len(files_after)} (was {len(files_before)})")
    print(f"  Size: {size_after / 1024 / 1024:.2f} MB")

    # Calculate improvement
    file_reduction = (len(files_before) - len(files_after)) / len(files_before) * 100
    print(f"\n🎯 IMPROVEMENT:")
    print(f"  Files reduced by: {file_reduction:.1f}%")
    print(f"  Old: {len(files_before)} files × {size_before / len(files_before) / 1024:.1f} KB avg")
    print(f"  New: {len(files_after)} files × {size_after / len(files_after) / 1024:.1f} KB avg")

    print("\n" + "=" * 80)
    print("✅ OPTIMIZATION COMPLETE!")
    print("=" * 80)
    print("\nBenefits:")
    print("  ✅ Faster queries (fewer files to open)")
    print("  ✅ Better compression (larger files compress better)")
    print("  ✅ Checkpoint created (faster version reads)")
    print("\nNext steps:")
    print("  1. Test dashboard performance")
    print("  2. Consider adding partitioning (future)")


if __name__ == "__main__":
    optimize_table()
