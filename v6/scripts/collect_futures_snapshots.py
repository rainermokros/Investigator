#!/usr/bin/env python
"""
Collect Futures Snapshots - Fixed Version

Direct IB connection version to avoid "competing live session" errors.
Uses specific contract expiry (YYYYMM format) to avoid ambiguous contracts.

Usage:
    python scripts/collect_futures_snapshots.py [--symbols ES,NQ,RTY] [--dry-run]

Exit codes:
    0: Success
    1: Recoverable error (will retry)
    2: Fatal error (do not retry)
"""

import argparse
import asyncio
import sys
from datetime import datetime, date
from pathlib import Path

from loguru import logger
from ib_async import IB, Future
import numpy as np

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

# Futures contract expiry mapping (front month)
# Use quarterly cycle: H (Mar), M (Jun), U (Sep), Z (Dec)
FUTURES_EXPIRY = {
    "ES": "202603",  # March 2026
    "NQ": "202603",  # March 2026
    "RTY": "202603",  # March 2026
}

# Contract specifications
FUTURES_CONTRACTS = {
    "ES": {"exchange": "CME", "currency": "USD", "multiplier": 50},
    "NQ": {"exchange": "CME", "currency": "USD", "multiplier": 20},
    "RTY": {"exchange": "CME", "currency": "USD", "multiplier": 5},
}


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Collect futures snapshots"
    )
    parser.add_argument(
        "--symbols",
        type=str,
        default="ES,NQ,RTY",
        help="Comma-separated list of futures symbols (default: ES,NQ,RTY)"
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Collection timeout in seconds (default: 30)"
    )
    parser.add_argument(
        "--ib-host",
        type=str,
        default="127.0.0.1",
        help="IB Gateway host (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--ib-port",
        type=int,
        default=4002,
        help="IB Gateway port (default: 4002)"
    )
    parser.add_argument(
        "--client-id",
        type=int,
        default=501,
        help="IB client ID (default: 501)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Don't write to Delta Lake (just fetch and display)"
    )

    return parser.parse_args()


