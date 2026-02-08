"""
Analyze All Delta Lake Tables

Shows distribution of data across all tables.

Run: python scripts/analyze_all_tables.py
"""

import polars as pl
from pathlib import Path
from deltalake import DeltaTable


def analyze_table(table_name: str, lake_path: str = "data/lake"):
    """Analyze a single Delta Lake table."""

    table_path = Path(lake_path) / table_name

    print("\n" + "=" * 80)
    print(f"TABLE: {table_name}")
    print("=" * 80)

    if not table_path.exists():
        print(f"\n❌ Path does not exist: {table_path}")
        return None

    try:
        dt = DeltaTable(table_path)
        print(f"\n✓ DeltaTable found (version {dt.version()})")
    except Exception as e:
        print(f"\n❌ Not a valid DeltaTable: {e}")
        return None

    try:
        df = pl.read_delta(table_path)
        record_count = len(df)
        print(f"✓ Records: {record_count:,}")
        print(f"✓ Columns: {len(df.columns)}")
        print(f"✓ Size: {df.estimated_size('mb'):.2f} MB")

        if record_count == 0:
            print("⚠️  Table is empty")
            return {"table": table_name, "records": 0, "columns": 0}

        # Show columns
        print(f"\nColumns:")
        for i, col in enumerate(df.columns, 1):
            dtype = df.schema[col]
            print(f"  {i:2d}. {col:<30} {dtype}")

        # Show first few rows
        print(f"\nFirst 3 rows:")
        print(df.head(3))

        # Symbol distribution if exists
        if "symbol" in df.columns:
            symbol_counts = df.group_by("symbol").agg(
                pl.len().alias("count")
            ).sort("count", descending=True)
            print(f"\nSymbol distribution:")
            print(symbol_counts)

        # Date range if timestamp exists
        for col in df.columns:
            if "time" in col.lower() or "date" in col.lower():
                try:
                    print(f"\n{col} range:")
                    print(df.select(pl.col(col).min(), pl.col(col).max()))
                except:
                    pass

        return {
            "table": table_name,
            "records": record_count,
            "columns": len(df.columns),
            "size_mb": df.estimated_size("mb")
        }

    except Exception as e:
        print(f"❌ Error reading table: {e}")
        return None


def main():
    lake_path = "data/lake"

    print("\n" + "=" * 80)
    print("V6 TRADING BOT - DELTA LAKE DATA OVERVIEW")
    print("=" * 80)

    # List all tables
    lake_dir = Path(lake_path)

    if not lake_dir.exists():
        print(f"\n❌ Lake path does not exist: {lake_path}")
        return

    tables = [d.name for d in lake_dir.iterdir() if d.is_dir() and not d.name.startswith("_")]

    print(f"\nFound {len(tables)} tables:")
    for i, table in enumerate(tables, 1):
        print(f"  {i}. {table}")

    # Analyze each table
    results = []
    for table in tables:
        result = analyze_table(table, lake_path)
        if result:
            results.append(result)

    # Summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)

    print(f"\n{'Table':<30} {'Records':>15} {'Columns':>10} {'Size (MB)':>12}")
    print("-" * 80)

    total_records = 0
    total_size = 0

    for r in results:
        print(f"{r['table']:<30} {r['records']:>15,} {r['columns']:>10} {r.get('size_mb', 0):>12.2f}")
        total_records += r['records']
        total_size += r.get('size_mb', 0)

    print("-" * 80)
    print(f"{'TOTAL':<30} {total_records:>15,} {'':>10} {total_size:>12.2f}")

    # Data collection status
    print("\n" + "=" * 80)
    print("DATA COLLECTION STATUS")
    print("=" * 80)

    if total_records == 0:
        print("\n⚠️  NO DATA COLLECTED YET")
        print("\nTables exist but are empty. Possible reasons:")
        print("  1. Data collection not started")
        print("  2. IB Gateway not connected")
        print("  3. Market data subscriptions not active")
        print("  4. Collection scripts not running")
        print("\nTo start collection:")
        print("  - Start IB Gateway")
        print("  - Run: python -m src.v6.orchestration.production")
    else:
        print(f"\n✓ COLLECTING DATA")
        print(f"  Total records across all tables: {total_records:,}")
        print(f"  Total storage: {total_size:.2f} MB")

    print("\n" + "=" * 80)


if __name__ == "__main__":
    main()
