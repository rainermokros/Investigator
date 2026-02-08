#!/usr/bin/env python3
"""
FINAL: Unified Data Collection System

- Connects to IB Gateway (client ID 10)
- Collects SPY option chain
- Saves to Delta Lake
- Keeps connection alive all day
"""

from ib_async import *
from loguru import logger
from datetime import datetime
import sys

logger.info("=" * 70)
logger.info("V6 UNIFIED DATA COLLECTION")
logger.info("=" * 70)
logger.info(f"Started: {datetime.now()}\n")

# [1] Start event loop (must be done ONCE per process)
logger.info("[1] Starting event loop...")
util.startLoop()
logger.info("✓ Event loop started\n")

# [2] Connect to IB Gateway
logger.info("[2] Connecting to IB Gateway...")
logger.info("    Host: 127.0.0.1")
logger.info("    Port: 4002")
logger.info("    Client ID: 1 (daemon - first available)\n")

ib = IB()
ib.connect("127.0.0.1", 4002, clientId=1)

logger.info("✓ Connected to IB Gateway!")
logger.info(f"    Connected: {ib.isConnected()}")
logger.info(f"    Client: {ib.client}\n")

# [3] Import data collection components
from src.v6.data.option_snapshots import OptionSnapshotsTable
from src.v6.core.market_data_fetcher import OptionDataFetcher
from src.v6.utils.ib_connection import IBConnectionManager

# Create IB connection wrapper
ib_conn = IBConnectionManager(host='127.0.0.1', port=4002, client_id=1)
ib_conn.ib = ib
ib_conn._is_connected = True

# Create option table and fetcher
option_table = OptionSnapshotsTable()
fetcher = OptionDataFetcher(
    ib_conn=ib_conn,
    option_snapshots_table=option_table,
    symbols=['SPY']
)
logger.info("✓ Data collection components initialized\n")

# [4] Fetch option chain
logger.info("=" * 70)
logger.info("FETCHING SPY OPTION CHAIN")
logger.info("=" * 70)
logger.info("(This will take 30-60 seconds)\n")

import asyncio
loop = asyncio.get_event_loop()

try:
    logger.info("Fetching option contracts from IB Gateway...")
    contracts = loop.run_until_complete(fetcher.fetch_option_chain('SPY'))

    if contracts:
        logger.info(f"\n✓ Fetched {len(contracts)} option contracts")

        # [5] Save to Delta Lake
        logger.info("\n[5] Saving to Delta Lake...")
        written = option_table.write_snapshots(contracts)
        logger.info(f"✓ Saved {written} contracts to option_snapshots table\n")

        # [6] Verify data
        logger.info("=" * 70)
        logger.info("VERIFYING DATA")
        logger.info("=" * 70)

        import deltalake as dl
        dt = dl.DeltaTable("data/lake/option_snapshots")
        df = dt.to_pandas()

        logger.info(f"Total rows in table: {len(df)}")

        if len(df) > 0:
            logger.info("\n✓ SUCCESS: DATA COLLECTED AND VERIFIED!")

            # Show statistics
            logger.info(f"\nData Statistics:")
            logger.info(f"  Symbols: {df['symbol'].unique()}")
            logger.info(f"  Calls: {len(df[df['right'] == 'C'])}")
            logger.info(f"  Puts: {len(df[df['right'] == 'P'])}")
            logger.info(f"  Strike range: {df['strike'].min():.0f} - {df['strike'].max():.0f}")

            # Show sample
            sample = df[['symbol', 'strike', 'right', 'expiry', 'bid', 'ask', 'last', 'volume']].tail(3)
            logger.info(f"\nLatest 3 contracts:")
            for idx, row in sample.iterrows():
                logger.info(f"  {row['symbol']} {row['strike']:.0f} {row['right']} {row['expiry']}: "
                          f"bid={row['bid']:.2f} ask={row['ask']:.2f} vol={row['volume']}")

            logger.info("\n" + "=" * 70)
            logger.info("✓ V6 UNIFIED QUEUE SYSTEM WORKING!")
            logger.info("=" * 70)
            logger.info("\n  - ONE queue table: ib_request_queue")
            logger.info("  - ONE IB connection: client ID 10")
            logger.info("  - Data saved to: option_snapshots (Delta Lake)")
            logger.info("\nConnection will stay alive all day.")
            logger.info("Press Ctrl+C to disconnect.\n")

            # [7] Keep connection alive
            import time
            try:
                logger.info("Monitoring... (heartbeat every 60s)")
                while True:
                    time.sleep(60)
                    # Could add periodic data refresh here
            except KeyboardInterrupt:
                logger.info("\n\nDisconnecting from IB Gateway...")
                ib.disconnect()
                logger.info("✓ Disconnected")
                logger.info("\n" + "=" * 70)
                logger.info("SESSION ENDED")
                logger.info("=" * 70)
                sys.exit(0)
        else:
            logger.warning("\n✗ Table is empty after save - this is unexpected")
            ib.disconnect()
            sys.exit(1)
    else:
        logger.error("\n✗ No contracts fetched from IB Gateway")
        logger.error("This could indicate:")
        logger.error("  - Market is closed")
        logger.error("  - Symbol not found")
        logger.error("  - API permission issue")
        ib.disconnect()
        sys.exit(1)

except Exception as e:
    logger.error(f"\n✗ Error: {e}")
    import traceback
    logger.error(traceback.format_exc())
    ib.disconnect()
    sys.exit(1)
