#!/usr/bin/env python3
"""
Periodic Position Snapshot Logger

Logs position snapshots at regular intervals for dashboard trend graphs.
Creates historical P&L and Delta data for the Trend Analysis tab.

Usage:
    # Run once (for testing)
    python v5/scripts/log_position_snapshots.py

    # Run continuously every 5 minutes
    python v5/scripts/log_position_snapshots.py --continuous --interval 300
"""

import sys
import asyncio
import argparse
import logging
from pathlib import Path
from datetime import datetime, date
from typing import List, Dict, Any

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import polars as pl
import deltalake as dl

from ib_async import IB
from v5.config.constants import DELTA_TABLES, IB_PORT
from v5.data.strategy_repository import StrategyRepository

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class PositionSnapshotLogger:
    """Log position snapshots for dashboard trend tracking."""

    def __init__(self):
        """Initialize snapshot logger."""
        self.repo = StrategyRepository()
        self.snapshots_path = DELTA_TABLES['rl_snapshots']
        self.executions_path = DELTA_TABLES['strategy_executions']
        self.legs_path = DELTA_TABLES['option_legs']

    async def log_snapshots(self) -> int:
        """
        Log snapshots for all open positions.

        Returns:
            Number of snapshots logged
        """
        try:
            # Connect to IB
            logger.info("Connecting to IB...")
            ib = IB()
            await ib.connectAsync('127.0.0.1', IB_PORT, clientId=998)

            # FIX: Use option_legs.status as source of truth instead of strategy_executions.status
            # This ensures we log snapshots for all positions with OPEN legs, even if
            # strategy_executions.status is incorrectly set to CLOSED
            try:
                dt_legs = dl.DeltaTable(str(self.legs_path))
                legs_df = pl.from_pandas(dt_legs.to_pandas())

                # Get strategies with OPEN legs
                strategies_with_open_legs = legs_df.filter(
                    pl.col("status") == "OPEN"
                )["strategy_execution_id"].unique().to_list()

                if not strategies_with_open_legs:
                    logger.info("No open positions to snapshot")
                    ib.disconnect()
                    return 0

                # Get full position data from repository
                all_positions = self.repo.get_open_positions()
                # Filter to only those with OPEN legs
                open_positions = [
                    pos for pos in all_positions
                    if pos['id'] in strategies_with_open_legs
                ]

            except Exception as e:
                logger.warning(f"Failed to query legs directly, falling back to get_open_positions(): {e}")
                open_positions = self.repo.get_open_positions()

            if not open_positions:
                logger.info("No open positions to snapshot")
                ib.disconnect()
                return 0

            logger.info(f"Found {len(open_positions)} open positions")

            logged = 0
            timestamp = datetime.now()

            for position in open_positions:
                strategy_id = position['id']
                symbol = position['symbol']

                # Fetch live position data from IB
                state = await self._fetch_position_state(ib, position)

                if state:
                    # Get episode ID for this position
                    episode_id = f"{symbol}_{strategy_id}"

                    # Log snapshot
                    await self._write_snapshot(
                        timestamp=timestamp,
                        episode_id=episode_id,
                        position_id=strategy_id,
                        state=state,
                    )
                    logged += 1
                    logger.info(f"✓ Logged snapshot for {symbol} strategy {strategy_id}")

            ib.disconnect()
            logger.info(f"Logged {logged} snapshots")
            return logged

        except Exception as e:
            logger.error(f"Failed to log snapshots: {e}", exc_info=True)
            return 0

    async def _fetch_position_state(self, ib: IB, position: Dict[str, Any]) -> Dict[str, Any]:
        """
        Fetch current position state from IB.

        Returns:
            State dict with Greeks, P&L, etc.
        """
        try:
            legs = position.get('legs', [])
            if not legs:
                return None

            # Calculate net Greeks and P&L
            net_delta = 0.0
            net_gamma = 0.0
            net_theta = 0.0
            net_vega = 0.0
            total_upl = 0.0

            for leg in legs:
                multiplier = -1 if leg['action'] == 'SELL' else 1
                quantity = leg.get('quantity', 1)

                # Use delta from Delta Lake (IB fetch would be too slow for all legs)
                delta = leg.get('delta', 0.0)
                gamma = leg.get('gamma', 0.0)
                theta = leg.get('theta', 0.0)
                vega = leg.get('vega', 0.0)

                net_delta += delta * multiplier * quantity
                net_gamma += gamma * multiplier * quantity
                net_theta += theta * multiplier * quantity
                net_vega += vega * multiplier * quantity

                # Calculate unrealized P&L
                if leg['status'] == 'OPEN':
                    entry_price = leg['entry_price']
                    current_premium = leg.get('current_premium', entry_price)

                    if leg['action'] == 'SELL':
                        # Credit strategy: profit = entry - current
                        upl = (entry_price - current_premium) * 100 * quantity
                    else:
                        # Debit strategy: profit = current - entry
                        upl = (current_premium - entry_price) * 100 * quantity

                    total_upl += upl

            # Calculate entry date
            entry_date = position.get('execution_date', '')
            if isinstance(entry_date, str):
                entry_datetime = datetime.strptime(entry_date, '%Y-%m-%d')
            else:
                entry_datetime = entry_date

            # Calculate days in position
            days_in = (date.today() - entry_datetime.date()).days

            # Calculate DTE (minimum across legs)
            current_dte = min(
                (leg['expiration'] - date.today()).days
                for leg in legs
                if leg['status'] == 'OPEN' and leg.get('expiration')
            )

            # Calculate UPL percent
            total_premium = position.get('total_premium', 1.0)
            upl_percent = (total_upl / total_premium * 100) if total_premium != 0 else 0.0

            return {
                'greeks': {
                    'delta': net_delta,
                    'gamma': net_gamma,
                    'theta': net_theta,
                    'vega': net_vega,
                },
                'upl': total_upl,
                'upl_percent': upl_percent,
                'net_delta': net_delta,
                'net_gamma': net_gamma,
                'net_theta': net_theta,
                'net_vega': net_vega,
                'dte': current_dte,
                'days_in_position': days_in,
                'iv_avg': sum(leg.get('iv', leg.get('delta', 0.2)) for leg in legs) / len(legs),
            }

        except Exception as e:
            logger.error(f"Failed to fetch state for position {position.get('id')}: {e}")
            return None

    async def _write_snapshot(
        self,
        timestamp: datetime,
        episode_id: str,
        position_id: int,
        state: Dict[str, Any],
    ) -> None:
        """Write snapshot to Delta Lake."""
        from deltalake.writer import write_deltalake

        # Get current max snapshot_id to generate next one
        try:
            dt = dl.DeltaTable(str(self.snapshots_path))
            existing_df = pl.from_pandas(dt.to_pandas())
            if not existing_df.is_empty():
                max_id = existing_df['snapshot_id'].max()
                next_id = max_id + 1
            else:
                next_id = 1
        except:
            next_id = 1

        snapshot_data = {
            'snapshot_id': next_id,
            'timestamp': timestamp,
            'episode_id': episode_id,
            'position_id': position_id,
            'state_json': __import__('json').dumps(state),
            'decision_json': __import__('json').dumps({'action': 'HOLD', 'reason': 'Periodic snapshot'}),
            'reward': 0.0,
            'done': False,
            'created_at': timestamp,
        }

        df = pl.DataFrame([snapshot_data])

        write_deltalake(
            str(self.snapshots_path),
            df.to_pandas(),
            mode='append',
        )


