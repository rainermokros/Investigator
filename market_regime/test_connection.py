"""
Test script for IBKR connection manager.

Tests connection to IB Gateway with retry logic.
Will fail gracefully if Gateway is not running.
"""

import asyncio
from src.ingestion.ib_connection import IBConnection


async def test_connection():
    """Test IB connection manager."""
    print("Testing IBKR connection manager...")

    try:
        conn = IBConnection()
        ib = await conn.connect_async()
        print("✓ Connection successful")
        conn.disconnect()
        return True

    except ConnectionRefusedError as e:
        print(f"✗ Connection refused (Gateway not running): {e}")
        print("  This is expected if IB Gateway is not started.")
        return False

    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        return False


if __name__ == "__main__":
    result = asyncio.run(test_connection())
    if result:
        print("\nAll tests passed!")
    else:
        print("\nConnection test failed - this is OK if Gateway is not running.")
