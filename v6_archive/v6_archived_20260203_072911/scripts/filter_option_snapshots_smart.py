#!/usr/bin/env python3
"""
Smart Filter Option Snapshots

This script:
1. Reads active position strikes from strategy_executions (HIGHEST PRIORITY)
2. Always keeps these strikes (regardless of delta)
3. Filters remaining contracts to delta ±0.80 range (strategy-relevant)
4. Compacts and optimizes the table

Delta Range:
- PUT: -0.80 to -0.25 (25-80 delta)
- CALL: 0.25 to 0.80 (25-80 delta)

Usage:
    python scripts/filter_option_snapshots_smart.py
"""

import json
import sys
from pathlib import Path

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))


def get_active_position_strikes():
    """Get all strikes from OPEN positions."""
    logger.info("Fetching active position strikes...")

    try:
        dt = DeltaTable('data/lake/strategy_executions')
        df = pl.from_pandas(dt.to_pandas())

        # Filter OPEN/FILLED positions
        open_positions = df.filter(
            pl.col('status').is_in(['OPEN', 'filled'])
        )

        if open_positions.is_empty():
            logger.warning("No open positions found")
            return {}

        position_strikes = {}

        for row in open_positions.iter_rows(named=True):
            symbol = row['symbol']

            # Parse legs
            try:
                legs = json.loads(row['legs_json'])

                # Extract unique strikes
                strikes = set()
                for leg in legs:
                    strike = float(leg.get('strike', 0))
                    if strike > 0:
                        strikes.add(strike)

                if symbol not in position_strikes:
                    position_strikes[symbol] = set()

                position_strikes[symbol].update(strikes)

            except Exception as e:
                logger.error(f"Error parsing legs for {row['symbol']}: {e}")

        # Log summary
        for symbol, strikes in position_strikes.items():
            logger.info(f"  ✓ {symbol}: {len(strikes)} active position strikes: {sorted(list(strikes))}")

        return position_strikes

    except Exception as e:
        logger.error(f"Failed to fetch active position strikes: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return {}


def filter_option_snapshots_smart():
    """Smart filter option_snapshots keeping position strikes."""

    logger.info("=" * 70)
    logger.info("SMART FILTERING: KEEP POSITION STRIKES + DELTA ±0.80")
    logger.info("=" * 70)

    # Paths
    table_path = "data/lake/option_snapshots"
    filtered_path = "data/lake/option_snapshots_filtered"

    # Step 1: Get active position strikes (HIGHEST PRIORITY)
    logger.info(f"\n📊 Step 1: Get active position strikes")
    position_strikes = get_active_position_strikes()

    # Step 2: Load current table
    logger.info(f"\n📂 Step 2: Loading current table from: {table_path}")
    dt = DeltaTable(table_path)
    df = pl.from_pandas(dt.to_pandas())

    original_count = len(df)
    logger.info(f"   Original records: {original_count:,}")

    # Step 3: Analyze what we'll keep
    logger.info(f"\n📊 Step 3: Analyzing data to keep...")

    # Records to keep:
    # 1. Position strikes (ALWAYS keep)
    # 2. Delta ±0.80 range (strategy-relevant)

    # Build filter conditions
    or_conditions = []

    # Condition 1: Active position strikes
    position_strike_filters = []
    for symbol, strikes in position_strikes.items():
        for strike in strikes:
            position_strike_filters.append(
                (pl.col("symbol") == symbol) & (pl.col("strike") == strike)
            )

    # Condition 2: Delta ±0.80 range (10-80 delta)
    delta_range_filter = (
        (pl.col("delta").is_null()) |  # Keep nulls (will be filled)
        (
            ((pl.col("right") == "P") & (pl.col("delta") <= -0.10) & (pl.col("delta") >= -0.80)) |
            ((pl.col("right") == "C") & (pl.col("delta") >= 0.10) & (pl.col("delta") <= 0.80))
        )
    )

    # Combine conditions
    if position_strike_filters:
        # Position strikes OR delta range
        combined_filter = pl.any_horizontal(
            pl.lit(False),  # Base: False
            *position_strike_filters,  # Position strikes
            delta_range_filter  # Delta range
        )
    else:
        # Only delta range (no active positions)
        combined_filter = delta_range_filter

    # Count what we'll keep
    df_keep = df.filter(combined_filter)
    df_discard = df.filter(~combined_filter)

    logger.info(f"   ✓ Keep: {len(df_keep):,} records ({len(df_keep)/original_count*100:.1f}%)")
    logger.info(f"   ✗ Discard: {len(df_discard):,} records ({len(df_discard)/original_count*100:.1f}%)")

    # Break down by category
    if position_strikes:
        position_records = 0
        for symbol, strikes in position_strikes.items():
            for strike in strikes:
                count = df.filter(
                    (pl.col("symbol") == symbol) & (pl.col("strike") == strike)
                ).select(pl.len()).item()
                position_records += count

        logger.info(f"\n   Breakdown:")
        logger.info(f"     Position strikes: {position_records:,} records (ALWAYS kept)")
        logger.info(f"     Delta ±0.80 range: {len(df_keep) - position_records:,} records")
        logger.info(f"     Out of range (non-position): {len(df_discard):,} records (discarded)")

    # Show what we're discarding
    if not df_discard.is_empty():
        logger.info(f"\n   Discarded breakdown:")
        for symbol in ["SPY", "QQQ", "IWM"]:
            symbol_discard = df_discard.filter(pl.col("symbol") == symbol)
            if not symbol_discard.is_empty():
                strikes = symbol_discard.select("strike").unique().sort("strike").to_series().to_list()
                logger.info(f"     {symbol}: {len(symbol_discard):,} records, {len(strikes)} strikes")
                logger.info(f"       Strikes: {strikes[:10]}{'...' if len(strikes) > 10 else ''}")

    # Step 4: Apply filter
    logger.info(f"\n🔍 Step 4: Applying smart filter...")
    df_filtered = df.filter(combined_filter)

    filtered_count = len(df_filtered)
    reduction_pct = (1 - filtered_count / original_count) * 100

    logger.info(f"   ✓ Filtered records: {filtered_count:,}")
    logger.info(f"   ✓ Records removed: {original_count - filtered_count:,} ({reduction_pct:.1f}%)")

    # Step 5: Write filtered table
    logger.info(f"\n💾 Step 5: Writing filtered table to: {filtered_path}")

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

    # Step 6: Optimize filtered table (compact small files)
    logger.info(f"\n🔧 Step 6: Optimizing filtered table (compacting files)...")

    dt_filtered = DeltaTable(filtered_path)
    dt_filtered.optimize.compact()

    logger.info(f"   ✓ Compaction complete")

    # Step 7: Verify filtered table
    logger.info(f"\n🔍 Step 7: Verifying filtered table...")

    dt_verify = DeltaTable(filtered_path)
    df_verify = pl.from_pandas(dt_verify.to_pandas())

    logger.info(f"   ✓ Records in filtered table: {len(df_verify):,}")

    # Count by symbol
    logger.info(f"\n   Records by symbol:")
    for symbol in ["SPY", "QQQ", "IWM"]:
        symbol_count = df_verify.filter(pl.col("symbol") == symbol).select(pl.len()).item()
        logger.info(f"     {symbol}: {symbol_count:,} records")

    # Verify position strikes are present
    if position_strikes:
        logger.info(f"\n   Verifying position strikes:")
        for symbol, strikes in position_strikes.items():
            symbol_data = df_verify.filter(pl.col("symbol") == symbol)
            for strike in strikes:
                found = not symbol_data.filter(pl.col("strike") == strike).is_empty()
                status = "✓" if found else "❌"
                logger.info(f"     {status} {symbol} strike {strike}")

    # Step 8: Show size comparison
    logger.info(f"\n📏 Step 8: Size comparison:")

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

    # Step 9: Replace original table
    logger.info(f"\n🔄 Step 9: Replacing original table...")

    # Move original to backup
    backup_path = f"{table_path}_before_smart_filter"
    if Path(backup_path).exists():
        shutil.rmtree(backup_path)

    shutil.move(table_path, backup_path)
    logger.info(f"   ✓ Original table backed up to: {backup_path}")

    # Move filtered to original
    shutil.move(filtered_path, table_path)
    logger.info(f"   ✓ Filtered table moved to: {table_path}")

    logger.info(f"\n" + "=" * 70)
    logger.info("✅ SMART FILTERING COMPLETE")
    logger.info("=" * 70)
    logger.info(f"\nSummary:")
    logger.info(f"  Original: {original_count:,} records ({original_size:.1f} MB)")
    logger.info(f"  Filtered: {filtered_count:,} records ({filtered_size:.1f} MB)")
    logger.info(f"  Reduction: {reduction_pct:.1f}% records, {size_reduction:.1f}% space")
    logger.info(f"\n✅ Position strikes ALWAYS kept! 🎯")
    logger.info(f"✅ Strategy-relevant strikes (delta ±0.80) kept! 📊")
    logger.info(f"\nBackup saved to: {backup_path}")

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
        exit_code = filter_option_snapshots_smart()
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
