#!/usr/bin/env python3
"""Test Delta History Data - Debug why charts show no data"""

import polars as pl
from deltalake import DeltaTable
from datetime import datetime, timedelta

# Check option_snapshots data
print("=" * 80)
print("OPTION_SNAPSHOTS DATA CHECK")
print("=" * 80)

try:
    dt = DeltaTable("data/lake/option_snapshots")
    df = pl.from_pandas(dt.to_pandas())

    print(f"\n📊 Total records: {len(df):,}")

    # Check date range
    print(f"\n📅 Date range:")
    print(f"   Earliest: {df['timestamp'].min()}")
    print(f"   Latest: {df['timestamp'].max()}")

    # Check symbols
    symbols = df['symbol'].unique().to_list()
    print(f"\n🎯 Symbols: {symbols}")

    # Check last 2 days
    cutoff = datetime.now() - timedelta(days=2)
    recent = df.filter(pl.col("timestamp") >= cutoff)
    print(f"\n⏰ Last 2 days: {len(recent):,} records")

    # Show sample data
    print(f"\n📋 Sample data (last 5 records):")
    sample = df.sort("timestamp", descending=True).head(5)
    for row in sample.iter_rows(named=True):
        print(f"   {row['timestamp']} | {row['symbol']} | {row['right']} | {row['strike']} | {row['expiry']} | Δ={row['delta']:.3f}")

    # Check for specific strikes (IWM 200, 235, etc.)
    print(f"\n🔍 Checking for specific strikes:")
    for symbol in ["SPY", "QQQ", "IWM"]:
        symbol_df = df.filter(pl.col("symbol") == symbol)
        print(f"\n   {symbol}: {len(symbol_df):,} records")
        if len(symbol_df) > 0:
            strikes = symbol_df['strike'].unique().sort().to_list()
            print(f"      Strikes: {strikes[:10]}...")  # First 10
            rights = symbol_df['right'].unique().to_list()
            print(f"      Rights: {rights}")

except Exception as e:
    print(f"❌ ERROR: {e}")
    import traceback
    traceback.print_exc()

# Check strategy_executions for position data
print("\n" + "=" * 80)
print("POSITION DATA CHECK")
print("=" * 80)

try:
    dt = DeltaTable("data/lake/strategy_executions")
    df = pl.from_pandas(dt.to_pandas())

    print(f"\n📊 Total executions: {len(df):,}")

    # Show open positions
    open_positions = df.filter(pl.col("status") == "OPEN")
    print(f"\n🔓 Open positions: {len(open_positions):,}")

    for row in open_positions.iter_rows(named=True):
        print(f"\n   {row['symbol']} - {row['strategy_type']} ({row['execution_id'][:8]}...)")
        print(f"   Entry: {row['entry_time']}")
        print(f"   Legs JSON:")
        import json
        legs = json.loads(row['legs_json'])
        for leg in legs:
            print(f"      {leg['action']} {leg['right']} {leg['strike']} {leg['expiration']}")

except Exception as e:
    print(f"❌ ERROR: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 80)
