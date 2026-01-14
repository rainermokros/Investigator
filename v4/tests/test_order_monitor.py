"""
Tests for OrderMonitor

Tests order status monitoring and confirmation tracking.
"""

import pytest
import asyncio
from datetime import datetime

from v4.execution.order_monitor import OrderMonitor


class MockOrderManager:
    """Mock order manager for testing."""

    def __init__(self):
        self.order_statuses = {}

    def set_order_status(self, order_id: str, status: str):
        """Set order status for testing."""
        self.order_statuses[order_id] = status

    async def get_order_status(self, order_id: str) -> str:
        """Get order status."""
        return self.order_statuses.get(order_id, 'SUBMITTED')


class MockConfig:
    """Mock config for testing."""
    pass


@pytest.mark.asyncio
async def test_monitor_order_filled():
    """Test monitoring order that fills immediately."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    # Mock order that fills immediately
    order_mgr.set_order_status('order_123', 'FILLED')

    result = await monitor.monitor_order('order_123', timeout=5.0)

    assert result['status'] == 'FILLED'
    assert result['order_id'] == 'order_123'
    assert result['filled_time'] is not None


@pytest.mark.asyncio
async def test_monitor_order_cancelled():
    """Test monitoring order that gets cancelled."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    # Mock order that gets cancelled
    order_mgr.set_order_status('order_123', 'CANCELLED')

    result = await monitor.monitor_order('order_123', timeout=5.0)

    assert result['status'] == 'CANCELLED'
    assert result['order_id'] == 'order_123'


@pytest.mark.asyncio
async def test_monitor_order_rejected():
    """Test monitoring order that gets rejected."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    # Mock order that gets rejected
    order_mgr.set_order_status('order_123', 'REJECTED')

    result = await monitor.monitor_order('order_123', timeout=5.0)

    assert result['status'] == 'REJECTED'
    assert result['order_id'] == 'order_123'
    assert result['error'] is not None


@pytest.mark.asyncio
async def test_monitor_order_timeout():
    """Test monitoring order that times out."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    # Mock order that stays SUBMITTED (never fills)
    order_mgr.set_order_status('order_123', 'SUBMITTED')

    result = await monitor.monitor_order('order_123', timeout=1.0, check_interval=0.5)

    assert result['status'] == 'TIMEOUT'
    assert result['order_id'] == 'order_123'
    assert 'timeout' in result['error'].lower()


@pytest.mark.asyncio
async def test_monitor_order_pending_then_filled():
    """Test monitoring order that fills after pending."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    # Start with SUBMITTED, then fill after 1 second
    order_mgr.set_order_status('order_123', 'SUBMITTED')

    async def fill_after_delay():
        await asyncio.sleep(0.5)
        order_mgr.set_order_status('order_123', 'FILLED')

    # Start background task to fill order
    asyncio.create_task(fill_after_delay())

    result = await monitor.monitor_order('order_123', timeout=5.0, check_interval=0.3)

    assert result['status'] == 'FILLED'
    assert result['order_id'] == 'order_123'


@pytest.mark.asyncio
async def test_monitor_orders_batch_all_filled():
    """Test monitoring multiple orders that all fill."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    # Mock all orders filled
    order_mgr.set_order_status('order_1', 'FILLED')
    order_mgr.set_order_status('order_2', 'FILLED')
    order_mgr.set_order_status('order_3', 'FILLED')

    results = await monitor.monitor_orders_batch(
        ['order_1', 'order_2', 'order_3'],
        timeout=5.0
    )

    assert len(results) == 3
    assert results['order_1']['status'] == 'FILLED'
    assert results['order_2']['status'] == 'FILLED'
    assert results['order_3']['status'] == 'FILLED'


@pytest.mark.asyncio
async def test_monitor_orders_batch_mixed_statuses():
    """Test monitoring multiple orders with different statuses."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    # Mock different statuses
    order_mgr.set_order_status('order_1', 'FILLED')
    order_mgr.set_order_status('order_2', 'CANCELLED')
    order_mgr.set_order_status('order_3', 'SUBMITTED')  # Will timeout

    results = await monitor.monitor_orders_batch(
        ['order_1', 'order_2', 'order_3'],
        timeout=1.0
    )

    assert len(results) == 3
    assert results['order_1']['status'] == 'FILLED'
    assert results['order_2']['status'] == 'CANCELLED'
    assert results['order_3']['status'] == 'TIMEOUT'


@pytest.mark.asyncio
async def test_monitor_orders_batch_one_error():
    """Test batch monitoring with one order raising an exception."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    # Mock orders
    order_mgr.set_order_status('order_1', 'FILLED')
    order_mgr.set_order_status('order_2', 'FILLED')

    # Make order_3 raise an exception
    original_get_status = order_mgr.get_order_status

    async def get_status_with_error(order_id):
        if order_id == 'order_3':
            raise Exception("Connection error")
        return await original_get_status(order_id)

    order_mgr.get_order_status = get_status_with_error

    results = await monitor.monitor_orders_batch(
        ['order_1', 'order_2', 'order_3'],
        timeout=5.0
    )

    assert len(results) == 3
    assert results['order_1']['status'] == 'FILLED'
    assert results['order_2']['status'] == 'FILLED'
    assert results['order_3']['status'] == 'ERROR'
    assert 'Connection error' in results['order_3']['error']


