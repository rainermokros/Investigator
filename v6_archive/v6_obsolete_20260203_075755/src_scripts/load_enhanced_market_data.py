"""
Enhanced Market Data Collector - IB API

Fetches COMPREHENSIVE market data from IB using whatToShow parameter.
Collects everything IB provides: IV, HV, bid/ask spreads, real-time quotes.

IB whatToShow values:
- 1: REALTIME (bid, ask, last, volume)
- 2: REALTIME + bid/ask/last + IV + HV
- 3: REALTIME + bid/ask/last + IV + HV + option volume
- 4: REALTIME + bid/ask/last + IV + HV + option volume + option open interest

This script fetches ALL available market data for SPY, QQQ, IWM.

Usage:
    python -m src.v6.scripts.load_enhanced_market_data
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List

from ib_async import IB, Contract, BarData
from loguru import logger

# IB whatToShow options
WHAT_TO_SHOW = {
    "realtime": 1,
    "realtime_with_vol": 2,
    "realtime_with_vol_and_oi": 3,
}


@dataclass
class EnhancedMarketData:
    """Comprehensive market data from IB."""
    symbol: str
    timestamp: datetime

    # Price data
    bid: float
    ask: float
    last: float
    close: float
    volume: int

    # Volatility data
    implied_vol: float
    historical_vol: float

    # Option data
    option_volume: int
    option_open_interest: int

    # Spreads
    bid_ask_spread: float
    bid_ask_spread_pct: float


class EnhancedMarketDataCollector:
    """
    Fetches comprehensive market data from IB API.

    Uses whatToShow parameter to get ALL available data:
    - Real-time bid/ask/last
    - Implied volatility (IV)
    - Historical volatility (HV)
    - Option volume and open interest
    """

    def __init__(self, ib_host: str = "127.0.0.1", ib_port: int = 7497):
        self.ib_host = ib_host
        self.ib_port = ib_port
        self.ib = IB()
        self.data_cache: Dict[str, EnhancedMarketData] = {}

    async def connect(self):
        """Connect to IB Gateway."""
        await self.ib.connectAsync(self.ib_host, self.ib_port, clientId=1)
        logger.info(f"✓ Connected to IB at {self.ib_host}:{self.ib_port}")

    async def disconnect(self):
        """Disconnect from IB."""
        await self.ib.disconnect()

    async def fetch_comprehensive_data(
        self,
        symbols: List[str] = ["SPY", "QQQ", "IWM"],
        what_to_show: int = 3,  # Get everything
    ) -> Dict[str, EnhancedMarketData]:
        """
        Fetch comprehensive market data for symbols.

        Args:
            symbols: List of symbols (SPY, QQQ, IWM)
            what_to_show: IB whatToShow parameter (1-4)
                - 1: Realtime (bid, ask, last, volume)
                - 2: Realtime + IV + HV
                - 3: Realtime + IV + HV + option volume
                - 4: Realtime + IV + HV + option volume + OI
        """
        logger.info("=" * 70)
        logger.info("FETCHING COMPREHENSIVE MARKET DATA FROM IB")
        logger.info(f"Symbols: {symbols}")
        logger.info(f"whatToShow: {what_to_show} (comprehensive)")
        logger.info("=" * 70)

        await self.connect()

        results = {}

        for symbol in symbols:
            try:
                logger.info(f"\nFetching {symbol}...")

                # Create contract
                if symbol == "SPY":
                    contract = Contract(
                        secType="STK",
                        symbol=symbol,
                        exchange="SMART",
                        currency="USD"
                    )
                elif symbol == "QQQ":
                    contract = Contract(
                        secType="STK",
                        symbol=symbol,
                        exchange="SMART",
                        currency="USD"
                    )
                elif symbol == "IWM":
                    contract = Contract(
                        secType="STK",
                        symbol=symbol,
                        exchange="SMART",
                        currency="USD"
                    )
                else:
                    logger.warning(f"Unknown symbol: {symbol}")
                    continue

                # Request real-time bars
                bars = await self.ib.reqRealTimeBarsAsync(
                    contract,
                    5,  # 5 second bars
                    whatToShow,
                    False
                )

                # Request market data snapshot
                ticker = await self.ib.reqTickersAsync(contract, 3)  # 3 = bid+ask+last

                # Wait for data
                await asyncio.sleep(2)

                # Get ticker data
                if symbol in self.ib.tickers:
                    tick = self.ib.tickers[symbol]

                    data = EnhancedMarketData(
                        symbol=symbol,
                        timestamp=datetime.now(),
                        bid=tick.bid if tick.bid else 0,
                        ask=tick.ask if tick.ask else 0,
                        last=tick.last if tick.last else 0,
                        close=tick.close if tick.close else 0,
                        volume=tick.volume if tick.volume else 0,
                        implied_vol=tick.impliedVolatility if tick.impliedVolatility else 0,
                        historical_vol=tick.historicalVolatility if tick.historicalVolatility else 0,
                        option_volume=tick.avOptionVolume if tick.avOptionVolume else 0,
                        option_open_interest=tick.avOpenInterest if tick.avOpenInterest else 0,
                        bid_ask_spread=(tick.ask - tick.bid) if (tick.ask and tick.bid) else 0,
                        bid_ask_spread_pct=((tick.ask - tick.bid) / tick.ask * 100) if tick.ask else 0,
                    )

                    results[symbol] = data

                    logger.info(f"  ✓ {symbol}:")
                    logger.info(f"    Last: ${data.last:.2f}")
                    logger.info(f"    Bid/Ask: ${data.bid:.2f} / ${data.ask:.2f}")
                    logger.info(f"    Spread: {data.bid_ask_spread_pct:.3f}%")
                    if data.implied_vol > 0:
                        logger.info(f"    IV: {data.implied_vol:.4f}")
                    if data.historical_vol > 0:
                        logger.info(f"    HV: {data.historical_vol:.4f}")
                    logger.info(f"    Volume: {data.volume:,}")

                else:
                    logger.warning(f"  ✗ No ticker data for {symbol}")

            except Exception as e:
                logger.error(f"  ✗ Error fetching {symbol}: {e}")

        await self.disconnect()

        # Summary
        logger.info("\n" + "=" * 70)
        logger.info(f"FETCHED {len(results)} SYMBOLS")
        logger.info("=" * 70)

        return results


def main():
    """Main entry point."""
    logger.info("Loading enhanced market data from IB...")

    collector = EnhancedMarketDataCollector()

    try:
        # Fetch with whatToShow=3 (most comprehensive)
        results = asyncio.run(collector.fetch_comprehensive_data(
            symbols=["SPY", "QQQ", "IWM"],
            what_to_show=3  # Get IV, HV, option volume
        ))

        if results:
            logger.info(f"\n✓ Successfully fetched {len(results)} symbols")

            for symbol, data in results.items():
                logger.info(f"\n{symbol}:")
                logger.info(f"  Last: ${data.last:.2f}")
                logger.info(f"  Spread: {data.bid_ask_spread_pct:.3f}%")
                if data.implied_vol > 0:
                    logger.info(f"  IV: {data.implied_vol:.4f}")
                if data.historical_vol > 0:
                    logger.info(f"  HV: {data.historical_vol:.4f}")
        else:
            logger.error("No data fetched")

    except Exception as e:
        logger.error(f"Failed: {e}")
        import traceback
        logger.error(traceback.format_exc())


if __name__ == "__main__":
    main()
