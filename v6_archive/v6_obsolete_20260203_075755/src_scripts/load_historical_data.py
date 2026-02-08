"""
Load Historical Market Data for SPY, QQQ, IWM from IB Gateway

Fetches historical OHLCV bars and saves them permanently to Delta Lake.
This is the underlying price data needed for backtesting and analysis.

Usage:
    # Load daily bars (last 252 trading days = 1 year)
    python -m src.v6.scripts.load_historical_data --interval 1d --days 252

    # Load hourly bars (last 30 days)
    python -m src.v6.scripts.load_historical_data --interval 1h --days 30
"""

import argparse
import asyncio
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl
from loguru import logger

from v6.data.market_bars import MarketBarsTable, MarketBar


async def load_from_ib_async(
    symbols: list[str],
    interval: str = "1d",
    days: int = 252,
    ib_host: str = "127.0.0.1",
    ib_port: int = 4002,
) -> int:
    """
    Load historical data from IB Gateway (async version).

    Args:
        symbols: List of symbols (SPY, QQQ, IWM)
        interval: Bar interval
        days: Number of days
        ib_host: IB gateway host
        ib_port: IB gateway port

    Returns:
        int: Number of bars loaded
    """
    try:
        from ib_async import IB, Contract
        from v6.utils.ib_connection import IBConnectionManager
    except ImportError:
        logger.error("ib_async not available - install with: pip install ib-async")
        return 0

    logger.info("=" * 70)
    logger.info("LOADING HISTORICAL DATA FROM IB GATEWAY")
    logger.info("=" * 70)
    logger.info(f"IB Gateway: {ib_host}:{ib_port}")

    bars_table = MarketBarsTable()
    total_loaded = 0

    # Create IB connection
    ib_conn = IBConnectionManager(
        host=ib_host,
        port=ib_port,
        client_id=999,  # Unique ID for data loading
    )

    try:
        # Connect to IB Gateway
        await ib_conn.connect()
        logger.info(f"✓ Connected to IB Gateway")

        for symbol in symbols:
            logger.info(f"\nLoading {symbol} from IB Gateway...")

            try:
                # Create stock contract
                contract = Contract(
                    secType="STK",
                    symbol=symbol,
                    exchange="SMART",
                    currency="USD"
                )

                # Map interval to IB format
                ib_interval = {
                    "1m": "1 min",
                    "5m": "5 mins",
                    "15m": "15 mins",
                    "1h": "1 hour",
                    "1d": "1 day",
                }.get(interval, "1 day")

                # Duration string
                duration_str = f"{days} D"

                logger.info(f"  Requesting {days} days of {interval} bars...")

                # Fetch TRADES data (price/volume)
                bars = await ib_conn.ib.reqHistoricalDataAsync(
                    contract,
                    endDateTime=datetime.now(),
                    durationStr=duration_str,
                    barSizeSetting=ib_interval,
                    whatToShow="TRADES",
                    useRTH=True,
                    formatDate=1
                )

                # Fetch OPTION_IMPLIED_VOLATILITY data
                iv_bars = await ib_conn.ib.reqHistoricalDataAsync(
                    contract,
                    endDateTime=datetime.now(),
                    durationStr=duration_str,
                    barSizeSetting=ib_interval,
                    whatToShow="OPTION_IMPLIED_VOLATILITY",
                    useRTH=True,
                    formatDate=1
                )

                # Fetch HISTORICAL_VOLATILITY data
                hv_bars = await ib_conn.ib.reqHistoricalDataAsync(
                    contract,
                    endDateTime=datetime.now(),
                    durationStr=duration_str,
                    barSizeSetting=ib_interval,
                    whatToShow="HISTORICAL_VOLATILITY",
                    useRTH=True,
                    formatDate=1
                )

                if not bars or len(bars) == 0:
                    logger.warning(f"  No data returned for {symbol}")
                    continue

                logger.info(f"  Downloaded {len(bars)} price bars, {len(iv_bars)} IV bars, {len(hv_bars)} HV bars")

                # Create lookup dictionaries for IV and HV (use date string as key)
                iv_lookup = {}
                for bar in iv_bars:
                    # Normalize to date string for matching
                    date_key = bar.date.strftime('%Y-%m-%d') if hasattr(bar.date, 'strftime') else str(bar.date)
                    iv_lookup[date_key] = bar

                hv_lookup = {}
                for bar in hv_bars:
                    date_key = bar.date.strftime('%Y-%m-%d') if hasattr(bar.date, 'strftime') else str(bar.date)
                    hv_lookup[date_key] = bar

                # Convert to MarketBar objects with IV and HV
                market_bars = []
                for bar in bars:
                    # Normalize timestamp to naive datetime
                    ts = bar.date

                    # Handle different date types from IB
                    if isinstance(ts, datetime):
                        if hasattr(ts, 'tzinfo') and ts.tzinfo is not None:
                            ts = ts.replace(tzinfo=None)
                    else:
                        # If it's a date object, convert to datetime
                        from datetime import date
                        if isinstance(ts, date):
                            ts = datetime.combine(ts, datetime.min.time())

                    # Get IV and HV for this timestamp (using date string as key)
                    date_key = ts.strftime('%Y-%m-%d')
                    iv_bar = iv_lookup.get(date_key)
                    hv_bar = hv_lookup.get(date_key)

                    market_bar = MarketBar(
                        symbol=symbol,
                        timestamp=ts,
                        open=float(bar.open),
                        high=float(bar.high),
                        low=float(bar.low),
                        close=float(bar.close),
                        volume=int(bar.volume) if bar.volume > 0 else 0,
                        interval=interval,
                        iv=float(iv_bar.close) if iv_bar and hasattr(iv_bar, 'close') and iv_bar.close else 0.0,
                        hv=float(hv_bar.close) if hv_bar and hasattr(hv_bar, 'close') and hv_bar.close else 0.0,
                    )
                    market_bars.append(market_bar)

                # Write to Delta Lake
                written = bars_table.write_bars(market_bars)
                total_loaded += written

                logger.info(f"  ✓ Wrote {written} bars to Delta Lake")

                # Show latest data
                if len(market_bars) > 0:
                    latest = market_bars[-1]
                    logger.info(f"  Latest: {latest.timestamp} - Close: ${latest.close:.2f}")

            except Exception as e:
                logger.error(f"  ✗ Failed to load {symbol}: {e}")
                continue

    except Exception as e:
        logger.error(f"✗ Failed to connect to IB Gateway: {e}")
        await ib_conn.disconnect()
        return 0
    finally:
        # Disconnect
        try:
            await ib_conn.disconnect()
            logger.info("✓ Disconnected from IB Gateway")
        except Exception as e:
            logger.debug(f"Note: {e}")

    logger.info("\n" + "=" * 70)
    logger.info(f"✓ LOADED {total_loaded} TOTAL BARS FROM IB GATEWAY")
    logger.info("=" * 70)

    return total_loaded


