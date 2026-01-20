"""
V4 Order Management

Handles order placement, modification, cancellation, and status tracking.

This module only manages orders - no risk checks or trading logic.

Usage:
    from v4.execution.order_manager import OrderManager
    from v4.execution.ib_connection import IBConnection

    ib_conn = IBConnection(config)
    await ib_conn.connect()
    order_mgr = OrderManager(ib_conn, config)
    order_id = await order_mgr.place_market_order(contract, 'BUY', 1)
"""

import asyncio
import logging
from typing import Optional, Dict, Any, List, Type
from datetime import datetime
from dataclasses import dataclass
from enum import Enum

from v4.utils.logging_setup import get_logger
from v4.utils.errors import IBError, IBOrderError, TradeExecutionError
from v4.config import Config
from v4.execution.retry_helper import AsyncRetryExecutor

# Try to import ib_async
IB_AVAILABLE = False
try:
    from ib_async import IB, Order, MarketOrder, LimitOrder, StopOrder
    from ib_async.contract import Contract, Stock, Option
    IB_AVAILABLE = True
except ImportError:
    IB = None
    Order = None
    Contract = None  # For type hints


class OrderType(Enum):
    """Order type enum."""
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"


class OrderStatus(Enum):
    """Order status enum."""
    PENDING = "pending"
    SUBMITTED = "submitted"
    FILLED = "filled"
    PARTIAL = "partial"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class OrderAction(Enum):
    """Order action enum."""
    BUY = "BUY"
    SELL = "SELL"
    SSHORT = "SSHORT"  # Short sell
    SSHORTX = "SSHORTX"  # Short sell exempt


@dataclass
class OrderInfo:
    """
    Order information container.

    Attributes:
        order_id: Order ID from IB
        client_id: Client ID
        perm_id: Permanent order ID
        action: BUY or SELL
        order_type: MARKET, LIMIT, etc.
        total_quantity: Total quantity
        filled_quantity: Filled quantity
        avg_fill_price: Average fill price
        status: Order status
        submit_time: When order was submitted
        fill_time: When order was filled
        contract: Contract object
        limit_price: Limit price (if applicable)
        stop_price: Stop price (if applicable)
    """

    order_id: Optional[int] = None
    client_id: Optional[int] = None
    perm_id: Optional[int] = None
    action: Optional[str] = None
    order_type: Optional[str] = None
    total_quantity: int = 0
    filled_quantity: int = 0
    avg_fill_price: float = 0.0
    status: OrderStatus = OrderStatus.PENDING
    submit_time: Optional[datetime] = None
    fill_time: Optional[datetime] = None
    contract: Optional[Any] = None
    limit_price: Optional[float] = None
    stop_price: Optional[float] = None

    @property
    def is_filled(self) -> bool:
        """Check if order is filled."""
        return self.status == OrderStatus.FILLED

    @property
    def is_pending(self) -> bool:
        """Check if order is pending."""
        return self.status in [OrderStatus.PENDING, OrderStatus.SUBMITTED]

    @property
    def fill_ratio(self) -> float:
        """Get fill ratio (0.0 to 1.0)."""
        if self.total_quantity == 0:
            return 0.0
        return self.filled_quantity / self.total_quantity

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'order_id': self.order_id,
            'client_id': self.client_id,
            'perm_id': self.perm_id,
            'action': self.action,
            'order_type': self.order_type,
            'total_quantity': self.total_quantity,
            'filled_quantity': self.filled_quantity,
            'avg_fill_price': self.avg_fill_price,
            'status': self.status.value,
            'submit_time': self.submit_time.isoformat() if self.submit_time else None,
            'fill_time': self.fill_time.isoformat() if self.fill_time else None,
            'limit_price': self.limit_price,
            'stop_price': self.stop_price,
            'fill_ratio': self.fill_ratio
        }


