"""Verification script for OrderTracker.

Tests callback handling with mocked trade/fill objects.
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../..')))

from unittest.mock import Mock, MagicMock
from datetime import datetime
from v5.trading.execution.order_tracker import OrderTracker


def test_order_tracker():
    """Test order tracker callbacks with mocked Delta Lake tables."""

    print("=" * 60)
    print("Testing OrderTracker")
    print("=" * 60)

    # Create mock Delta Lake tables
    strategies_table = Mock()
    legs_table = Mock()
    executions_table = Mock()

    tracker = OrderTracker(
        spark=None,  # Not needed for callback logic
        strategies_table=strategies_table,
        legs_table=legs_table,
        executions_table=executions_table
    )

    # Test 1: Fill event callback
    print("\n[Test 1] Fill event callback...")

    # Create mock trade
    trade = Mock()
    trade.order = Mock()
    trade.order.orderId = 12345
    trade.order.referenceId = 'strat_20260128_spy_ic_001'
    trade.order.lmtPrice = 2.50

    # Create mock fill
    fill = Mock()
    fill.time = datetime.now()
    fill.price = 2.48
    fill.quantity = 1

    # Mock legs_table to return unfilled legs
    legs_table.read_legs_by_strategy = Mock(return_value=[
        {'leg_id': 'leg_001', 'leg_status': 'pending', 'leg_sequence': 1},
        {'leg_id': 'leg_002', 'leg_status': 'pending', 'leg_sequence': 2},
        {'leg_id': 'leg_003', 'leg_status': 'pending', 'leg_sequence': 3},
        {'leg_id': 'leg_004', 'leg_status': 'pending', 'leg_sequence': 4}
    ])

    # Mock update_leg_status
    legs_table.update_leg_status = Mock()

    try:
        tracker.on_fill(trade, fill)

        # Verify update_leg_status was called
        if legs_table.update_leg_status.call_count == 0:
            print("✗ update_leg_status was not called")
            return False

        # Get call arguments
        call_args = legs_table.update_leg_status.call_args
        leg_id = call_args[1]['leg_id']
        new_status = call_args[1]['new_status']
        fill_price = call_args[1]['fill_price']

        if new_status != 'filled':
            print(f"✗ Wrong status: {new_status} (expected 'filled')")
            return False

        if fill_price != 2.48:
            print(f"✗ Wrong fill price: {fill_price} (expected 2.48)")
            return False

        print("✓ Fill event handled correctly")
        print(f"  Leg updated: {leg_id}")
        print(f"  Status: {new_status}")
        print(f"  Fill price: ${fill_price:.2f}")

    except Exception as e:
        print(f"✗ Failed to handle fill event: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Test 2: Status update callback
    print("\n[Test 2] Status update callback...")

    trade.orderStatus = Mock()
    trade.orderStatus.status = 'Filled'

    try:
        tracker.on_status_update(trade)

        # Verify update_strategy_status was called
        if strategies_table.update_strategy_status.call_count == 0:
            print("✗ update_strategy_status was not called")
            return False

        call_args = strategies_table.update_strategy_status.call_args
        strategy_id = call_args[0][0]
        new_status = call_args[0][1]

        if new_status != 'filled':
            print(f"✗ Wrong status: {new_status} (expected 'filled')")
            return False

        print("✓ Status update handled correctly")
        print(f"  Strategy: {strategy_id}")
        print(f"  Status: {new_status}")

    except Exception as e:
        print(f"✗ Failed to handle status update: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Test 3: All legs filled detection
    print("\n[Test 3] All legs filled detection...")

    # After 4th fill, all legs should be filled
    tracker._strategy_fills['strat_20260128_spy_ic_001'] = {
        'leg_001': 2.48,
        'leg_002': 1.23,
        'leg_003': 2.42,
        'leg_004': 1.18
    }

    # Mock legs_table to return all filled legs
    legs_table.read_legs_by_strategy = Mock(return_value=[
        {'leg_id': 'leg_001', 'leg_status': 'filled'},
        {'leg_id': 'leg_002', 'leg_status': 'filled'},
        {'leg_id': 'leg_003', 'leg_status': 'filled'},
        {'leg_id': 'leg_004', 'leg_status': 'filled'}
    ])

    all_filled = tracker._all_legs_filled('strat_20260128_spy_ic_001')

    if not all_filled:
        print("✗ All legs should be filled")
        return False

    print("✓ All legs filled detected correctly")

    # Test 4: Rejected order handling
    print("\n[Test 4] Rejected order handling...")

    trade.orderStatus.status = 'Rejected'

    try:
        tracker.on_status_update(trade)

        # Verify update_strategy_legs_status was called with 'rejected'
        if legs_table.update_strategy_legs_status.call_count == 0:
            print("✗ update_strategy_legs_status was not called")
            return False

        call_args = legs_table.update_strategy_legs_status.call_args
        strategy_id = call_args[0][0]
        status = call_args[0][1]

        if status != 'rejected':
            print(f"✗ Wrong status: {status} (expected 'rejected')")
            return False

        print("✓ Rejected order handled correctly")
        print(f"  All legs updated to: {status}")

    except Exception as e:
        print(f"✗ Failed to handle rejected order: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Test 5: Error callback
    print("\n[Test 5] Error callback...")

    error = Exception("Insufficient margin")

    try:
        tracker.on_error(trade, error)

        # Verify legs were updated to rejected
        # Should be called twice now (once from test 4, once from test 5)
        if legs_table.update_strategy_legs_status.call_count < 2:
            print("✗ update_strategy_legs_status was not called for error")
            return False

        print("✓ Error callback handled correctly")
        print(f"  Error: {error}")

    except Exception as e:
        print(f"✗ Failed to handle error: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Test 6: Status mapping
    print("\n[Test 6] IB status to internal status mapping...")

    test_cases = [
        ('Submitted', 'submitted'),
        ('Filled', 'filled'),
        ('Cancelled', 'cancelled'),
        ('Rejected', 'rejected'),
        ('PendingSubmit', 'pending'),
        ('Inactive', 'cancelled')
    ]

    for ib_status, expected_internal in test_cases:
        internal = OrderTracker.STATUS_MAP.get(ib_status)
        if internal != expected_internal:
            print(f"✗ Wrong mapping: {ib_status} → {internal} (expected {expected_internal})")
            return False

    print("✓ All status mappings correct")

    print("\n" + "=" * 60)
    print("All OrderTracker tests passed!")
    print("=" * 60)

    return True


if __name__ == '__main__':
    success = test_order_tracker()
    sys.exit(0 if success else 1)
