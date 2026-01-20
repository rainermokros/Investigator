"""
IB Connection Manager with Auto-Reconnect and Fault Tolerance

This module provides a robust IB connection manager that:
- Connects to IB Gateway with async/await
- Auto-reconnects on disconnect with exponential backoff
- Monitors connection health with heartbeats
- Manages connection pooling
- Handles rate limiting gracefully

Based on ib-async-api expertise skill.
"""

import asyncio
import logging
import random
from datetime import datetime
from typing import Optional, List, Callable
from contextlib import asynccontextmanager

from ib_async import IB, Contract
from ib_async.contract import Stock
from ib_async.wrapper import RequestError

from v5.config.constants import (
    IB_HOST,
    IB_PORT,
    IB_CLIENT_ID_MIN,
    IB_CLIENT_ID_MAX,
    IB_MAX_RETRIES,
    IB_RETRY_DELAY_INITIAL,
    IB_HEARTBEAT_INTERVAL,
    IB_CONNECTION_TIMEOUT,
)
from v5.utils.circuit_breaker import IB_TWS_BREAKER
from v5.utils.retry import async_retry, retry_stats

logger = logging.getLogger(__name__)

# Retry decorator for IB connection
ib_retry = async_retry(
    max_retries=IB_MAX_RETRIES,
    base_delay=IB_RETRY_DELAY_INITIAL,
    max_delay=30.0,
    exception_types=(ConnectionError, OSError, TimeoutError),
)


