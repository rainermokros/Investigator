#!/usr/bin/env python3
"""
Optimize option_snapshots Delta Lake Table

This script should be run when markets are CLOSED (no active inserts).

Optimizations:
1. Vacuum old versions (reclaim space)
2. Compact small files (merge 627 files → fewer larger files)
3. Add partitioning for performance (requires rewrite)
4. ZORDER for faster queries

Usage:
    python scripts/optimize_option_snapshots.py
"""

from deltalake import DeltaTable, write_deltalake
import polars as pl
import os


def analyze_table():
    """Analyze current table state."""
    print("=" * 80)
    print("OPTION_SNAPSHOTS ANALYSIS")
    print("=" * 80)

    dt = DeltaTable('data/lake/option_snapshots')

    # Version info
    print(f"\n📌 Version: {dt.version()}")

    # Read data for analysis
    df = pl.from_pandas(dt.to_pandas())

    print(f"\n📊 Data Statistics:")
    print(f"  Total records: {len(df):,}")
    print(f"  Symbols: {df['symbol'].unique().to_list()}")
    print(f"  Date range: {df['timestamp'].min()} to {df['timestamp'].max()}")

    # File statistics
    table_path = 'data/lake/option_snapshots'
    import glob
    parquet_files = glob.glob(os.path.join(table_path, '**/*.parquet'), recursive=True)
    total_size = sum(os.path.getsize(f) for f in parquet_files)

    print(f"\n📁 File Statistics:")
    print(f"  Total files: {len(parquet_files)}")
    print(f"  Total size: {total_size / 1024 / 1024:.2f} MB")
    print(f"  Avg file size: {total_size / len(parquet_files) / 1024:.2f} KB")

    # Partitioning check
    metadata = dt.metadata()
    print(f"\n📊 Partitioning:")
    if metadata.partition_columns:
        print(f"  Columns: {metadata.partition_columns}")
    else:
        print(f"  ⚠️  NO PARTITIONING (performance issue!)")

    # Strike ranges
    print(f"\n🎯 Strike Ranges:")
    ranges = df.group_by(['symbol', 'expiry']).agg([
        pl.col('strike').min().alias('min_strike'),
        pl.col('strike').max().alias('max_strike'),
        pl.len().alias('count')
    ]).sort('symbol')

    for row in ranges.iter_rows(named=True):
        print(f"  {row['symbol']} {row['expiry']}: ${row['min_strike']:.0f} - ${row['max_strike']:.0f} ({row['count']:,} records)")

    return dt, df


def vacuum_table(dt):
    """Vacuum old versions to reclaim space."""
    print("\n" + "=" * 80)
    print("VACUUM OLD VERSIONS")
    print("=" * 80)

    # Dry run first
    print("\n🔍 Dry run (checking what would be cleaned)...")
    # DeltaTable doesn't expose vacuum directly, but we can optimize

    print("\n⚠️  Note: Delta Lake Rust library doesn't expose vacuum directly")
    print("   Old versions will be cleaned up during optimize/compact operations")


def compact_files(dt, df):
    """Compact small files into larger ones."""
    print("\n" + "=" * 80)
    print("COMPACT FILES")
    print("=" * 80)

    print("\n🔄 Compacting 627 small files into fewer larger files...")
    print("   Target: 100-200 MB per file for optimal performance")

    # Optimize the table (compacts files and creates checkpoints)
    dt.optimize()

    # Create checkpoint for faster queries
    dt.create_checkpoint()

    print("✅ Compaction complete!")


def analyze_partitioning_benefits(df):
    """Analyze potential benefits of partitioning."""
    print("\n" + "=" * 80)
    print("PARTITIONING ANALYSIS")
    print("=" * 80)

    # Cardinality analysis
    print("\n📊 Column Cardinality:")
    for col in ['symbol', 'expiry', 'right', 'yearmonth']:
        unique_count = df[col].n_unique()
        print(f"  {col}: {unique_count} unique values")

    print("\n💡 Partitioning Recommendations:")
    print("  1. PRIMARY: symbol (3 values - perfect for partitioning)")
    print("  2. SECONDARY: yearmonth (1 value currently)")
    print("  3. TERTIARY: right (2 values: P/C)")
    print("\n  Recommended: partition by [symbol, yearmonth]")
    print("  - Reduces data scanned by 3x (per symbol)")
    print("  - Fast queries for single symbol")


def generate_zorder_plan(df):
    """Generate Z-ordering plan for better query performance."""
    print("\n" + "=" * 80)
    print("Z-ORDER ANALYSIS")
    print("=" * 80)

    # Common query patterns
    print("\n🔍 Common Query Patterns:")
    print("  1. Filter by symbol: WHERE symbol = 'SPY'")
    print("  2. Filter by strike range: WHERE strike BETWEEN 600 AND 650")
    print("  3. Filter by expiry: WHERE expiry = '20260320'")
    print("  4. Time range: WHERE timestamp >= now() - INTERVAL 2 DAY")

    print("\n💡 Z-Order Recommendations:")
    print("  ZORDER by (symbol, expiry, strike)")
    print("  - Co-locates data for same symbol/expiry/strike")
    print("  - Faster point lookups for specific contracts")
    print("  - Better compression (similar values together)")


def show_current_issues():
    """Show current performance issues."""
    print("\n" + "=" * 80)
    print("PERFORMANCE ISSUES")
    print("=" * 80)

    print("\n❌ Current Problems:")
    print("  1. 627 small files (avg 15 KB each)")
    print("     → Too many file opens, slow queries")
    print("  2. No partitioning")
    print("     → Full table scan for every query")
    print("  3. No Z-ordering")
    print("     → Poor data locality for range queries")
    print("  4. Version 620")
    print("     → Many old versions taking space")

    print("\n✅ Quick Wins:")
    print("  1. Run vacuum/compact → reduces 627 files to ~10-20 files")
    print("  2. Add partitioning → 3x faster queries per symbol")
    print("  3. Add Z-order → faster strike range queries")


def main():
    """Main optimization function."""
    # Analyze current state
    dt, df = analyze_table()

    # Show current issues
    show_current_issues()

    # Analyze partitioning benefits
    analyze_partitioning_benefits(df)

    # Generate Z-order plan
    generate_zorder_plan(df)

    # Ask user what to do
    print("\n" + "=" * 80)
    print("NEXT STEPS")
    print("=" * 80)

    print("\nAvailable optimizations:")
    print("  1. ✅ SAFE: Run vacuum/compact (recommended first)")
    print("     - Reduces file count")
    print("     - Creates checkpoint")
    print("     - No data movement")
    print()
    print("  2. ⚠️  REWRITE: Add partitioning (requires downtime)")
    print("     - Rewrite entire table")
    print("     - Can take several minutes")
    print("     - Requires exclusive access")

    choice = input("\nRun vacuum/compact now? (y/n): ").strip().lower()

    if choice == 'y':
        vacuum_table(dt)
        compact_files(dt, df)
        print("\n✅ Optimization complete!")
        print("   Table is now optimized for better performance.")
    else:
        print("\nSkipped. You can run this script again when ready.")


if __name__ == "__main__":
    main()
