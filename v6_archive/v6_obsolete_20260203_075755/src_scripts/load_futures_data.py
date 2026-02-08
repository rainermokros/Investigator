"""
Initial Futures Data Loader

This script performs the initial load of futures data into Delta Lake.
Fetches current market data for ES, NQ, RTY futures and saves permanently.

Usage:
    # Load current futures data
    python -m src.v6.scripts.load_futures_data

    # Load with custom IB connection
    python -m src.v6.scripts.load_futures_data --port 7497
"""

import asyncio
import argparse
from datetime import datetime
from pathlib import Path

from loguru import logger

from v6.config.futures_config import FuturesConfig
from v6.core.futures_fetcher import FuturesFetcher
from v6.data.futures_persistence import FuturesSnapshotsTable, DeltaLakeFuturesWriter


async def load_futures_data(
    ib_host: str = "127.0.0.1",
    ib_port: int = 4002,  # Changed from 7497 to 4002 (IB Gateway)
    ib_client_id: int = 1,
    symbols: list = None,
) -> int:
    """
    Load current futures data into Delta Lake.

    Args:
        ib_host: IB gateway host
        ib_port: IB gateway port
        ib_client_id: IB client ID
        symbols: List of symbols to load (default: ES, NQ, RTY)

    Returns:
        int: Number of snapshots loaded
    """
    logger.info("=" * 70)
    logger.info("INITIAL FUTURES DATA LOAD")
    logger.info("=" * 70)

    # Initialize components
    config = FuturesConfig()
    if symbols is None:
        symbols = config.enabled_symbols

    logger.info(f"Symbols to load: {symbols}")

    # Create Delta Lake table
    snapshots_table = FuturesSnapshotsTable()
    logger.info(f"✓ Delta Lake table ready: {snapshots_table.table_path}")

    # Create futures fetcher
    fetcher = FuturesFetcher(
        config=config,
        ib_host=ib_host,
        ib_port=ib_port,
        ib_client_id=ib_client_id
    )

    # Create writer
    writer = DeltaLakeFuturesWriter(snapshots_table, batch_interval=1)

    try:
        # Connect to IB
        logger.info(f"\nConnecting to IB gateway at {ib_host}:{ib_port}...")
        await fetcher.connect()
        logger.info("✓ Connected")

        # Subscribe to futures
        logger.info(f"\nSubscribing to futures data...")
        await fetcher.subscribe_to_futures(symbols)
        logger.info(f"✓ Subscribed to {len(symbols)} symbols")

        # Wait for data to arrive
        logger.info("\nWaiting for market data (this may take 10-30 seconds)...")
        await asyncio.sleep(15)

        # Get snapshots
        logger.info("\nFetching current snapshots...")
        snapshots = await fetcher.get_current_snapshots()

        if not snapshots:
            logger.error("❌ No futures data received!")
            logger.error("Possible issues:")
            logger.error("  - IB Gateway not running")
            logger.error("  - Market closed (futures trade nearly 24/7)")
            logger.error("  - Network connection issues")
            return 0

        logger.info(f"✓ Received {len(snapshots)} snapshots")

        # Display snapshots
        logger.info("\n" + "=" * 70)
        logger.info("FUTURES SNAPSHOTS")
        logger.info("=" * 70)

        for snapshot in snapshots:
            logger.info(f"\n{snapshot.symbol}:")
            logger.info(f"  Last: ${snapshot.last:.2f}")
            logger.info(f"  Bid/Ask: ${snapshot.bid:.2f} / ${snapshot.ask:.2f}")
            logger.info(f"  Volume: {snapshot.volume:,}")
            if snapshot.change_1h is not None:
                logger.info(f"  1H Change: {snapshot.change_1h:+.2f}")
            if snapshot.change_4h is not None:
                logger.info(f"  4H Change: {snapshot.change_4h:+.2f}")
            if snapshot.change_daily is not None:
                logger.info(f"  Daily Change: {snapshot.change_daily:+.2f}")

        # Write to Delta Lake
        logger.info("\n" + "=" * 70)
        logger.info("WRITING TO DELTA LAKE")
        logger.info("=" * 70)

        written = await writer.write_snapshots(snapshots)
        logger.info(f"✓ Written {written} snapshots to Delta Lake")

        # Verify data
        logger.info("\n" + "=" * 70)
        logger.info("VERIFICATION")
        logger.info("=" * 70)

        import polars as pl
        dt = snapshots_table.get_table()
        df = pl.from_pandas(dt.to_pandas())

        logger.info(f"\nTotal snapshots in table: {len(df)}")
        logger.info(f"Symbols: {df.select(pl.col('symbol').unique()).to_series().to_list()}")

        if len(df) > 0:
            logger.info(f"Date range: {df.select(pl.col('timestamp').min()).item()} to {df.select(pl.col('timestamp').max()).item()}")

            # Show latest per symbol
            latest = df.sort('timestamp', descending=True).unique(subset=['symbol'], keep='first')
            logger.info("\nLatest snapshots:")
            for row in latest.rows(named=True):
                logger.info(f"  {row['symbol']}: ${row['last']:.2f} (Daily: {row['change_daily']:+.2f})")

        logger.info("\n" + "=" * 70)
        logger.info("✓ INITIAL LOAD COMPLETE")
        logger.info("=" * 70)

        return written

    except Exception as e:
        logger.error(f"\n❌ Load failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 0

    finally:
        # Cleanup
        logger.info("\nDisconnecting...")
        try:
            await fetcher.disconnect()
            logger.info("✓ Disconnected")
        except Exception as e:
            logger.warning(f"Disconnect error (non-critical): {e}")


async def main():
    """Main entry point."""
    # Configure logging
    logger.remove()
    logger.add(
        lambda msg: print(msg, end=""),
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )
    logger.add(
        "logs/load_futures_data.log",
        rotation="10 MB",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}"
    )

    # Parse arguments
    parser = argparse.ArgumentParser(description="Load futures data into Delta Lake")
    parser.add_argument("--host", default="127.0.0.1", help="IB gateway host")
    parser.add_argument("--port", type=int, default=7497, help="IB gateway port")
    parser.add_argument("--client-id", type=int, default=1, help="IB client ID")
    parser.add_argument("--symbols", nargs="+", default=["ES", "NQ", "RTY"],
                       help="Futures symbols to load")

    args = parser.parse_args()

    logger.info(f"Starting futures data load...")
    logger.info(f"IB Gateway: {args.host}:{args.port}")
    logger.info(f"Symbols: {args.symbols}")

    # Run load
    written = await load_futures_data(
        ib_host=args.host,
        ib_port=args.port,
        ib_client_id=args.client_id,
        symbols=args.symbols
    )

    if written > 0:
        logger.info(f"\n✓ Successfully loaded {written} futures snapshots")
        logger.info("\nNext steps:")
        logger.info("  1. Set up continuous collection: add to scheduler")
        logger.info("  2. Integrate with entry decisions")
        logger.info("  3. Monitor futures dashboard")
    else:
        logger.error("\n✗ No data loaded - check logs for details")


if __name__ == "__main__":
    asyncio.run(main())
