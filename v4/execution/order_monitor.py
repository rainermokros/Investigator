"""
V4 Order Monitor

Monitor order status and track confirmations for submitted orders.

Usage:
    from v4.execution.order_monitor import OrderMonitor

    monitor = OrderMonitor(order_manager, config)
    result = await monitor.monitor_order('order_123', timeout=30.0)
    if result['status'] == 'FILLED':
        print(f"Filled at {result['fill_price']}")
"""

from typing import Dict, List, Optional, Any
import asyncio
from datetime import datetime
import logging


class OrderMonitor:
    """
    Monitor order status and confirmations.

    Tracks submitted orders until they are filled, cancelled, or timeout.
    Supports monitoring single orders or batches in parallel.

    Attributes:
        order_manager: OrderManager instance for querying order status
        config: V4 configuration object
        monitored_orders: Dict of currently monitored orders
    """

    def __init__(self, order_manager, config):
        """
        Initialize order monitor.

        Args:
            order_manager: OrderManager instance for order queries
            config: V4 configuration object
        """
        self.order_manager = order_manager
        self.config = config
        self.monitored_orders: Dict[str, dict] = {}
        self.logger = logging.getLogger(__name__)

    async def monitor_order(
        self,
        order_id: str,
        timeout: float = 30.0,
        check_interval: float = 1.0
    ) -> Dict[str, Any]:
        """
        Monitor order until filled, cancelled, or timeout.

        Args:
            order_id: IB order ID to monitor
            timeout: Maximum time to wait (seconds)
            check_interval: Check status every N seconds

        Returns:
            {
                'order_id': str,
                'status': 'FILLED' | 'CANCELLED' | 'SUBMITTED' | 'REJECTED' | 'TIMEOUT',
                'fill_price': float (if filled),
                'filled_time': datetime (if filled),
                'error': str (if rejected or timeout)
            }

        Example:
            >>> result = await monitor.monitor_order('12345', timeout=30.0)
            >>> if result['status'] == 'FILLED':
            ...     print(f"Filled at ${result['fill_price']}")
        """
        start_time = datetime.now()
        self.logger.info(f"Monitoring order {order_id} (timeout={timeout}s)")

        try:
            while (datetime.now() - start_time).total_seconds() < timeout:
                # Check order status
                status = await self.order_manager.get_order_status(order_id)

                if status in ['FILLED', 'CANCELLED', 'REJECTED']:
                    self.logger.info(f"Order {order_id} {status}")
                    return self._build_result(order_id, status)

                # Wait before next check
                await asyncio.sleep(check_interval)

            # Timeout reached
            self.logger.warning(f"Order {order_id} timed out after {timeout}s")
            return {
                'order_id': order_id,
                'status': 'TIMEOUT',
                'error': f'Order not filled within {timeout}s'
            }

        except Exception as e:
            self.logger.error(f"Error monitoring order {order_id}: {e}")
            return {
                'order_id': order_id,
                'status': 'ERROR',
                'error': str(e)
            }

    async def monitor_orders_batch(
        self,
        order_ids: List[str],
        timeout: float = 30.0
    ) -> Dict[str, Dict[str, Any]]:
        """
        Monitor multiple orders in parallel.

        Args:
            order_ids: List of order IDs to monitor
            timeout: Maximum time to wait for each order

        Returns:
            {order_id: result_dict} mapping

        Example:
            >>> results = await monitor.monitor_orders_batch(
            ...     ['12345', '12346', '12347'],
            ...     timeout=30.0
            ... )
            >>> for order_id, result in results.items():
            ...     print(f"{order_id}: {result['status']}")
        """
        self.logger.info(f"Monitoring {len(order_ids)} orders in parallel")

        tasks = [
            self.monitor_order(oid, timeout)
            for oid in order_ids
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        return {
            order_id: result if not isinstance(result, Exception) else {
                'order_id': order_id,
                'status': 'ERROR',
                'error': str(result)
            }
            for order_id, result in zip(order_ids, results)
        }

    async def wait_for_fill(
        self,
        order_id: str,
        timeout: float = 30.0,
        check_interval: float = 0.5
    ) -> Optional[float]:
        """
        Wait for order to fill and return fill price.

        Simplified version that returns fill price or None.

        Args:
            order_id: IB order ID to monitor
            timeout: Maximum time to wait (seconds)
            check_interval: Check status every N seconds

        Returns:
            Fill price if filled, None otherwise
        """
        result = await self.monitor_order(order_id, timeout, check_interval)

        if result['status'] == 'FILLED':
            return result.get('fill_price')
        else:
            return None

    async def wait_for_all_fills(
        self,
        order_ids: List[str],
        timeout: float = 30.0
    ) -> Dict[str, Optional[float]]:
        """
        Wait for all orders to fill and return fill prices.

        Args:
            order_ids: List of order IDs to monitor
            timeout: Maximum time to wait for each order

        Returns:
            {order_id: fill_price or None} mapping
        """
        results = await self.monitor_orders_batch(order_ids, timeout)

        return {
            order_id: result.get('fill_price') if result['status'] == 'FILLED' else None
            for order_id, result in results.items()
        }

    def _build_result(self, order_id: str, status: str) -> Dict[str, Any]:
        """
        Build result dict for order.

        Args:
            order_id: Order ID
            status: Order status (FILLED, CANCELLED, REJECTED)

        Returns:
            Result dictionary
        """
        result = {
            'order_id': order_id,
            'status': status,
            'fill_price': None,
            'filled_time': None,
            'error': None
        }

        # Add fill details if filled
        if status == 'FILLED':
            result['filled_time'] = datetime.now()

            # TODO: Query order_manager for fill price
            # For now, use mock value
            result['fill_price'] = self._get_fill_price(order_id)

        # Add error message if rejected
        if status == 'REJECTED':
            result['error'] = self._get_rejection_reason(order_id)

        return result

    def _get_fill_price(self, order_id: str) -> Optional[float]:
        """
        Get fill price for order.

        TODO: Query order_manager for real fill price
        """
        # Mock implementation
        return 2.50

    def _get_rejection_reason(self, order_id: str) -> Optional[str]:
        """
        Get rejection reason for order.

        TODO: Query order_manager for real rejection reason
        """
        # Mock implementation
        return "Order rejected by IB"
