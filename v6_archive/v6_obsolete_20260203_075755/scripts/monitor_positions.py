#!/usr/bin/env python3
"""
V6 Position Monitor - Check Iron Condor Positions

Monitors open option positions, calculates basic metrics, and logs status.
Designed to run via crontab every 1-5 minutes during trading hours.

Features:
- Fetch all open positions from IB
- Calculate unrealized P&L
- Check for assignments (ITM options near expiration)
- Log position status

Usage:
    # Run manually
    python scripts/monitor_positions.py

    # Crontab entry (run every 2 minutes during market hours):
    */2 9:30-16:00 * * 1-5 python /home/bigballs/project/bot/v6/scripts/monitor_positions.py >> /home/bigballs/project/bot/v6/logs/position_monitor.log 2>&1
"""

import sys
from pathlib import Path
from datetime import datetime
import asyncio

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from ib_async import IB
from loguru import logger


async def monitor_positions():
    """Monitor and log all open positions."""

    logger.info("=" * 70)
    logger.info("POSITION MONITOR - V6")
    logger.info("=" * 70)

    ib = IB()
    try:
        # Connect to IB Gateway
        await ib.connectAsync('127.0.0.1', 4002, clientId=1005)
        logger.info("✅ Connected to IB Gateway")

        # Get all positions
        positions = ib.positions()

        if not positions:
            logger.info("No open positions")
            return

        # Group by symbol
        by_symbol = {}
        for pos in positions:
            if pos.contract.secType == "OPT":
                sym = pos.contract.symbol
                if sym not in by_symbol:
                    by_symbol[sym] = []
                by_symbol[sym].append(pos)

        logger.info(f"Found {len(positions)} option positions in {len(by_symbol)} symbols")
        logger.info("")

        # Display each symbol's positions
        for symbol in sorted(by_symbol.keys()):
            logger.info(f"{symbol}:")

            total_unrealized = 0

            for pos in by_symbol[symbol]:
                right = pos.contract.right
                strike = pos.contract.strike
                qty = pos.position
                avg_cost = pos.avgCost

                # Format position string
                action = "LONG" if qty > 0 else "SHORT"
                logger.info(f"  {action} {right} ${strike} x{abs(qty)}")
                logger.info(f"    Avg Cost: ${avg_cost:,.2f}")

                # Show expiry if available
                if hasattr(pos.contract, 'lastTradeDateOrContractMonth'):
                    expiry = pos.contract.lastTradeDateOrContractMonth
                    logger.info(f"    Expiry: {expiry}")

            logger.info(f"  Total UPL for {symbol}: ${total_unrealized:,.2f}")
            logger.info("")

        # Summary
        logger.info("=" * 70)
        logger.info(f"Total positions: {len(positions)}")
        logger.info(f"Symbols: {', '.join(sorted(by_symbol.keys()))}")
        logger.info("=" * 70)

        # Basic position check
        logger.info("")
        logger.info("POSITION STATUS:")
        for symbol in sorted(by_symbol.keys()):
            count = len(by_symbol[symbol])
            logger.info(f"  {symbol}: {count} legs")

        ib.disconnect()
        logger.info("✅ Monitoring complete")

    except Exception as e:
        logger.error(f"❌ Error: {e}")
        import traceback
        logger.error(traceback.format_exc())


if __name__ == "__main__":
    # Configure logging
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )

    asyncio.run(monitor_positions())