def load_from_ib(
    symbols: list[str],
    interval: str = "1d",
    days: int = 252,
    ib_host: str = "127.0.0.1",
    ib_port: int = 4002,
) -> int:
    """
    Load historical data from IB Gateway (sync wrapper).

    Args:
        symbols: List of symbols (SPY, QQQ, IWM)
        interval: Bar interval
        days: Number of days
        ib_host: IB gateway host (default: 127.0.0.1)
        ib_port: IB gateway port (default: 4002)

    Returns:
        int: Number of bars loaded
    """
    import asyncio

    # Run async function - handle existing event loop
    try:
        # Check if there's already a running event loop
        loop = asyncio.get_running_loop()
        # If we get here, there's a running loop - need to use a different approach
        logger.warning("Event loop already running - creating new thread for IB connection")
        import concurrent.futures
        import threading

        # Create a new event loop in a thread
        result = [0]
        exception = [None]

        def run_in_thread():
            try:
                new_loop = asyncio.new_event_loop()
                asyncio.set_event_loop(new_loop)
                try:
                    result[0] = new_loop.run_until_complete(
                        load_from_ib_async(
                            symbols=symbols,
                            interval=interval,
                            days=days,
                            ib_host=ib_host,
                            ib_port=ib_port,
                        )
                    )
                finally:
                    new_loop.close()
            except Exception as e:
                exception[0] = e

        thread = threading.Thread(target=run_in_thread)
        thread.start()
        thread.join(timeout=120)  # 2 minute timeout

        if exception[0]:
            raise exception[0]

        return result[0]

    except RuntimeError:
        # No running loop, safe to create/use one
        try:
            loop = asyncio.get_event_loop()
            if loop.is_closed():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        return loop.run_until_complete(
            load_from_ib_async(
                symbols=symbols,
                interval=interval,
                days=days,
                ib_host=ib_host,
                ib_port=ib_port,
            )
        )


