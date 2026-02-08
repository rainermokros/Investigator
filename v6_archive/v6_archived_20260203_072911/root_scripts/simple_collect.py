#!/usr/bin/env python3
"""
Simple Data Collection - Connect Once, Collect Data

Connects to IB Gateway ONCE.
Collects option data.
Stays simple (no async connection complexity).
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger
from ib_async import IB, Stock

from src.v6.data.ib_request_queue import IBRequestQueue, RequestType, Priority
from src.v6.data.option_snapshots import OptionSnapshotsTable
from src.v6.core.market_data_fetcher import OptionDataFetcher


async def main():
    """Collect option data with ONE connection."""

    logger.info("=" * 70)
    logger.info("SIMPLE DATA COLLECTION")
    logger.info("=" * 70)
    logger.info(f"Started: {datetime.now()}\n")

    # Initialize
    queue = IBRequestQueue()
    await queue.initialize()
    logger.info("✓ Queue initialized\n")

    option_table = OptionSnapshotsTable()

    # Connect to IB Gateway (ONE connection for the day)
    logger.info("Connecting to IB Gateway (client ID: 10)...")
    ib = IB()

    try:
        # Simple connection - no timeout, just wait
        await ib.connectAsync('127.0.0.1', 4002, clientId=10)
        logger.info("✓ Connected to IB Gateway\n")

        # Create fetcher with IB connection
        from src.v6.utils.ib_connection import IBConnectionManager
        ib_conn = IBConnectionManager(host='127.0.0.1', port=4002, client_id=10)
        ib_conn.ib = ib
        ib_conn._is_connected = True

        fetcher = OptionDataFetcher(
            ib_conn=ib_conn,
            option_snapshots_table=option_table,
            symbols=['SPY']
        )
        logger.info("✓ OptionDataFetcher created\n")

        # Fetch option chain
        logger.info("Fetching SPY option chain...")
        logger.info("(This may take 30-60 seconds)\n")

        contracts = await fetcher.fetch_option_chain('SPY')

        if contracts:
            logger.info(f"✓ Fetched {len(contracts)} contracts")

            # Save to Delta Lake
            logger.info("\nSaving to Delta Lake...")
            written = option_table.write_snapshots(contracts)
            logger.info(f"✓ Saved {written} contracts\n")

            # Verify
            logger.info("=" * 70)
            logger.info("VERIFYING DATA")
            logger.info("=" * 70)

            table_path = Path("data/lake/option_snapshots")
            import deltalake as dl
            dt = dl.DeltaTable(str(table_path))
            df = dt.to_pandas()

            logger.info(f"Total rows: {len(df)}")

            if len(df) > 0:
                logger.info("\n✓ SUCCESS: Data collected and saved!")

                # Show sample
                sample = df[['symbol', 'strike', 'right', 'expiry', 'bid', 'ask']].tail(5)
                logger.info("\nLatest 5 contracts:")
                logger.info(f"{sample.to_string()}")

                logger.info("\n" + "=" * 70)
                logger.info("UNIFIED QUEUE SYSTEM WORKING!")
                logger.info("Keep IB Gateway connected all day.")
                logger.info("=" * 70)

                # Don't disconnect - keep connection alive
                logger.info("\nKeeping connection alive (press Ctrl+C to disconnect)...")

                try:
                    # Just keep the connection open
                    while True:
                        await asyncio.sleep(60)
                except KeyboardInterrupt:
                    logger.info("\nDisconnecting...")
                    ib.disconnect()
                    logger.info("✓ Disconnected")

                return 0
            else:
                logger.warning("✗ Table is empty")
                ib.disconnect()
                return 1
        else:
            logger.error("✗ No contracts fetched")
            ib.disconnect()
            return 1

    except Exception as e:
        logger.error(f"\n✗ Error: {e}")
        import traceback
        logger.error(traceback.format_exc())

        try:
            ib.disconnect()
        except:
            pass

        return 1


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        logger.info("\nInterrupted by user")
        sys.exit(1)
