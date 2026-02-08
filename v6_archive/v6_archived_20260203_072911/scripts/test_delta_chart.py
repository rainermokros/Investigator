#!/usr/bin/env python3
"""
Test Delta/Price Chart with SPY Iron Condor

Test legs:
- Leg 1: BUY PUT 635.0 (2026-03-20)
- Leg 2: SELL PUT 645.0 (2026-03-20)
- Leg 3: SELL CALL 745.0 (2026-03-20)
- Leg 4: BUY CALL 755.0 (2026-03-20)
"""

import polars as pl
from deltalake import DeltaTable
from datetime import datetime, timedelta, date


def test_delta_chart():
    print("=" * 80)
    print("TESTING DELTA/PRICE CHART")
    print("=" * 80)

    # Test data from user
    legs = [
        {'action': 'BUY', 'right': 'PUT', 'strike': 635.0, 'expiration': '2026-03-20', 'quantity': 2},
        {'action': 'SELL', 'right': 'PUT', 'strike': 645.0, 'expiration': '2026-03-20', 'quantity': 2},
        {'action': 'SELL', 'right': 'CALL', 'strike': 745.0, 'expiration': '2026-03-20', 'quantity': 2},
        {'action': 'BUY', 'right': 'CALL', 'strike': 755.0, 'expiration': '2026-03-20', 'quantity': 2},
    ]

    symbol = 'SPY'

    print(f"\n📊 Test Position:")
    print(f"  Symbol: {symbol}")
    print(f"  Legs: {len(legs)}")
    for i, leg in enumerate(legs, 1):
        print(f"    Leg {i}: {leg['action']} {leg['right']} {leg['strike']} {leg['expiration']} qty={leg['quantity']}")

    # Load option_snapshots
    print(f"\n🔍 Loading option_snapshots data...")
    dt = DeltaTable('data/lake/option_snapshots')
    df = pl.from_pandas(dt.to_pandas())

    # Filter by symbol and time range (last 2 days)
    cutoff_time = datetime.now() - timedelta(days=2)
    df = df.filter(
        (pl.col("symbol") == symbol) &
        (pl.col("timestamp") >= cutoff_time)
    )

    print(f"  Records in last 2 days: {len(df):,}")

    # Test each leg
    print(f"\n🎯 Testing Leg Data Availability:")
    from datetime import date

    right_map = {"PUT": "P", "CALL": "C", "put": "p", "call": "c"}

    for i, leg in enumerate(legs, 1):
        right = leg['right'].upper()
        strike = leg['strike']
        expiry = leg['expiration']

        # Format expiry
        if isinstance(expiry, date):
            expiry_str = expiry.strftime('%Y%m%d')
        elif isinstance(expiry, str) and '-' in expiry:
            expiry_str = expiry.replace('-', '')
        else:
            expiry_str = str(expiry)

        right_mapped = right_map.get(right, right)

        # Check if data exists
        leg_df = df.filter(
            (pl.col("right") == right_mapped) &
            (pl.col("strike") == strike) &
            (pl.col("expiry") == expiry_str)
        )

        if len(leg_df) > 0:
            latest = leg_df.sort("timestamp", descending=True).row(0, named=True)
            print(f"  ✅ Leg {i} ({right} {strike}): Found {len(leg_df):,} records")
            print(f"      Latest: {latest['timestamp']}, Δ={latest['delta']:.3f}")
        else:
            print(f"  ❌ Leg {i} ({right} {strike}): NOT FOUND")
            print(f"      Searching for: right={right_mapped}, strike={strike}, expiry={expiry_str}")

            # Debug: show what's available
            print(f"      Available strikes for {right} at this expiry:")
            available = df.filter(
                (pl.col("right") == right_mapped) &
                (pl.col("expiry") == expiry_str)
            )
            if len(available) > 0:
                strikes = available['strike'].unique().sort().to_list()
                print(f"        {strikes[:10]}...")  # First 10

    # Calculate position Delta over time
    print(f"\n📈 Calculating Position Delta History:")

    # Build leg filters
    leg_filters = []
    for leg in legs:
        right = leg['right'].upper()
        strike = leg['strike']
        expiry = leg['expiration']

        if isinstance(expiry, date):
            expiry_str = expiry.strftime('%Y%m%d')
        elif isinstance(expiry, str) and '-' in expiry:
            expiry_str = expiry.replace('-', '')
        else:
            expiry_str = str(expiry)

        right_mapped = right_map.get(right, right)

        leg_filters.append({
            'right': right_mapped,
            'strike': strike,
            'expiry': expiry_str,
            'quantity': leg['quantity'],
            'action': leg['action'].upper(),
            'leg_num': len(leg_filters) + 1
        })

    # Group by timestamp
    timestamps = df.select("timestamp").unique().sort("timestamp").to_series()

    print(f"  Unique timestamps: {len(timestamps)}")

    if len(timestamps) == 0:
        print(f"  ❌ No data available!")
        return

    # Calculate Delta for each timestamp
    history = []
    for ts in timestamps[:10]:  # First 10 timestamps
        df_at_time = df.filter(pl.col("timestamp") == ts)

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
                else:  # SELL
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

    print(f"\n  Sample Delta History (first 10 points):")
    for point in history:
        print(f"    {point['timestamp']}: Δ={point['delta']:.3f} ({point['legs_found']}/{len(legs)} legs)")

    if len(history) > 0:
        print(f"\n  ✅ SUCCESS! Chart would display {len(history)} data points")
        print(f"  Delta range: {min(p['delta'] for p in history):.3f} to {max(p['delta'] for p in history):.3f}")
    else:
        print(f"  ❌ No data points generated!")

    print("\n" + "=" * 80)
    print("TEST COMPLETE")
    print("=" * 80)


if __name__ == "__main__":
    test_delta_chart()
