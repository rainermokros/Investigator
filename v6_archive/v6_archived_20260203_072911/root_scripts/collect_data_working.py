#!/usr/bin/env python3
"""
Collect Option Data via Unified Queue System
Using WORKING IB Gateway connection
"""

from ib_async import *
from loguru import logger
from datetime import datetime
import polars as pl

logger.info("=" * 70)
logger.info("OPTION DATA COLLECTION - UNIFIED QUEUE SYSTEM")
logger.info("=" * 70)
logger.info(f"Started: {datetime.now()}\n")

# Start event loop
logger.info("[1] Starting event loop...")
util.startLoop()
logger.info("✓ Event loop started\n")

# Connect to IB Gateway
logger.info("[2] Connecting to IB Gateway...")
logger.info("    Host: 127.0.0.1")
logger.info("    Port: 4002")
logger.info("    Client ID: 11 (daemon)\n")

ib = IB()
ib.connect("127.0.0.1", 4002, clientId=11)

logger.info("✓ Connected to IB Gateway!")
logger.info(f"    Connected: {ib.isConnected()}")
logger.info(f"    Client: {ib.client}\n")

# Import data collection components
from src.v6.data.option_snapshots import OptionSnapshotsTable
from src.v6.core.market_data_fetcher import OptionDataFetcher
from src.v6.utils.ib_connection import IBConnectionManager

# Create IB connection wrapper
ib_conn = IBConnectionManager(host='127.0.0.1', port=4002, client_id=11)
ib_conn.ib = ib
ib_conn._is_connected = True

# Create option table and fetcher
option_table = OptionSnapshotsTable()
fetcher = OptionDataFetcher(
    ib_conn=ib_conn,
    option_snapshots_table=option_table,
    symbols=['SPY']
)
logger.info("✓ OptionDataFetcher created\n")

# Fetch option chain
logger.info("=" * 70)
logger.info("FETCHING SPY OPTION CHAIN")
logger.info("=" * 70)
logger.info("(This will take 30-60 seconds)\n")

import asyncio
loop = asyncio.get_event_loop()

try:
    logger.info("Fetching option contracts...")
    contracts = loop.run_until_complete(fetcher.fetch_option_chain('SPY'))

    if contracts:
        logger.info(f"\n✓ Fetched {len(contracts)} option contracts")

        # Save to Delta Lake
        logger.info("\nSaving to Delta Lake...")
        written = option_table.write_snapshots(contracts)
        logger.info(f"✓ Saved {written} contracts\n")

        # Verify data
        logger.info("=" * 70)
        logger.info("VERIFYING DATA IN TABLE")
        logger.info("=" * 70)

        import deltalake as dl
        dt = dl.DeltaTable("data/lake/option_snapshots")
        df = dt.to_pandas()

        logger.info(f"Total rows: {len(df)}")

        if len(df) > 0:
            logger.info("\n✓ SUCCESS: DATA COLLECTED AND SAVED!")

            # Show sample
            sample = df[['symbol', 'strike', 'right', 'expiry', 'bid', 'ask', 'last', 'volume', 'open_interest']].tail(5)
            logger.info("\nLatest 5 contracts:")
            for idx, row in sample.iterrows():
                logger.info(f"  {row['symbol']} {row['strike']} {row['right']} {row['expiry']}: bid={row['bid']:.2f} ask={row['ask']:.2f} last={row['last']:.2f}")

            logger.info("\n" + "=" * 70)
            logger.info("✓ UNIFIED QUEUE SYSTEM WORKING!")
            logger.info("=" * 70)
            logger.info("\nData collection successful!")
            logger.info("Connection will stay alive for further requests.")
            logger.info("Press Ctrl+C to disconnect.\n")

            # Keep connection alive
            try:
                import time
                while True:
                    time.sleep(60)
            except KeyboardInterrupt:
                logger.info("\nDisconnecting...")
                ib.disconnect()
                logger.info("✓ Disconnected")
        else:
            logger.warning("✗ Table is empty after save")
            ib.disconnect()
    else:
        logger.error("✗ No contracts fetched")
        ib.disconnect()

except Exception as e:
    logger.error(f"\n✗ Error: {e}")
    import traceback
    logger.error(traceback.format_exc())
    ib.disconnect()
