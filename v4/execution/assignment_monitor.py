"""
V4 Assignment Monitor

Monitors option positions for assignment and auto-closes strategies to prevent
naked positions that would require massive margin.

Assignment Risk:
- If short option leg gets assigned (especially on ITM options), you end up with
  a stock position that's not hedged
- This creates naked calls/puts on the other legs
- Margin requirement explodes (can be 10x-20x original margin)

Solution:
- Monitor all open strategy positions
- Detect assignments (position changes from option to stock)
- Immediately close entire strategy (all legs) to prevent naked positions
- Alert user to assignment event

Usage:
    from v4.execution.assignment_monitor import AssignmentMonitor
    from v4.execution.ib_connection import IBConnection

    ib_conn = IBConnection(config)
    await ib_conn.connect()

    monitor = AssignmentMonitor(ib_conn, config)
    await monitor.start()

    # Monitor detects assignments and auto-closes strategies
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
from dataclasses import dataclass

from v4.utils.logging_setup import get_logger
from v4.config import Config
from v4.data.strategy_logger import StrategyLogger


@dataclass
class PositionSnapshot:
    """
    Snapshot of a position at a point in time.

    Attributes:
        strategy_id: Strategy execution ID
        symbol: Underlying symbol
        legs: List of leg positions
        timestamp: When snapshot was taken
    """
    strategy_id: int
    symbol: str
    legs: List[Dict[str, Any]]
    timestamp: datetime


class AssignmentMonitor:
    """
    Monitors strategy positions for assignment and auto-closes on detection.

    How it works:
    1. Takes snapshot of all open strategy positions every 60 seconds
    2. Compares current positions to previous snapshot
    3. Detects assignment when:
       - Option position disappears (assigned/exercised)
       - Stock position appears (from assignment)
       - Position quantity changes unexpectedly
    4. Auto-closes entire strategy (all legs) to prevent naked positions
    5. Logs assignment event and alerts user

    Attributes:
        ib_conn: IBConnection instance
        config: V4 configuration object
        logger_db: StrategyLogger instance
        snapshots: Dict of strategy_id -> PositionSnapshot
        monitoring: Whether monitor is running
    """

    def __init__(self, ib_conn, config: Config):
        """
        Initialize assignment monitor.

        Args:
            ib_conn: IBConnection instance
            config: V4 configuration object

        Example:
            >>> monitor = AssignmentMonitor(ib_conn, config)
            >>> await monitor.start()
        """
        self.ib_conn = ib_conn
        self.config = config
        self.logger = get_logger(__name__)
        self.logger_db = StrategyLogger()

        self.snapshots: Dict[int, PositionSnapshot] = {}
        self.monitoring = False
        self._monitor_task: Optional[asyncio.Task] = None

        self.logger.info("AssignmentMonitor initialized")

    async def start(self, check_interval: float = 60.0):
        """
        Start monitoring for assignments.

        Args:
            check_interval: Seconds between position checks (default 60)

        Example:
            >>> await monitor.start(check_interval=30)  # Check every 30 seconds
        """
        if self.monitoring:
            self.logger.warning("Assignment monitor already running")
            return

        self.monitoring = True
        self.logger.info(f"Starting assignment monitor (interval: {check_interval}s)")

        # Take initial snapshot
        await self._take_snapshots()

        # Start monitoring loop
        self._monitor_task = asyncio.create_task(
            self._monitor_loop(check_interval)
        )

    async def stop(self):
        """Stop monitoring for assignments."""
        if not self.monitoring:
            return

        self.monitoring = False

        if self._monitor_task and not self._monitor_task.done():
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass

        self.logger.info("Assignment monitor stopped")

    async def _monitor_loop(self, check_interval: float):
        """
        Monitoring loop - checks for assignments periodically.

        Args:
            check_interval: Seconds between checks
        """
        while self.monitoring:
            try:
                await asyncio.sleep(check_interval)

                if not self.monitoring:
                    break

                # Check for assignments
                await self._check_assignments()

            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error(f"Error in assignment monitor loop: {e}")
                # Continue monitoring despite errors

    async def _take_snapshots(self):
        """Take snapshots of all open strategy positions."""
        self.logger.info("Taking position snapshots...")

        # Get all open strategies from database
        open_strategies = self.logger_db.get_open_strategies()

        for strategy in open_strategies:
            strategy_id = strategy['id']
            symbol = strategy['symbol']

            # Get current position from IB
            current_position = await self._get_current_position(symbol, strategy_id)

            # Create snapshot
            snapshot = PositionSnapshot(
                strategy_id=strategy_id,
                symbol=symbol,
                legs=current_position,
                timestamp=datetime.now()
            )

            self.snapshots[strategy_id] = snapshot

        self.logger.info(f"Snapshots taken for {len(self.snapshots)} strategies")

    async def _get_current_position(
        self,
        symbol: str,
        strategy_id: int
    ) -> List[Dict[str, Any]]:
        """
        Get current position for a strategy from IB.

        Args:
            symbol: Underlying symbol
            strategy_id: Strategy execution ID

        Returns:
            List of leg positions
        """
        if not self.ib_conn.is_connected:
            self.logger.warning("IB not connected - cannot get positions")
            return []

        try:
            # Get positions from IB
            positions = self.ib_conn.ib.positions()

            # Filter positions for this symbol/strategy
            strategy_positions = []
            for pos in positions:
                if pos.contract.symbol == symbol:
                    strategy_positions.append({
                        'conId': pos.contract.conId,
                        'symbol': pos.contract.symbol,
                        'right': getattr(pos.contract, 'right', 'STOCK'),
                        'strike': getattr(pos.contract, 'strike', 0),
                        'quantity': pos.position,
                        'avgCost': pos.avgCost
                    })

            return strategy_positions

        except Exception as e:
            self.logger.error(f"Error getting position for {symbol}: {e}")
            return []

    async def _check_assignments(self):
        """Check for assignment by comparing current positions to snapshots."""
        for strategy_id, snapshot in self.snapshots.items():
            try:
                # Get current position
                current_position = await self._get_current_position(
                    snapshot.symbol,
                    strategy_id
                )

                # Compare to snapshot
                assignment_detected = self._detect_assignment(
                    snapshot.legs,
                    current_position
                )

                if assignment_detected:
                    self.logger.error(
                        f"ASSIGNMENT DETECTED for strategy {strategy_id} ({snapshot.symbol})! "
                        "Auto-closing strategy to prevent naked position."
                    )

                    # Auto-close the strategy
                    await self._auto_close_strategy(strategy_id, snapshot.symbol)

                    # Remove from monitoring
                    del self.snapshots[strategy_id]

            except Exception as e:
                self.logger.error(f"Error checking strategy {strategy_id}: {e}")

    def _detect_assignment(
        self,
        previous_legs: List[Dict[str, Any]],
        current_legs: List[Dict[str, Any]]
    ) -> bool:
        """
        Detect if assignment occurred by comparing positions.

        Assignment indicators:
        1. Option position disappeared (went to 0)
        2. Stock position appeared (wasn't there before)
        3. Position quantity changed dramatically

        Args:
            previous_legs: Previous position legs
            current_legs: Current position legs

        Returns:
            True if assignment detected
        """
        # Create maps by conId for comparison
        prev_map = {leg['conId']: leg for leg in previous_legs}
        curr_map = {leg['conId']: leg for leg in current_legs}

        # Check for disappeared options
        for con_id, prev_leg in prev_map.items():
            if prev_leg['right'] in ['CALL', 'PUT']:  # Option position
                if con_id not in curr_map:
                    # Option position disappeared - likely assigned
                    self.logger.warning(
                        f"Option position disappeared: conId={con_id}, "
                        f"prev_qty={prev_leg['quantity']}"
                    )
                    return True

                # Check for quantity change
                curr_leg = curr_map[con_id]
                qty_change = abs(curr_leg['quantity'] - prev_leg['quantity'])
                if qty_change > 0:
                    self.logger.warning(
                        f"Position quantity changed: conId={con_id}, "
                        f"prev_qty={prev_leg['quantity']}, curr_qty={curr_leg['quantity']}"
                    )
                    return True

        # Check for appeared stock
        for con_id, curr_leg in curr_map.items():
            if curr_leg['right'] == 'STOCK':  # Stock position
                if con_id not in prev_map:
                    # Stock position appeared - likely from assignment
                    self.logger.warning(
                        f"Stock position appeared: conId={con_id}, "
                        f"qty={curr_leg['quantity']}"
                    )
                    return True

        return False

    async def _auto_close_strategy(self, strategy_id: int, symbol: str):
        """
        Auto-close a strategy to prevent naked position.

        Closes all legs of the strategy immediately at market price.

        Args:
            strategy_id: Strategy execution ID
            symbol: Underlying symbol
        """
        self.logger.error(f"Auto-closing strategy {strategy_id} ({symbol})...")

        try:
            # Get strategy legs from database
            strategy = self.logger_db.get_strategy_by_id(strategy_id)

            if not strategy:
                self.logger.error(f"Strategy {strategy_id} not found in database")
                return

            legs = strategy.get('legs', [])

            # Close each leg at market
            for leg in legs:
                await self._close_leg(leg, symbol)

            # Update strategy status in database
            self.logger_db.update_strategy_status(
                strategy_id=strategy_id,
                status='CLOSED_ON_ASSIGNMENT',
                close_reason='Assignment detected - auto-closed to prevent naked position'
            )

            self.logger.info(f"✓ Strategy {strategy_id} closed successfully")

        except Exception as e:
            self.logger.error(f"Failed to auto-close strategy {strategy_id}: {e}")

    async def _close_leg(self, leg: Dict[str, Any], symbol: str):
        """
        Close a single leg at market.

        Args:
            leg: Leg dict with action, right, strike, etc.
            symbol: Underlying symbol
        """
        if not self.ib_conn.is_connected:
            self.logger.error("IB not connected - cannot close leg")
            return

        try:
            from ib_async import Order, MarketOrder
            from ib_async.contract import Option

            # Create contract
            right = leg.get('right', 'CALL')
            strike = leg.get('strike', 0.0)
            expiration = leg.get('expiration', '').replace('-', '')

            contract = Option(
                symbol=symbol,
                right=right,
                strike=strike,
                lastTradeDateOrContractMonth=expiration,
                exchange='SMART',
                currency='USD'
            )

            # Reverse the action for closing
            original_action = leg.get('action', 'BUY')
            close_action = 'BUY' if original_action == 'SELL' else 'SELL'
            quantity = leg.get('quantity', 1)

            # Create market order (immediate fill)
            order = MarketOrder(close_action, quantity)

            # Place order
            trade = self.ib_conn.ib.placeOrder(contract, order)

            self.logger.info(
                f"Closed leg: {close_action} {symbol} {right} ${strike} "
                f"(Order ID: {trade.order.orderId})"
            )

        except Exception as e:
            self.logger.error(f"Failed to close leg: {e}")
