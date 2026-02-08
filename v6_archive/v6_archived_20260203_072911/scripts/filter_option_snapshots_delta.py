#!/usr/bin/env python3
"""
Filter Option Snapshots to Delta ±0.80 Range

This script:
1. Reads the current option_snapshots table
2. Filters to keep only delta ±0.80 contracts (strategy-relevant)
3. Compacts the result into a new optimized table
4. Replaces the old table with the filtered one

Delta Range:
- PUT: -0.80 to -0.25 (25-80 delta)
- CALL: 0.25 to 0.80 (25-80 delta)

Usage:
    python scripts/filter_option_snapshots_delta.py
"""

import sys
from pathlib import Path

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))


def filter_option_snapshots():
    """Filter option_snapshots to delta ±0.80 range."""

    logger.info("=" * 70)
    logger.info("FILTERING OPTION SNAPSHOTS TO DELTA ±0.80 RANGE")
    logger.info("=" * 70)

    # Paths
    table_path = "data/lake/option_snapshots"
    filtered_path = "data/lake/option_snapshots_filtered"

    # Step 1: Load current table
    logger.info(f"\n📂 Loading current table from: {table_path}")
    dt = DeltaTable(table_path)
    df = pl.from_pandas(dt.to_pandas())

    original_count = len(df)
    logger.info(f"   Original records: {original_count:,}")

    # Step 2: Analyze current data
    logger.info(f"\n📊 Analyzing current data...")

    # Count records by delta range
    in_range = df.filter(
        (pl.col("delta").is_null()) |
        (
            ((pl.col("right") == "P") & (pl.col("delta") <= -0.25) & (pl.col("delta") >= -0.80)) |
            ((pl.col("right") == "C") & (pl.col("delta") >= 0.25) & (pl.col("delta") <= 0.80))
        )
    )

    out_of_range = df.filter(
        (pl.col("delta").is_not_null()) &
        ~(
            ((pl.col("right") == "P") & (pl.col("delta") <= -0.25) & (pl.col("delta") >= -0.80)) |
            ((pl.col("right") == "C") & (pl.col("delta") >= 0.25) & (pl.col("delta") <= 0.80))
        )
    )

    logger.info(f"   ✓ In delta ±0.80 range: {len(in_range):,} records ({len(in_range)/original_count*100:.1f}%)")
    logger.info(f"   ✗ Out of delta ±0.80 range: {len(out_of_range):,} records ({len(out_of_range)/original_count*100:.1f}%)")

    # Show out-of-range breakdown
    if not out_of_range.is_empty():
        logger.info(f"\n   Out-of-range breakdown:")
        for symbol in ["SPY", "QQQ", "IWM"]:
            symbol_out = out_of_range.filter(pl.col("symbol") == symbol)
            if not symbol_out.is_empty():
                logger.info(f"     {symbol}: {len(symbol_out):,} records")

    # Step 3: Filter to delta ±0.80 range
    logger.info(f"\n🔍 Filtering to delta ±0.80 range...")

    df_filtered = df.filter(
        (pl.col("delta").is_null()) |  # Keep records with null delta (will be filled later)
        (
            ((pl.col("right") == "P") & (pl.col("delta") <= -0.25) & (pl.col("delta") >= -0.80)) |
            ((pl.col("right") == "C") & (pl.col("delta") >= 0.25) & (pl.col("delta") <= 0.80))
        )
    )

    filtered_count = len(df_filtered)
    reduction_pct = (1 - filtered_count / original_count) * 100

    logger.info(f"   ✓ Filtered records: {filtered_count:,}")
    logger.info(f"   ✓ Size reduction: {reduction_pct:.1f}%")

    # Step 4: Write filtered table
    logger.info(f"\n💾 Writing filtered table to: {filtered_path}")

    # Delete existing filtered table if present
    import shutil
    if Path(filtered_path).exists():
        shutil.rmtree(filtered_path)
        logger.info(f"   Deleted existing filtered table")

    # Round strikes for partitioning
    df_partitioned = df_filtered.with_columns(
        pl.col("strike").round(0).alias("strike_partition")
    )

    write_deltalake(
        filtered_path,
        df_partitioned,
        mode="overwrite",
        partition_by=["strike_partition", "symbol"]
    )

    logger.info(f"   ✓ Written {filtered_count:,} records")

    # Step 5: Optimize filtered table (compact small files)
    logger.info(f"\n🔧 Optimizing filtered table (compacting files)...")

    dt_filtered = DeltaTable(filtered_path)
    dt_filtered.optimize.compact()

    # Vacuum old versions (minimum 168 hours required)
    # Skip vacuum for now, can be done later manually
    # dt_filtered.vacuum(retention_hours=168)

    logger.info(f"   ✓ Compaction complete")

    # Step 6: Verify filtered table
    logger.info(f"\n🔍 Verifying filtered table...")

    dt_verify = DeltaTable(filtered_path)
    df_verify = pl.from_pandas(dt_verify.to_pandas())

    logger.info(f"   ✓ Records in filtered table: {len(df_verify):,}")

    # Count by symbol
    logger.info(f"\n   Records by symbol:")
    for symbol in ["SPY", "QQQ", "IWM"]:
        symbol_count = df_verify.filter(pl.col("symbol") == symbol).select(pl.len()).item()
        logger.info(f"     {symbol}: {symbol_count:,} records")

    # Step 7: Show size comparison
    logger.info(f"\n📏 Size comparison:")

    import shutil

    original_size = sum(
        f.stat().st_size for f in Path(table_path).rglob('*') if f.is_file()
    ) / (1024 * 1024)  # MB

    filtered_size = sum(
        f.stat().st_size for f in Path(filtered_path).rglob('*') if f.is_file()
    ) / (1024 * 1024)  # MB

    size_reduction = (1 - filtered_size / original_size) * 100

    logger.info(f"   Original table: {original_size:.1f} MB")
    logger.info(f"   Filtered table: {filtered_size:.1f} MB")
    logger.info(f"   Space saved: {size_reduction:.1f}%")

    # Step 8: Replace original table
    logger.info(f"\n🔄 Replacing original table...")

    # Move original to backup
    backup_path = f"{table_path}_before_filter"
    if Path(backup_path).exists():
        shutil.rmtree(backup_path)

    shutil.move(table_path, backup_path)
    logger.info(f"   ✓ Original table backed up to: {backup_path}")

    # Move filtered to original
    shutil.move(filtered_path, table_path)
    logger.info(f"   ✓ Filtered table moved to: {table_path}")

    logger.info(f"\n" + "=" * 70)
    logger.info("✅ FILTERING COMPLETE")
    logger.info("=" * 70)
    logger.info(f"\nSummary:")
    logger.info(f"  Original: {original_count:,} records ({original_size:.1f} MB)")
    logger.info(f"  Filtered: {filtered_count:,} records ({filtered_size:.1f} MB)")
    logger.info(f"  Reduction: {reduction_pct:.1f}% records, {size_reduction:.1f}% space")
    logger.info(f"\nBackup saved to: {backup_path}")
    logger.info(f"\n✅ Table now contains only delta ±0.80 contracts! 🎯")

    return 0


def main():
    """Main entry point."""

    # Setup logging
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )

    try:
        exit_code = filter_option_snapshots()
        sys.exit(exit_code)
    except KeyboardInterrupt:
        logger.info("\n✗ Filtering cancelled by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Filtering failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()
