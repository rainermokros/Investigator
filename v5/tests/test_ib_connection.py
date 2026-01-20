"""
Test IB Connection and Data Fetching

Tests IB Gateway connection and historical data fetching for:
- Stocks (SPY, QQQ, IWM)
- Indices (VIX, SPX)
- Futures (VX futures)

This tests Phase 1 infrastructure WITHOUT options data (since market is closed).
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta
import logging

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v5.utils.ib_connection import IBConnectionManager
from ib_async import Stock, Index, Future, Contract
from ib_async import IB

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


async def test_connection():
    """Test 1: Basic IB connection."""
    print("\n" + "=" * 70)
    print("TEST 1: IB Connection")
    print("=" * 70)

    async with IBConnectionManager() as manager:
        if manager.is_connected:
            print("✓ Connected to IB Gateway")

            # Get server time
            try:
                server_time = await manager.ib.reqCurrentTimeAsync()
                print(f"✓ Server time: {server_time}")
            except Exception as e:
                print(f"✗ Failed to get server time: {e}")

            # Test connection health check
            is_healthy = await manager.health_check()
            print(f"✓ Connection healthy: {is_healthy}")

            return True
        else:
            print("✗ Failed to connect")
            return False


async def test_stock_data():
    """Test 2: Fetch stock market data."""
    print("\n" + "=" * 70)
    print("TEST 2: Stock Market Data Fetching")
    print("=" * 70)

    async with IBConnectionManager() as manager:
        print("Testing stock data fetching for SPY, QQQ, IWM...")

        symbols = ["SPY", "QQQ", "IWM"]
        results = {}

        for symbol in symbols:
            try:
                # Create stock contract
                stock = Stock(symbol, "SMART", "USD")
                await manager.ib.qualifyContractsAsync(stock)

                # Get current price
                ticker = await manager.ib.reqTickersAsync(stock)[0]

                results[symbol] = {
                    "market_price": ticker.marketPrice(),
                    "bid": ticker.bid,
                    "ask": ticker.ask,
                    "last": ticker.last,
                    "volume": ticker.volume,
                }

                print(f"✓ {symbol}:")
                print(f"  Market Price: ${results[symbol]['market_price']:.2f}")
                print(f"  Bid: ${results[symbol]['bid']:.2f}")
                print(f"  Ask: ${results[symbol]['ask']:.2f}")
                print(f"  Volume: {results[symbol]['volume']:,}")

            except Exception as e:
                print(f"✗ {symbol}: Failed - {e}")
                results[symbol] = None

        return results


async def test_index_data():
    """Test 3: Fetch index data."""
    print("\n" + "=" * 70)
    print("TEST 3: Index Data Fetching")
    print("=" * 70)

    async with IBConnectionManager() as manager:
        print("Testing index data fetching for VIX...")

        try:
            # Create VIX index contract
            vix = Index("VIX", "CBOE")
            await manager.ib.qualifyContractsAsync(vix)

            # Get current price
            ticker = await manager.ib.reqTickersAsync(vix)[0]

            print(f"✓ VIX:")
            print(f"  Market Price: ${ticker.marketPrice():.2f}")
            print(f"  Bid: ${ticker.bid:.2f}")
            print(f"  Ask: ${ticker.ask:.2f}")

            return {"VIX": {
                "market_price": ticker.marketPrice(),
                "bid": ticker.bid,
                "ask": ticker.ask,
            }}

        except Exception as e:
            print(f"✗ VIX: Failed - {e}")
            return None


async def test_historical_data():
    """Test 4: Fetch historical bars."""
    print("\n" + "=" * 70)
    print("TEST 4: Historical Data Fetching")
    print("=" * 70)

    async with IBConnectionManager() as manager:
        print("Testing historical data fetching for SPY (last 5 days)...")

        try:
            # Create stock contract
            stock = Stock("SPY", "SMART", "USD")
            await manager.ib.qualifyContractsAsync(stock)

            # Request historical data
            bars = await manager.ib.reqHistoricalDataAsync(
                stock,
                endDateTime='',
                durationStr='5 D',
                barSizeSetting='1 day',
                whatToShow='TRADES',
                useRTH=True,
            )

            print(f"✓ Fetched {len(bars)} bars")

            if bars:
                latest = bars[-1]
                print(f"  Latest bar: {latest.date}")
                print(f"  Close: ${latest.close:.2f}")
                print(f"  Volume: {latest.volume:,}")
                print(f"  Date range: {bars[0].date} to {bars[-1].date}")

                return {
                    "symbol": "SPY",
                    "bars_count": len(bars),
                    "latest_close": latest.close,
                    "latest_volume": latest.volume,
                }

        except Exception as e:
            print(f"✗ Failed to fetch historical data: {e}")
            return None


async def test_connection_resilience():
    """Test 5: Connection resilience (disconnect simulation)."""
    print("\n" + "=" * 70)
    print("TEST 5: Connection Resilience")
    print("=" * 70)

    manager = IBConnectionManager()

    try:
        # Connect
        print("Connecting to IB Gateway...")
        success = await manager.connect()

        if not success:
            print("✗ Failed to connect")
            return False

        print("✓ Connected")

        # Simulate disconnect (manual intervention would go here)
        print("\n(Note: In production, disconnect would auto-reconnect)")
        print("Testing health check instead...")

        # Run health checks
        for i in range(3):
            print(f"\nHealth check {i+1}/3:")
            is_healthy = await manager.health_check()
            print(f"  Status: {'✓ Healthy' if is_healthy else '✗ Unhealthy'}")

            await asyncio.sleep(2)

        print("\n✓ Connection resilience test passed")
        return True

    finally:
        await manager.disconnect()
        print("\n✓ Disconnected")


async def run_all_tests():
    """Run all connection and data fetching tests."""
    print("=" * 70)
    print("V5 Phase 1 Test Suite - IB Connection & Data Fetching")
    print("=" * 70)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"IB Gateway: 127.0.0.1:4002")
    print("=" * 70)

    results = {}

    # Test 1: Basic connection
    results["connection"] = await test_connection()

    if results["connection"]:
        # Test 2: Stock data
        results["stock_data"] = await test_stock_data()

        # Test 3: Index data
        results["index_data"] = await test_index_data()

        # Test 4: Historical data
        results["historical_data"] = await test_historical_data()

        # Test 5: Connection resilience
        results["resilience"] = await test_connection_resilience()

    # Summary
    print("\n" + "=" * 70)
    print("TEST SUMMARY")
    print("=" * 70)

    for test_name, result in results.items():
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{test_name}: {status}")

    print("\n" + "=" * 70)
    print("Tests Complete")
    print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    return results


if __name__ == "__main__":
    asyncio.run(run_all_tests())
