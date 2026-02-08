#!/usr/bin/env python3
"""
Test Unified Queue System - Collect Real Data from IB Gateway

Uses daemon client ID (< 100) to connect to IB Gateway and collect data.
Verifies that data is actually saved to Delta Lake tables.
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

from src.v6.data.ib_request_queue import IBRequestQueue, RequestType, Priority
from src.v6.core.unified_queue_worker import UnifiedQueueWorker


async def main():
    """Test queue system with real IB Gateway connection."""

    logger.info("=" * 70)
    logger.info("UNIFIED QUEUE SYSTEM - REAL DATA COLLECTION TEST")
    logger.info("=" * 70)
    logger.info(f"Started: {datetime.now()}")

    # Initialize queue
    logger.info("\n[1] Initializing IB request queue...")
    queue = IBRequestQueue()
    await queue.initialize()
    logger.info("✓ Queue initialized")

    # Get initial stats
    stats = await queue.get_queue_stats()
    logger.info(f"  Pending: {stats['pending']}, Processing: {stats['processing']}, Success: {stats['success']}, Failed: {stats['failed']}")

    # Queue test requests
    logger.info("\n[2] Queuing test requests...")

    # 1. Market bars (background priority, can use Yahoo Finance)
    logger.info("  → Queuing market_bars request: SPY")
    await queue.insert(
        request_type=RequestType.MARKET_BARS.value,
        symbol="SPY",
        priority=Priority.BACKGROUND.value,
        parameters={"days": 5, "interval": "1d"},
        result_table="market_bars"
    )

    # 2. Option chain (normal priority)
    logger.info("  → Queuing option_chain request: SPY")
    await queue.insert(
        request_type=RequestType.OPTION_CHAIN.value,
        symbol="SPY",
        priority=Priority.NORMAL.value,
        parameters={"dte": 45},
        result_table="option_snapshots"
    )

    # 3. Futures snapshot (normal priority)
    logger.info("  → Queuing futures_snapshot request: ES")
    await queue.insert(
        request_type=RequestType.FUTURES_SNAPSHOT.value,
        symbol="ES",
        priority=Priority.NORMAL.value,
        parameters={},
        result_table="futures_snapshots"
    )

    logger.info("  → Queuing futures_snapshot request: NQ")
    await queue.insert(
        request_type=RequestType.FUTURES_SNAPSHOT.value,
        symbol="NQ",
        priority=Priority.NORMAL.value,
        parameters={},
        result_table="futures_snapshots"
    )

    logger.info("  → Queuing futures_snapshot request: RTY")
    await queue.insert(
        request_type=RequestType.FUTURES_SNAPSHOT.value,
        symbol="RTY",
        priority=Priority.NORMAL.value,
        parameters={},
        result_table="futures_snapshots"
    )

    # Check stats
    stats = await queue.get_queue_stats()
    logger.info(f"\n  Queued requests: {stats['pending']} pending")

    # Create worker with DAEMON client ID
    logger.info("\n[3] Creating UnifiedQueueWorker...")
    logger.info("  → Using daemon client ID: 10 (< 100, as required)")
    worker = UnifiedQueueWorker(
        ib_host='127.0.0.1',
        ib_port=4002,
        client_id=10,  # DAEMON ID (< 100)
        batch_size=10,
        poll_interval=5
    )
    logger.info("✓ Worker created")

    # Process queue
    logger.info("\n[4] Processing queue (collecting real data from IB Gateway)...")
    logger.info("=" * 70)

    try:
        # Process for 60 seconds or until queue empty
        start_time = datetime.now()
        max_duration = 60  # seconds

        while (datetime.now() - start_time).seconds < max_duration:
            # Get batch
            requests = await queue.get_batch(limit=10)

            if not requests:
                logger.info("✓ Queue empty, checking results...")
                break

            logger.info(f"\nProcessing {len(requests)} requests...")

            # Process each request
            for req in requests:
                try:
                    logger.info(f"  [{req.request_type}] {req.symbol}")

                    if req.request_type == RequestType.OPTION_CHAIN.value:
                        await worker._process_option_chain(req)
                        await queue.mark_success(req.request_id)
                        logger.info(f"    ✓ SUCCESS")

                    elif req.request_type == RequestType.FUTURES_SNAPSHOT.value:
                        await worker._process_futures_snapshot(req)
                        await queue.mark_success(req.request_id)
                        logger.info(f"    ✓ SUCCESS")

                    elif req.request_type == RequestType.MARKET_BARS.value:
                        await worker._process_market_bars(req)
                        await queue.mark_success(req.request_id)
                        logger.info(f"    ✓ SUCCESS")

                    else:
                        raise ValueError(f"Unknown request type: {req.request_type}")

                except Exception as e:
                    logger.error(f"    ✗ FAILED: {e}")
                    await queue.mark_failed(req.request_id, str(e))

            # Check stats
            stats = await queue.get_queue_stats()
            logger.info(f"\n  Queue stats: {stats['pending']} pending, {stats['success']} success, {stats['failed']} failed")

            # Wait a bit
            await asyncio.sleep(2)

    except Exception as e:
        logger.error(f"Fatal error: {e}")
        import traceback
        traceback.print_exc()
        return 1

    finally:
        # Disconnect
        try:
            await worker.ib_conn.disconnect()
            logger.info("\n✓ Disconnected from IB Gateway")
        except:
            pass

    # Final stats
    logger.info("\n" + "=" * 70)
    logger.info("FINAL QUEUE STATS")
    logger.info("=" * 70)
    stats = await queue.get_queue_stats()
    logger.info(f"Pending: {stats['pending']}")
    logger.info(f"Processing: {stats['processing']}")
    logger.info(f"Success: {stats['success']}")
    logger.info(f"Failed: {stats['failed']}")

    # Verify data in tables
    logger.info("\n" + "=" * 70)
    logger.info("VERIFYING DATA IN TABLES")
    logger.info("=" * 70)

    tables_to_check = [
        ("Market Bars", "data/lake/market_bars"),
        ("Option Snapshots", "data/lake/option_snapshots"),
        ("Futures Snapshots", "data/lake/futures_snapshots"),
    ]

    all_have_data = True
    for table_name, table_path in tables_to_check:
        path = Path(table_path)
        if path.exists():
            try:
                import deltalake as dl
                dt = dl.DeltaTable(str(path))
                df = dt.to_pandas()
                row_count = len(df)
                logger.info(f"  {table_name}: {row_count} rows")

                if row_count > 0:
                    logger.info(f"    ✓ HAS DATA")
                    logger.info(f"    Latest: {df.iloc[-1].to_dict()}")
                else:
                    logger.warning(f"    ✗ EMPTY")
                    all_have_data = False
            except Exception as e:
                logger.error(f"    ✗ ERROR: {e}")
                all_have_data = False
        else:
            logger.warning(f"  {table_name}: ✗ Table doesn't exist")
            all_have_data = False

    logger.info("\n" + "=" * 70)
    if all_have_data:
        logger.info("✓ SUCCESS: All tables have data!")
        logger.info("=" * 70)
        return 0
    else:
        logger.warning("✗ WARNING: Some tables are empty")
        logger.info("=" * 70)
        return 1


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        logger.info("\nInterrupted by user")
        sys.exit(1)
