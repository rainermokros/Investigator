#!/usr/bin/env python3
"""Test both ports 4000 and 4002"""

import asyncio
from ib_async import IB, Stock


async def test_port(port):
    """Test connection to specific port."""

    print(f"\nTesting port {port}...")

    ib = IB()

    try:
        await ib.connectAsync('127.0.0.1', port, clientId=10, timeout=10)

        print(f"✓ Connected to port {port}!")

        # Test contract
        contract = Stock('SPY', 'SMART', 'USD')
        qualified = await ib.qualifyContractsAsync(contract)
        print(f"✓ Qualified: {qualified[0].symbol}")

        ib.disconnect()
        print(f"✓ Disconnected from port {port}")

        return True

    except Exception as e:
        print(f"✗ Port {port} failed: {type(e).__name__}")
        return False


async def main():
    """Test both ports."""

    print("=" * 70)
    print("TESTING IB GATEWAY PORTS")
    print("=" * 70)

    results = {}

    # Test port 4000
    results[4000] = await test_port(4000)

    # Wait a bit
    await asyncio.sleep(2)

    # Test port 4002
    results[4002] = await test_port(4002)

    # Summary
    print("\n" + "=" * 70)
    print("RESULTS")
    print("=" * 70)
    print(f"Port 4000: {'✓ WORKS' if results[4000] else '✗ FAILED'}")
    print(f"Port 4002: {'✓ WORKS' if results[4002] else '✗ FAILED'}")

    working_port = [p for p, success in results.items() if success]

    if working_port:
        print(f"\n✓ USE PORT {working_port[0]}")
        return 0
    else:
        print("\n✗ NO PORT WORKING")
        return 1


if __name__ == "__main__":
    import sys
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
