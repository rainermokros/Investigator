#!/usr/bin/env python3
"""
ULTRA SIMPLE - Just like the notebook example
"""

from ib_async import *

# Start event loop
util.startLoop()

# Connect
ib = IB()
ib.connect("127.0.0.1", 4002, clientId=1)

print("Connected!")

# Test simple request
contract = Stock('SPY', 'SMART', 'USD')
ib.qualifyContracts(contract)

print(f"Qualified: {contract.symbol}")

# Simple option chain request
print("\nRequesting option chain...")
from ib_async import Option

# Request option chain for SPY
ib.reqSecDefOptParams(
    underlyingSymbol='SPY',
    futFopExchange='',
    underlyingSecType='STK',
    underlyingConId=756733
)

# Wait a bit
import time
time.sleep(5)

print("\nIf you see this, we're connected!")
print("Check if IB Gateway shows the connection.")

# Keep alive
try:
    while True:
        time.sleep(60)
except KeyboardInterrupt:
    ib.disconnect()
    print("Disconnected")
