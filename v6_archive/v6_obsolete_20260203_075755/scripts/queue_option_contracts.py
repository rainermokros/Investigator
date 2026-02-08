#!/usr/bin/env python
"""
Queue Option Contracts for Consulting

Cron-friendly script to queue all unique option contracts with >20 DTE
for data collection. Designed to run once daily at 8:00 AM ET.

Usage:
    python scripts/queue_option_contracts.py [--min-dte 20]

Exit codes:
    0: Success
    1: Recoverable error
    2: Fatal error
"""

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from v6.data.ib_request_queue import IBRequestQueue


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Queue option contracts for consulting"
    )
    parser.add_argument(
        "--min-dte",
        type=int,
        default=20,
        help="Minimum days to expiration (default: 20)"
    )

    return parser.parse_args()


def queue_contracts(min_dte: int) -> int:
    """
    Queue all unique option contracts with DTE >= min_dte.

    Args:
        min_dte: Minimum days to expiration

    Returns:
        Number of contracts queued

    Raises:
        Exception: If queuing fails
    """
    import polars as pl

    logger.info(f"Reading option snapshots from Delta Lake...")

    # Read option snapshots
    try:
        df = pl.read_delta("data/lake/option_snapshots")
    except Exception as e:
        logger.error(f"Failed to read option snapshots: {e}")
        logger.info("This is normal for first run - no contracts to queue")
        return 0

    if len(df) == 0:
        logger.info("No option snapshots found - nothing to queue")
        return 0

    # Parse expiry and calculate DTE
    logger.info("Calculating DTE for all contracts...")

    df = df.with_columns([
        pl.col("expiry").str.strptime(pl.Date, "%Y%m%d").alias("expiry_date")
    ])

    today = datetime.now().date()
    df = df.with_columns([
        (pl.col("expiry_date") - pl.lit(today)).dt.total_days().alias("dte")
    ])

    # Filter: DTE >= min_dte
    df_filtered = df.filter(pl.col("dte") >= min_dte)

    logger.info(f"Found {len(df_filtered)} contracts with DTE >= {min_dte}")

    # Get unique contracts
    unique_contracts = df_filtered.select([
        "symbol", "strike", "expiry", "right", "dte"
    ]).unique()

    logger.info(f"Found {len(unique_contracts)} unique contracts to queue")

    # Queue each contract
    queue = IBRequestQueue()

    queued = 0
    failed = 0

    # Make insert async
    async def queue_contracts_async():
        nonlocal queued, failed

        for contract in unique_contracts.to_pandas().itertuples():
            try:
                await queue.insert(
                    request_type="option_contract_consult",
                    symbol=contract.symbol,
                    parameters={
                        "strike": float(contract.strike),
                        "expiry": str(contract.expiry),
                        "right": contract.right,
                        "dte": int(contract.dte)
                    },
                    result_table="option_snapshots",
                    priority=2  # Normal priority
                )
                queued += 1

                if queued % 100 == 0:
                    logger.info(f"  Queued {queued} contracts so far...")

            except Exception as e:
                logger.error(f"Error queuing contract {contract.symbol} {contract.strike}: {e}")
                failed += 1

    # Run async
    import asyncio
    asyncio.run(queue_contracts_async())

    return queued


def main():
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
    logger.info("QUEUE OPTION CONTRACTS FOR CONSULTING")
    logger.info("=" * 70)
    logger.info(f"Time: {datetime.now()}")
    logger.info(f"Minimum DTE: {args.min_dte}")
    logger.info("-" * 70)

    try:
        queued = queue_contracts(args.min_dte)

        logger.info("-" * 70)
        logger.info(f"✓ Queued {queued} option contracts for consulting")
        logger.info("=" * 70)

        return 0

    except Exception as e:
        logger.error(f"✗ Failed to queue contracts: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 2


if __name__ == "__main__":
    sys.exit(main())