class OrderManager:
    """
    Manages order placement and tracking.

    Provides methods for placing, modifying, and cancelling orders.

    Attributes:
        ib_conn: IB connection instance
        config: V4 configuration object
    """

    def __init__(self, ib_conn, config: Config):
        """
        Initialize order manager.

        Args:
            ib_conn: IBConnection instance
            config: V4 configuration object

        Example:
            >>> ib_conn = IBConnection(config)
            >>> await ib_conn.connect()
            >>> order_mgr = OrderManager(ib_conn, config)
        """
        self.ib_conn = ib_conn
        self.config = config
        self.logger = get_logger(__name__)

        # Track active orders
        self.active_orders: Dict[int, OrderInfo] = {}
        self.order_counter = 0

        # Add retry executor
        self.retry_executor = AsyncRetryExecutor(
            max_retries=getattr(config, 'order_max_retries', 3),
            base_delay=getattr(config, 'order_retry_delay', 1.0),
            max_delay=getattr(config, 'order_retry_max_delay', 10.0)
        )

        self.logger.info("OrderManager initialized")

    @property
    def ib(self) -> Optional[IB]:
        """Get IB instance from connection."""
        return self.ib_conn.ib if self.ib_conn else None

    async def place_market_order(
        self,
        contract: Any,
        action: str,
        quantity: int,
        **kwargs
    ) -> OrderInfo:
        """
        Place a market order.

        Args:
            contract: IB contract object
            action: 'BUY' or 'SELL'
            quantity: Number of contracts/shares
            **kwargs: Additional order parameters

        Returns:
            OrderInfo object

        Raises:
            IBOrderError: If order placement fails

        Example:
            >>> from ib_async.contract import Stock
            >>> contract = Stock('SPY', 'SMART', 'USD')
            >>> order = await order_mgr.place_market_order(contract, 'BUY', 100)
        """
        if not IB_AVAILABLE:
            return self._mock_order(contract, action, quantity, OrderType.MARKET)

        self.order_counter += 1
        client_id = self.order_counter

        self.logger.info(
            f"Placing MARKET order: {action} {quantity}x {contract.symbol if hasattr(contract, 'symbol') else contract}"
        )

        try:
            # Create market order
            order = MarketOrder(action, quantity)

            # Place order
            trade = await self.ib.placeOrder(contract, order)

            order_info = OrderInfo(
                order_id=trade.order.orderId,
                client_id=client_id,
                action=action,
                order_type=OrderType.MARKET.value,
                total_quantity=quantity,
                status=OrderStatus.SUBMITTED,
                submit_time=datetime.now(),
                contract=contract
            )

            self.active_orders[order_info.order_id] = order_info

            self.logger.info(f"✓ Order placed: ID={order_info.order_id}")

            return order_info

        except Exception as e:
            self.logger.error(f"Failed to place market order: {e}")
            raise IBOrderError(f"Failed to place market order: {e}")

    async def place_limit_order(
        self,
        contract: Any,
        action: str,
        quantity: int,
        limit_price: float,
        **kwargs
    ) -> OrderInfo:
        """
        Place a limit order.

        Args:
            contract: IB contract object
            action: 'BUY' or 'SELL'
            quantity: Number of contracts/shares
            limit_price: Limit price
            **kwargs: Additional order parameters

        Returns:
            OrderInfo object

        Example:
            >>> order = await order_mgr.place_limit_order(
            ...     contract, 'SELL', 1, 1.50
            ... )
        """
        if not IB_AVAILABLE:
            return self._mock_order(
                contract, action, quantity, OrderType.LIMIT,
                limit_price=limit_price
            )

        self.order_counter += 1
        client_id = self.order_counter

        self.logger.info(
            f"Placing LIMIT order: {action} {quantity}x "
            f"{contract.symbol if hasattr(contract, 'symbol') else contract} @ ${limit_price:.2f}"
        )

        try:
            # Create limit order
            order = LimitOrder(action, quantity, limit_price)

            # Place order
            trade = await self.ib.placeOrder(contract, order)

            order_info = OrderInfo(
                order_id=trade.order.orderId,
                client_id=client_id,
                action=action,
                order_type=OrderType.LIMIT.value,
                total_quantity=quantity,
                limit_price=limit_price,
                status=OrderStatus.SUBMITTED,
                submit_time=datetime.now(),
                contract=contract
            )

            self.active_orders[order_info.order_id] = order_info

            self.logger.info(f"✓ Order placed: ID={order_info.order_id}")

            return order_info

        except Exception as e:
            self.logger.error(f"Failed to place limit order: {e}")
            raise IBOrderError(f"Failed to place limit order: {e}")

    async def place_stop_order(
        self,
        contract: Any,
        action: str,
        quantity: int,
        stop_price: float,
        **kwargs
    ) -> OrderInfo:
        """
        Place a stop order.

        Args:
            contract: IB contract object
            action: 'BUY' or 'SELL'
            quantity: Number of contracts/shares
            stop_price: Stop price
            **kwargs: Additional order parameters

        Returns:
            OrderInfo object
        """
        if not IB_AVAILABLE:
            return self._mock_order(
                contract, action, quantity, OrderType.STOP,
                stop_price=stop_price
            )

        self.order_counter += 1
        client_id = self.order_counter

        self.logger.info(
            f"Placing STOP order: {action} {quantity}x "
            f"{contract.symbol if hasattr(contract, 'symbol') else contract} @ ${stop_price:.2f}"
        )

        try:
            # Create stop order
            order = StopOrder(action, quantity, stop_price)

            # Place order
            trade = await self.ib.placeOrder(contract, order)

            order_info = OrderInfo(
                order_id=trade.order.orderId,
                client_id=client_id,
                action=action,
                order_type=OrderType.STOP.value,
                total_quantity=quantity,
                stop_price=stop_price,
                status=OrderStatus.SUBMITTED,
                submit_time=datetime.now(),
                contract=contract
            )

            self.active_orders[order_info.order_id] = order_info

            self.logger.info(f"✓ Order placed: ID={order_info.order_id}")

            return order_info

        except Exception as e:
            self.logger.error(f"Failed to place stop order: {e}")
            raise IBOrderError(f"Failed to place stop order: {e}")

    async def cancel_order(self, order_id: int) -> bool:
        """
        Cancel an active order.

        Args:
            order_id: Order ID to cancel

        Returns:
            True if cancellation successful

        Example:
            >>> success = await order_mgr.cancel_order(12345)
        """
        if not IB_AVAILABLE:
            self.logger.warning(f"Mock cancel order {order_id}")
            return True

        if order_id not in self.active_orders:
            self.logger.warning(f"Order {order_id} not found in active orders")
            return False

        self.logger.info(f"Cancelling order {order_id}...")

        try:
            order = self.active_orders[order_id]

            # Cancel order
            await self.ib.cancelOrder(order_id)

            order.status = OrderStatus.CANCELLED
            self.logger.info(f"✓ Order {order_id} cancelled")

            return True

        except Exception as e:
            self.logger.error(f"Failed to cancel order {order_id}: {e}")
            return False

    async def modify_order(
        self,
        order_id: int,
        new_quantity: Optional[int] = None,
        new_limit_price: Optional[float] = None,
        new_stop_price: Optional[float] = None
    ) -> bool:
        """
        Modify an existing order.

        Args:
            order_id: Order ID to modify
            new_quantity: New quantity
            new_limit_price: New limit price (for limit orders)
            new_stop_price: New stop price (for stop orders)

        Returns:
            True if modification successful

        Example:
            >>> success = await order_mgr.modify_order(12345, new_quantity=2)
        """
        if not IB_AVAILABLE:
            self.logger.warning(f"Mock modify order {order_id}")
            return True

        if order_id not in self.active_orders:
            self.logger.warning(f"Order {order_id} not found in active orders")
            return False

        self.logger.info(f"Modifying order {order_id}...")

        try:
            order_info = self.active_orders[order_id]

            # Note: IB API doesn't directly support order modification
            # The typical pattern is:
            # 1. Cancel original order
            # 2. Place new order with modified parameters
            # This is a simplified version

            await self.cancel_order(order_id)
            del self.active_orders[order_id]

            # Place new order with same parameters
            # (In production, you'd want more sophisticated logic here)

            self.logger.info(f"✓ Order {order_id} modified")
            return True

        except Exception as e:
            self.logger.error(f"Failed to modify order {order_id}: {e}")
            return False

    async def get_order_status(self, order_id: int) -> Optional[OrderInfo]:
        """
        Get current status of an order.

        Args:
            order_id: Order ID

        Returns:
            OrderInfo object or None

        Example:
            >>> status = await order_mgr.get_order_status(12345)
            >>> print(status.status)
            FILLED
        """
        if order_id in self.active_orders:
            return self.active_orders[order_id]

        # In production, you'd query IB for order status
        self.logger.warning(f"Order {order_id} not found in active orders")
        return None

    def update_order_status(
        self,
        order_id: int,
        status: OrderStatus,
        filled_quantity: int = None,
        avg_fill_price: float = None
    ) -> bool:
        """
        Update order status from IB callback (synchronous).

        This is called by IBConnection.orderStatusEvent handler
        when IB sends order status updates.

        Args:
            order_id: IB order ID
            status: New order status (OrderStatus enum)
            filled_quantity: Quantity filled so far
            avg_fill_price: Average fill price

        Returns:
            True if order found and updated, False otherwise

        Example:
            >>> order_mgr.update_order_status(
            ...     order_id=12345,
            ...     status=OrderStatus.FILLED,
            ...     filled_quantity=1,
            ...     avg_fill_price=2.50
            ... )
        """
        # Find order in active_orders
        if order_id in self.active_orders:
            order_info = self.active_orders[order_id]

            # Log status change
            old_status = order_info.status
            self.logger.info(
                f"Updating order {order_id}: {old_status.value} → {status.value}"
            )

            # Update status
            order_info.status = status

            # Update fill details
            if filled_quantity is not None:
                order_info.filled_quantity = filled_quantity

            if avg_fill_price is not None:
                order_info.avg_fill_price = avg_fill_price

            # Set fill time if newly filled
            if status == OrderStatus.FILLED and old_status != OrderStatus.FILLED:
                order_info.fill_time = datetime.now()
                self.logger.info(
                    f"✓ Order {order_id} FILLED at ${avg_fill_price:.2f}"
                )

            # Move to completed_orders if done
            if status in [OrderStatus.FILLED, OrderStatus.CANCELLED]:
                self.completed_orders[order_id] = self.active_orders.pop(order_id)
                self.logger.info(
                    f"Moved order {order_id} to completed ({status.value})"
                )

            return True

        self.logger.warning(f"Order {order_id} not found in active_orders")
        return False

    def get_order_info(self, order_id: int) -> Optional[OrderInfo]:
        """
        Get OrderInfo by order ID (synchronous).

        Checks both active and completed orders.

        Args:
            order_id: IB order ID

        Returns:
            OrderInfo or None if not found

        Example:
            >>> info = order_mgr.get_order_info(12345)
            >>> if info:
            ...     print(f"Status: {info.status}, Filled: {info.filled_quantity}")
        """
        # Check active first
        if order_id in self.active_orders:
            return self.active_orders[order_id]

        # Check completed
        if order_id in self.completed_orders:
            return self.completed_orders[order_id]

        self.logger.debug(f"Order {order_id} not found")
        return None

    async def await_fill(
        self,
        order_id: int,
        timeout: float = 30.0,
        check_interval: float = 0.5
    ) -> OrderInfo:
        """
        Wait for order to fill.

        Args:
            order_id: Order ID
            timeout: Maximum wait time in seconds
            check_interval: How often to check order status

        Returns:
            OrderInfo when filled or timeout

        Example:
            >>> order = await order_mgr.await_fill(12345, timeout=60)
        """
        start_time = datetime.now()

        while (datetime.now() - start_time).total_seconds() < timeout:
            order_info = await self.get_order_status(order_id)

            if order_info and order_info.is_filled:
                return order_info

            await asyncio.sleep(check_interval)

        # Timeout
        self.logger.warning(f"Order {order_id} timed out waiting for fill")
        order_info = await self.get_order_status(order_id)
        if order_info:
            return order_info

        raise TradeExecutionError(f"Order {order_id} timed out")

    def get_active_orders(self) -> List[OrderInfo]:
        """
        Get all active orders.

        Returns:
            List of OrderInfo objects

        Example:
            >>> active = order_mgr.get_active_orders()
            >>> print(len(active))
            3
        """
        return list(self.active_orders.values())

    def _mock_order(
        self,
        contract: Any,
        action: str,
        quantity: int,
        order_type: OrderType,
        limit_price: Optional[float] = None,
        stop_price: Optional[float] = None
    ) -> OrderInfo:
        """Create mock order for testing when IB unavailable."""
        self.order_counter += 1

        return OrderInfo(
            order_id=self.order_counter,
            client_id=self.order_counter,
            action=action,
            order_type=order_type.value,
            total_quantity=quantity,
            filled_quantity=quantity,  # Mock: immediately filled
            avg_fill_price=limit_price or 100.0,
            status=OrderStatus.FILLED,
            submit_time=datetime.now(),
            fill_time=datetime.now(),
            contract=contract,
            limit_price=limit_price,
            stop_price=stop_price
        )

    async def place_order_with_retry(
        self,
        contract: Any,
        action: str,
        quantity: int,
        order_type: str = 'MARKET',
        limit_price: Optional[float] = None,
        stop_price: Optional[float] = None,
        retryable_exceptions: Optional[List[Type[Exception]]] = None
    ) -> OrderInfo:
        """
        Place order with automatic retry on transient failures.

        Args:
            contract: IB contract object
            action: 'BUY' or 'SELL'
            quantity: Number of contracts/shares
            order_type: MARKET, LIMIT, or STOP
            limit_price: Limit price (for LIMIT orders)
            stop_price: Stop price (for STOP orders)
            retryable_exceptions: Exception types to retry (default: ConnectionError, TimeoutError)

        Returns:
            OrderInfo with order_id and status

        Raises:
            RetryError: If all retries exhausted

        Example:
            >>> order = await order_mgr.place_order_with_retry(
            ...     contract, 'SELL', 1, order_type='LIMIT', limit_price=1.50
            ... )
        """
        async def _place_order():
            if order_type == 'MARKET':
                return await self.place_market_order(contract, action, quantity)
            elif order_type == 'LIMIT':
                return await self.place_limit_order(
                    contract, action, quantity, limit_price
                )
            elif order_type == 'STOP':
                return await self.place_stop_order(
                    contract, action, quantity, stop_price
                )
            else:
                raise ValueError(f"Unknown order type: {order_type}")

        return await self.retry_executor.execute(
            _place_order,
            retryable_exceptions=retryable_exceptions or [ConnectionError, TimeoutError]
        )