class IBConnectionManager:
    """
    Manages IB Gateway connection with auto-reconnect and health monitoring.

    Features:
    - Async connection with exponential backoff retry
    - Auto-reconnect on disconnect
    - Heartbeat monitoring (ping every 60 seconds)
    - Connection pool management
    - Health check before operations
    """

    def __init__(
        self,
        host: str = IB_HOST,
        port: int = IB_PORT,
        client_id: Optional[int] = None,
        max_retries: int = IB_MAX_RETRIES,
        retry_delay: float = IB_RETRY_DELAY_INITIAL,
    ):
        """
        Initialize IB connection manager.

        Args:
            host: IB Gateway host
            port: IB Gateway port (4002 for IB Gateway, 7497 for TWS)
            client_id: Client ID (random if None)
            max_retries: Maximum connection retry attempts
            retry_delay: Initial retry delay (seconds)
        """
        self.host = host
        self.port = port
        self.client_id = client_id or random.randint(IB_CLIENT_ID_MIN, IB_CLIENT_ID_MAX)
        self.max_retries = max_retries
        self.retry_delay = retry_delay

        self.ib = IB()
        self._is_connected = False
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._disconnect_callbacks: List[Callable] = []
        self._lock = asyncio.Lock()  # Protect connection state changes

        logger.info(
            f"IBConnectionManager initialized: "
            f"{host}:{port}, client_id={self.client_id}"
        )

    @property
    def is_connected(self) -> bool:
        """Check if IB connection is active."""
        return self._is_connected and self.ib.isConnected()

    async def connect(self) -> bool:
        """
        Connect to IB Gateway with exponential backoff retry and circuit breaker.

        Uses circuit breaker to prevent repeated connection attempts when service is down.

        Returns:
            True if connection successful, False otherwise
        """
        async with self._lock:
            if self.is_connected:
                logger.warning("Already connected to IB Gateway")
                return True

            # Check circuit breaker
            try:
                await IB_TWS_BREAKER._check_state()
            except Exception as e:
                logger.error(f"Circuit breaker is OPEN: {e}")
                return False

            logger.info(f"Connecting to IB Gateway: {self.host}:{self.port} (client_id={self.client_id})")

            for attempt in range(self.max_retries):
                try:
                    # Attempt connection with timeout
                    await asyncio.wait_for(
                        self.ib.connectAsync(
                            self.host,
                            self.port,
                            clientId=self.client_id,
                        ),
                        timeout=IB_CONNECTION_TIMEOUT,
                    )

                    self._is_connected = True
                    logger.info(f"✓ Connected to IB Gateway (attempt {attempt + 1}/{self.max_retries})")

                    # Record success with circuit breaker
                    await IB_TWS_BREAKER.on_success()

                    # Start heartbeat monitoring
                    self._start_heartbeat()

                    return True

                except asyncio.TimeoutError:
                    logger.warning(
                        f"Connection timeout (attempt {attempt + 1}/{self.max_retries})"
                    )
                    await IB_TWS_BREAKER.on_failure(asyncio.TimeoutError("Connection timeout"))
                except ConnectionError as e:
                    logger.error(
                        f"Connection failed (attempt {attempt + 1}/{self.max_retries}): {e}"
                    )
                    await IB_TWS_BREAKER.on_failure(e)
                except Exception as e:
                    logger.error(
                        f"Connection failed (attempt {attempt + 1}/{self.max_retries}): {e}"
                    )
                    await IB_TWS_BREAKER.on_failure(e)

                # Exponential backoff before retry
                if attempt < self.max_retries - 1:
                    delay = self.retry_delay * (2 ** attempt)
                    logger.info(f"Waiting {delay:.1f}s before retry...")
                    await asyncio.sleep(delay)

            logger.error(f"Failed to connect after {self.max_retries} attempts")
            return False

    async def disconnect(self) -> None:
        """
        Disconnect from IB Gateway and cleanup resources.

        Uses lock to prevent race conditions with concurrent connect/disconnect calls.
        """
        async with self._lock:
            logger.info("Disconnecting from IB Gateway...")

            # Stop heartbeat monitoring
            self._stop_heartbeat()

            # Disconnect IB connection
            if self.ib.isConnected():
                self.ib.disconnect()
                logger.info("✓ Disconnected from IB Gateway")

            self._is_connected = False

            # Call disconnect callbacks
            for callback in self._disconnect_callbacks:
                try:
                    callback()
                except Exception as e:
                    logger.error(f"Error in disconnect callback: {e}")

    def _start_heartbeat(self) -> None:
        """Start heartbeat monitoring task."""
        if self._heartbeat_task and not self._heartbeat_task.done():
            return

        self._heartbeat_task = asyncio.create_task(self._heartbeat_monitor())
        logger.info(f"Heartbeat monitoring started (interval={IB_HEARTBEAT_INTERVAL}s)")

    def _stop_heartbeat(self) -> None:
        """Stop heartbeat monitoring task."""
        if self._heartbeat_task and not self._heartbeat_task.done():
            self._heartbeat_task.cancel()
            logger.info("Heartbeat monitoring stopped")

    async def _heartbeat_monitor(self) -> None:
        """
        Monitor connection health with periodic pings.

        If connection is lost, attempt auto-reconnect.
        """
        while self.is_connected:
            try:
                await asyncio.sleep(IB_HEARTBEAT_INTERVAL)

                # Check connection health
                if not self.ib.isConnected():
                    logger.warning("Connection lost detected by heartbeat")
                    await self._handle_disconnect()
                    break

                # Optionally ping server (check reqCurrentTime)
                # This helps detect stale connections
                try:
                    await asyncio.wait_for(
                        self.ib.reqCurrentTimeAsync(),
                        timeout=5.0,
                    )
                    logger.debug("Heartbeat: connection healthy")
                except asyncio.TimeoutError:
                    logger.warning("Heartbeat: timeout checking connection")
                    await self._handle_disconnect()
                    break

            except asyncio.CancelledError:
                # Task was cancelled (normal shutdown)
                break
            except Exception as e:
                logger.error(f"Heartbeat error: {e}")
                await self._handle_disconnect()
                break

    async def _handle_disconnect(self) -> None:
        """
        Handle unexpected disconnect with auto-reconnect.

        Uses lock to prevent race conditions with concurrent connect/disconnect calls.
        Note: This is called from heartbeat monitor, so we use try_acquire to avoid deadlock.
        """
        logger.warning("Handling unexpected disconnect...")

        # Try to acquire lock (non-blocking to avoid deadlock with heartbeat)
        if self._lock.locked():
            # Another operation is handling the connection state
            logger.debug("Connection state change already in progress, skipping disconnect handler")
            return

        async with self._lock:
            self._is_connected = False
            self._stop_heartbeat()

            # Notify callbacks
            for callback in self._disconnect_callbacks:
                try:
                    callback()
                except Exception as e:
                    logger.error(f"Error in disconnect callback: {e}")

        # Attempt auto-reconnect (outside lock to allow concurrent operations)
        logger.info("Attempting auto-reconnect...")
        await self.connect()

    def register_disconnect_callback(self, callback: Callable) -> None:
        """
        Register a callback to be called on disconnect.

        Args:
            callback: Function to call on disconnect
        """
        self._disconnect_callbacks.append(callback)
        logger.debug(f"Registered disconnect callback: {callback.__name__}")

    async def health_check(self) -> bool:
        """
        Check if connection is healthy.

        Returns:
            True if connection is healthy, False otherwise
        """
        if not self.is_connected:
            return False

        try:
            # Quick ping to check connection
            await asyncio.wait_for(
                self.ib.reqCurrentTimeAsync(),
                timeout=5.0,
            )
            return True
        except Exception as e:
            logger.warning(f"Health check failed: {e}")
            return False

    async def ensure_connected(self) -> None:
        """
        Ensure connection is active, reconnect if necessary.

        Raises:
            ConnectionError: If unable to establish connection
        """
        if not await self.health_check():
            logger.warning("Connection unhealthy, attempting reconnect...")
            success = await self.connect()
            if not success:
                raise ConnectionError("Failed to establish IB connection")

    @asynccontextmanager
    async def connection_context(self):
        """
        Context manager for safe connection usage.

        Ensures connection is active before operation and handles errors.

        Usage:
            async with manager.connection_context():
                # Your IB operations here
                await ib.reqHistoricalDataAsync(...)

        Yields:
            IB connection instance
        """
        await self.ensure_connected()
        try:
            yield self.ib
        except RequestError as e:
            if e.code == 162:  # Pacing violation
                logger.warning(f"Rate limit hit: {e}")
            raise
        except Exception as e:
            logger.error(f"Error during IB operation: {e}")
            # Check if connection was lost
            if not self.is_connected:
                logger.warning("Connection lost during operation")
            raise

    async def __aenter__(self):
        """Async context manager entry."""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.disconnect()


