#!/usr/bin/env python3
"""Test synchronous connection to IB Gateway"""

from ib_async import IB, Stock

print("=" * 70)
print("TESTING SYNCHRONOUS CONNECTION")
print("=" * 70)

ib = IB()

try:
    print("\nConnecting to IB Gateway...")
    print("Using: ib.connect('127.0.0.1', 4002, clientId=10)")
    print()

    # Use connect() NOT connectAsync()
    ib.connect('127.0.0.1', 4002, clientId=10)

    print("✓ Connected to IB Gateway!")
    print(f"  Connected: {ib.isConnected()}")

    # Test contract
    print("\nTesting contract qualification...")
    contract = Stock('SPY', 'SMART', 'USD')
    ib.qualifyContracts(contract)

    print(f"✓ Qualified: {contract.symbol}")

    print("\n" + "=" * 70)
    print("SUCCESS: IB Gateway connection works!")
    print("=" * 70)

    print("\nKeeping connection alive...")
    print("Press Ctrl+C to disconnect")

    import time
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        print("\nDisconnecting...")
        ib.disconnect()
        print("✓ Disconnected")

except Exception as e:
    print(f"\n✗ Error: {e}")
    import traceback
    traceback.print_exc()
    exit(1)
