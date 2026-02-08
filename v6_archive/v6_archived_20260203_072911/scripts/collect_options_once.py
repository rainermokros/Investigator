#!/usr/bin/env python3
"""
One-Shot Option Data Collector

Collects option chain data for SPY, QQQ, IWM once and exits.
Designed to be run by the scheduler every 5 minutes during market hours.

This script:
1. Connects to IB Gateway
2. Collects option chain data for all symbols
3. Writes to Delta Lake
4. Disconnects cleanly

Usage:
    python scripts/collect_options_once.py
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from v6.config.paper_config import PaperTradingConfig
from v6.core.market_data_fetcher import OptionDataFetcher
from v6.data.option_snapshots import OptionSnapshotsTable
from v6.utils.ib_connection import IBConnectionManager


async def collect_option_data_once(
    config_path: str = "config/paper_trading.yaml",
) -> dict:
    """
    Collect option chain data once.

    Args:
        config_path: Path to paper trading config

    Returns:
        dict: Collection results
    """
    print("=" * 70)
    print("ONE-SHOT OPTION DATA COLLECTION")
    print("=" * 70)

    # Load config
    try:
        config = PaperTradingConfig.load_from_file(config_path)
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        return {"success": False, "error": str(e)}

    # Create IB connection manager (uses client_id=999 from config)
    ib_conn = IBConnectionManager(
        host=config.ib_host,
        port=config.ib_port,
        client_id=config.ib_client_id,
    )

    # Create option snapshots table
    option_snapshots_table = OptionSnapshotsTable(
        table_path=f"{config.data_dir}/option_snapshots",
    )

    # Create option data fetcher
    fetcher = OptionDataFetcher(
        ib_conn=ib_conn,
        option_snapshots_table=option_snapshots_table,
        symbols=config.allowed_symbols,
    )

    results = {}
    total_contracts = 0

    try:
        # Connect to IB
        print(f"\nConnecting to IB Gateway at {config.ib_host}:{config.ib_port}...")
        await ib_conn.connect()
        print("✓ Connected")

        # Collect data for each symbol
        print(f"\nCollecting data for {len(config.allowed_symbols)} symbols...")

        start_time = datetime.now()

        for symbol in config.allowed_symbols:
            try:
                print(f"\n  {symbol}:")

                # Fetch market data
                market_data = await fetcher.get_market_data(symbol)

                # Write to Delta Lake
                contracts = market_data.get("option_chain", [])
                written = 0
                if contracts:
                    written = option_snapshots_table.write_snapshots(contracts)
                    total_contracts += written

                results[symbol] = {
                    "contracts_written": written,
                    "iv_rank": market_data.get("iv_rank", 0),
                    "vix": market_data.get("vix", 0),
                    "trend": market_data.get("underlying_trend", "unknown"),
                }

                print(f"    ✓ {written} contracts written")
                print(f"    IV Rank: {results[symbol]['iv_rank']:.1f}")
                print(f"    VIX: {results[symbol]['vix']:.2f}")
                print(f"    Trend: {results[symbol]['trend']}")

            except Exception as e:
                logger.error(f"Error collecting data for {symbol}: {e}")
                results[symbol] = {
                    "error": str(e),
                    "contracts_written": 0,
                }
                print(f"    ✗ Error: {e}")

        elapsed = (datetime.now() - start_time).total_seconds()

        print("\n" + "=" * 70)
        print("COLLECTION COMPLETE")
        print("=" * 70)
        print(f"Total contracts written: {total_contracts}")
        print(f"Elapsed time: {elapsed:.1f}s")
        print("=" * 70)

        return {
            "success": True,
            "total_contracts": total_contracts,
            "elapsed_seconds": elapsed,
            "results": results,
        }

    except Exception as e:
        logger.error(f"Collection failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return {"success": False, "error": str(e)}

    finally:
        # Disconnect from IB
        print("\nDisconnecting...")
        try:
            await ib_conn.disconnect()
            print("✓ Disconnected")
        except Exception as e:
            logger.warning(f"Disconnect error (non-critical): {e}")


async def main():
    """Main entry point."""
    # Configure logging
    logger.remove()
    logger.add(
        lambda msg: print(msg, end=""),
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )
    logger.add(
        "logs/collect_options_once.log",
        rotation="10 MB",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}"
    )

    # Run collection
    result = await collect_option_data_once()

    if result.get("success"):
        logger.info(f"✓ Successfully collected {result.get('total_contracts', 0)} contracts")
        sys.exit(0)
    else:
        logger.error(f"✗ Collection failed: {result.get('error', 'Unknown error')}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