@pytest.mark.asyncio
async def test_wait_for_fill_success():
    """Test wait_for_fill returns fill price on success."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    order_mgr.set_order_status('order_123', 'FILLED')

    fill_price = await monitor.wait_for_fill('order_123', timeout=5.0)

    assert fill_price is not None
    assert isinstance(fill_price, float)


@pytest.mark.asyncio
async def test_wait_for_fill_timeout():
    """Test wait_for_fill returns None on timeout."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    order_mgr.set_order_status('order_123', 'SUBMITTED')

    fill_price = await monitor.wait_for_fill('order_123', timeout=1.0)

    assert fill_price is None


@pytest.mark.asyncio
async def test_wait_for_fill_cancelled():
    """Test wait_for_fill returns None when order cancelled."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    order_mgr.set_order_status('order_123', 'CANCELLED')

    fill_price = await monitor.wait_for_fill('order_123', timeout=5.0)

    assert fill_price is None


@pytest.mark.asyncio
async def test_wait_for_all_fills_all_filled():
    """Test wait_for_all_fills returns all fill prices."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    order_mgr.set_order_status('order_1', 'FILLED')
    order_mgr.set_order_status('order_2', 'FILLED')
    order_mgr.set_order_status('order_3', 'FILLED')

    fill_prices = await monitor.wait_for_all_fills(
        ['order_1', 'order_2', 'order_3'],
        timeout=5.0
    )

    assert len(fill_prices) == 3
    assert fill_prices['order_1'] is not None
    assert fill_prices['order_2'] is not None
    assert fill_prices['order_3'] is not None


@pytest.mark.asyncio
async def test_wait_for_all_fills_mixed():
    """Test wait_for_all_fills with mixed results."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    order_mgr.set_order_status('order_1', 'FILLED')
    order_mgr.set_order_status('order_2', 'CANCELLED')
    order_mgr.set_order_status('order_3', 'SUBMITTED')

    fill_prices = await monitor.wait_for_all_fills(
        ['order_1', 'order_2', 'order_3'],
        timeout=1.0
    )

    assert len(fill_prices) == 3
    assert fill_prices['order_1'] is not None
    assert fill_prices['order_2'] is None  # Cancelled
    assert fill_prices['order_3'] is None  # Timeout


@pytest.mark.asyncio
async def test_monitor_order_custom_check_interval():
    """Test monitoring with custom check interval."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    order_mgr.set_order_status('order_123', 'FILLED')

    # Use longer check interval
    result = await monitor.monitor_order('order_123', timeout=5.0, check_interval=2.0)

    assert result['status'] == 'FILLED'


@pytest.mark.asyncio
async def test_monitor_order_long_timeout():
    """Test monitoring with long timeout."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    order_mgr.set_order_status('order_123', 'SUBMITTED')

    # Use 60 second timeout (but order never fills)
    import time
    start = time.time()
    result = await monitor.monitor_order('order_123', timeout=1.0)  # Actually use 1s for test speed
    elapsed = time.time() - start

    assert result['status'] == 'TIMEOUT'
    assert elapsed >= 1.0  # Should wait at least timeout


@pytest.mark.asyncio
async def test_monitor_order_exception_handling():
    """Test monitoring handles exceptions gracefully."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    # Make get_order_status raise exception
    async def raise_exception(order_id):
        raise Exception("Network error")

    order_mgr.get_order_status = raise_exception

    result = await monitor.monitor_order('order_123', timeout=5.0)

    assert result['status'] == 'ERROR'
    assert 'Network error' in result['error']


@pytest.mark.asyncio
async def test_monitor_order_zero_timeout():
    """Test monitoring with zero timeout returns immediately."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    order_mgr.set_order_status('order_123', 'SUBMITTED')

    result = await monitor.monitor_order('order_123', timeout=0.1)

    # Should timeout immediately
    assert result['status'] == 'TIMEOUT'


@pytest.mark.asyncio
async def test_monitor_empty_order_list():
    """Test monitoring empty order list."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    results = await monitor.monitor_orders_batch([], timeout=5.0)

    assert len(results) == 0


@pytest.mark.asyncio
async def test_fill_price_included():
    """Test that fill price is included in result for filled orders."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    order_mgr.set_order_status('order_123', 'FILLED')

    result = await monitor.monitor_order('order_123', timeout=5.0)

    assert result['status'] == 'FILLED'
    assert result['fill_price'] is not None
    assert isinstance(result['fill_price'], float)


@pytest.mark.asyncio
async def test_filled_time_set():
    """Test that filled_time is set for filled orders."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    order_mgr.set_order_status('order_123', 'FILLED')

    before = datetime.now()
    result = await monitor.monitor_order('order_123', timeout=5.0)
    after = datetime.now()

    assert result['status'] == 'FILLED'
    assert result['filled_time'] is not None
    assert before <= result['filled_time'] <= after


@pytest.mark.asyncio
async def test_rejected_order_has_error():
    """Test that rejected orders include error message."""
    order_mgr = MockOrderManager()
    config = MockConfig()
    monitor = OrderMonitor(order_mgr, config)

    order_mgr.set_order_status('order_123', 'REJECTED')

    result = await monitor.monitor_order('order_123', timeout=5.0)

    assert result['status'] == 'REJECTED'
    assert result['error'] is not None
    assert isinstance(result['error'], str)
