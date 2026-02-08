#!/usr/bin/env python3
"""
Enhanced Option Chain Collector with Active Position Strikes

This collector ensures ALL strikes from open positions are collected,
PLUS additional strikes around the current price for new opportunities.

Usage:
    python scripts/collect_option_snapshots_enhanced.py
"""

import asyncio
import sys
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl
from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from v6.core.market_data_fetcher import OptionDataFetcher
from v6.data.option_snapshots import OptionSnapshotsTable


async def get_active_position_strikes() -> dict:
    """
    Get all strikes from OPEN positions.

    Returns:
        Dictionary mapping symbol to set of unique strikes
        {
            'SPY': {635.0, 645.0, 745.0, 755.0},
            'QQQ': {...},
            'IWM': {...}
        }
    """
    logger.info("Fetching active position strikes...")

    try:
        from deltalake import DeltaTable
        import json

        dt = DeltaTable('data/lake/strategy_executions')
        df = pl.from_pandas(dt.to_pandas())

        # Filter OPEN/FILLED positions
        open_positions = df.filter(
            pl.col('status').is_in(['OPEN', 'filled'])
        )

        if open_positions.is_empty():
            logger.warning("No open positions found")
            return {}

        position_strikes = {}

        for row in open_positions.iter_rows(named=True):
            symbol = row['symbol']

            # Parse legs
            try:
                legs = json.loads(row['legs_json'])

                # Extract unique strikes
                strikes = set()
                for leg in legs:
                    strike = float(leg.get('strike', 0))
                    if strike > 0:
                        strikes.add(strike)

                if symbol not in position_strikes:
                    position_strikes[symbol] = set()

                position_strikes[symbol].update(strikes)

            except Exception as e:
                logger.error(f"Error parsing legs for {row['symbol']}: {e}")

        # Log summary
        for symbol, strikes in position_strikes.items():
            logger.info(f"✓ {symbol}: {len(strikes)} active position strikes: {sorted(list(strikes))}")

        return position_strikes

    except Exception as e:
        logger.error(f"Failed to fetch active position strikes: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return {}


async def collect_option_snapshots_with_positions():
    """
    Collect option snapshots including active position strikes.

    Process:
    1. Get strikes from all OPEN positions (PRIORITY)
    2. Fetch current option chain from IB
    3. Merge: Position strikes + Delta-filtered strikes
    4. Save to Delta Lake
    """

    logger.info("=" * 70)
    logger.info("ENHANCED OPTION SNAPSHOT COLLECTION")
    logger.info("=" * 70)
    logger.info(f"Time: {datetime.now()}")

    # Step 1: Get active position strikes (HIGHEST PRIORITY)
    position_strikes = await get_active_position_strikes()

    # Step 2: Fetch market data (includes option chain)
    symbols = ['SPY', 'QQQ', 'IWM']

    try:
        fetcher = OptionDataFetcher(symbols=symbols)
        await fetcher.connect()

        all_snapshots = []
        collection_time = datetime.now()

        for symbol in symbols:
            logger.info(f"\nProcessing {symbol}...")

            # Fetch option chain (includes ALL strikes)
            contracts = await fetcher.fetch_option_chain(symbol)

            if not contracts:
                logger.warning(f"No contracts fetched for {symbol}")
                continue

            # Get position strikes for this symbol
            symbol_position_strikes = position_strikes.get(symbol, set())
            logger.info(f"Position strikes: {sorted(symbol_position_strikes)}")

            # Build snapshot data
            for contract in contracts:
                # Check if this strike is:
                # 1. In active positions (ALWAYS include)
                # 2. In delta ±0.8 range (include for monitoring)

                is_position_strike = contract.strike in symbol_position_strikes

                # Include if:
                # - It's from an active position, OR
                # - It's in delta ±0.8 range (strategy-relevant: 10-80 delta)
                should_include = (
                    is_position_strike or
                    (contract.delta is not None and 0.10 <= abs(contract.delta) <= 0.80)
                )

                if should_include:
                    snapshot = {
                        "timestamp": collection_time,
                        "symbol": symbol,
                        "strike": contract.strike,
                        "expiry": contract.expiry,
                        "right": contract.right,  # P or C
                        "bid": contract.bid,
                        "ask": contract.ask,
                        "last": contract.last,
                        "volume": contract.volume or 0,
                        "open_interest": contract.open_interest or 0,
                        "iv": contract.iv or 0.0,
                        "delta": contract.delta or 0.0,
                        "gamma": contract.gamma or 0.0,
                        "theta": contract.theta or 0.0,
                        "vega": contract.vega or 0.0,
                        "date": datetime.now().date()
                    }
                    all_snapshots.append(snapshot)

            logger.info(f"✓ {symbol}: Collected {len([s for s in all_snapshots if s['symbol'] == symbol])} snapshots")

        # Save to Delta Lake
        if all_snapshots:
            import polars as pl

            df = pl.DataFrame(all_snapshots)
            snapshots_table = OptionSnapshotsTable()
            snapshots_table.append_snapshot(df)

            logger.info(f"\n✓ Total snapshots saved: {len(all_snapshots)}")

            # Summary by symbol
            summary_df = pl.DataFrame(all_snapshots).group_by('symbol').agg([
                pl.len().alias('count')
            ])

            logger.info("\nSummary by symbol:")
            for row in summary_df.iter_rows(named=True):
                logger.info(f"  {row['symbol']}: {row['count']:,} snapshots")

        await fetcher.disconnect()

        logger.info("\n" + "=" * 70)
        logger.info("✓ COLLECTION COMPLETE")
        logger.info("=" * 70)

        return 0

    except Exception as e:
        logger.error(f"Collection failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 1


async def main():
    """Main entry point."""

    # Setup logging
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )

    try:
        exit_code = await collect_option_snapshots_with_positions()
        sys.exit(exit_code)
    except KeyboardInterrupt:
        logger.info("\n✗ Collection cancelled by user")
        sys.exit(130)


if __name__ == "__main__":
    exit_code = asyncio.run(main())
