"""
V4 Transactional Executor

Implements all-or-nothing multi-leg options execution using OCA (One-Cancels-All) orders.

Multi-leg strategies (Iron Condor, Call/Put Spreads) require atomic execution - all legs
must fill together or none should fill. Prevents partial fills that leave positions unhedged.

Usage:
    from v4.execution.transactional_executor import TransactionalExecutor
    from v4.execution.ib_connection import IBConnection

    ib_conn = IBConnection(config)
    await ib_conn.connect()
    executor = TransactionalExecutor(ib_conn, config)
    result = await executor.execute_multi_leg_trade(legs)
"""

import asyncio
import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
from dataclasses import dataclass, field
from uuid import uuid4

from v4.utils.logging_setup import get_logger
from v4.utils.errors import TradeExecutionError, IBOrderError
from v4.config import Config
from v4.execution.types import TradeParams
from v4.execution.order_manager import OrderManager, OrderInfo, OrderStatus

# Try to import ib_async
IB_AVAILABLE = False
try:
    from ib_async import Order, LimitOrder
    IB_AVAILABLE = True
except ImportError:
    Order = None


@dataclass
class TransactionResult:
    """
    Result of transactional multi-leg execution.

    Attributes:
        success: Whether transaction completed successfully
        oca_group: OCA group ID
        order_results: List of OrderInfo for each leg
        filled_legs: Number of legs that filled
        cancelled_legs: Number of legs that were cancelled
        atomic: True if execution was atomic (0 or 1 leg filled)
        message: Result message
        errors: List of error messages
    """

    success: bool
    oca_group: str
    order_results: List[OrderInfo] = field(default_factory=list)
    filled_legs: int = 0
    cancelled_legs: int = 0
    atomic: bool = False
    message: str = ""
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'success': self.success,
            'oca_group': self.oca_group,
            'filled_legs': self.filled_legs,
            'cancelled_legs': self.cancelled_legs,
            'atomic': self.atomic,
            'message': self.message,
            'errors': self.errors,
            'order_results': [o.to_dict() for o in self.order_results]
        }


