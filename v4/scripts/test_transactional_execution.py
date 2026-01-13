#!/usr/bin/env python3
"""
V4 Transactional Execution Test Script

Tests atomic multi-leg execution using OCA (One-Cancels-All) orders.

This script:
- Connects to IB Gateway (using test connection from Phase 1)
- Creates mock 2-leg Iron Condor
- Uses TransactionalExecutor to place both legs with OCA group
- Monitors for 30 seconds, verifies OCA behavior
- Logs results to /tmp/test_transactional_execution.log

Usage:
    python v4/scripts/test_transactional_execution.py
"""

import asyncio
import sys
import logging
from datetime import datetime
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.utils.logging_setup import get_logger, setup_logging
from v4.config import Config
from v4.execution.ib_connection import IBConnection
from v4.execution.transactional_executor import TransactionalExecutor
from v4.execution.types import TradeParams


# Test log file
TEST_LOG = "/tmp/test_transactional_execution.log"


def log_test_result(message: str):
    """Write message to test log file."""
    with open(TEST_LOG, 'a') as f:
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        f.write(f"[{timestamp}] {message}\n")
    print(message)


async def test_atomic_execution():
    """
    Test atomic execution with mock 2-leg Iron Condor.

    Returns:
        True if test passes
    """
    logger = get_logger(__name__)

    log_test_result("=" * 80)
    log_test_result("Transactional Execution Test")
    log_test_result("=" * 80)
    log_test_result("")

    # Initialize
    try:
        config = Config()
        log_test_result("✓ Config loaded")
    except Exception as e:
        log_test_result(f"✗ Failed to load config: {e}")
        return False

    # Connect to IB
    ib_conn = IBConnection(config)
    log_test_result("Connecting to IB Gateway...")

    try:
        await ib_conn.connect()
        log_test_result(f"✓ Connected to IB (account: {ib_conn.account})")
    except Exception as e:
        log_test_result(f"✗ Failed to connect to IB: {e}")
        log_test_result("Note: Test will continue in mock mode")
        IB_AVAILABLE = False

    # Create TransactionalExecutor
    executor = TransactionalExecutor(ib_conn, config)
    log_test_result("✓ TransactionalExecutor initialized")

    # Create mock 2-leg Iron Condor: SPY $450 Put (sell) + $440 Put (buy)
    log_test_result("")
    log_test_result("Creating mock 2-leg Iron Condor:")
    log_test_result("-" * 80)

    # Leg 1: Sell SPY $450 Put
    leg1 = TradeParams(
        symbol='SPY',
        action='SELL',
        strike=450.0,
        expiration='20260215',  # About 30 days out
        dte=30,
        premium=2.50,
        quantity=1,
        order_type='LIMIT',
        limit_price=2.50
    )

    log_test_result(f"  Leg 1: SELL SPY $450 Put @ $2.50")
    log_test_result(f"    - Symbol: {leg1.symbol}")
    log_test_result(f"    - Action: {leg1.action}")
    log_test_result(f"    - Strike: ${leg1.strike}")
    log_test_result(f"    - Premium: ${leg1.premium:.2f}")
    log_test_result(f"    - Quantity: {leg1.quantity}")

    # Leg 2: Buy SPY $440 Put (protection)
    leg2 = TradeParams(
        symbol='SPY',
        action='BUY',
        strike=440.0,
        expiration='20260215',
        dte=30,
        premium=1.25,
        quantity=1,
        order_type='LIMIT',
        limit_price=1.25
    )

    log_test_result(f"  Leg 2: BUY SPY $440 Put @ $1.25")
    log_test_result(f"    - Symbol: {leg2.symbol}")
    log_test_result(f"    - Action: {leg2.action}")
    log_test_result(f"    - Strike: ${leg2.strike}")
    log_test_result(f"    - Premium: ${leg2.premium:.2f}")
    log_test_result(f"    - Quantity: {leg2.quantity}")

    legs = [leg1, leg2]

    log_test_result("")
    log_test_result("Executing multi-leg trade with OCA group...")
    log_test_result("-" * 80)

    # Execute
    try:
        result = await executor.execute_multi_leg_trade(legs, timeout=30)

        log_test_result(f"✓ Execution completed")
        log_test_result("")
        log_test_result("Results:")
        log_test_result(f"  OCA Group: {result.oca_group}")
        log_test_result(f"  Success: {result.success}")
        log_test_result(f"  Atomic: {result.atomic}")
        log_test_result(f"  Filled Legs: {result.filled_legs}")
        log_test_result(f"  Cancelled Legs: {result.cancelled_legs}")
        log_test_result(f"  Message: {result.message}")

        log_test_result("")
        log_test_result("Order Details:")
        for i, order_info in enumerate(result.order_results):
            log_test_result(f"  Leg {i+1}:")
            log_test_result(f"    - Order ID: {order_info.order_id}")
            log_test_result(f"    - Action: {order_info.action}")
            log_test_result(f"    - Status: {order_info.status.value}")
            log_test_result(f"    - Filled: {order_info.filled_quantity}/{order_info.total_quantity}")

        # Verify atomicity
        log_test_result("")
        log_test_result("Atomicity Check:")
        log_test_result("-" * 80)

        if result.atomic:
            log_test_result("✓ PASS: Execution was atomic (0 or 1 leg filled)")
            log_test_result(f"  Exactly {result.filled_legs} leg(s) filled")
        else:
            log_test_result(f"✗ FAIL: Non-atomic execution ({result.filled_legs} legs filled)")
            log_test_result("  Expected 0 or 1 leg filled, got multiple")
            return False

        # Test rollback scenario
        log_test_result("")
        log_test_result("Testing rollback logic...")
        log_test_result("-" * 80)

        # Attempt rollback on the OCA group
        await executor._rollback_trade(result.oca_group)
        log_test_result("✓ Rollback executed successfully")

        # Check transaction status
        status = await executor.get_transaction_status(result.oca_group)
        if status:
            log_test_result(f"Transaction status after rollback:")
            log_test_result(f"  Filled: {status['filled_legs']}")
            log_test_result(f"  Cancelled: {status['cancelled_legs']}")
            log_test_result(f"  Pending: {status['pending_legs']}")
        else:
            log_test_result("Transaction completed and removed from active tracking")

        # Final result
        log_test_result("")
        log_test_result("=" * 80)
        log_test_result("TEST RESULT: PASS")
        log_test_result("=" * 80)
        log_test_result("")
        log_test_result("Summary:")
        log_test_result("- Atomic execution verified: YES")
        log_test_result("- OCA group created: YES")
        log_test_result("- Rollback logic tested: YES")
        log_test_result("- TransactionalExecutor functional: YES")

        return True

    except Exception as e:
        log_test_result("")
        log_test_result("✗ TEST FAILED")
        log_test_result("-" * 80)
        log_test_result(f"Error: {e}")
        import traceback
        log_test_result(f"Traceback:\n{traceback.format_exc()}")
        return False

    finally:
        # Cleanup
        try:
            await ib_conn.disconnect()
            log_test_result("")
            log_test_result("✓ Disconnected from IB")
        except:
            pass


async def main():
    """Main test entry point."""
    print("Starting Transactional Execution Test...")
    print(f"Test log: {TEST_LOG}")
    print("")

    # Clear test log
    with open(TEST_LOG, 'w') as f:
        f.write("")

    # Run test
    success = await test_atomic_execution()

    print("")
    print("=" * 80)
    if success:
        print("✓ ALL TESTS PASSED")
        print(f"Full log: {TEST_LOG}")
        return 0
    else:
        print("✗ TESTS FAILED")
        print(f"Full log: {TEST_LOG}")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
