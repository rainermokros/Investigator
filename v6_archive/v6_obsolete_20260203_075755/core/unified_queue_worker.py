"""
Unified Queue Worker - Single IB Gateway Processor

Processes ALL IB requests from the unified queue:
- Option chains
- Futures snapshots
- Market bars
- Position updates

This is THE ONLY component that connects to IB Gateway in V6!
All other components queue requests here.

Usage:
    from v6.core.unified_queue_worker import UnifiedQueueWorker

    worker = UnifiedQueueWorker(
        ib_host='127.0.0.1',
        ib_port=4002,
        client_id=999
    )

    # Start processing queue
    await worker.start()
"""

import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from pathlib import Path

from ib_async import IB, Contract
from loguru import logger

from v6.data.ib_request_queue import IBRequestQueue, IBRequest, RequestType, QueueStatus
from v6.utils.ib_connection import IBConnectionManager
from v6.data.option_snapshots import OptionSnapshotsTable
from v6.data.futures_persistence import FuturesSnapshotsTable, FuturesSnapshot
from v6.data.market_bars import MarketBarsTable, MarketBar
from v6.core.models import OptionContract


class UnifiedQueueWorker:
    """
    Unified queue worker - processes ALL IB requests.

    **Responsibilities:**
    - Pull requests from ib_request_queue (Delta Lake)
    - Process requests by priority
    - Connect to IB Gateway (single connection)
    - Save results to appropriate tables
    - Mark requests as SUCCESS/FAILED

    **Architecture:**
        Queue → Worker → IB Gateway → Result Tables

    **Benefits:**
    - ONE IB connection point
    - Batch processing (conserve streaming slots)
    - Easy monitoring (all requests visible in queue)
    - Simple error handling (queue retries)
    """

    def __init__(
        self,
        ib_host: str = "127.0.0.1",
        ib_port: int = 4002,
        client_id: int = 999,
        batch_size: int = 50,
        poll_interval: int = 10,
    ):
        """
        Initialize unified queue worker.

        Args:
            ib_host: IB Gateway host
            ib_port: IB Gateway port
            client_id: IB client ID
            batch_size: Max requests per batch (default: 50)
            poll_interval: Seconds between queue polls (default: 10)
        """
        self.ib_conn = IBConnectionManager(
            host=ib_host,
            port=ib_port,
            client_id=client_id
        )
        self.queue = IBRequestQueue()
        self.batch_size = batch_size
        self.poll_interval = poll_interval
        self.running = False

        # Storage tables
        self.option_snapshots_table = OptionSnapshotsTable()
        self.futures_snapshots_table = FuturesSnapshotsTable()
        self.market_bars_table = MarketBarsTable()

        logger.info(
            f"✓ UnifiedQueueWorker initialized: "
            f"batch_size={batch_size}, poll_interval={poll_interval}s"
        )

    async def start(self):
        """Start queue processing loop."""
        if self.running:
            logger.warning("UnifiedQueueWorker already running")
            return

        self.running = True
        logger.info("=" * 70)
        logger.info("UNIFIED QUEUE WORKER STARTING")
        logger.info("=" * 70)
        logger.info("Processing ALL IB requests from single queue...")

        try:
            # Connect to IB Gateway
            logger.info(f"\nConnecting to IB Gateway at {self.ib_conn.host}:{self.ib_conn.port}...")
            await self.ib_conn.connect()
            logger.info("✓ Connected to IB Gateway")

            # Main processing loop
            while self.running:
                try:
                    # Get batch from queue
                    requests = await self.queue.get_batch(limit=self.batch_size)

                    if not requests:
                        # No requests, wait
                        logger.debug("No requests in queue, waiting...")
                        await asyncio.sleep(self.poll_interval)
                        continue

                    logger.info(f"\nProcessing {len(requests)} requests from queue...")

                    # Process batch
                    success_count = 0
                    failed_count = 0

                    for req in requests:
                        try:
                            logger.info(f"  [{req.request_type}] {req.symbol} (id: {req.request_id[:8]})")

                            # Process by request type
                            if req.request_type == RequestType.OPTION_CHAIN.value:
                                await self._process_option_chain(req)
                                success_count += 1

                            elif req.request_type == RequestType.FUTURES_SNAPSHOT.value:
                                await self._process_futures_snapshot(req)
                                success_count += 1

                            elif req.request_type == RequestType.MARKET_BARS.value:
                                await self._process_market_bars(req)
                                success_count += 1

                            elif req.request_type == RequestType.POSITION_UPDATE.value:
                                await self._process_position_update(req)
                                success_count += 1

                            else:
                                raise ValueError(f"Unknown request type: {req.request_type}")

                            # Mark success
                            await self.queue.mark_success(req.request_id)

                        except Exception as e:
                            logger.error(f"  ✗ Failed: {e}")
                            await self.queue.mark_failed(req.request_id, str(e))
                            failed_count += 1

                    logger.info(f"  ✓ Batch complete: {success_count} success, {failed_count} failed")

                except Exception as e:
                    logger.error(f"Error in processing loop: {e}")
                    await asyncio.sleep(self.poll_interval)

        except Exception as e:
            logger.error(f"Fatal error in UnifiedQueueWorker: {e}")
            raise
        finally:
            await self.stop()

    async def stop(self):
        """Stop queue processing loop."""
        self.running = False
        try:
            await self.ib_conn.disconnect()
            logger.info("✓ Disconnected from IB Gateway")
        except:
            pass
        logger.info("UnifiedQueueWorker stopped")

    async def _process_option_chain(self, req: IBRequest) -> None:
        """Process option chain request."""
        logger.debug(f"Fetching option chain for {req.symbol}...")

        # Import here to avoid circular dependency
        from v6.core.market_data_fetcher import OptionDataFetcher

        # Create fetcher
        fetcher = OptionDataFetcher(
            ib_conn=self.ib_conn,
            option_snapshots_table=self.option_snapshots_table,
            symbols=[req.symbol]
        )

        # Fetch option chain
        contracts = await fetcher.fetch_option_chain(req.symbol)

        # Save to Delta Lake
        if contracts:
            written = self.option_snapshots_table.write_snapshots(contracts)
            logger.info(f"    ✓ Saved {written} option contracts")
        else:
            raise ValueError("No option contracts fetched")

    async def _process_futures_snapshot(self, req: IBRequest) -> None:
        """Process futures snapshot request."""
        logger.debug(f"Fetching futures snapshot for {req.symbol}...")

        # Get contract
        if req.symbol == "ES":
            exchange = "CME"
            currency = "USD"
        elif req.symbol == "NQ":
            exchange = "CME"
            currency = "USD"
        elif req.symbol == "RTY":
            exchange = "CME"
            currency = "USD"
        else:
            raise ValueError(f"Unknown futures symbol: {req.symbol}")

        # Create contract (use front month)
        contract = Contract(
            secType='FUT',
            symbol=req.symbol,
            exchange=exchange,
            currency=currency
        )

        # Qualify to get specific contract
        qualified = await self.ib_conn.ib.qualifyContractsAsync(contract)

        if not qualified:
            raise ValueError(f"Could not qualify {req.symbol} futures contract")

        contract = qualified[0]

        # Request market data
        ticker = await self.ib_conn.ib.reqTickersAsync(contract, 3)  # 3 = bid+ask+last

        if not ticker or not ticker[0]:
            raise ValueError("No ticker data received")

        t = ticker[0]

        # Create snapshot
        snapshot = FuturesSnapshot(
            symbol=req.symbol,
            timestamp=datetime.now(),
            bid=t.bid if t.bid else 0.0,
            ask=t.ask if t.ask else 0.0,
            last=t.last if t.last else 0.0,
            volume=t.volume if t.volume else 0,
            open_interest=t.openInterest if t.openInterest else None,
            implied_vol=t.modelGreeks.impliedVol if t.modelGreeks else None,
            change_1h=None,  # TODO: Calculate from history
            change_4h=None,
            change_overnight=None,
            change_daily=None
        )

        # Save to Delta Lake
        # Note: FuturesSnapshotsTable expects list of tuples/dicts, need to adapt
        import deltalake as dl
        import polars as pl

        df = pl.DataFrame({
            'symbol': [snapshot.symbol],
            'timestamp': [snapshot.timestamp],
            'bid': [snapshot.bid],
            'ask': [snapshot.ask],
            'last': [snapshot.last],
            'volume': [snapshot.volume],
            'open_interest': [snapshot.open_interest],
            'implied_vol': [snapshot.implied_vol],
            'change_1h': [snapshot.change_1h],
            'change_4h': [snapshot.change_4h],
            'change_overnight': [snapshot.change_overnight],
            'change_daily': [snapshot.change_daily],
            'date': [snapshot.timestamp.date()]
        })

        dl.write_deltalake(
            str(self.futures_snapshots_table.table_path),
            df,
            mode='append'
        )

        logger.info(f"    ✓ Saved {req.symbol} futures snapshot")

    async def _process_market_bars(self, req: IBRequest) -> None:
        """Process historical market bars request."""
        logger.debug(f"Fetching market bars for {req.symbol}...")

        # For now, use Yahoo Finance (free, no IB needed)
        # IB historical data is complex (needs specific bars)
        import yfinance as yf

        symbol_map = {
            "SPY": "SPY",
            "QQQ": "QQQ",
            "IWM": "IWM"
        }

        yahoo_symbol = symbol_map.get(req.symbol, req.symbol)

        # Get parameters
        days = req.parameters.get('days', 5)
        interval = req.parameters.get('interval', '1d')

        # Fetch from Yahoo Finance
        ticker = yf.Ticker(yahoo_symbol)
        hist = ticker.history(period=f"{days}d", interval=interval)

        if len(hist) == 0:
            raise ValueError(f"No historical data for {req.symbol}")

        # Convert to MarketBar objects
        bars = []
        for ts, row in hist.iterrows():
            bar = MarketBar(
                symbol=req.symbol,
                timestamp=ts,
                open=row['Open'],
                high=row['High'],
                low=row['Low'],
                close=row['Close'],
                volume=int(row['Volume']),
                interval=interval
            )
            bars.append(bar)

        # Save to Delta Lake
        written = self.market_bars_table.write_bars(bars)
        logger.info(f"    ✓ Saved {written} market bars for {req.symbol}")

    async def _process_position_update(self, req: IBRequest) -> None:
        """Process position update request."""
        logger.debug(f"Updating position data for {req.symbol}...")

        # TODO: Implement position update logic
        # This would fetch current position data and save to positions table

        logger.info(f"    ✓ Position update for {req.symbol} (not yet implemented)")

    async def get_stats(self) -> dict:
        """Get worker statistics."""
        return {
            "running": self.running,
            "ib_connected": self.ib_conn.is_connected,
            "queue_stats": await self.queue.get_queue_stats()
        }


# Convenience function for testing
async def main():
    """Test unified queue worker."""
    worker = UnifiedQueueWorker()

    try:
        # Add some test requests
        logger.info("Adding test requests to queue...")

        await worker.queue.insert(
            request_type=RequestType.OPTION_CHAIN.value,
            symbol="SPY",
            priority=2,
            parameters={"dte": 45},
            result_table="option_snapshots"
        )

        await worker.queue.insert(
            request_type=RequestType.FUTURES_SNAPSHOT.value,
            symbol="ES",
            priority=2,
            parameters={},
            result_table="futures_snapshots"
        )

        # Start processing
        await worker.start()

    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    finally:
        await worker.stop()


if __name__ == "__main__":
    asyncio.run(main())
