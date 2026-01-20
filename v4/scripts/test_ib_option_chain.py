#!/usr/bin/env python3
"""Test IB option chain fetch."""
import asyncio
import sys
sys.path.insert(0, '.')

from v4.config import Config
from v4.execution.ib_connection import IBConnection

async def test():
    config = Config()
    ib_conn = IBConnection(config)

    print("Connecting to IB...")
    connected = await ib_conn.connect()
    print(f"Connected: {connected}")

    if not connected:
        print("Failed to connect")
        return

    print("Getting option chain parameters for IWM...")

    try:
        # Use the async version to avoid event loop conflict
        sec_def_list = await ib_conn.ib.reqSecDefOptParamsAsync(
            'IWM',      # underlyingSymbol
            '',         # futFopExchange
            'STK',      # underlyingSecType
            0           # underlyingConId
        )

        print(f"Got {len(sec_def_list)} security definitions")

        if sec_def_list:
            sec_def = sec_def_list[0]
            print(f"Expirations: {len(sec_def.expirations)}")
            print(f"First 3 expirations: {sec_def.expirations[:3]}")
            print(f"Strikes: {len(sec_def.strikes)}")
            print(f"First 5 strikes: {sec_def.strikes[:5]}")

    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await ib_conn.disconnect()
        print("Disconnected")

if __name__ == '__main__':
    asyncio.run(test())
