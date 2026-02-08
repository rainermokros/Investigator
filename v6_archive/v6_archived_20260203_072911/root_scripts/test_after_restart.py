#!/usr/bin/env python3
"""
Test IB Gateway connection after restart
"""

from ib_async import *
import sys

print("=" * 70)
print("TESTING IB GATEWAY CONNECTION (AFTER RESTART)")
print("=" * 70)

# Start event loop
print("\n[1] Starting event loop...")
util.startLoop()
print("✓ Event loop started")

# Connect
print("\n[2] Connecting to IB Gateway...")
print("    Host: 127.0.0.1")
print("    Port: 4002")
print("    Client ID: 10")

ib = IB()

try:
    ib.connect("127.0.0.1", 4002, clientId=10)

    print("\n✓ SUCCESS: Connected to IB Gateway!")
    print(f"    Connected: {ib.isConnected()}")
    print(f"    Client: {ib.client}")

    # Test simple request
    print("\n[3] Testing contract qualification...")
    contract = Stock('SPY', 'SMART', 'USD')
    ib.qualifyContracts(contract)

    print(f"✓ Qualified: {contract.symbol}")
    print(f"   ConId: {contract.conId}")

    print("\n" + "=" * 70)
    print("✓ IB GATEWAY CONNECTION WORKING!")
    print("=" * 70)
    print("\nConnection is ready. You can now collect data.")
    print("Press Ctrl+C to disconnect...")

    # Keep alive
    import time
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        print("\n\nDisconnecting...")
        ib.disconnect()
        print("✓ Disconnected")
        sys.exit(0)

except Exception as e:
    print(f"\n✗ CONNECTION FAILED: {e}")
    print("\nPossible issues:")
    print("  1. IB Gateway is not running")
    print("  2. API settings were not saved (click OK/Apply)")
    print("  3. IB Gateway was not restarted after saving settings")
    print("  4. Port 4002 is blocked")
    print("\nPlease check and try again.")
    sys.exit(1)
