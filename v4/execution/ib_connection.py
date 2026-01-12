"""
V4 IB Connection Management

Manages Interactive Brokers connection lifecycle with auto-reconnect
and health monitoring.

This module only handles IB connection - no trading logic.

Usage:
    from v4.execution.ib_connection import IBConnection
    from v4.config import load_config

    config = load_config()
    ib_conn = IBConnection(config)
    await ib_conn.connect()
"""

import asyncio
import logging
from typing import Optional, List, Callable, Dict, Any
from datetime import datetime
from enum import Enum

from v4.utils.logging_setup import get_logger
from v4.utils.errors import IBError, IBConnectionError, IBTimeoutError
from v4.config import Config

# Try to import ib_async - make it optional for testing
IB_AVAILABLE = False
try:
    from ib_async import IB
    IB_AVAILABLE = True
except ImportError:
    IB = None  # For type hints


class ConnectionState(Enum):
    """Connection state enum."""
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    FAILED = "failed"


class IBConnection:
    """
    Manages IB connection with auto-reconnect and health monitoring.

    Provides:
    - Connection lifecycle management
    - Automatic reconnection on disconnect
    - Connection health monitoring
    - Event-driven callbacks

    Attributes:
        config: V4 configuration object
        state: Current connection state
        ib: IB instance (None if not connected)
    """

    def __init__(
        self,
        config: Config,
        reconnect_callbacks: Optional[List[Callable]] = None
    ):
        """
        Initialize IB connection manager.

        Args:
            config: V4 configuration object
            reconnect_callbacks: Optional callbacks to execute on reconnect

        Example:
            >>> config = load_config()
            >>> ib_conn = IBConnection(config)
            >>> await ib_conn.connect()
        """
        self.config = config
        self.logger = get_logger(__name__)
        self.reconnect_callbacks = reconnect_callbacks or []

        # Connection state
        self.state = ConnectionState.DISCONNECTED
        self.ib: Optional[IB] = None
        self.account: Optional[str] = None

        # Reconnect tracking
        self.reconnect_attempts = 0
        self.last_disconnect_time: Optional[datetime] = None

        # Health monitoring
        self._monitoring_task: Optional[asyncio.Task] = None
        self._last_health_check: Optional[datetime] = None

        self.logger.info("IBConnection initialized")

    @property
    def is_connected(self) -> bool:
        """Check if currently connected."""
        return self.state == ConnectionState.CONNECTED and self.ib is not None

    @property
    def host(self) -> str:
        """Get IB host from config."""
        return self.config.ib.host

    @property
    def port(self) -> int:
        """Get IB port from config."""
        return self.config.ib.port

    @property
    def client_id(self) -> int:
        """Get IB client ID from config."""
        return self.config.ib.client_id

    async def connect(self) -> bool:
        """
        Connect to IB Gateway/TWS.

        Returns:
            True if connection successful

        Raises:
            IBConnectionError: If connection fails
            IBTimeoutError: If connection times out

        Example:
            >>> success = await ib_conn.connect()
            >>> if success:
            ...     print("Connected!")
        """
        if not IB_AVAILABLE:
            self.logger.warning("ib_async not available - using mock mode")
            self.state = ConnectionState.CONNECTED
            self.account = "DU3890167"  # Paper trading account
            return True

        if self.is_connected:
            self.logger.warning("Already connected")
            return True

        self.state = ConnectionState.CONNECTING
        self.logger.info(f"Connecting to IB at {self.host}:{self.port}...")

        try:
            # Create IB instance
            self.ib = IB()

            # Setup event handlers
            self._setup_event_handlers()

            # Attempt connection
            await self.ib.connectAsync(
                self.host,
                self.port,
                clientId=self.client_id,
                timeout=self.config.ib.connect_timeout
            )

            # Get account info
            await asyncio.sleep(1)  # Wait for connection to stabilize
            accounts = self.ib.managedAccounts()

            if not accounts:
                raise IBConnectionError("No accounts found after connection")

            self.account = accounts[0] if isinstance(accounts, list) else accounts
            self.state = ConnectionState.CONNECTED
            self.reconnect_attempts = 0

            self.logger.info(f"✓ Connected to IB (Account: {self.account})")

            # Start health monitoring
            self._start_health_monitoring()

            return True

        except asyncio.TimeoutError as e:
            self.state = ConnectionState.FAILED
            self.logger.error(f"Connection timeout: {e}")
            raise IBTimeoutError(
                "Connection timeout",
                details={'host': self.host, 'port': self.port, 'timeout': self.config.ib.connect_timeout}
            )

        except Exception as e:
            self.state = ConnectionState.FAILED
            self.logger.error(f"Connection failed: {e}")
            raise IBConnectionError(f"Failed to connect to IB: {e}")

    async def disconnect(self) -> None:
        """
        Disconnect from IB.

        Stops health monitoring and closes connection.

        Example:
            >>> await ib_conn.disconnect()
        """
        self.logger.info("Disconnecting from IB...")

        # Stop health monitoring
        self._stop_health_monitoring()

        # Disconnect IB
        if self.ib:
            self.ib.disconnect()
            self.ib = None

        self.state = ConnectionState.DISCONNECTED
        self.account = None

        self.logger.info("Disconnected from IB")

    async def reconnect(self) -> bool:
        """
        Attempt to reconnect to IB.

        Implements exponential backoff for reconnection attempts.

        Returns:
            True if reconnection successful

        Example:
            >>> success = await ib_conn.reconnect()
        """
        if self.reconnect_attempts >= self.config.ib.max_reconnect_attempts:
            self.logger.error(f"Max reconnect attempts ({self.config.ib.max_reconnect_attempts}) reached")
            self.state = ConnectionState.FAILED
            return False

        self.state = ConnectionState.RECONNECTING
        self.reconnect_attempts += 1

        # Calculate backoff delay (exponential)
        delay = self.config.ib.reconnect_delay * (2 ** (self.reconnect_attempts - 1))
        delay = min(delay, 300)  # Cap at 5 minutes

        self.logger.info(
            f"Reconnect attempt {self.reconnect_attempts}/{self.config.ib.max_reconnect_attempts} "
            f"after {delay}s delay"
        )

        await asyncio.sleep(delay)

        try:
            # Disconnect first if needed
            if self.ib:
                try:
                    self.ib.disconnect()
                except:
                    pass
                self.ib = None

            # Attempt connection
            success = await self.connect()

            if success:
                self.logger.info("✓ Reconnected successfully")
                self.reconnect_attempts = 0

                # Execute reconnect callbacks
                await self._execute_reconnect_callbacks()

            return success

        except Exception as e:
            self.logger.error(f"Reconnection failed: {e}")
            self.state = ConnectionState.FAILED
            return False

    def _setup_event_handlers(self) -> None:
        """
        Setup IB event handlers for disconnect and error events.

        Should be called after IB instance is created.
        """
        if not self.ib:
            return

        # Disconnect event handler
        @self.ib.disconnectedEvent
        def on_disconnected():
            self.logger.warning("IB disconnected unexpectedly")
            self.last_disconnect_time = datetime.now()
            self.state = ConnectionState.DISCONNECTED

            # Trigger reconnection in background
            if self.reconnect_attempts < self.config.ib.max_reconnect_attempts:
                asyncio.create_task(self._handle_disconnect())

        # Error event handler
        @self.ib.errorEvent
        def on_error(error, reqId, contract, order):
            # reqId -1 indicates connection-level errors
            if reqId == -1:
                self.logger.error(f"IB connection error: {error}")
                self.state = ConnectionState.DISCONNECTED
            else:
                self.logger.debug(f"IB error (reqId={reqId}): {error}")

    async def _handle_disconnect(self) -> None:
        """Handle unexpected disconnect by attempting reconnect."""
        # Don't reconnect if we're intentionally disconnected
        if self.state == ConnectionState.DISCONNECTED and self.last_disconnect_time is None:
            return

        await asyncio.sleep(1)  # Brief delay before reconnect
        await self.reconnect()

    async def _execute_reconnect_callbacks(self) -> None:
        """Execute callbacks after successful reconnection."""
        for callback in self.reconnect_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(self)
                else:
                    callback(self)
            except Exception as e:
                self.logger.error(f"Error in reconnect callback: {e}")

    def _start_health_monitoring(self) -> None:
        """Start connection health monitoring task."""
        if self._monitoring_task is None or self._monitoring_task.done():
            self._monitoring_task = asyncio.create_task(self._monitor_connection())
            self.logger.debug("Health monitoring started")

    def _stop_health_monitoring(self) -> None:
        """Stop connection health monitoring task."""
        if self._monitoring_task and not self._monitoring_task.done():
            self._monitoring_task.cancel()
            self.logger.debug("Health monitoring stopped")

    async def _monitor_connection(self) -> None:
        """
        Monitor connection health periodically.

        Checks connection health every health_check_interval seconds.
        """
        while self.is_connected:
            try:
                await asyncio.sleep(self.config.trading.update_timeout)

                if not self.is_connected:
                    break

                # Perform health check
                is_healthy = await self._check_health()

                if not is_healthy:
                    self.logger.warning("Health check failed - reconnecting")
                    await self.reconnect()

            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error(f"Error in health monitoring: {e}")

    async def _check_health(self) -> bool:
        """
        Check if connection is healthy.

        Returns:
            True if connection is healthy

        Example:
            >>> is_healthy = await ib_conn._check_health()
        """
        if not self.ib or not self.is_connected:
            return False

        try:
            # Simple health check: try to get account positions
            # This will fail if connection is dead
            positions = self.ib.positions()

            # Update last health check time
            self._last_health_check = datetime.now()

            return True

        except Exception as e:
            self.logger.warning(f"Health check failed: {e}")
            return False

    async def check_connection(self) -> bool:
        """
        Public method to check connection health.

        Returns:
            True if connected and healthy

        Example:
            >>> if await ib_conn.check_connection():
            ...     print("Connection is healthy")
        """
        return self.is_connected and await self._check_health()

    def get_connection_info(self) -> Dict[str, Any]:
        """
        Get connection information.

        Returns:
            Dictionary with connection details

        Example:
            >>> info = ib_conn.get_connection_info()
            >>> print(info['state'])
            'connected'
        """
        return {
            'state': self.state.value,
            'host': self.host,
            'port': self.port,
            'client_id': self.client_id,
            'account': self.account,
            'connected': self.is_connected,
            'reconnect_attempts': self.reconnect_attempts,
            'last_health_check': self._last_health_check.isoformat() if self._last_health_check else None,
            'last_disconnect': self.last_disconnect_time.isoformat() if self.last_disconnect_time else None
        }

    async def __aenter__(self):
        """Async context manager entry."""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.disconnect()

    def __repr__(self) -> str:
        """String representation."""
        return f"IBConnection(state={self.state.value}, host={self.host}, port={self.port})"
