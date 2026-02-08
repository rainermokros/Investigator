#!/usr/bin/env python3
"""
Simple test - Connect to IB Gateway with daemon client ID
"""

import asyncio
from ib_async import IB


async def main():
    """Test IB Gateway connection with daemon client ID."""

    print("=" * 70)
    print("TESTING IB GATEWAY CONNECTION")
    print("=" * 70)
    print(f"Using daemon client ID: 10 (< 100)")
    print(f"Connecting to: 127.0.0.1:4002")
    print()

    ib = IB()

    try:
        print("Connecting...")
        await ib.connectAsync('127.0.0.1', 4002, clientId=10, timeout=10)

        print("✓ Connected!")
        print(f"  Connection: {ib.isConnected()}")
        print(f"  Client ID: {ib.clientId}")
        print(f"  Server version: {ib.serverVersion()}")

        # Test simple request
        print("\nTesting simple request...")
        from ib_async import Stock
        contract = Stock('SPY', 'SMART', 'USD')
        qual = await ib.qualifyContractsAsync(contract)

        print(f"✓ Qualified contract: {qual[0]}")

        # Disconnect
        await ib.disconnect()
        print("\n✓ Disconnected")
        print("\n" + "=" * 70)
        print("SUCCESS: IB Gateway connection works!")
        print("=" * 70)
        return 0

    except Exception as e:
        print(f"\n✗ FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    import sys
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
