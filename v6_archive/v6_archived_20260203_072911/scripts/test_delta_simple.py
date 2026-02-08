#!/usr/bin/env python3
"""Simple test of delta history without Streamlit"""

import sys
sys.path.insert(0, 'src')

import polars as pl
from deltalake import DeltaTable

# Test data
legs = [
    {'action': 'BUY', 'right': 'PUT', 'strike': 635.0, 'expiration': '2026-03-20', 'quantity': 2},
    {'action': 'SELL', 'right': 'PUT', 'strike': 645.0, 'expiration': '2026-03-20', 'quantity': 2},
    {'action': 'SELL', 'right': 'CALL', 'strike': 745.0, 'expiration': '2026-03-20', 'quantity': 2},
    {'action': 'BUY', 'right': 'CALL', 'strike': 755.0, 'expiration': '2026-03-20', 'quantity': 2},
]

symbol = 'SPY'

print('=' * 80)
print('TESTING DELTA HISTORY (ALL AVAILABLE DATA)')
print('=' * 80)

# Load data
dt = DeltaTable('data/lake/option_snapshots')
df = pl.from_pandas(dt.to_pandas())

# Filter by symbol (no time filter)
df = df.filter(pl.col("symbol") == symbol)

print(f'\n📊 Total records for {symbol}: {len(df):,}')

# Build leg filters
from datetime import date
right_map = {"PUT": "P", "CALL": "C"}

leg_filters = []
for leg in legs:
    expiry_str = leg['expiration'].replace('-', '')
    right_mapped = right_map.get(leg['right'].upper(), leg['right'])

    leg_filters.append({
        'right': right_mapped,
        'strike': leg['strike'],
        'expiry': expiry_str,
        'quantity': leg['quantity'],
        'action': leg['action'].upper()
    })

# Get all timestamps (group by second, not microsecond)
df_with_second = df.with_columns(
    pl.col("timestamp").dt.truncate('1s').alias("timestamp_second")
)
timestamps = df_with_second.select("timestamp_second").unique().sort("timestamp_second").to_series()
print(f'\n⏰ Total timestamps (by second): {len(timestamps)}')

# Calculate Delta for each timestamp
history = []
for ts in timestamps:
    # Get all data within this second
    df_at_time = df.filter(
        (pl.col("timestamp") >= ts) &
        (pl.col("timestamp") < (ts + pl.duration(seconds=1)))
    )

    total_delta = 0.0
    total_contracts = 0
    legs_found = 0

    for leg_filter in leg_filters:
        leg_df = df_at_time.filter(
            (pl.col("right") == leg_filter['right']) &
            (pl.col("strike") == leg_filter['strike']) &
            (pl.col("expiry") == leg_filter['expiry'])
        )

        if not leg_df.is_empty():
            legs_found += 1
            leg_data = leg_df.row(0, named=True)
            quantity = leg_filter['quantity']
            action = leg_filter['action']

            if action == 'BUY':
                delta_contrib = leg_data['delta'] * quantity
            else:
                delta_contrib = -leg_data['delta'] * quantity

            total_delta += delta_contrib
            total_contracts += abs(quantity)

    if legs_found > 0:
        avg_delta = total_delta / total_contracts if total_contracts > 0 else 0.0
        history.append({
            "timestamp": ts,
            "delta": avg_delta,
            "legs_found": legs_found
        })

if history:
    print(f'\n✅ SUCCESS! Generated {len(history)} data points')
    print(f'\n📅 Date Range: {history[0]["timestamp"]} to {history[-1]["timestamp"]}')
    print(f'\n📊 Sample Data (first 5):')
    for point in history[:5]:
        print(f'  {point["timestamp"]}: Δ={point["delta"]:.3f} ({point["legs_found"]}/4 legs)')

    print(f'\n📈 Statistics:')
    deltas = [p["delta"] for p in history]
    print(f'  Min Delta: {min(deltas):.3f}')
    print(f'  Max Delta: {max(deltas):.3f}')
    print(f'  Latest Delta: {deltas[-1]:.3f}')

    print('\n' + '=' * 80)
    print('✅ CHARTS WILL WORK!')
    print('=' * 80)
else:
    print('\n❌ No data points generated!')