async def run_continuous(interval: int = 300):
    """Run snapshot logging continuously."""
    logger.info(f"Starting continuous snapshot logging (interval: {interval}s)")

    snapshot_logger = PositionSnapshotLogger()

    while True:
        try:
            await snapshot_logger.log_snapshots()
            logger.info(f"Waiting {interval}s until next snapshot...")
            await asyncio.sleep(interval)
        except asyncio.CancelledError:
            logger.info("Snapshot logging stopped")
            break
        except Exception as e:
            logger.error(f"Error in snapshot logging loop: {e}", exc_info=True)
            await asyncio.sleep(60)  # Wait 1 minute before retry


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Log position snapshots for dashboard trends"
    )
    parser.add_argument(
        '--continuous',
        action='store_true',
        help='Run continuously (for background service)'
    )
    parser.add_argument(
        '--interval',
        type=int,
        default=300,
        help='Seconds between snapshots (default: 300)'
    )

    args = parser.parse_args()

    if args.continuous:
        await run_continuous(args.interval)
    else:
        snapshot_logger = PositionSnapshotLogger()
        count = await snapshot_logger.log_snapshots()
        print(f"\n✓ Logged {count} snapshots")
        print("\nRefresh your dashboard to see updated trend data.")
        print("\nTo run continuously:")
        print("  python v5/scripts/log_position_snapshots.py --continuous")


if __name__ == "__main__":
    asyncio.run(main())
