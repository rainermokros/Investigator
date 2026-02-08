#!/usr/bin/env python3
"""
Simplest possible connection test - no timeout
"""

from ib_async import *
import time

print("=" * 70)
print("SIMPLEST CONNECTION TEST - NO TIMEOUT")
print("=" * 70)

# Start event loop
print("\n[1] Starting event loop...")
util.startLoop()
print("✓ Done")

# Connect - let's try with NO timeout restrictions
print("\n[2] Connecting to IB Gateway...")
print("    Host: 127.0.0.1")
print("    Port: 4002")
print("    Client ID: 999 (adhoc)")
print("    Waiting for connection (no timeout)...")

ib = IB()

# Try with different timeout settings
try:
    # Increase request timeout
    ib.RequestTimeout = 120  # 120 seconds instead of default

    ib.connect("127.0.0.1", 4002, clientId=999)

    print("\n✓ SUCCESS! Connected!")
    print(f"  Connected: {ib.isConnected()}")

    # Test simple request
    print("\n[3] Testing stock contract...")
    stock = Stock('SPY', 'SMART', 'USD')
    ib.qualifyContracts(stock)
    print(f"✓ Qualified: {stock.symbol} (conId: {stock.conId})")

    print("\n" + "=" * 70)
    print("CONNECTION WORKING!")
    print("=" * 70)

    print("\nKeeping connection alive for 10 seconds...")
    time.sleep(10)

    print("\nDisconnecting...")
    ib.disconnect()
    print("✓ Done")

except Exception as e:
    print(f"\n✗ Error: {e}")
    import traceback
    traceback.print_exc()