# =============================================================================
# Utility Functions
# =============================================================================

async def test_connection(host: str = IB_HOST, port: int = IB_PORT) -> bool:
    """
    Test IB Gateway connection.

    Args:
        host: IB Gateway host
        port: IB Gateway port

    Returns:
        True if connection successful, False otherwise
    """
    manager = IBConnectionManager(host=host, port=port)

    try:
        success = await manager.connect()
        if success:
            logger.info("✓ IB Gateway connection test successful")
            await manager.disconnect()
        return success
    except Exception as e:
        logger.error(f"✗ IB Gateway connection test failed: {e}")
        return False


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    import sys

    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    async def main():
        """Test IB connection."""
        print("=" * 70)
        print("IB Connection Manager - Connection Test")
        print("=" * 70)

        async with IBConnectionManager() as manager:
            if manager.is_connected:
                print("✓ Connected to IB Gateway")

                # Test ping
                server_time = await manager.ib.reqCurrentTimeAsync()
                print(f"✓ Server time: {server_time}")

                # Test stock contract
                stock = Stock("SPY", "SMART", "USD")
                await manager.ib.qualifyContractsAsync(stock)
                print(f"✓ Qualified contract: {stock}")

                await asyncio.sleep(2)  # Keep connection open briefly

                print("✓ All tests passed")
            else:
                print("✗ Failed to connect")
                sys.exit(1)

    asyncio.run(main())
