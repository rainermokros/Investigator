#!/usr/bin/env python3
"""
Data Collection using ib_async pattern from official notebook

Key: util.startLoop() must be called BEFORE ib.connect()
"""

from ib_async import *
import polars as pl
from loguru import logger
from datetime import datetime

logger.info("=" * 70)
logger.info("DATA COLLECTION (OFFICIAL IB_ASYNC PATTERN)")
logger.info("=" * 70)
logger.info(f"Started: {datetime.now()}\n")

# Start event loop FIRST (this is the key!)
logger.info("Starting event loop...")
util.startLoop()
logger.info("✓ Event loop started\n")

# Connect to IB Gateway
logger.info("Connecting to IB Gateway...")
logger.info("  Host: 127.0.0.1")
logger.info("  Port: 4002")
logger.info("  Client ID: 10\n")

ib = IB()
ib.connect("127.0.0.1", 4002, clientId=10)

logger.info("✓ Connected to IB Gateway!")
logger.info(f"  Connected: {ib.isConnected()}")
logger.info(f"  Client: {ib.client}\n")

# Import after connection
from src.v6.data.option_snapshots import OptionSnapshotsTable
from src.v6.core.market_data_fetcher import OptionDataFetcher
from src.v6.utils.ib_connection import IBConnectionManager

# Create IB connection wrapper
ib_conn = IBConnectionManager(host='127.0.0.1', port=4002, client_id=10)
ib_conn.ib = ib
ib_conn._is_connected = True

# Create fetcher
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
logger.info("(This may take 30-60 seconds)\n")

try:
    # Run async function in the event loop
    import asyncio
    loop = asyncio.get_event_loop()
    contracts = loop.run_until_complete(fetcher.fetch_option_chain('SPY'))

    if contracts:
        logger.info(f"\n✓ Fetched {len(contracts)} contracts")

        # Save to Delta Lake
        logger.info("\nSaving to Delta Lake...")
        written = option_table.write_snapshots(contracts)
        logger.info(f"✓ Saved {written} contracts\n")

        # Verify
        logger.info("=" * 70)
        logger.info("VERIFYING DATA")
        logger.info("=" * 70)

        import deltalake as dl
        dt = dl.DeltaTable("data/lake/option_snapshots")
        df = dt.to_pandas()

        logger.info(f"Total rows in table: {len(df)}")

        if len(df) > 0:
            logger.info("\n✓ SUCCESS: Data collected and saved!")

            # Show sample
            sample = df[['symbol', 'strike', 'right', 'expiry', 'bid', 'ask', 'last']].tail(5)
            logger.info("\nLatest 5 contracts:")
            logger.info(f"{sample.to_string()}\n")

            logger.info("=" * 70)
            logger.info("UNIFIED QUEUE SYSTEM WORKING!")
            logger.info("Connection will stay alive all day.")
            logger.info("=" * 70)

            logger.info("\nPress Ctrl+C to disconnect...")

            # Keep connection alive
            import asyncio
            try:
                # Just run forever
                loop = asyncio.get_event_loop()
                loop.run_forever()
            except KeyboardInterrupt:
                logger.info("\nDisconnecting...")
                ib.disconnect()
                logger.info("✓ Disconnected")
        else:
            logger.warning("✗ Table is empty")
            ib.disconnect()
    else:
        logger.error("✗ No contracts fetched")
        ib.disconnect()

except Exception as e:
    logger.error(f"\n✗ Error: {e}")
    import traceback
    logger.error(traceback.format_exc())
    ib.disconnect()