def verify_loaded_data(symbols: list[str]):
    """Verify and display loaded data."""
    logger.info("\n" + "=" * 70)
    logger.info("VERIFYING LOADED DATA")
    logger.info("=" * 70)

    bars_table = MarketBarsTable()
    summary = bars_table.get_bars_summary()

    logger.info(f"\nTotal bars in table: {summary['total_rows']:,}")
    logger.info(f"Symbols: {summary['symbols']}")
    logger.info(f"Intervals: {summary['intervals']}")

    if summary['total_rows'] > 0:
        logger.info(f"Date range: {summary['date_range']['start']} to {summary['date_range']['end']}")
        logger.info(f"Latest timestamp: {summary['latest_timestamp']}")

        # Show per-symbol stats
        logger.info("\nPer-symbol details:")
        for symbol in symbols:
            latest_bars = bars_table.read_latest_bars(symbol, interval="1d", limit=5)

            if len(latest_bars) > 0:
                logger.info(f"\n{symbol}:")
                logger.info(f"  Total bars: {len(latest_bars)}")

                # Show latest 5 bars
                logger.info(f"  Latest bars:")
                for bar in latest_bars.rows(named=True):
                    logger.info(
                        f"    {bar['timestamp'].date()} | "
                        f"O: ${bar['open']:.2f} | "
                        f"H: ${bar['high']:.2f} | "
                        f"L: ${bar['low']:.2f} | "
                        f"C: ${bar['close']:.2f} | "
                        f"V: {bar['volume']:,}"
                    )
            else:
                logger.info(f"\n{symbol}: No data")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Load historical market data (SPY, QQQ, IWM) from IB Gateway"
    )
    parser.add_argument(
        "--symbols",
        nargs="+",
        default=["SPY", "QQQ", "IWM"],
        help="Symbols to load (default: SPY QQQ IWM)"
    )
    parser.add_argument(
        "--interval",
        default="1d",
        choices=["1m", "5m", "15m", "1h", "1d"],
        help="Bar interval (default: 1d)"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=252,
        help="Number of days to load (default: 252 = 1 year)"
    )
    parser.add_argument(
        "--ib-host",
        default="127.0.0.1",
        help="IB gateway host (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--ib-port",
        type=int,
        default=4002,
        help="IB gateway port (default: 4002)"
    )

    args = parser.parse_args()

    # Configure logging
    logger.remove()
    logger.add(
        lambda msg: print(msg, end=""),
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )
    logger.add(
        "logs/load_historical_data.log",
        rotation="10 MB",
        level="DEBUG"
    )

    logger.info(f"Loading historical market data from IB Gateway...")
    logger.info(f"Symbols: {args.symbols}")
    logger.info(f"Interval: {args.interval}")
    logger.info(f"Days: {args.days}")
    logger.info(f"IB Gateway: {args.ib_host}:{args.ib_port}")

    # Load data from IB Gateway
    loaded = load_from_ib(
        symbols=args.symbols,
        interval=args.interval,
        days=args.days,
        ib_host=args.ib_host,
        ib_port=args.ib_port
    )

    # Verify
    if loaded > 0:
        logger.info(f"\n✓ Successfully loaded {loaded} bars")
        verify_loaded_data(args.symbols)

        logger.info(f"\nNext steps:")
        logger.info(f"  1. Data is now in Delta Lake: data/lake/market_bars")
        logger.info(f"  2. Can be used for backtesting, ML training, analysis")
        logger.info(f"  3. Load more intervals: 1h, 5m, 1m for intraday data")
    else:
        logger.error(f"\n✗ No data loaded")


if __name__ == "__main__":
    main()
