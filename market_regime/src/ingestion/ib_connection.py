"""
IBKR Connection Manager with Reconnection Logic

Provides resilient connection management to Interactive Brokers Gateway
with automatic reconnection and exponential backoff retry logic.
"""

import asyncio
from typing import Optional

from ib_async import IB


class IBConnection:
    """
    Manages IBKR Gateway connections with automatic reconnection.

    Features:
    - Async connection using connectAsync()
    - Exponential backoff retry logic (2^attempt * 5 seconds)
    - Configurable retry attempts (default: 3)
    - Market data type configuration for free delayed data
    - Connection validation
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 4002,
        client_id: int = 1,
        max_retries: int = 3,
        timeout: int = 15,
    ):
        """
        Initialize IB connection manager.

        Args:
            host: IB Gateway host (default: 127.0.0.1)
            port: IB Gateway port (default: 4002, configurable per environment)
            client_id: Unique client ID for this connection
            max_retries: Maximum connection retry attempts
            timeout: Connection timeout in seconds
        """
        self.host = host
        self.port = port
        self.client_id = client_id
        self.max_retries = max_retries
        self.timeout = timeout
        self.ib: Optional[IB] = None

    def connect(self) -> IB:
        """
        Connect to IB Gateway with automatic reconnection.

        Implements exponential backoff retry logic:
        - Attempt 1: Immediate
        - Attempt 2: Wait 2^1 * 5 = 10 seconds
        - Attempt 3: Wait 2^2 * 5 = 20 seconds

        Returns:
            Connected IB object

        Raises:
            ConnectionRefusedError: If all retry attempts fail
        """
        import time

        for attempt in range(self.max_retries):
            try:
                print(f"Connection attempt {attempt + 1}/{self.max_retries}...")

                # Create new IB instance
                self.ib = IB()

                # Synchronous connection (ib_async manages its own event loop)
                self.ib.connect(
                    self.host, self.port, clientId=self.client_id,
                    timeout=self.timeout
                )

                # Set market data type for free delayed-frozen data (development)
                # Type 4 = delayed-frozen (free, no subscription required)
                self.ib.reqMarketDataType(4)

                print(f"Connected to IB Gateway on port {self.port}")
                return self.ib

            except (ConnectionRefusedError, Exception) as e:
                if attempt < self.max_retries - 1:
                    # Calculate exponential backoff wait time
                    wait_time = (2**attempt) * 5
                    print(
                        f"Connection failed: {e}. Retrying in {wait_time} seconds..."
                    )
                    time.sleep(wait_time)
                else:
                    # Final attempt failed
                    print(f"Failed to connect after {self.max_retries} attempts")
                    raise ConnectionRefusedError(
                        f"Could not connect to IB Gateway at {self.host}:{self.port} "
                        f"after {self.max_retries} attempts. Last error: {e}"
                    )

    async def connect_async(self) -> IB:
        """
        Async wrapper for connect(). Provided for compatibility but
        delegates to synchronous connect() to avoid event loop conflicts.

        Returns:
            Connected IB object
        """
        # Just call the sync version in current thread
        return self.connect()

    def disconnect(self) -> None:
        """Disconnect from IB Gateway."""
        if self.ib and self.ib.isConnected():
            self.ib.disconnect()
            print("Disconnected from IB Gateway")

    async def __aenter__(self):
        """Async context manager entry."""
        self.ib = await self.connect_async()
        return self.ib

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        self.disconnect()