async def collect_futures(
    symbols: list,
    ib_host: str,
    ib_port: int,
    client_id: int,
    timeout: int,
    dry_run: bool
) -> int:
    """
    Collect futures data for all symbols.

    Args:
        symbols: List of symbols to collect
        ib_host: IB Gateway host
        ib_port: IB Gateway port
        client_id: IB client ID
        timeout: Collection timeout in seconds
        dry_run: If True, don't write to Delta Lake

    Returns:
        Number of futures snapshots collected
    """
    logger.info(f"Connecting to IB Gateway at {ib_host}:{ib_port}")

    ib = IB()

    try:
        await ib.connectAsync(host=ib_host, port=ib_port, clientId=client_id, timeout=10)
        logger.success("✓ Connected to IB Gateway")

        snapshots_data = []
        collection_time = datetime.now()

        logger.info(f"Collecting futures for {', '.join(symbols)}...")

        for symbol in symbols:
            try:
                # Get contract specification and expiry
                if symbol not in FUTURES_EXPIRY:
                    logger.warning(f"No expiry configured for {symbol}, skipping")
                    continue

                contract_spec = FUTURES_CONTRACTS[symbol]
                expiry = FUTURES_EXPIRY[symbol]

                # Create contract with specific expiry
                contract = Future(
                    symbol=symbol,
                    lastTradeDateOrContractMonth=expiry,
                    exchange=contract_spec["exchange"],
                    currency=contract_spec["currency"],
                )

                # Qualify contract
                qualified = await ib.qualifyContractsAsync(contract)
                if not qualified:
                    logger.warning(f"Could not qualify contract for {symbol}")
                    continue

                contract = qualified[0]
                logger.info(f"✓ Qualified {symbol}: {contract.localSymbol} ({contract.lastTradeDateOrContractMonth})")

                # Request market data (snapshot mode)
                ticker = ib.reqMktData(contract, "", False, False)

                # Wait for data to populate
                await asyncio.sleep(2)

                # Get price data
                last_price = ticker.last
                bid = ticker.bid
                ask = ticker.ask
                volume = ticker.volume if hasattr(ticker, 'volume') and ticker.volume else 0

                if not last_price:
                    logger.warning(f"No price data for {symbol}")
                    ib.cancelMktData(contract)
                    continue

                # Create snapshot dict with all required fields
                snapshot = {
                    "symbol": symbol,
                    "timestamp": collection_time,
                    "bid": float(bid) if bid else np.nan,
                    "ask": float(ask) if ask else np.nan,
                    "last": float(last_price) if last_price else np.nan,
                    "volume": int(volume) if volume else 0,
                    "open_interest": 0,
                    "implied_vol": np.nan,
                    "change_1h": np.nan,
                    "change_4h": np.nan,
                    "change_overnight": np.nan,
                    "change_daily": np.nan,
                    "expiry": contract.lastTradeDateOrContractMonth,
                    "is_front_month": True,
                    "date": date.today()
                }
                snapshots_data.append(snapshot)

                logger.info(f"  ✓ {symbol}: {last_price:.2f} (bid: {bid:.2f}, ask: {ask:.2f}, vol: {volume})")

                # Cancel market data to free up slots
                ib.cancelMktData(contract)

            except Exception as e:
                logger.error(f"Error collecting {symbol}: {e}")
                continue

        # Write to Delta Lake (unless dry-run)
        if not dry_run and snapshots_data:
            import polars as pl
            from deltalake import write_deltalake

            # Define explicit schema to match FuturesSnapshotsTable
            df = pl.DataFrame(snapshots_data, schema={
                'timestamp': pl.Datetime,
                'symbol': pl.String,
                'bid': pl.Float64,
                'ask': pl.Float64,
                'last': pl.Float64,
                'volume': pl.Int64,
                'open_interest': pl.Int64,
                'implied_vol': pl.Float64,
                'change_1h': pl.Float64,
                'change_4h': pl.Float64,
                'change_overnight': pl.Float64,
                'change_daily': pl.Float64,
                'expiry': pl.String,
                'is_front_month': pl.Boolean,
                'date': pl.Date
            })
            write_deltalake('/home/bigballs/project/bot/v6/data/lake/futures_snapshots/', df, mode='append')
            logger.success(f"✓ Wrote {len(snapshots_data)} futures snapshots to Delta Lake")
        elif dry_run and snapshots_data:
            logger.info(f"[DRY RUN] Would write {len(snapshots_data)} futures snapshots")

        return len(snapshots_data)

    finally:
        try:
            ib.disconnect()
        except:
            pass


async def main():
    """Main entry point."""
    args = parse_args()

    # Setup logging
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )

    logger.info("=" * 70)
    logger.info("FUTURES SNAPSHOT COLLECTION")
    logger.info("=" * 70)
    logger.info(f"Time: {datetime.now()}")
    logger.info(f"Symbols: {args.symbols}")
    logger.info(f"Timeout: {args.timeout}s")
    logger.info(f"Dry Run: {args.dry_run}")
    logger.info("-" * 70)

    try:
        # Parse symbols
        symbols = [s.strip().upper() for s in args.symbols.split(",")]

        # Validate symbols
        valid_symbols = {"ES", "NQ", "RTY"}
        for symbol in symbols:
            if symbol not in valid_symbols:
                logger.error(f"Invalid symbol: {symbol}. Must be one of {valid_symbols}")
                return 2

        # Collect with timeout
        collected = await asyncio.wait_for(
            collect_futures(
                symbols=symbols,
                ib_host=args.ib_host,
                ib_port=args.ib_port,
                client_id=args.client_id,
                timeout=args.timeout,
                dry_run=args.dry_run
            ),
            timeout=args.timeout
        )

        logger.info("-" * 70)
        logger.info(f"✓ Collection complete: {collected} futures snapshots")
        logger.info("=" * 70)

        return 0

    except asyncio.TimeoutError:
        logger.error(f"✗ Collection timed out after {args.timeout}s")
        return 1  # Recoverable error

    except ConnectionError as e:
        logger.error(f"✗ Connection error: {e}")
        return 1  # Recoverable error

    except Exception as e:
        logger.error(f"✗ Collection failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 2  # Fatal error


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
