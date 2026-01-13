"""
V4 Trade Executor

Coordinates trade execution with risk validation and order management.

This is the main entry point for executing trades safely.

Usage:
    from v4.execution.executor import TradeExecutor
    from v4.execution.ib_connection import IBConnection

    ib_conn = IBConnection(config)
    executor = TradeExecutor(ib_conn, config)
    result = await executor.execute_trade(trade_params)
"""

import asyncio
import logging
from typing import Dict, Any, Optional, List, Union
from datetime import datetime

from v4.utils.logging_setup import get_logger
from v4.utils.errors import TradeExecutionError, RiskLimitError, TransactionalError
from v4.config import Config

from v4.execution.ib_connection import IBConnection
from v4.execution.order_manager import OrderManager, OrderInfo
from v4.execution.risk_manager import RiskManager
from v4.execution.transactional_executor import TransactionalExecutor
from v4.execution.types import TradeParams, TradeResult


class TradeExecutor:
    """
    Coordinates trade execution with risk checks.

    Combines OrderManager and RiskManager for safe trading.

    Attributes:
        ib_conn: IBConnection instance
        order_mgr: OrderManager instance
        risk_mgr: RiskManager instance
        config: V4 configuration object
    """

    def __init__(self, ib_conn: IBConnection, config: Config):
        """
        Initialize trade executor.

        Args:
            ib_conn: IBConnection instance
            config: V4 configuration object

        Example:
            >>> ib_conn = IBConnection(config)
            >>> await ib_conn.connect()
            >>> executor = TradeExecutor(ib_conn, config)
        """
        self.ib_conn = ib_conn
        self.config = config
        self.logger = get_logger(__name__)

        # Create managers
        self.order_mgr = OrderManager(ib_conn, config)
        self.risk_mgr = RiskManager(ib_conn, config)
        self.transactional_executor = TransactionalExecutor(ib_conn, config)

        # Trade counter
        self._trade_counter = 0

        self.logger.info("TradeExecutor initialized")

    async def execute_trade(
        self,
        trade_params: Union[TradeParams, List[TradeParams]],
        contract: Any = None,
        skip_risk_checks: bool = False
    ) -> TradeResult:
        """
        Execute a trade with full risk validation.

        Args:
            trade_params: TradeParams object (single-leg) or List[TradeParams] (multi-leg)
            contract: IB contract object (optional, will be created if not provided)
            skip_risk_checks: Skip risk validation (for testing)

        Returns:
            TradeResult object

        Raises:
            TradeExecutionError: If execution fails

        Example:
            >>> # Single-leg trade
            >>> params = TradeParams(
            ...     symbol='SPY', action='SELL_PUT', strike=450,
            ...     expiration='20250228', dte=45, premium=1.50
            ... )
            >>> result = await executor.execute_trade(params)
            >>>
            >>> # Multi-leg trade
            >>> leg1 = TradeParams(symbol='SPY', action='SELL', strike=450, ...)
            >>> leg2 = TradeParams(symbol='SPY', action='BUY', strike=440, ...)
            >>> result = await executor.execute_trade([leg1, leg2])
        """

        # Detect multi-leg trade
        if self._detect_multi_leg(trade_params):
            self.logger.info("Multi-leg trade detected, using TransactionalExecutor")
            return await self.execute_multi_leg(trade_params, skip_risk_checks)

        # Single-leg trade
        self.logger.info(
            f"Executing single-leg trade: {trade_params.symbol} {trade_params.action} "
            f"${trade_params.strike} @ ${trade_params.premium:.2f}"
        )

        # Step 1: Risk validation
        if not skip_risk_checks:
            is_valid, errors = await self.risk_mgr.validate_trade(
                symbol=trade_params.symbol,
                action=trade_params.action,
                strike=trade_params.strike,
                dte=trade_params.dte,
                premium=trade_params.premium,
                quantity=trade_params.quantity,
                probability=trade_params.probability
            )

            if not is_valid:
                self.logger.error(f"Risk validation failed: {errors}")
                return TradeResult(
                    success=False,
                    message="Risk validation failed",
                    errors=errors
                )

        # Step 2: Place order
        try:
            order_info = await self._place_order(trade_params, contract)

            # Generate trade ID
            self._trade_counter += 1
            trade_id = f"TRADE_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{self._trade_counter}"

            self.logger.info(f"✓ Trade executed successfully: {trade_id}")

            return TradeResult(
                success=True,
                trade_id=trade_id,
                order_id=order_info.order_id,
                message=f"Order placed successfully",
                order_info=order_info,
                execution_time=datetime.now()
            )

        except Exception as e:
            self.logger.error(f"Trade execution failed: {e}")
            return TradeResult(
                success=False,
                message=f"Execution failed: {str(e)}",
                execution_time=datetime.now()
            )

    async def _place_order(
        self,
        trade_params: TradeParams,
        contract: Any = None
    ) -> OrderInfo:
        """
        Place order based on trade parameters.

        Args:
            trade_params: TradeParams object
            contract: IB contract object

        Returns:
            OrderInfo object
        """
        if contract is None:
            # In production, would create contract here
            contract = self._create_contract(trade_params)

        # Place order based on type
        if trade_params.order_type == 'MARKET':
            order_info = await self.order_mgr.place_market_order(
                contract,
                trade_params.action,
                trade_params.quantity
            )
        elif trade_params.order_type == 'LIMIT':
            limit_price = trade_params.limit_price or trade_params.premium
            order_info = await self.order_mgr.place_limit_order(
                contract,
                trade_params.action,
                trade_params.quantity,
                limit_price
            )
        elif trade_params.order_type == 'STOP':
            if not trade_params.stop_price:
                raise TradeExecutionError("Stop price required for stop orders")
            order_info = await self.order_mgr.place_stop_order(
                contract,
                trade_params.action,
                trade_params.quantity,
                trade_params.stop_price
            )
        else:
            raise TradeExecutionError(f"Unknown order type: {trade_params.order_type}")

        return order_info

    def _create_contract(self, trade_params: TradeParams) -> Any:
        """
        Create IB contract object from trade parameters.

        Args:
            trade_params: TradeParams object

        Returns:
            IB contract object

        Note:
            This is a placeholder - implementation depends on ib_async availability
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

    async def close_position(
        self,
        trade_id: str,
        current_price: float,
        exit_reason: str
    ) -> TradeResult:
        """
        Close a position with exit order.

        Args:
            trade_id: Trade ID to close
            current_price: Current option price
            exit_reason: Reason for exit (TP, SL, Delta, DTE, etc.)

        Returns:
            TradeResult object

        Example:
            >>> result = await executor.close_position(
            ...     'TRADE_20250111_123456_1', 0.75, 'TP'
            ... )
        """
        self.logger.info(f"Closing position {trade_id}: {exit_reason} @ ${current_price:.2f}")

        # In production, would:
        # 1. Get original trade details from database
        # 2. Determine closing order action (opposite of entry)
        # 3. Place closing order
        # 4. Update database with exit info

        # For now, return mock result
        return TradeResult(
            success=True,
            trade_id=trade_id,
            message=f"Position closed: {exit_reason}",
            execution_time=datetime.now()
        )

    async def cancel_order(self, order_id: int) -> bool:
        """
        Cancel an active order.

        Args:
            order_id: Order ID to cancel

        Returns:
            True if cancellation successful

        Example:
            >>> cancelled = await executor.cancel_order(12345)
        """
        self.logger.info(f"Cancelling order {order_id}...")

        success = await self.order_mgr.cancel_order(order_id)

        if success:
            self.logger.info(f"✓ Order {order_id} cancelled")
        else:
            self.logger.warning(f"✗ Failed to cancel order {order_id}")

        return success

    async def modify_order(
        self,
        order_id: int,
        new_quantity: Optional[int] = None,
        new_price: Optional[float] = None
    ) -> bool:
        """
        Modify an active order.

        Args:
            order_id: Order ID to modify
            new_quantity: New quantity
            new_price: New limit/stop price

        Returns:
            True if modification successful

        Example:
            >>> modified = await executor.modify_order(12345, new_quantity=2)
        """
        self.logger.info(f"Modifying order {order_id}...")

        success = await self.order_mgr.modify_order(
            order_id,
            new_quantity=new_quantity,
            new_limit_price=new_price
        )

        if success:
            self.logger.info(f"✓ Order {order_id} modified")
        else:
            self.logger.warning(f"✗ Failed to modify order {order_id}")

        return success

    async def get_execution_summary(self) -> Dict[str, Any]:
        """
        Get summary of recent executions.

        Returns:
            Dictionary with execution statistics

        Example:
            >>> summary = await executor.get_execution_summary()
            >>> print(summary['total_trades'])
        """
        active_orders = self.order_mgr.get_active_orders()

        return {
            'active_orders': len(active_orders),
            'connection_state': self.ib_conn.state.value,
            'connected': self.ib_conn.is_connected,
            'account': self.ib_conn.account,
            'timestamp': datetime.now().isoformat()
        }

    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on execution system.

        Returns:
            Dictionary with health status

        Example:
            >>> health = await executor.health_check()
            >>> print(health['ib_connected'])
        """
        # Check IB connection
        ib_connected = self.ib_conn.is_connected

        if ib_connected:
            is_healthy = await self.ib_conn.check_connection()
        else:
            is_healthy = False

        return {
            'healthy': is_healthy,
            'ib_connected': ib_connected,
            'connection_state': self.ib_conn.state.value,
            'active_orders': len(self.order_mgr.get_active_orders()),
            'timestamp': datetime.now().isoformat()
        }

    def _detect_multi_leg(
        self,
        trade_params: Union[TradeParams, List[TradeParams]]
    ) -> bool:
        """
        Detect if trade_params represents a multi-leg trade.

        Args:
            trade_params: TradeParams or List[TradeParams]

        Returns:
            True if multi-leg trade
        """
        return isinstance(trade_params, list) and len(trade_params) > 1

    async def execute_multi_leg(
        self,
        legs: List[TradeParams],
        skip_risk_checks: bool = False
    ) -> TradeResult:
        """
        Execute multi-leg trade atomically using TransactionalExecutor.

        Args:
            legs: List of TradeParams
            skip_risk_checks: Skip risk validation (for testing)

        Returns:
            TradeResult object

        Raises:
            TransactionalError: If atomic execution fails
        """
        if len(legs) < 2:
            raise TradeExecutionError(
                "Multi-leg trade requires at least 2 legs",
                details={"num_legs": len(legs)}
            )

        self.logger.info(f"Executing multi-leg trade with {len(legs)} legs")

        # Log all legs
        for i, leg in enumerate(legs):
            self.logger.info(
                f"  Leg {i+1}: {leg.symbol} {leg.action} "
                f"${leg.strike} @ ${leg.premium:.2f}"
            )

        # Step 1: Risk validation for all legs
        if not skip_risk_checks:
            self.logger.info("Validating all legs...")
            for i, leg in enumerate(legs):
                is_valid, errors = await self.risk_mgr.validate_trade(
                    symbol=leg.symbol,
                    action=leg.action,
                    strike=leg.strike,
                    dte=leg.dte,
                    premium=leg.premium,
                    quantity=leg.quantity,
                    probability=leg.probability
                )

                if not is_valid:
                    self.logger.error(f"Risk validation failed for leg {i}: {errors}")
                    return TradeResult(
                        success=False,
                        message=f"Risk validation failed for leg {i+1}",
                        errors=errors
                    )

        # Step 2: Execute atomically
        try:
            tx_result = await self.transactional_executor.execute_multi_leg_trade(legs)

            # Check atomicity
            if not tx_result.atomic:
                self.logger.error(
                    f"Non-atomic execution: {tx_result.filled_legs} legs filled"
                )
                raise TransactionalError(
                    f"Non-atomic execution detected",
                    oca_group=tx_result.oca_group,
                    partial_fills=tx_result.filled_legs
                )

            # Generate trade ID
            self._trade_counter += 1
            trade_id = f"MULTILEG_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{self._trade_counter}"

            self.logger.info(
                f"✓ Multi-leg trade executed successfully: {trade_id} "
                f"({tx_result.filled_legs} filled, {tx_result.cancelled_legs} cancelled)"
            )

            # Convert TransactionResult to TradeResult
            # Use first order_id as primary
            primary_order_id = None
            if tx_result.order_results:
                primary_order_id = tx_result.order_results[0].order_id

            return TradeResult(
                success=True,
                trade_id=trade_id,
                order_id=primary_order_id,
                message=tx_result.message,
                execution_time=datetime.now(),
                errors=tx_result.errors
            )

        except TransactionalError as e:
            self.logger.error(f"Transactional execution failed: {e}")
            return TradeResult(
                success=False,
                message=f"Multi-leg execution failed: {str(e)}",
                errors=[str(e)],
                execution_time=datetime.now()
            )

        except Exception as e:
            self.logger.error(f"Multi-leg execution failed: {e}")
            return TradeResult(
                success=False,
                message=f"Execution failed: {str(e)}",
                execution_time=datetime.now()
            )
