#!/usr/bin/env python3
"""
Test IB Gateway connection on port 4002.

Verifies that:
1. IB Gateway is running on port 4002
2. Connection can be established
3. Market data type can be set

Run with: python test_ib_connection.py
"""

import asyncio
from src.ingestion.ib_connection import IBConnection


async def test_connection():
    """Test IB Gateway connection."""
    print("=" * 60)
    print("IB Gateway Connection Test (Port 4002)")
    print("=" * 60)
    print()

    print("Attempting to connect to IB Gateway...")
    print("  Host: 127.0.0.1")
    print("  Port: 4002")
    print()

    try:
        # Create connection manager
        conn = IBConnection(port=4002)

        # Attempt connection
        ib = await conn.connect_async()

        print("✓ Connection successful!")
        print()
        print(f"  Host: {conn.host}")
        print(f"  Port: {conn.port}")
        print(f"  Client ID: {conn.client_id}")
        print(f"  Connection state: Connected")
        print()

        # Set market data type for free delayed data
        ib.reqMarketDataType(4)  # 4 = delayed-frozen (free, no subscription needed)
        print("✓ Market data type set to 4 (delayed-frozen)")
        print()

        # Test contract resolution
        from src.ingestion.contract_resolver import get_contract

        test_symbol = "SPY"
        contract = get_contract(test_symbol)
        print(f"✓ Contract resolver test: {test_symbol}")
        print(f"  Symbol: {contract.symbol}")
        print(f"  Type: {contract.secType}")
        print(f"  Exchange: {contract.exchange}")
        print(f"  Currency: {contract.currency}")
        print()

        print("=" * 60)
        print("All connection tests passed!")
        print("=" * 60)
        print()
        print("Ready for data collection.")

        # Disconnect cleanly
        ib.disconnect()
        print("Disconnected from IB Gateway.")

    except ConnectionRefusedError as e:
        print("✗ Connection failed!")
        print()
        print("Error: Could not connect to IB Gateway on port 4002")
        print()
        print("Please verify:")
        print("  1. IB Gateway is running")
        print("  2. Port is set to 4002 in IB Gateway settings")
        print("  3. No firewall blocking localhost connections")
        print()
        print(f"Technical details: {e}")
        return False

    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        return False

    return True


if __name__ == "__main__":
    success = asyncio.run(test_connection())
    exit(0 if success else 1)