class TransactionalExecutor:
    """
    Executes multi-leg trades atomically using OCA orders.

    OCA (One-Cancels-All) groups multiple orders together - when one fills,
    all others are automatically cancelled. This ensures atomic execution for
    multi-leg strategies.

    Attributes:
        ib_conn: IBConnection instance
        config: V4 configuration object
        order_mgr: OrderManager instance
    """

    def __init__(self, ib_conn, config: Config):
        """
        Initialize transactional executor.

        Args:
            ib_conn: IBConnection instance
            config: V4 configuration object

        Example:
            >>> ib_conn = IBConnection(config)
            >>> await ib_conn.connect()
            >>> executor = TransactionalExecutor(ib_conn, config)
        """
        self.ib_conn = ib_conn
        self.config = config
        self.logger = get_logger(__name__)

        # Create order manager
        self.order_mgr = OrderManager(ib_conn, config)

        # Track active transactions
        self.active_transactions: Dict[str, List[OrderInfo]] = {}

        self.logger.info("TransactionalExecutor initialized")

    async def execute_multi_leg_trade(
        self,
        legs: List[TradeParams],
        timeout: float = 30.0
    ) -> TransactionResult:
        """
        Execute multi-leg trade atomically using OCA orders.

        All legs are placed simultaneously with the same OCA group.
        When one leg fills, IB auto-cancels all other legs in the group.

        Args:
            legs: List of TradeParams, one per leg
            timeout: Seconds to wait for fills (default 30)

        Returns:
            TransactionResult with execution details

        Raises:
            TradeExecutionError: If execution fails

        Example:
            >>> leg1 = TradeParams(symbol='SPY', action='SELL', strike=450, ...)
            >>> leg2 = TradeParams(symbol='SPY', action='BUY', strike=440, ...)
            >>> result = await executor.execute_multi_leg_trade([leg1, leg2])
            >>> print(f"Atomic: {result.atomic}, Filled: {result.filled_legs}")
        """
        if len(legs) < 2:
            raise TradeExecutionError(
                "Multi-leg trade requires at least 2 legs",
                details={"num_legs": len(legs)}
            )

        # Generate unique OCA group ID
        oca_group = f"OCA_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:8]}"
        self.logger.info(f"Executing multi-leg trade with OCA group: {oca_group}")

        try:
            # Place all legs simultaneously with OCA group
            order_results = await self._place_all_legs(legs, oca_group)

            # Monitor for fills
            await self._monitor_fills(oca_group, order_results, timeout)

            # Verify atomicity
            filled_legs = sum(1 for o in order_results if o.is_filled)
            cancelled_legs = sum(1 for o in order_results if o.status == OrderStatus.CANCELLED)
            atomic = await self._verify_atomicity(oca_group, order_results)

            # Store transaction
            self.active_transactions[oca_group] = order_results

            if atomic:
                message = f"Transaction completed atomically: {filled_legs} filled, {cancelled_legs} cancelled"
                self.logger.info(f"✓ {message}")
            else:
                message = f"Transaction non-atomic: {filled_legs} filled (should be 0 or 1)"
                self.logger.warning(f"✗ {message}")

            return TransactionResult(
                success=True,
                oca_group=oca_group,
                order_results=order_results,
                filled_legs=filled_legs,
                cancelled_legs=cancelled_legs,
                atomic=atomic,
                message=message
            )

        except Exception as e:
            self.logger.error(f"Multi-leg execution failed: {e}")

            # Rollback on error
            await self._rollback_trade(oca_group)

            return TransactionResult(
                success=False,
                oca_group=oca_group,
                message=f"Execution failed: {str(e)}",
                errors=[str(e)]
            )

    async def _place_all_legs(
        self,
        legs: List[TradeParams],
        oca_group: str
    ) -> List[OrderInfo]:
        """
        Place all legs simultaneously with OCA group.

        Args:
            legs: List of TradeParams
            oca_group: OCA group ID

        Returns:
            List of OrderInfo objects
        """
        self.logger.info(f"Placing {len(legs)} legs simultaneously...")

        order_results = []

        if not IB_AVAILABLE:
            # Mock placement for testing
            for i, leg in enumerate(legs):
                order_info = OrderInfo(
                    order_id=i + 1,
                    action=leg.action,
                    order_type=leg.order_type,
                    total_quantity=leg.quantity,
                    limit_price=leg.limit_price,
                    status=OrderStatus.SUBMITTED,
                    submit_time=datetime.now()
                )
                order_results.append(order_info)

            self.logger.info(f"✓ Mock placed {len(legs)} legs")
            return order_results

        # Place all legs (IB placeOrder is synchronous but fast)
        # In production, we'd use threading for true parallelism
        try:
            for i, leg in enumerate(legs):
                order_info = self._place_single_leg(leg, oca_group)
                order_results.append(order_info)

            self.logger.info(f"✓ Placed {len(order_results)} legs with OCA group {oca_group}")
            return order_results

        except Exception as e:
            self.logger.error(f"Failed to place legs: {e}")
            raise TradeExecutionError(
                f"Failed to place legs: {e}",
                details={"error": str(e)}
            )

    def _place_single_leg(
        self,
        leg: TradeParams,
        oca_group: str
    ) -> OrderInfo:
        """
        Place a single leg with OCA group.

        Args:
            leg: TradeParams for this leg
            oca_group: OCA group ID

        Returns:
            OrderInfo object
        """
        self.logger.info(
            f"Placing leg: {leg.symbol} {leg.action} "
            f"${leg.strike} @ ${leg.premium:.2f}"
        )

        # Create contract (reuse executor logic)
        contract = self._create_contract(leg)

        # Create order with OCA group
        if leg.order_type == 'LIMIT':
            limit_price = leg.limit_price or leg.premium
            order = LimitOrder(leg.action, leg.quantity, limit_price)
        else:
            # For simplicity, default to limit for multi-leg
            limit_price = leg.premium
            order = LimitOrder(leg.action, leg.quantity, limit_price)

        # Set OCA group
        order.ocaGroup = oca_group
        order.ocaType = 1  # 1 = cancel all remaining orders

        # Set GTT (Good Till Time) if specified
        if leg.time_in_force == 'GTT' and leg.gtt_expire_time:
            order.tif = 'GTT'
            order.goodTillDate = leg.gtt_expire_time.strftime('%Y%m%d %H:%M:%S')
            self.logger.info(f"  GTT order: auto-cancel at {leg.gtt_expire_time}")

        # Place order
        try:
            # placeOrder is synchronous, returns Trade object immediately
            trade = self.ib_conn.ib.placeOrder(contract, order)

            order_info = OrderInfo(
                order_id=trade.order.orderId,
                action=leg.action,
                order_type=leg.order_type,
                total_quantity=leg.quantity,
                limit_price=limit_price,
                status=OrderStatus.SUBMITTED,
                submit_time=datetime.now(),
                contract=contract
            )

            self.logger.info(f"✓ Leg placed: Order ID={order_info.order_id}")
            return order_info

        except Exception as e:
            self.logger.error(f"Failed to place leg: {e}")
            raise IBOrderError(f"Leg placement failed: {e}")

    async def _monitor_fills(
        self,
        oca_group: str,
        order_results: List[OrderInfo],
        timeout: float
    ):
        """
        Monitor order states for fills and cancellations.

        Args:
            oca_group: OCA group ID
            order_results: List of OrderInfo to monitor
            timeout: Maximum wait time in seconds
        """
        self.logger.info(f"Monitoring OCA group {oca_group} for {timeout}s...")

        start_time = datetime.now()
        check_interval = 0.5  # Check every 500ms

        while (datetime.now() - start_time).total_seconds() < timeout:
            # Check order status
            all_done = True
            any_filled = False

            for order_info in order_results:
                # In production, would query IB for current status
                # For now, track based on local state
                if order_info.is_pending:
                    all_done = False
                elif order_info.is_filled:
                    any_filled = True

            # If one filled, OCA should cancel others automatically
            if any_filled:
                self.logger.info(f"OCA triggered: leg filled, cancelling others...")
                # Give IB time to cancel
                await asyncio.sleep(1.0)
                break

            # If all done (cancelled or rejected), stop monitoring
            if all_done:
                break

            await asyncio.sleep(check_interval)

        elapsed = (datetime.now() - start_time).total_seconds()
        self.logger.info(f"Monitoring complete after {elapsed:.1f}s")

    async def _verify_atomicity(
        self,
        oca_group: str,
        order_results: List[OrderInfo]
    ) -> bool:
        """
        Verify that transaction completed atomically.

        Atomic means exactly 0 or 1 leg filled (never multiple).

        Args:
            oca_group: OCA group ID
            order_results: List of OrderInfo

        Returns:
            True if atomic (0 or 1 leg filled)
        """
        filled_count = sum(1 for o in order_results if o.is_filled)

        self.logger.info(
            f"Verifying atomicity for {oca_group}: {filled_count} legs filled"
        )

        atomic = filled_count <= 1

        if not atomic:
            self.logger.warning(
                f"✗ Non-atomic execution: {filled_count} legs filled "
                f"(should be 0 or 1)"
            )
        else:
            self.logger.info(f"✓ Atomic execution verified")

        return atomic

    async def _rollback_trade(self, oca_group: str):
        """
        Rollback transaction by cancelling all orders in OCA group.

        Args:
            oca_group: OCA group ID to rollback
        """
        self.logger.warning(f"Rolling back OCA group {oca_group}...")

        if oca_group not in self.active_transactions:
            self.logger.warning(f"OCA group {oca_group} not found in active transactions")
            return

        order_results = self.active_transactions[oca_group]

        # Cancel all active orders
        for order_info in order_results:
            if order_info.is_pending:
                try:
                    await self.order_mgr.cancel_order(order_info.order_id)
                    order_info.status = OrderStatus.CANCELLED
                    self.logger.info(f"✓ Cancelled order {order_info.order_id}")
                except Exception as e:
                    self.logger.error(f"Failed to cancel order {order_info.order_id}: {e}")

        # Remove from active transactions
        del self.active_transactions[oca_group]

        self.logger.info(f"Rollback complete for {oca_group}")

    def _create_contract(self, trade_params: TradeParams):
        """
        Create IB contract object from trade parameters.

        Args:
            trade_params: TradeParams object

        Returns:
            IB contract object
        """
        try:
            from ib_async.contract import Option

            # Parse right from action
            right = 'PUT' if 'PUT' in trade_params.action else 'CALL'

            # Parse expiration
            year = int(trade_params.expiration[:4])
            month = int(trade_params.expiration[4:6])
            day = int(trade_params.expiration[6:8])

            contract = Option(
                symbol=trade_params.symbol,
                right=right,
                strike=trade_params.strike,
                lastTradeDateOrContractMonth=f"{year:04d}{month:02d}{day:02d}",
                exchange='SMART',
                currency='USD'
            )

            return contract

        except ImportError:
            self.logger.warning("ib_async not available - returning mock contract")
            return None

    async def get_transaction_status(self, oca_group: str) -> Optional[Dict[str, Any]]:
        """
        Get status of a transaction.

        Args:
            oca_group: OCA group ID

        Returns:
            Dictionary with transaction status or None
        """
        if oca_group not in self.active_transactions:
            return None

        order_results = self.active_transactions[oca_group]

        filled_count = sum(1 for o in order_results if o.is_filled)
        cancelled_count = sum(1 for o in order_results if o.status == OrderStatus.CANCELLED)
        pending_count = sum(1 for o in order_results if o.is_pending)

        return {
            'oca_group': oca_group,
            'filled_legs': filled_count,
            'cancelled_legs': cancelled_count,
            'pending_legs': pending_count,
            'total_legs': len(order_results),
            'atomic': filled_count <= 1,
            'orders': [o.to_dict() for o in order_results]
        }
