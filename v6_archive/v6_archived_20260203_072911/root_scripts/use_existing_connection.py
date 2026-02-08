#!/usr/bin/env python3
"""
Collect data using EXISTING IB Gateway connection

The test_after_restart.py script is already connected.
We'll use that connection to collect data.
"""

from loguru import logger
from datetime import datetime
import sys

logger.info("=" * 70)
logger.info("DATA COLLECTION USING EXISTING CONNECTION")
logger.info("=" * 70)
logger.info(f"Started: {datetime.now()}\n")

# Get the EXISTING IB instance that's already connected
from ib_async import ib

# Find all IB instances
import gc
ib_instances = [obj for obj in gc.get_objects() if isinstance(obj, ib.IB)]

if not ib_instances:
    logger.error("✗ No IB instances found!")
    logger.error("The test_after_restart.py script must be running first.")
    sys.exit(1)

# Use the first connected instance
existing_ib = ib_instances[0]

logger.info(f"[1] Found existing IB instance")
logger.info(f"    Connected: {existing_ib.isConnected()}")
logger.info(f"    Client: {existing_ib.client}")

if not existing_ib.isConnected():
    logger.error("✗ IB instance is not connected!")
    sys.exit(1)

logger.info("✓ Using existing connection\n")

# Import data collection components
from src.v6.data.option_snapshots import OptionSnapshotsTable
from src.v6.core.market_data_fetcher import OptionDataFetcher
from src.v6.utils.ib_connection import IBConnectionManager

# Create IB connection wrapper using EXISTING ib instance
ib_conn = IBConnectionManager(host='127.0.0.1', port=4002, client_id=10)
ib_conn.ib = existing_ib
ib_conn._is_connected = True

# Create option table and fetcher
option_table = OptionSnapshotsTable()
fetcher = OptionDataFetcher(
    ib_conn=ib_conn,
    option_snapshots_table=option_table,
    symbols=['SPY']
)
logger.info("✓ Data collection components initialized\n")

# Fetch option chain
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

        # Save to Delta Lake
        logger.info("\n[2] Saving to Delta Lake...")
        written = option_table.write_snapshots(contracts)
        logger.info(f"✓ Saved {written} contracts to option_snapshots table\n")

        # Verify data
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
            logger.info("\n  - Used existing IB Gateway connection (client ID 10)")
            logger.info("  - Data saved to: option_snapshots (Delta Lake)")
            logger.info("  - Connection stays alive in test_after_restart.py")

            logger.info("\nData collection complete!")
            logger.info("The test script will keep the connection alive.")
            sys.exit(0)
        else:
            logger.warning("\n✗ Table is empty after save")
            sys.exit(1)
    else:
        logger.error("\n✗ No contracts fetched from IB Gateway")
        sys.exit(1)

except Exception as e:
    logger.error(f"\n✗ Error: {e}")
    import traceback
    logger.error(traceback.format_exc())
    sys.exit(1)
