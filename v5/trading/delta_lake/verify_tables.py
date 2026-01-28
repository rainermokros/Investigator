"""Verification script for strategies and legs tables.

Tests foreign key relationship and basic CRUD operations.
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../..')))

from datetime import date, datetime

try:
    from pyspark.sql import SparkSession
    from pyspark.sql.types import DateType
    SPARK_AVAILABLE = True
except ImportError:
    print("PySpark not available - skipping verification")
    SPARK_AVAILABLE = False
    sys.exit(0)

from v5.trading.delta_lake.strategies_table import StrategiesTable
from v5.trading.delta_lake.legs_table import LegsTable


def verify_strategies_legs_tables():
    """Verify strategies and legs tables with foreign key relationship."""

    print("=" * 60)
    print("Verifying Strategies and Legs Tables")
    print("=" * 60)

    # Create Spark session
    spark = SparkSession.builder \
        .appName("StrategiesLegsVerification") \
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension") \
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog") \
        .getOrCreate()

    # Create temp paths for testing
    strategies_path = "/tmp/test_strategies"
    legs_path = "/tmp/test_legs"

    # Initialize table managers
    strategies_table = StrategiesTable(spark, strategies_path)
    legs_table = LegsTable(spark, legs_path)

    # Test 1: Create tables
    print("\n[Test 1] Creating tables...")
    try:
        strategies_table.create_table()
        legs_table.create_table()
        print("✓ Tables created successfully")
    except Exception as e:
        print(f"✗ Failed to create tables: {e}")
        return False

    # Test 2: Write strategy with 4 legs
    print("\n[Test 2] Writing strategy with 4 legs...")
    try:
        # Write strategy
        strategy_data = {
            'strategy_id': 'strat_20260128_spy_ic_001',
            'strategy_type': 'iron_condor',
            'underlying': 'SPY',
            'entry_date': date(2026, 1, 28),
            'entry_time': datetime.now().time(),
            'market_regime': 'neutral',
            'iv_rank': 45.2,
            'iv_percentile': 55.3,
            'iv_regime': 'high',
            'strategy_rationale': 'Test strategy for verification',
            'max_profit': 150.0,
            'max_loss': 350.0,
            'risk_reward_ratio': 0.43,
            'selected_over_alternatives': '["straddle", "butterfly"]',
            'alternative_rankings': '{"straddle": 2, "butterfly": 3}',
            'entry_net_credit': -1.50,
            'strategy_status': 'pending'
        }

        strategies_table.write_strategy(strategy_data)

        # Write 4 legs
        legs_data = [
            {
                'leg_id': 'leg_001',
                'strategy_id': 'strat_20260128_spy_ic_001',
                'leg_sequence': 1,
                'leg_type': 'short_call',
                'action': 'SELL',
                'strike': 495.0,
                'expiration': date(2026, 2, 14),
                'delta_at_entry': 16.2,
                'quantity': 1,
                'entry_price': 2.50,
                'leg_status': 'pending'
            },
            {
                'leg_id': 'leg_002',
                'strategy_id': 'strat_20260128_spy_ic_001',
                'leg_sequence': 2,
                'leg_type': 'long_call',
                'action': 'BUY',
                'strike': 500.0,
                'expiration': date(2026, 2, 14),
                'delta_at_entry': 10.5,
                'quantity': 1,
                'entry_price': 1.25,
                'leg_status': 'pending'
            },
            {
                'leg_id': 'leg_003',
                'strategy_id': 'strat_20260128_spy_ic_001',
                'leg_sequence': 3,
                'leg_type': 'short_put',
                'action': 'SELL',
                'strike': 470.0,
                'expiration': date(2026, 2, 14),
                'delta_at_entry': -16.3,
                'quantity': 1,
                'entry_price': 2.45,
                'leg_status': 'pending'
            },
            {
                'leg_id': 'leg_004',
                'strategy_id': 'strat_20260128_spy_ic_001',
                'leg_sequence': 4,
                'leg_type': 'long_put',
                'action': 'BUY',
                'strike': 465.0,
                'expiration': date(2026, 2, 14),
                'delta_at_entry': -10.1,
                'quantity': 1,
                'entry_price': 1.20,
                'leg_status': 'pending'
            }
        ]

        legs_table.write_legs(legs_data)
        print("✓ Strategy and legs written successfully")
    except Exception as e:
        print(f"✗ Failed to write strategy/legs: {e}")
        return False

    # Test 3: Query legs by strategy_id (foreign key)
    print("\n[Test 3] Querying legs by strategy_id (foreign key test)...")
    try:
        legs = legs_table.read_legs_by_strategy('strat_20260128_spy_ic_001')

        if len(legs) != 4:
            print(f"✗ Expected 4 legs, got {len(legs)}")
            return False

        # Verify foreign key relationship
        for leg in legs:
            if leg['strategy_id'] != 'strat_20260128_spy_ic_001':
                print(f"✗ Leg {leg['leg_id']} has wrong strategy_id")
                return False

        print(f"✓ Retrieved {len(legs)} legs with correct strategy_id")
        print(f"  Leg types: {[leg['leg_type'] for leg in legs]}")
    except Exception as e:
        print(f"✗ Failed to query legs: {e}")
        return False

    # Test 4: Query strategy
    print("\n[Test 4] Querying strategy...")
    try:
        strategy = strategies_table.read_strategy('strat_20260128_spy_ic_001')

        if strategy is None:
            print("✗ Strategy not found")
            return False

        if strategy['strategy_type'] != 'iron_condor':
            print(f"✗ Wrong strategy type: {strategy['strategy_type']}")
            return False

        print(f"✓ Retrieved strategy: {strategy['strategy_id']}")
        print(f"  Type: {strategy['strategy_type']}")
        print(f"  Status: {strategy['strategy_status']}")
    except Exception as e:
        print(f"✗ Failed to query strategy: {e}")
        return False

    # Test 5: Update strategy status
    print("\n[Test 5] Updating strategy status...")
    try:
        strategies_table.update_strategy_status('strat_20260128_spy_ic_001', 'submitted')

        updated = strategies_table.read_strategy('strat_20260128_spy_ic_001')
        if updated['strategy_status'] != 'submitted':
            print(f"✗ Status not updated: {updated['strategy_status']}")
            return False

        print("✓ Strategy status updated to 'submitted'")
    except Exception as e:
        print(f"✗ Failed to update status: {e}")
        return False

    # Test 6: Update leg status
    print("\n[Test 6] Updating leg status...")
    try:
        legs_table.update_leg_status('leg_001', 'filled', fill_price=2.48)

        updated_leg = legs_table.read_leg('leg_001')
        if updated_leg['leg_status'] != 'filled':
            print(f"✗ Leg status not updated: {updated_leg['leg_status']}")
            return False

        if abs(updated_leg['entry_price'] - 2.48) > 0.01:
            print(f"✗ Fill price not updated: {updated_leg['entry_price']}")
            return False

        print("✓ Leg status updated to 'filled' with fill_price")
    except Exception as e:
        print(f"✗ Failed to update leg: {e}")
        return False

    print("\n" + "=" * 60)
    print("All verification tests passed!")
    print("=" * 60)

    # Cleanup
    import shutil
    try:
        shutil.rmtree(strategies_path, ignore_errors=True)
        shutil.rmtree(legs_path, ignore_errors=True)
        print("\n✓ Cleaned up test tables")
    except Exception as e:
        print(f"\nWarning: Could not cleanup test tables: {e}")

    return True


if __name__ == '__main__':
    success = verify_strategies_legs_tables()
    sys.exit(0 if success else 1)
