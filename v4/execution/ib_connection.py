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
from v4.utils.rate_limiter import RateLimiter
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

    Class Constants:
        DEFAULT_HOST: Default IB host (127.0.0.1)
        PAPER_PORT: Paper trading port (4002)
        LIVE_PORT: Live trading port (7497)
        DEFAULT_CLIENT_ID: Default client ID (1)
        CONNECT_TIMEOUT: Default connection timeout (30 seconds)
        RECONNECT_DELAY: Initial reconnect delay (5 seconds)
        MAX_RECONNECT_ATTEMPTS: Maximum reconnect attempts (3)
    """

    # IB Connection Constants
    DEFAULT_HOST = "127.0.0.1"
    PAPER_PORT = 4002
    LIVE_PORT = 7497
    DEFAULT_CLIENT_ID = 1
    CONNECT_TIMEOUT = 30
    RECONNECT_DELAY = 5
    MAX_RECONNECT_ATTEMPTS = 3

    def __init__(
        self,
        config: Config,
        reconnect_callbacks: Optional[List[Callable]] = None,
        client_id: Optional[int] = None
    ):
        """
        Initialize IB connection manager.

        Args:
            config: V4 configuration object
            reconnect_callbacks: Optional callbacks to execute on reconnect
            client_id: Optional client ID (overrides config)

        Example:
            >>> config = load_config()
            >>> ib_conn = IBConnection(config)
            >>> await ib_conn.connect()
        """
        self.config = config
        self.logger = get_logger(__name__)
        self.reconnect_callbacks = reconnect_callbacks or []
        self._override_client_id = client_id  # Store override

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

        # Rate limiting
        self.rate_limiter: Optional[RateLimiter] = None
        self._initialize_rate_limiter()

        # Order manager (for tracking order status via callbacks)
        # Initialized lazily when needed to avoid circular imports
        self.order_manager = None

        self.logger.info("IBConnection initialized")

    def _initialize_rate_limiter(self) -> None:
        """
        Initialize rate limiter based on configuration.

        Only creates rate limiter if rate limiting is enabled in config.
        """
        # Check if rate limiting is enabled
        if not hasattr(self.config, 'rate_limit'):
            self.logger.debug("Rate limiting not configured - disabled")
            return

        rate_limit_config = self.config.rate_limit

        if not getattr(rate_limit_config, 'enabled', False):
            self.logger.debug("Rate limiting disabled in config")
            return

        # Get rate limit parameters
        requests_per_second = getattr(rate_limit_config, 'requests_per_second', 5)
        burst_capacity = getattr(rate_limit_config, 'burst_capacity', 10)

        # Create rate limiter
        self.rate_limiter = RateLimiter(
            requests_per_second=requests_per_second,
            burst_capacity=burst_capacity
        )

        self.logger.info(
            f"Rate limiting enabled: {requests_per_second} req/s, "
            f"burst capacity {burst_capacity}"
        )

    async def _rate_limit_request(self) -> None:
        """
        Apply rate limiting before making IB API request.

        Blocks if rate limit would be exceeded. Logs wait times.
        Health checks are exempt from rate limiting for fast detection.
        """
        if self.rate_limiter is None:
            return

        # Acquire token from rate limiter
        await self.rate_limiter.acquire()

    def _handle_rate_limit_error(self, error_code: int, error_msg: str) -> None:
        """
        Handle rate limit errors by auto-reducing rate limit.

        Args:
            error_code: IB error code (321, 162, or 200)
            error_msg: Error message from IB
        """
        if self.rate_limiter is None:
            self.logger.warning(
                f"Rate limit error detected (code {error_code}) but rate limiting disabled: {error_msg}"
            )
            return

        # Check if auto-adjust is enabled
        if not hasattr(self.config, 'rate_limit'):
            return

        rate_limit_config = self.config.rate_limit
        if not getattr(rate_limit_config, 'auto_adjust', True):
            self.logger.warning(
                f"Rate limit error (code {error_code}): {error_msg} "
                "(auto-adjust disabled)"
            )
            return

        # Reduce rate by 50%
        current_rate = self.rate_limiter.requests_per_second
        new_rate = current_rate * 0.5

        # Minimum rate: 1 req/sec
        new_rate = max(new_rate, 1.0)

        self.logger.warning(
            f"Rate limit error detected (code {error_code}): {error_msg}. "
            f"Auto-reducing rate from {current_rate:.1f} to {new_rate:.1f} req/s"
        )

        self.rate_limiter.set_rate(new_rate)

    def set_rate_limit(self, requests_per_second: float) -> None:
        """
        Dynamically adjust rate limit.

        Useful for manual intervention or testing.

        Args:
            requests_per_second: New rate limit (requests per second)

        Example:
            >>> ib_conn.set_rate_limit(2.5)  # Reduce to 2.5 req/s
        """
        if self.rate_limiter is None:
            self.logger.warning("Cannot set rate limit - rate limiting disabled")
            return

        self.rate_limiter.set_rate(requests_per_second)
        self.logger.info(f"Rate limit manually adjusted to {requests_per_second} req/s")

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
        """Get IB client ID from config or override."""
        if self._override_client_id is not None:
            return self._override_client_id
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

            # Apply rate limiting before connection
            await self._rate_limit_request()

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

            # Initialize OrderManager for order status tracking
            from v4.execution.order_manager import OrderManager
            self.order_manager = OrderManager(self, self.config)
            self.logger.info("✓ OrderManager initialized for order status callbacks")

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
                # Check for rate limit errors
                error_code = error.code if hasattr(error, 'code') else None
                error_msg = str(error)

                # Rate limit errors: 321 (historical data), 162 (no market data/pacing), 200 (general)
                if error_code in [321, 162, 200]:
                    self._handle_rate_limit_error(error_code, error_msg)
                else:
                    self.logger.debug(f"IB error (reqId={reqId}): {error}")

        # =========================================================================
        # Order Status Event Handler - CRITICAL for tracking fills
        # =========================================================================
        @self.ib.orderStatusEvent
        def on_order_status(
            trade,
            order,
            status,
            filled_quantity,
            remaining_quantity,
            avg_fill_price,
            perm_id,
            client_id,
            parent_id,
            last_liquidity
        ):
            """
            Handle order status updates from IB.

            This callback fires whenever an order's status changes:
            - Pending → Submitted → Filled → Cancelled
            IB calls this automatically when orders are filled/cancelled.
            """
            from v4.execution.order_manager import OrderStatus

            # Map IB status strings to our OrderStatus enum
            status_map = {
                'PendingSubmit': OrderStatus.PENDING,
                'Submitted': OrderStatus.SUBMITTED,
                'ApiPending': OrderStatus.SUBMITTED,
                'ApiCancelled': OrderStatus.CANCELLED,
                'Cancelled': OrderStatus.CANCELLED,
                'Filled': OrderStatus.FILLED,
                'PartiallyFilled': OrderStatus.PARTIALLY_FILLED,
                'PreSubmitted': OrderStatus.PENDING,
            }

            mapped_status = status_map.get(status, OrderStatus.PENDING)

            self.logger.info(
                f"📊 Order {order.orderId} status: {status} → {mapped_status.value} "
                f"(filled={filled_quantity}, remaining={remaining_quantity}, "
                f"avg_price={avg_fill_price:.2f if avg_fill_price else 0})"
            )

            # Update OrderInfo in OrderManager (if available)
            if hasattr(self, 'order_manager') and self.order_manager:
                self.order_manager.update_order_status(
                    order_id=order.orderId,
                    status=mapped_status,
                    filled_quantity=filled_quantity,
                    avg_fill_price=avg_fill_price
                )

        # =========================================================================
        # Execution Details Event Handler - CRITICAL for fill information
        # =========================================================================
        @self.ib.execDetailsEvent
        def on_exec_details(trade, fill):
            """
            Handle execution details (fills) from IB.

            This callback fires with detailed fill information:
            - Execution price
            - Execution time
            - Fill quantity
            """
            self.logger.info(
                f"💰 Execution: Order {fill.orderId} filled {fill.shares} "
                f"shares @ ${fill.price1:.2f} at {fill.time}"
            )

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

    async def get_margin_requirement(
        self,
        symbol: str,
        legs: List[Dict[str, Any]]
    ) -> float:
        """
        Get margin requirement using IB's whatIfOrder API.

        Creates a SINGLE combo order (Bag) with all legs and queries IB once.
        This is MUCH faster than calling whatIf for each leg separately.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            legs: List of leg dicts with:
                - action: BUY or SELL
                - right: CALL or PUT
                - strike: Strike price
                - expiration: Expiration date (YYYY-MM-DD or YYYYMMDD)
                - quantity: Number of contracts
                - premium: Premium per share

        Returns:
            Margin requirement in dollars

        Example:
            >>> legs = [
            ...     {'action': 'SELL', 'right': 'PUT', 'strike': 440, ...},
            ...     {'action': 'BUY', 'right': 'PUT', 'strike': 435, ...}
            ... ]
            >>> margin = await ib_conn.get_margin_requirement('SPY', legs)
        """
        if not IB_AVAILABLE or not self.is_connected:
            self.logger.warning("IB not available - using fallback margin calculation")
            return self._fallback_margin_calculation(symbol, legs)

        if not legs or len(legs) == 0:
            return 0.0

        try:
            from ib_async import LimitOrder
            from ib_async.contract import Option, ComboLeg

            # For multi-leg strategies, we need to:
            # 1. Qualify each individual option contract to get conIds
            # 2. Create a Bag (combo) contract with all legs
            # 3. Call whatIf ONCE for the entire combo

            combo_legs = []
            all_same_expiration = True
            first_expiration = None

            # Step 1: Qualify all individual contracts IN PARALLEL and build combo legs
            async def qualify_and_create_leg(leg):
                """Qualify one contract and create its combo leg."""
                # Format expiration to YYYYMMDD
                expiration = leg.get('expiration', '').replace('-', '')
                right = leg.get('right', 'CALL')
                strike = leg.get('strike', 0.0)
                action = leg.get('action', 'BUY')
                quantity = leg.get('quantity', 1)

                # Create individual option contract
                opt_contract = Option(
                    symbol=symbol,
                    lastTradeDateOrContractMonth=expiration,
                    strike=strike,
                    right=right,
                    exchange='SMART',
                    currency='USD'
                )

                # Qualify to get conId
                qualified = await self.ib.qualifyContractsAsync(opt_contract)
                if not qualified or len(qualified) == 0:
                    self.logger.warning(f"Could not qualify contract for {symbol} {right} {strike}")
                    return None

                con_id = qualified[0].conId

                # Create combo leg
                # ratio: positive for long, negative for short
                combo_leg = ComboLeg(
                    conId=con_id,
                    ratio=quantity if action == 'BUY' else -quantity,
                    exchange='SMART'
                )

                return combo_leg

            # Qualify all contracts in parallel
            leg_results = await asyncio.gather(*[
                qualify_and_create_leg(leg) for leg in legs
            ], return_exceptions=True)

            # Collect successful results
            for result in leg_results:
                if isinstance(result, Exception):
                    self.logger.warning(f"Error qualifying leg: {result}")
                    continue
                if result is not None:
                    combo_legs.append(result)

            if not combo_legs:
                self.logger.warning(f"No valid combo legs for {symbol} - using fallback")
                return self._fallback_margin_calculation(symbol, legs)

            # Step 2: Create Bag (combo) contract
            from ib_async.contract import Bag

            bag_contract = Bag(
                symbol=symbol,
                currency='USD',
                exchange='SMART',
                comboLegs=combo_legs
            )

            # Step 3: Create limit order
            # Use net premium as limit price
            total_premium = sum(
                leg.get('premium', 0.0) * (1 if leg.get('action') == 'BUY' else -1)
                for leg in legs
            )

            order = LimitOrder(
                action='BUY' if total_premium < 0 else 'SELL',  # Debit = BUY, Credit = SELL
                totalQuantity=1,
                lmtPrice=abs(total_premium)
            )

            # Step 4: Get whatIf info from IB - ONE CALL for the entire combo!
            what_if = await self.ib.whatIfOrderAsync(bag_contract, order)

            if what_if and hasattr(what_if, 'initMarginChange'):
                margin = abs(what_if.initMarginChange)
                self.logger.info(f"Total margin for {symbol} ({len(legs)} legs): ${margin:.2f}")
                return margin
            else:
                self.logger.warning(f"Could not get margin for {symbol} - using fallback")
                return self._fallback_margin_calculation(symbol, legs)

        except Exception as e:
            self.logger.error(f"Error getting margin from IB: {e}")
            import traceback
            traceback.print_exc()
            return self._fallback_margin_calculation(symbol, legs)

    def _fallback_margin_calculation(
        self,
        symbol: str,
        legs: List[Dict[str, Any]]
    ) -> float:
        """
        Fallback margin calculation when IB API unavailable.

        Calculates max loss based on wing width.

        Args:
            symbol: Underlying symbol
            legs: List of leg dicts

        Returns:
            Estimated margin requirement
        """
        # Get wing width from legs (difference between strikes)
        strikes = [leg.get('strike', 0.0) for leg in legs]
        if len(strikes) >= 2:
            wing_width = max(strikes) - min(strikes)
        else:
            # Default wing widths
            wing_width = 5.0 if symbol != 'IWM' else 3.0

        # Max loss = wing_width × 100 shares per contract
        return wing_width * 100
