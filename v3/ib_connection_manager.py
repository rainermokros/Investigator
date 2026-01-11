#!/usr/bin/env python3
"""
V3 IB Connection Manager with Auto-Reconnect

Enhances IB connection with:
- Automatic reconnection on disconnect
- Connection health monitoring
- Position reconciliation
- Event-driven error handling

Usage:
    from v3.ib_connection_manager import IBConnectionManager

    manager = IBConnectionManager(port=4002)
    await manager.connect()

    # Connection is now monitored and will auto-reconnect
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional, Callable, List, Dict
import json

try:
    from ib_async import IB
    from ib_async.contract import Stock
except ImportError:
    raise ImportError("ib_async required. Install with: pip install ib_async")

logger = logging.getLogger(__name__)


class IBConnectionManager:
    """
    Manages IB connection with automatic reconnection and health monitoring.

    Features:
    - Auto-reconnect on disconnect (up to max_attempts)
    - Health monitoring with periodic checks
    - Position reconciliation after reconnect
    - Event-driven error handling
    """

    def __init__(
        self,
        port: int = 4002,
        host: str = '127.0.0.1',
        client_id: int = 1,
        max_reconnect_attempts: int = 5,
        reconnect_delay: int = 10,
        health_check_interval: int = 300,  # 5 minutes
        reconnect_callbacks: Optional[List[Callable]] = None
    ):
        """
        Initialize IB connection manager.

        Args:
            port: IB port (4002 for paper, 7497 for live)
            host: IB host address
            client_id: Client ID for IB connection
            max_reconnect_attempts: Maximum reconnection attempts
            reconnect_delay: Delay between reconnect attempts (seconds)
            health_check_interval: How often to check connection health (seconds)
            reconnect_callbacks: Optional list of callbacks to execute on reconnect
        """
        self.port = port
        self.host = host
        self.client_id = client_id
        self.max_reconnect_attempts = max_reconnect_attempts
        self.reconnect_delay = reconnect_delay
        self.health_check_interval = health_check_interval
        self.reconnect_callbacks = reconnect_callbacks or []

        # IB connection
        self.ib = IB()
        self.connected = False
        self.reconnect_attempts = 0

        # State tracking
        self.account = None
        self.positions_before_disconnect = []
        self.monitoring_task = None

        # Setup event handlers
        self._setup_event_handlers()

    def _setup_event_handlers(self):
        """Setup IB event handlers for disconnect and error events."""
        # Disconnect event handler
        @self.ib.disconnectedEvent
        def on_disconnected():
            logger.warning("IB disconnected unexpectedly")
            self.connected = False
            # Trigger reconnection in background
            asyncio.create_task(self._handle_disconnect())

        # Error event handler
        @self.ib.errorEvent
        def on_error(error, reqId, contract, order):
            if reqId == -1:  # Connection-level error
                logger.error(f"IB connection error: {error}")
                self.connected = False

    async def connect(self) -> bool:
        """
        Connect to IB with automatic retry.

        Returns:
            True if connection successful, False otherwise
        """
        logger.info(f"Connecting to IB at {self.host}:{self.port}")

        try:
            await self.ib.connectAsync(
                self.host,
                self.port,
                clientId=self.client_id,
                timeout=10
            )

            self.connected = True
            self.reconnect_attempts = 0

            # Get account info
            await asyncio.sleep(1)  # Wait for connection to stabilize
            accounts = self.ib.accounts()

            if not accounts:
                logger.error("No accounts found after connection")
                return False

            self.account = accounts[0]
            logger.info(f"✓ Connected to IB (Account: {self.account})")

            # Start health monitoring
            if self.monitoring_task is None or self.monitoring_task.done():
                self.monitoring_task = asyncio.create_task(self._monitor_connection())

            # Store initial positions for reconciliation
            await self._store_positions()

            # Execute reconnect callbacks if this was a reconnection
            if self.reconnect_attempts > 0:
                await self._on_reconnect()

            return True

        except Exception as e:
            logger.error(f"Connection failed: {e}")
            self.connected = False
            return False

    async def _handle_disconnect(self):
        """Handle unexpected disconnect."""
        logger.warning("Handling unexpected disconnect...")

        # Don't attempt reconnect if we're intentionally disconnecting
        if not self.connected:
            return

        # Attempt reconnection
        await self.reconnect()

    async def reconnect(self) -> bool:
        """
        Attempt to reconnect to IB.

        Returns:
            True if reconnection successful, False otherwise
        """
        if self.reconnect_attempts >= self.max_reconnect_attempts:
            logger.error(f"Max reconnect attempts ({self.max_reconnect_attempts}) reached")
            logger.error("Manual intervention required")
            return False

        self.reconnect_attempts += 1
        logger.info(f"Reconnect attempt {self.reconnect_attempts}/{self.max_reconnect_attempts}")

        # Wait before reconnecting
        await asyncio.sleep(self.reconnect_delay)

        # Try to connect
        success = await self.connect()

        if success:
            logger.info("✓ Reconnected successfully")

            # Reconcile positions
            await self._reconcile_positions()

            # Reset reconnect attempts
            self.reconnect_attempts = 0

        return success

    async def _monitor_connection(self):
        """
        Monitor connection health periodically.

        Checks connection every health_check_interval seconds.
        """
        while self.connected:
            try:
                await asyncio.sleep(self.health_check_interval)

                # Check if still connected
                if not self.ib.isConnected():
                    logger.warning("Health check: Connection lost")
                    self.connected = False
                    await self._handle_disconnect()
                    break

                # Verify we can still access account
                try:
                    accounts = self.ib.accounts()
                    if not accounts:
                        logger.warning("Health check: No accounts accessible")
                        self.connected = False
                        await self._handle_disconnect()
                        break

                    logger.debug(f"Health check: Connection OK (Account: {accounts[0]})")

                except Exception as e:
                    logger.warning(f"Health check failed: {e}")
                    self.connected = False
                    await self._handle_disconnect()
                    break

            except Exception as e:
                logger.error(f"Error in health monitoring: {e}")
                break

        logger.info("Health monitoring stopped")

    async def _store_positions(self):
        """Store current positions for reconciliation later."""
        try:
            positions = await self.ib.positionsAsync()
            self.positions_before_disconnect = [
                {
                    'symbol': pos.contract.symbol,
                    'position': pos.position,
                    'avgCost': pos.avgCost,
                    'contract': pos.contract
                }
                for pos in positions
            ]
            logger.debug(f"Stored {len(self.positions_before_disconnect)} positions")
        except Exception as e:
            logger.error(f"Error storing positions: {e}")
            self.positions_before_disconnect = []

    async def _reconcile_positions(self):
        """
        Reconcile positions after reconnection.

        Compares positions before disconnect with current positions.
        Logs any discrepancies.
        """
        logger.info("Reconciling positions after reconnection...")

        try:
            # Get current positions
            current_positions = await self.ib.positionsAsync()

            # Build dict of current positions
            current_pos_dict = {
                pos.contract.symbol: pos.position
                for pos in current_positions
            }

            # Build dict of old positions
            old_pos_dict = {
                pos['symbol']: pos['position']
                for pos in self.positions_before_disconnect
            }

            # Check for discrepancies
            discrepancies = []

            # Symbols in old but not in new (closed externally?)
            for symbol in old_pos_dict:
                if symbol not in current_pos_dict:
                    discrepancies.append({
                        'symbol': symbol,
                        'issue': 'Position missing (possibly closed externally)',
                        'old_position': old_pos_dict[symbol]
                    })

            # Symbols in new but not in old (opened externally?)
            for symbol in current_pos_dict:
                if symbol not in old_pos_dict:
                    discrepancies.append({
                        'symbol': symbol,
                        'issue': 'New position detected (possibly opened externally)',
                        'current_position': current_pos_dict[symbol]
                    })

            # Position size changes
            for symbol in old_pos_dict:
                if symbol in current_pos_dict:
                    if old_pos_dict[symbol] != current_pos_dict[symbol]:
                        discrepancies.append({
                            'symbol': symbol,
                            'issue': 'Position size changed',
                            'old_position': old_pos_dict[symbol],
                            'current_position': current_pos_dict[symbol]
                        })

            if discrepancies:
                logger.warning("Position discrepancies detected:")
                for disc in discrepancies:
                    logger.warning(f"  {disc['symbol']}: {disc['issue']}")
                logger.warning("Please verify positions manually")

                # Save discrepancies to file
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                filename = f'v3/logs/position_discrepancies_{timestamp}.json'
                try:
                    with open(filename, 'w') as f:
                        json.dump({
                            'timestamp': datetime.now().isoformat(),
                            'discrepancies': discrepancies
                        }, f, indent=2)
                    logger.info(f"Discrepancies saved to {filename}")
                except Exception as e:
                    logger.error(f"Could not save discrepancies: {e}")
            else:
                logger.info("✓ Positions reconciled successfully")

        except Exception as e:
            logger.error(f"Error reconciling positions: {e}")

    async def _on_reconnect(self):
        """Execute callbacks after successful reconnection."""
        logger.info("Executing reconnect callbacks...")

        for callback in self.reconnect_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(self)
                else:
                    callback(self)
            except Exception as e:
                logger.error(f"Reconnect callback error: {e}")

    async def disconnect(self):
        """
        Disconnect from IB intentionally.

        Stops health monitoring and disconnects.
        """
        logger.info("Disconnecting from IB...")

        self.connected = False  # Prevent reconnection attempts

        # Stop health monitoring
        if self.monitoring_task and not self.monitoring_task.done():
            self.monitoring_task.cancel()
            try:
                await self.monitoring_task
            except asyncio.CancelledError:
                pass

        # Disconnect from IB
        if self.ib.isConnected():
            await self.ib.disconnectAsync()

        logger.info("✓ Disconnected")

    def is_connected(self) -> bool:
        """Check if currently connected to IB."""
        return self.connected and self.ib.isConnected()

    async def execute_with_connection_check(self, coro, max_retries: int = 3):
        """
        Execute coroutine with connection check and auto-reconnect.

        Args:
            coro: Coroutine to execute
            max_retries: Maximum retry attempts

        Returns:
            Result of coroutine execution

        Raises:
            Exception: If execution fails after max retries
        """
        for attempt in range(max_retries):
            # Check connection
            if not self.is_connected():
                logger.warning(f"Connection check failed (attempt {attempt + 1}/{max_retries})")
                await self.reconnect()

            # Try to execute
            try:
                return await coro
            except Exception as e:
                logger.warning(f"Execution failed (attempt {attempt + 1}): {e}")
                if attempt < max_retries - 1:
                    await self.reconnect()
                else:
                    raise


# Convenience functions for common operations

async def get_qqq_price(manager: IBConnectionManager) -> Optional[float]:
    """
    Get current QQQ price with connection check.

    Args:
        manager: IB connection manager

    Returns:
        Current QQQ price or None if failed
    """
    async def _get_price():
        contract = Stock('QQQ', 'SMART', 'USD')
        [ticker] = await manager.ib.reqTickersAsync(contract)
        price = ticker.marketPrice()

        if price:
            return float(price)
        else:
            raise ValueError("Could not get QQQ price")

    try:
        return await manager.execute_with_connection_check(_get_price())
    except Exception as e:
        logger.error(f"Failed to get QQQ price: {e}")
        return None


async def get_positions(manager: IBConnectionManager) -> List:
    """
    Get current positions with connection check.

    Args:
        manager: IB connection manager

    Returns:
        List of positions or empty list if failed
    """
    async def _get_positions():
        return await manager.ib.positionsAsync()

    try:
        return await manager.execute_with_connection_check(_get_positions())
    except Exception as e:
        logger.error(f"Failed to get positions: {e}")
        return []


# Example usage and testing
async def test_auto_reconnect():
    """Test auto-reconnect functionality."""
    print("Testing IB Auto-Reconnect")
    print("=" * 50)

    # Create manager
    manager = IBConnectionManager(
        port=4002,
        max_reconnect_attempts=3,
        reconnect_delay=5,
        health_check_interval=30  # Check every 30 seconds
        reconnect_callbacks=[
            lambda m: logger.info("Callback: Reconnected successfully!")
        ]
    )

    # Connect
    if await manager.connect():
        print("✓ Connected")

        # Get price
        price = await get_qqq_price(manager)
        if price:
            print(f"✓ QQQ Price: ${price:.2f}")

        # Simulate long-running operation with health checks
        print("\nMonitoring connection for 2 minutes...")
        print("(Try stopping/starting IB Gateway to test auto-reconnect)")

        await asyncio.sleep(120)

        # Disconnect
        await manager.disconnect()
        print("✓ Test complete")
    else:
        print("✗ Connection failed")


if __name__ == '__main__':
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    # Run test
    asyncio.run(test_auto_reconnect())
