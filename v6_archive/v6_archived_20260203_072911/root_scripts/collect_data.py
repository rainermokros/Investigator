#!/usr/bin/env python3
"""
Simple Data Collection via Unified Queue

Collects data ONE request at a time.
Uses daemon client ID 10.
Does not overload IB Gateway.
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

from ib_async import IB, Stock
from src.v6.data.ib_request_queue import IBRequestQueue, RequestType, Priority
from src.v6.core.unified_queue_worker import UnifiedQueueWorker


async def collect_option_chain():
    """Collect ONE option chain from IB Gateway."""

    logger.info("=" * 70)
    logger.info("COLLECTING OPTION DATA (UNIFIED QUEUE)")
    logger.info("=" * 70)
    logger.info(f"Symbol: SPY")
    logger.info(f"Client ID: 10 (daemon)")
    logger.info(f"Started: {datetime.now()}\n")

    # Initialize queue
    queue = IBRequestQueue()
    await queue.initialize()
    logger.info("✓ Queue initialized\n")

    # Queue request
    logger.info("Queuing option_chain request...")
    request_id = await queue.insert(
        request_type=RequestType.OPTION_CHAIN.value,
        symbol="SPY",
        priority=Priority.NORMAL.value,
        parameters={"dte": 45},
        result_table="option_snapshots"
    )
    logger.info(f"✓ Queued: {request_id[:8]}\n")

    # Create worker
    worker = UnifiedQueueWorker(
        ib_host='127.0.0.1',
        ib_port=4002,
        client_id=10,
        batch_size=1,  # ONE at a time
        poll_interval=5
    )

    try:
        # Connect to IB Gateway
        logger.info("Connecting to IB Gateway...")
        await worker.ib_conn.connect()
        logger.info("✓ Connected\n")

        # Get request from queue
        logger.info("Fetching request from queue...")
        requests = await queue.get_batch(limit=1)

        if not requests:
            logger.warning("No requests in queue")
            return False

        req = requests[0]
        logger.info(f"  Request: [{req.request_type}] {req.symbol}")
        logger.info(f"  ID: {req.request_id}\n")

        # Process
        logger.info("Processing request (this may take 30-60 seconds)...")
        await worker._process_option_chain(req)
        logger.info("\n✓ Request processed successfully")

        # Mark success
        await queue.mark_success(req.request_id)
        logger.info("✓ Marked as SUCCESS\n")

        # Disconnect
        logger.info("Disconnecting from IB Gateway...")
        await worker.ib_conn.disconnect()
        logger.info("✓ Disconnected\n")

        return True

    except Exception as e:
        logger.error(f"\n✗ Failed: {e}")
        await queue.mark_failed(request_id, str(e))

        try:
            await worker.ib_conn.disconnect()
        except:
            pass

        return False


async def verify_data():
    """Verify data was saved to table."""

    logger.info("=" * 70)
    logger.info("VERIFYING DATA")
    logger.info("=" * 70)

    table_path = Path("data/lake/option_snapshots")

    if not table_path.exists():
        logger.error("✗ Table doesn't exist")
        return False

    try:
        import deltalake as dl
        dt = dl.DeltaTable(str(table_path))
        df = dt.to_pandas()

        row_count = len(df)
        logger.info(f"Table: option_snapshots")
        logger.info(f"Rows: {row_count}")

        if row_count == 0:
            logger.warning("✗ Table is EMPTY")
            return False

        logger.info("\n✓ DATA COLLECTED SUCCESSFULLY!\n")

        # Show sample
        logger.info("Sample data (latest 3 rows):")
        sample = df[['symbol', 'strike', 'right', 'expiry', 'bid', 'ask', 'last']].tail(3)
        logger.info(f"\n{sample.to_string()}")

        return True

    except Exception as e:
        logger.error(f"✗ Error: {e}")
        return False


async def main():
    """Run data collection."""

    try:
        # Collect option chain
        success = await collect_option_chain()

        if not success:
            logger.error("\n✗ Data collection FAILED")
            return 1

        # Verify data
        verified = await verify_data()

        # Summary
        logger.info("\n" + "=" * 70)
        logger.info("SUMMARY")
        logger.info("=" * 70)
        logger.info(f"Collection: {'✓ SUCCESS' if success else '✗ FAILED'}")
        logger.info(f"Verification: {'✓ VERIFIED' if verified else '✗ NOT VERIFIED'}")

        if success and verified:
            logger.info("\n✓ UNIFIED QUEUE SYSTEM WORKING!")
            logger.info("=" * 70)
            return 0
        else:
            logger.warning("\n✗ Issues detected")
            logger.info("=" * 70)
            return 1

    except Exception as e:
        logger.error(f"\n✗ Fatal error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 1


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        logger.info("\nInterrupted by user")
        sys.exit(1)
