"""
Analyze Option Contract Data Distribution

Analyzes the option_snapshots Delta Lake table to show:
- Date range covered
- Expiration dates
- Symbols (SPY, QQQ, IWM)
- Contract counts per category
- Data completeness metrics

Run: python scripts/analyze_option_data_distribution.py
"""

import polars as pl
from pathlib import Path
from datetime import datetime, date
from deltalake import DeltaTable


def analyze_option_snapshots(lake_path: str = "data/lake"):
    """Analyze option_snapshots table distribution."""

    snapshots_path = Path(lake_path) / "option_snapshots"

    print("\n" + "=" * 80)
    print("OPTION CONTRACT DATA DISTRIBUTION ANALYSIS")
    print("=" * 80)

    # Check if table exists
    if not snapshots_path.exists():
        print(f"\n❌ Table not found: {snapshots_path}")
        print("   No option data available yet.")
        return

    try:
        dt = DeltaTable(snapshots_path)
        print(f"\n✓ Found DeltaTable: {snapshots_path}")
        print(f"  Version: {dt.version()}")
    except Exception as e:
        print(f"\n❌ Error reading DeltaTable: {e}")
        return

    # Load data
    print("\n📊 Loading data...")
    try:
        df = pl.read_delta(snapshots_path)
        print(f"✓ Loaded {len(df):,} records")
    except Exception as e:
        print(f"❌ Error loading data: {e}")
        return

    if len(df) == 0:
        print("\n⚠️  Table is empty - no option contracts collected yet")
        return

    # Basic info
    print("\n" + "=" * 80)
    print("BASIC DATA OVERVIEW")
    print("=" * 80)

    print(f"\nTotal Records: {len(df):,}")
    print(f"Total Columns: {len(df.columns)}")
    print(f"Memory Size: {df.estimated_size('mb'):.2f} MB")

    # Show columns
    print(f"\nColumns: {', '.join(df.columns)}")

    # Symbol distribution
    print("\n" + "=" * 80)
    print("SYMBOL DISTRIBUTION")
    print("=" * 80)

    if "symbol" in df.columns:
        symbol_counts = df.group_by("symbol").agg(
            pl.len().alias("count")
        ).sort("count", descending=True)

        print("\nContracts per Symbol:")
        print(symbol_counts)

        print("\nPercentage Distribution:")
        total = len(df)
        for row in symbol_counts.iter_rows(named=True):
            pct = (row["count"] / total) * 100
            print(f"  {row['symbol']}: {row['count']:,} ({pct:.1f}%)")
    else:
        print("\n⚠️  No 'symbol' column found")

    # Date distribution (if timestamp column exists)
    print("\n" + "=" * 80)
    print("DATE DISTRIBUTION")
    print("=" * 80)

    timestamp_col = None
    for col in ["timestamp", "created_at", "snapshot_time", "time"]:
        if col in df.columns:
            timestamp_col = col
            break

    if timestamp_col:
        df_with_date = df.with_columns(
            pl.col(timestamp_col).str.strptime(pl.Datetime, "%Y-%m-%dT%H:%M:%S%.f").alias("datetime")
        )

        df_with_date = df_with_date.with_columns(
            pl.col("datetime").dt.date().alias("date")
        )

        date_counts = df_with_date.group_by("date").agg(
            pl.len().alias("count")
        ).sort("date")

        print(f"\nRecords per Date ({len(date_counts)} unique days):")
        print(date_counts)

        if len(date_counts) > 0:
            min_date = date_counts["date"].min()
            max_date = date_counts["date"].max()
            date_range = (max_date - min_date).days

            print(f"\nDate Range:")
            print(f"  First: {min_date}")
            print(f"  Last: {max_date}")
            print(f"  Span: {date_range} days")

            # Average records per day
            avg_per_day = len(df) / len(date_counts)
            print(f"  Average: {avg_per_day:,.0f} records/day")
    else:
        print("\n⚠️  No timestamp column found")

    # Expiration distribution
    print("\n" + "=" * 80)
    print("EXPIRATION DISTRIBUTION")
    print("=" * 80)

    if "expiration" in df.columns:
        exp_counts = df.group_by("expiration").agg(
            pl.len().alias("count")
        ).sort("expiration")

        print(f"\nContracts per Expiration ({len(exp_counts)} unique dates):")
        print(exp_counts)

        # Calculate DTE distribution if we have timestamps
        if timestamp_col and len(df_with_date) > 0:
            # Get latest date for DTE calculation
            latest_date = df_with_date["date"].max()

            exp_with_dte = []
            for row in exp_counts.iter_rows(named=True):
                exp_date = row["expiration"]
                if isinstance(exp_date, date):
                    dte = (exp_date - latest_date).days
                    exp_with_dte.append({
                        "expiration": exp_date,
                        "count": row["count"],
                        "dte": dte
                    })

            if exp_with_dte:
                print(f"\nExpiration Details (as of {latest_date}):")
                print(f"{'Expiration':<15} {'DTE':>6} {'Contracts':>12}")
                print("-" * 40)
                for item in sorted(exp_with_dte, key=lambda x: x["expiration"]):
                    print(f"{item['expiration']!s:<15} {item['dte']:>6} {item['count']:>12,}")
    else:
        print("\n⚠️  No 'expiration' column found")

    # Option type distribution (calls vs puts)
    print("\n" + "=" * 80)
    print("OPTION TYPE DISTRIBUTION")
    print("=" * 80)

    if "option_type" in df.columns or "right" in df.columns:
        opt_type_col = "option_type" if "option_type" in df.columns else "right"

        type_counts = df.group_by(opt_type_col).agg(
            pl.len().alias("count")
        ).sort(opt_type_col)

        print(f"\nContracts by Type:")
        print(type_counts)

        total_type = type_counts["count"].sum()
        for row in type_counts.iter_rows(named=True):
            pct = (row["count"] / total_type) * 100
            print(f"  {row[opt_type_col]}: {row['count']:,} ({pct:.1f}%)")
    else:
        print("\n⚠️  No 'option_type' or 'right' column found")

    # Strike price distribution
    print("\n" + "=" * 80)
    print("STRIKE PRICE DISTRIBUTION")
    print("=" * 80)

    if "strike" in df.columns:
        print(f"\nStrike Price Statistics:")
        strike_stats = df.select(
            pl.col("strike").min().alias("min_strike"),
            pl.col("strike").max().alias("max_strike"),
            pl.col("strike").mean().alias("avg_strike"),
            pl.col("strike").std().alias("std_strike"),
            pl.col("strike").n_unique().alias("unique_strikes"),
        )
        print(strike_stats)

        # Strike range by symbol
        if "symbol" in df.columns:
            print(f"\nStrike Range by Symbol:")
            strike_by_symbol = df.group_by("symbol").agg(
                pl.col("strike").min().alias("min_strike"),
                pl.col("strike").max().alias("max_strike"),
                pl.col("strike").n_unique().alias("unique_strikes"),
            )
            print(strike_by_symbol)
    else:
        print("\n⚠️  No 'strike' column found")

    # Cross-tabulation: Symbol x Option Type
    print("\n" + "=" * 80)
    print("CROSS-TABULATION: SYMBOL × OPTION TYPE")
    ("=" * 80)

    if "symbol" in df.columns and ("option_type" in df.columns or "right" in df.columns):
        opt_type_col = "option_type" if "option_type" in df.columns else "right"

        cross_tab = df.group_by(["symbol", opt_type_col]).agg(
            pl.len().alias("count")
        ).sort("symbol", opt_type_col)

        print(f"\nContracts by Symbol and Type:")
        print(cross_tab)

        # Pivot for better view
        print(f"\nPivot View:")
        pivot_df = df.pivot(
            values=opt_type_col,
            index="symbol",
            columns=opt_type_col,
            aggregate_function="len",
            sort_columns=True
        )
        print(pivot_df)
    else:
        print("\n⚠️  Cannot create cross-tabulation (missing columns)")

    # Data quality checks
    print("\n" + "=" * 80)
    print("DATA QUALITY CHECKS")
    print("=" * 80)

    null_counts = df.select(
        pl.all().is_null().sum()
    ).row(0)

    print("\nNull Values by Column:")
    for col, null_count in zip(df.columns, null_counts):
        if null_count > 0:
            pct = (null_count / len(df)) * 100
            print(f"  {col}: {null_count:,} ({pct:.1f}%)")

    if sum(null_counts) == 0:
        print("  ✓ No null values found")

    # Duplicate check
    if len(df) > 0:
        # Check for duplicate records based on key columns
        key_cols = [col for col in ["symbol", "strike", "expiration", "option_type", "right"]
                    if col in df.columns]

        if key_cols:
            dupes = df.groupby(key_cols).agg(
                pl.len().alias("count")
            ).filter(pl.col("count") > 1)

            if len(dupes) > 0:
                print(f"\n⚠️  Found {len(dupes)} duplicate contract records")
            else:
                print(f"\n✓ No duplicate contracts found")

    # Summary statistics
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)

    print(f"\n✓ Data Collection Status: {'FUNCTIONING' if len(df) > 0 else 'NOT COLLECTING'}")
    print(f"  Total Records: {len(df):,}")
    print(f"  Symbols: {df['symbol'].n_unique() if 'symbol' in df.columns else 0}")
    print(f"  Dates: {len(date_counts) if timestamp_col else 0}")
    print(f"  Expirations: {df['expiration'].n_unique() if 'expiration' in df.columns else 0}")

    if timestamp_col and len(date_counts) > 0:
        print(f"\n✓ Collection Period: {min_date} to {max_date} ({date_range} days)")

    print(f"\n" + "=" * 80)


if __name__ == "__main__":
    import sys

    lake_path = sys.argv[1] if len(sys.argv) > 1 else "data/lake"
    analyze_option_snapshots(lake_path)
