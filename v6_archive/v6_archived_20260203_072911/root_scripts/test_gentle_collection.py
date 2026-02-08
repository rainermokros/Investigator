#!/usr/bin/env python3
"""
Gentle Data Collection Test - Unified Queue System

Uses ONE queue table connection.
Gives IB Gateway time between requests.
Does NOT overload.
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

from ib_async import IB, Stock
from src.v6.data.ib_request_queue import IBRequestQueue, RequestType, Priority
from src.v6.core.unified_queue_worker import UnifiedQueueWorker


async def test_ib_connection():
    """Test IB Gateway connection first."""

    logger.info("=" * 70)
    logger.info("STEP 1: Test IB Gateway Connection")
    logger.info("=" * 70)

    ib = IB()

    try:
        logger.info("Connecting to IB Gateway (client ID: 10)...")
        await ib.connectAsync('127.0.0.1', 4002, clientId=10, timeout=30)

        logger.info("✓ Connected to IB Gateway")

        # Test simple contract
        logger.info("\nTesting contract qualification...")
        contract = Stock('SPY', 'SMART', 'USD')
        qualified = await ib.qualifyContractsAsync(contract)

        logger.info(f"✓ Qualified: {qualified[0]}")

        ib.disconnect()
        logger.info("✓ Disconnected (testing complete)")

        return True

    except Exception as e:
        logger.error(f"✗ Connection failed: {e}")
        return False


async def collect_market_bars():
    """Collect market bars (Yahoo Finance - no IB needed)."""

    logger.info("\n" + "=" * 70)
    logger.info("STEP 2: Collect Market Bars (Yahoo Finance)")
    logger.info("=" * 70)

    queue = IBRequestQueue()
    await queue.initialize()

    # Queue market bars request
    logger.info("Queuing market_bars request: SPY...")
    request_id = await queue.insert(
        request_type=RequestType.MARKET_BARS.value,
        symbol="SPY",
        priority=Priority.BACKGROUND.value,
        parameters={"days": 5, "interval": "1d"},
        result_table="market_bars"
    )
    logger.info(f"✓ Queued: {request_id[:8]}")

    # Create worker
    worker = UnifiedQueueWorker(
        ib_host='127.0.0.1',
        ib_port=4002,
        client_id=10,
        batch_size=1,  # Process ONE at a time
        poll_interval=5
    )

    # Process
    try:
        logger.info("\nProcessing queue (Yahoo Finance - no IB connection)...")
        requests = await queue.get_batch(limit=1)

        if requests:
            req = requests[0]
            logger.info(f"  [{req.request_type}] {req.symbol}")

            await worker._process_market_bars(req)
            await queue.mark_success(req.request_id)

            logger.info("✓ Market bars collected")

        return True

    except Exception as e:
        logger.error(f"✗ Failed: {e}")
        await queue.mark_failed(request_id, str(e))
        return False


async def collect_option_chain():
    """Collect ONE option chain (gentle)."""

    logger.info("\n" + "=" * 70)
    logger.info("STEP 3: Collect Option Chain (IB Gateway)")
    logger.info("=" * 70)
    logger.info("Waiting 5 seconds before connecting...")

    await asyncio.sleep(5)  # Give IB Gateway a break

    queue = IBRequestQueue()
    await queue.initialize()

    # Queue ONE option chain request
    logger.info("Queuing option_chain request: SPY...")
    request_id = await queue.insert(
        request_type=RequestType.OPTION_CHAIN.value,
        symbol="SPY",
        priority=Priority.NORMAL.value,
        parameters={"dte": 45},
        result_table="option_snapshots"
    )
    logger.info(f"✓ Queued: {request_id[:8]}")

    # Create worker
    worker = UnifiedQueueWorker(
        ib_host='127.0.0.1',
        ib_port=4002,
        client_id=10,
        batch_size=1,  # Process ONE at a time
        poll_interval=10  # Longer wait between requests
    )

    # Process
    try:
        logger.info("\nProcessing queue (IB Gateway - gentle)...")
        logger.info("Connecting to IB Gateway...")

        # Connect first
        await worker.ib_conn.connect()
        logger.info("✓ Connected to IB Gateway")

        # Wait a bit
        await asyncio.sleep(2)

        # Get and process request
        requests = await queue.get_batch(limit=1)

        if requests:
            req = requests[0]
            logger.info(f"  [{req.request_type}] {req.symbol}")
            logger.info("  Fetching option chain...")

            await worker._process_option_chain(req)
            await queue.mark_success(req.request_id)

            logger.info("✓ Option chain collected")

        # Disconnect
        await worker.ib_conn.disconnect()
        logger.info("✓ Disconnected from IB Gateway")

        return True

    except Exception as e:
        logger.error(f"✗ Failed: {e}")
        await queue.mark_failed(request_id, str(e))
        try:
            await worker.ib_conn.disconnect()
        except:
            pass
        return False


async def verify_data():
    """Verify data is in tables."""

    logger.info("\n" + "=" * 70)
    logger.info("STEP 4: Verify Data in Tables")
    logger.info("=" * 70)

    tables = [
        ("Market Bars", "data/lake/market_bars"),
        ("Option Snapshots", "data/lake/option_snapshots"),
    ]

    all_ok = True
    for table_name, table_path in tables:
        path = Path(table_path)
        if path.exists():
            try:
                import deltalake as dl
                dt = dl.DeltaTable(str(path))
                df = dt.to_pandas()
                row_count = len(df)

                if row_count > 0:
                    logger.info(f"  {table_name}: {row_count} rows ✓")
                else:
                    logger.warning(f"  {table_name}: EMPTY ✗")
                    all_ok = False
            except Exception as e:
                logger.error(f"  {table_name}: ERROR: {e} ✗")
                all_ok = False
        else:
            logger.warning(f"  {table_name}: Table doesn't exist ✗")
            all_ok = False

    return all_ok


async def main():
    """Run gentle data collection test."""

    logger.info("=" * 70)
    logger.info("GENTLE DATA COLLECTION TEST")
    logger.info("Unified Queue System - ONE Connection")
    logger.info("=" * 70)
    logger.info(f"Started: {datetime.now()}\n")

    results = {}

    # Step 1: Test IB Gateway connection
    results['ib_connection'] = await test_ib_connection()

    if not results['ib_connection']:
        logger.error("\n✗ IB Gateway connection failed - cannot continue")
        return 1

    # Step 2: Collect market bars (Yahoo Finance)
    results['market_bars'] = await collect_market_bars()

    # Give IB Gateway a break
    logger.info("\nWaiting 10 seconds before next request...")
    await asyncio.sleep(10)

    # Step 3: Collect option chain (IB Gateway)
    results['option_chain'] = await collect_option_chain()

    # Step 4: Verify data
    results['data_verified'] = await verify_data()

    # Summary
    logger.info("\n" + "=" * 70)
    logger.info("SUMMARY")
    logger.info("=" * 70)
    logger.info(f"IB Gateway Connection: {'✓' if results['ib_connection'] else '✗'}")
    logger.info(f"Market Bars Collected: {'✓' if results['market_bars'] else '✗'}")
    logger.info(f"Option Chain Collected: {'✓' if results['option_chain'] else '✗'}")
    logger.info(f"Data Verified: {'✓' if results['data_verified'] else '✗'}")

    if all(results.values()):
        logger.info("\n✓ SUCCESS: All data collected!")
        logger.info("=" * 70)
        return 0
    else:
        logger.warning("\n✗ PARTIAL: Some collection failed")
        logger.info("=" * 70)
        return 1


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        logger.info("\nInterrupted by user")
        sys.exit(1)
