#!/usr/bin/env python3
"""
ONE script to connect and collect data
Uses util.startLoop() once, connects, collects, keeps alive
"""

from ib_async import *
from loguru import logger
from datetime import datetime
import sys

logger.info("=" * 70)
logger.info("V6 UNIFIED DATA COLLECTION - ONE SCRIPT")
logger.info("=" * 70)
logger.info(f"Started: {datetime.now()}\n")

# [1] Start event loop (must be done once)
logger.info("[1] Starting event loop...")
util.startLoop()
logger.info("✓ Event loop started\n")

# [2] Connect to IB Gateway
logger.info("[2] Connecting to IB Gateway...")
logger.info("    Host: 127.0.0.1:4002")
logger.info("    Client ID: 999 (adhoc)\n")

ib = IB()

# Increase timeout for first connection
ib.RequestTimeout = 60

try:
    ib.connect("127.0.0.1", 4002, clientId=999)

    logger.info("✓ Connected to IB Gateway!")
    logger.info(f"    Connected: {ib.isConnected()}")
    logger.info(f"    Client: {ib.client}\n")

    # [3] Import and setup data collection
    from src.v6.data.option_snapshots import OptionSnapshotsTable
    from src.v6.core.market_data_fetcher import OptionDataFetcher
    from src.v6.utils.ib_connection import IBConnectionManager
    import asyncio

    ib_conn = IBConnectionManager(host='127.0.0.1', port=4002, client_id=999)
    ib_conn.ib = ib
    ib_conn._is_connected = True

    option_table = OptionSnapshotsTable()
    fetcher = OptionDataFetcher(
        ib_conn=ib_conn,
        option_snapshots_table=option_table,
        symbols=['SPY']
    )
    logger.info("✓ Data collection initialized\n")

    # [4] Fetch option chain
    logger.info("=" * 70)
    logger.info("FETCHING SPY OPTION CHAIN")
    logger.info("=" * 70)
    logger.info("(This will take 30-60 seconds)\n")

    loop = asyncio.get_event_loop()
    contracts = loop.run_until_complete(fetcher.fetch_option_chain('SPY'))

    if contracts:
        logger.info(f"\n✓ Fetched {len(contracts)} option contracts")

        # [5] Save to Delta Lake
        logger.info("\n[5] Saving to Delta Lake...")
        written = option_table.write_snapshots(contracts)
        logger.info(f"✓ Saved {written} contracts to option_snapshots\n")

        # [6] Verify
        logger.info("=" * 70)
        logger.info("VERIFICATION")
        logger.info("=" * 70)

        import deltalake as dl
        import polars as pl

        dt = dl.DeltaTable("data/lake/option_snapshots")
        df = pl.from_pandas(dt.to_pandas())

        logger.info(f"Total rows: {len(df)}")

        if len(df) > 0:
            logger.info("\n✓ SUCCESS!")
            logger.info(f"  Calls: {len(df.filter(pl.col('right') == 'C'))}")
            logger.info(f"  Puts: {len(df.filter(pl.col('right') == 'P'))}")

            logger.info("\n" + "=" * 70)
            logger.info("✓ V6 UNIFIED QUEUE SYSTEM WORKING!")
            logger.info("=" * 70)
            logger.info("\nKeeping connection alive...")
            logger.info("Press Ctrl+C to disconnect\n")

            # Keep alive
            import time
            try:
                while True:
                    time.sleep(60)
            except KeyboardInterrupt:
                logger.info("\nDisconnecting...")
                ib.disconnect()
                logger.info("✓ Done")
                sys.exit(0)

except Exception as e:
    logger.error(f"\n✗ Error: {e}")
    import traceback
    logger.error(traceback.format_exc())
    sys.exit(1)
