#!/usr/bin/env python3
"""
Example: Using IBConnectionManager with V3 System

Shows how to integrate auto-reconnect into your trading workflow.
"""

import asyncio
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from v3.ib_connection_manager import IBConnectionManager, get_qqq_price, get_positions
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)


async def example_trading_workflow():
    """
    Example trading workflow with auto-reconnect.

    This shows how to use IBConnectionManager in your daily trading.
    """

    # 1. Create connection manager
    manager = IBConnectionManager(
        port=4002,  # Paper trading
        max_reconnect_attempts=5,
        reconnect_delay=10,
        health_check_interval=300  # 5 minutes
    )

    # 2. Connect with auto-reconnect
    print("Connecting to IB...")
    if not await manager.connect():
        print("✗ Connection failed")
        return

    try:
        # 3. Execute trading operations with automatic connection checks
        print("\n--- Trading Operations ---")

        # Get QQQ price (auto-reconnect if needed)
        price = await get_qqq_price(manager)
        if price:
            print(f"QQQ Price: ${price:.2f}")

        # Get positions (auto-reconnect if needed)
        positions = await get_positions(manager)
        print(f"Open positions: {len(positions)}")

        # Execute custom operation with connection check
        async def place_order():
            # Your order logic here
            print("Placing order...")
            await asyncio.sleep(2)  # Simulate order placement
            print("✓ Order placed")

        # Execute with connection check and auto-reconnect
        await manager.execute_with_connection_check(place_order())

        # Keep connection alive for monitoring
        print("\n--- Monitoring (Press Ctrl+C to stop) ---")
        print("Auto-reconnect is active. Try stopping IB Gateway!")

        # Simulate monitoring loop
        while manager.is_connected():
            await asyncio.sleep(10)
            print(f"Monitoring... (Connected: {manager.is_connected()})")

    except KeyboardInterrupt:
        print("\nStopped by user")

    finally:
        # 4. Always disconnect when done
        print("\nDisconnecting...")
        await manager.disconnect()
        print("✓ Done")


async def example_scheduler_integration():
    """
    Example: How to integrate with V3 scheduler.

    Shows how IBConnectionManager would be used in your daily workflow.
    """

    manager = IBConnectionManager(port=4002)

    # 7:00 AM - Data update
    print("\n[7:00 AM] Data update")
    await manager.connect()
    # ... run V2 pipeline ...
    await manager.disconnect()

    # 7:30 AM - Model prediction
    print("\n[7:30 AM] Model prediction")
    # ... run prediction ...
    # No IB connection needed for prediction

    # 9:30 AM - Execute trades
    print("\n[9:30 AM] Execute trades")
    await manager.connect()
    # ... execute trades ...
    # Connection stays alive for monitoring

    # 3:00 PM - Monitor positions
    print("\n[3:00 PM] Monitor positions")
    # Check connection is still alive
    if manager.is_connected():
        positions = await get_positions(manager)
        # ... monitor positions ...
    else:
        # Auto-reconnect if needed
        await manager.connect()
        positions = await get_positions(manager)

    # 4:00 PM - Daily summary
    print("\n[4:00 PM] Daily summary")
    await manager.disconnect()


if __name__ == '__main__':
    print("=" * 60)
    print("IB Auto-Reconnect Example".center(60))
    print("=" * 60)
    print()

    # Run example
    asyncio.run(example_trading_workflow())
