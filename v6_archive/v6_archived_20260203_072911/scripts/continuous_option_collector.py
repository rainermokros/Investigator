#!/usr/bin/env python3
"""
Continuous Option Data Collector Service

Runs during market hours, staying connected to IB Gateway continuously.
Collects option chain data every 5 minutes without disconnecting.

This service:
1. Starts at market open (scheduler launch)
2. Connects to IB Gateway once
3. Collects option data every 5 minutes
4. Stops at market close (scheduler stops service)

Usage:
    # Start manually (for testing)
    python scripts/continuous_option_collector.py

    # Start via scheduler (recommended)
    Scheduler will launch at market open and stop at market close
"""

import asyncio
import signal
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from v6.config.paper_config import PaperTradingConfig
from v6.core.market_data_fetcher import OptionDataFetcher
from v6.data.option_snapshots import OptionSnapshotsTable
from v6.utils.ib_connection import IBConnectionManager


class ContinuousOptionCollector:
    """Continuous option data collection service."""

    def __init__(
        self,
        ib_conn: IBConnectionManager,
        option_snapshots_table: OptionSnapshotsTable,
        symbols: list,
        collection_interval: int = 300,  # 5 minutes
    ):
        self.ib_conn = ib_conn
        self.option_snapshots_table = option_snapshots_table
        self.symbols = symbols
        self.collection_interval = collection_interval
        self.running = False
        self._collection_task = None

        # Create option data fetcher
        self.option_fetcher = OptionDataFetcher(
            ib_conn=ib_conn,
            option_snapshots_table=option_snapshots_table,
            symbols=symbols,
        )

        logger.info(
            f"✓ ContinuousCollector initialized: "
            f"symbols={self.symbols}, "
            f"interval={self.collection_interval}s"
        )

    async def start(self):
        """Start continuous collection."""
        if self.running:
            logger.warning("ContinuousCollector already running")
            return

        self.running = True
        self._collection_task = asyncio.create_task(self._collection_loop())
        logger.info("✓ Continuous collector started")

    async def stop(self):
        """Stop continuous collection."""
        if not self.running:
            logger.warning("ContinuousCollector not running")
            return

        logger.info("Stopping continuous collector...")
        self.running = False

        # Cancel collection task
        if self._collection_task and not self._collection_task.done():
            self._collection_task.cancel()
            try:
                await self._collection_task
            except asyncio.CancelledError:
                pass

        logger.info("✓ Continuous collector stopped")

    async def _collection_loop(self):
        """Continuous collection loop - keeps connection alive."""
        logger.info(f"Starting continuous collection (interval: {self.collection_interval}s)")

        while self.running:
            try:
                # Run collection cycle
                await self._collect_all_symbols()

                # Wait for next interval (but check running flag periodically)
                for _ in range(self.collection_interval):
                    if not self.running:
                        break
                    await asyncio.sleep(1)

            except asyncio.CancelledError:
                logger.info("Collection loop cancelled")
                break
            except Exception as e:
                logger.error(f"Error in collection loop: {e}", exc_info=True)
                # Wait before retrying (but keep checking running flag)
                for _ in range(60):
                    if not self.running:
                        break
                    await asyncio.sleep(1)

    async def _collect_all_symbols(self):
        """Collect option chains for all symbols."""
        logger.info(f"Starting collection cycle for {len(self.symbols)} symbols...")

        start_time = datetime.now()
        total_contracts = 0

        for symbol in self.symbols:
            try:
                # Fetch option chain and market data
                market_data = await self.option_fetcher.get_market_data(symbol)

                # Write to Delta Lake
                contracts = market_data.get("option_chain", [])
                if contracts:
                    written = self.option_fetcher.option_snapshots_table.write_snapshots(contracts)
                    total_contracts += written

                    logger.info(
                        f"✓ {symbol}: {written} contracts, "
                        f"IV Rank={market_data['iv_rank']:.1f}, "
                        f"VIX={market_data['vix']:.2f}, "
                        f"Trend={market_data['underlying_trend']}"
                    )
                else:
                    logger.warning(f"No contracts fetched for {symbol}")

            except Exception as e:
                logger.error(f"Error collecting data for {symbol}: {e}")
                continue

        elapsed = (datetime.now() - start_time).total_seconds()

        logger.info(
            f"✓ Collection cycle complete: "
            f"{total_contracts} contracts in {elapsed:.1f}s"
        )

    def get_stats(self) -> dict:
        """Get collector statistics."""
        return {
            "running": self.running,
            "symbols": self.symbols,
            "collection_interval": self.collection_interval,
        }


async def main():
    """Main entry point for continuous collector."""
    # Configure logging
    logger.remove()
    logger.add(
        lambda msg: print(msg, end=""),
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )
    logger.add(
        "logs/continuous_collector.log",
        rotation="10 MB",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}"
    )

    print("=" * 70)
    print("CONTINUOUS OPTION DATA COLLECTOR")
    print("=" * 70)

    # Load config
    try:
        config = PaperTradingConfig.load_from_file("config/paper_trading.yaml")
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        sys.exit(1)

    # Create IB connection
    ib_conn = IBConnectionManager(
        host=config.ib_host,
        port=config.ib_port,
        client_id=config.ib_client_id,
    )

    # Create option snapshots table
    option_snapshots_table = OptionSnapshotsTable(
        table_path=f"{config.data_dir}/option_snapshots",
    )

    # Create continuous collector
    collector = ContinuousOptionCollector(
        ib_conn=ib_conn,
        option_snapshots_table=option_snapshots_table,
        symbols=config.allowed_symbols,
        collection_interval=300,  # 5 minutes
    )

    # Setup signal handlers for graceful shutdown
    loop = asyncio.get_running_loop()

    def signal_handler():
        logger.info("Received shutdown signal")
        asyncio.create_task(shutdown())

    async def shutdown():
        await collector.stop()
        await ib_conn.disconnect()
        logger.info("Shutdown complete")
        sys.exit(0)

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, signal_handler)

    try:
        # Connect to IB
        logger.info(f"Connecting to IB Gateway at {config.ib_host}:{config.ib_port}...")
        await ib_conn.connect()
        logger.info("✓ Connected")

        # Start continuous collection
        await collector.start()

        logger.info("=" * 70)
        logger.info("CONTINUOUS COLLECTOR RUNNING")
        logger.info("Collecting option data every 5 minutes...")
        logger.info("Press Ctrl+C to stop")
        logger.info("=" * 70)

        # Run until stopped
        while collector.running:
            await asyncio.sleep(1)

    except Exception as e:
        logger.error(f"Collector error: {e}")
        import traceback
        logger.error(traceback.format_exc())
    finally:
        # Cleanup
        await collector.stop()
        await ib_conn.disconnect()
        logger.info("✓ Disconnected")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\n✓ Collector stopped by user")
        sys.exit(0)
