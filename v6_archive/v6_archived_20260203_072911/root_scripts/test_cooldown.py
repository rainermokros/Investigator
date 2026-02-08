#!/usr/bin/env python3
"""
Wait for IB Gateway cooldown, then test connection
"""

import asyncio
import time
from ib_async import IB, Stock


async def main():
    """Wait and test connection."""

    print("=" * 70)
    print("IB GATEWAY COOLDOWN TEST")
    print("=" * 70)
    print("\nWaiting 30 seconds for IB Gateway to stabilize...")
    print("(This gives IB Gateway time to recover from previous connections)\n")

    # Wait 30 seconds
    for i in range(30, 0, -5):
        print(f"  {i} seconds remaining...")
        await asyncio.sleep(5)

    print("\nAttempting connection now...")

    ib = IB()

    try:
        print("Connecting to 127.0.0.1:4002 with client ID 10...")
        await ib.connectAsync('127.0.0.1', 4002, clientId=10, timeout=30)

        print("\n✓ CONNECTED to IB Gateway!")

        # Test contract
        print("\nTesting contract qualification...")
        contract = Stock('SPY', 'SMART', 'USD')
        qualified = await ib.qualifyContractsAsync(contract)
        print(f"✓ Qualified: {qualified[0].symbol}")

        # Disconnect
        print("\nDisconnecting...")
        ib.disconnect()
        print("✓ Disconnected")

        print("\n" + "=" * 70)
        print("SUCCESS: IB Gateway is ready!")
        print("=" * 70)
        return 0

    except Exception as e:
        print(f"\n✗ FAILED: {e}")
        print("\nIB Gateway may still be cooling down. Wait longer and try again.")
        return 1


if __name__ == "__main__":
    import sys
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
