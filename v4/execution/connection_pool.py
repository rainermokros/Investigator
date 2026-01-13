"""
V4 IB Connection Pool

Manages pool of IB connections for concurrent data collection.

Purpose: Single IB connection limits throughput to ~1 request per second.
Connection pool with multiple IB connections enables parallel data fetching,
reducing collection time from minutes to seconds.

Usage:
    from v4.execution.connection_pool import ConnectionPool
    from v4.config import load_config

    config = load_config()
    pool = ConnectionPool(config, pool_size=4)
    await pool.connect_all()

    # Use pool for concurrent operations
    results = await pool.execute_parallel(tasks)

    await pool.close_all()
"""

import asyncio
import logging
from typing import List, Callable, Any, Optional
from datetime import datetime

from v4.utils.logging_setup import get_logger
from v4.execution.ib_connection import IBConnection
from v4.config import Config


class ConnectionPool:
    """
    Manages pool of IB connections for parallel data fetching.

    Features:
    - Multiple IB connections with sequential client_ids
    - Acquire/release pattern for connection reuse
    - Semaphore enforces max concurrent operations
    - Parallel execution across pool

    Attributes:
        config: V4 configuration object
        pool_size: Number of connections in pool
        connections: List of IBConnection instances
        available: Queue of available connections
        semaphore: Limits concurrent operations to pool_size
    """

    def __init__(
        self,
        config: Config,
        pool_size: int = 4
    ):
        """
        Initialize connection pool.

        Args:
            config: V4 configuration object
            pool_size: Number of connections to create (default: 4)

        Example:
            >>> config = load_config()
            >>> pool = ConnectionPool(config, pool_size=4)
        """
        self.config = config
        self.pool_size = pool_size
        self.logger = get_logger(__name__)

        # Create connections with sequential client_ids
        self.connections: List[IBConnection] = []
        base_client_id = self.config.ib.client_id

        for i in range(pool_size):
            # Create config for this connection with unique client_id
            conn_config = config
            conn_config.ib.client_id = base_client_id + i

            conn = IBConnection(conn_config)
            self.connections.append(conn)

        # Queue to track available connections
        self.available: Optional[asyncio.Queue] = None

        # Semaphore to limit concurrent operations
        self.semaphore: Optional[asyncio.Semaphore] = None

        self.logger.info(
            f"ConnectionPool initialized with {pool_size} connections "
            f"(client_ids {base_client_id}-{base_client_id + pool_size - 1})"
        )

    async def connect_all(self) -> None:
        """
        Connect all pool connections to IB Gateway.

        Raises:
            IBConnectionError: If any connection fails

        Example:
            >>> await pool.connect_all()
        """
        self.logger.info(f"Connecting {self.pool_size} pool connections...")

        # Initialize queue and semaphore
        self.available = asyncio.Queue()
        self.semaphore = asyncio.Semaphore(self.pool_size)

        # Connect all connections
        connect_tasks = [conn.connect() for conn in self.connections]
        results = await asyncio.gather(*connect_tasks, return_exceptions=True)

        # Check for failures
        failed = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                failed.append((i, result))
                self.logger.error(
                    f"Connection {i} (client_id={self.connections[i].client_id}) failed: {result}"
                )
            elif result is True:
                # Add to available queue
                await self.available.put(self.connections[i])
                self.logger.debug(
                    f"Connection {i} (client_id={self.connections[i].client_id}) connected"
                )

        if failed:
            raise Exception(
                f"Failed to connect {len(failed)} pool connections: {failed}"
            )

        self.logger.info(f"✓ All {self.pool_size} pool connections connected")

    async def acquire(self) -> IBConnection:
        """
        Get available connection from pool.

        Blocks if no connections available (waits for release).

        Returns:
            IBConnection instance

        Example:
            >>> conn = await pool.acquire()
            >>> # Use connection
            >>> await pool.release(conn)
        """
        if self.available is None:
            raise RuntimeError("Pool not connected - call connect_all() first")

        self.logger.debug("Acquiring connection from pool...")
        conn = await self.available.get()
        self.logger.debug(f"Acquired connection (client_id={conn.client_id})")
        return conn

    async def release(self, connection: IBConnection) -> None:
        """
        Return connection to pool.

        Args:
            connection: IBConnection instance to release

        Example:
            >>> await pool.release(conn)
        """
        if self.available is None:
            raise RuntimeError("Pool not connected - call connect_all() first")

        self.logger.debug(f"Releasing connection (client_id={connection.client_id})")
        await self.available.put(connection)

    async def close_all(self) -> None:
        """
        Disconnect all pool connections.

        Example:
            >>> await pool.close_all()
        """
        self.logger.info("Closing all pool connections...")

        disconnect_tasks = [conn.disconnect() for conn in self.connections]
        await asyncio.gather(*disconnect_tasks, return_exceptions=True)

        # Clear queue and semaphore
        if self.available:
            # Drain queue
            while not self.available.empty():
                try:
                    self.available.get_nowait()
                except asyncio.QueueEmpty:
                    break
        self.available = None
        self.semaphore = None

        self.logger.info("✓ All pool connections closed")

    async def execute_parallel(
        self,
        tasks: List[Callable[[IBConnection], Any]]
    ) -> List[Any]:
        """
        Execute tasks across pool in parallel.

        Each task is a callable that takes an IBConnection argument.
        Tasks are distributed across pool up to pool_size concurrent operations.

        Args:
            tasks: List of callables, each taking IBConnection argument

        Returns:
            List of results from each task (in same order as tasks)

        Example:
            >>> async def fetch_etf_data(conn):
            ...     # Use connection to fetch data
            ...     return data
            >>>
            >>> tasks = [fetch_etf_data for _ in range(10)]
            >>> results = await pool.execute_parallel(tasks)
        """
        if self.semaphore is None:
            raise RuntimeError("Pool not connected - call connect_all() first")

        self.logger.info(f"Executing {len(tasks)} tasks across pool of {self.pool_size}")

        async def run_task(task: Callable[[IBConnection], Any]) -> Any:
            """Run a single task with acquired connection."""
            async with self.semaphore:
                conn = await self.acquire()
                try:
                    result = await task(conn)
                    return result
                finally:
                    await self.release(conn)

        # Execute all tasks in parallel
        task_coroutines = [run_task(task) for task in tasks]
        results = await asyncio.gather(*task_coroutines)

        self.logger.info(f"✓ Completed {len(tasks)} tasks")
        return results

    def get_pool_info(self) -> dict:
        """
        Get pool information.

        Returns:
            Dictionary with pool details

        Example:
            >>> info = pool.get_pool_info()
            >>> print(info['pool_size'])
            4
        """
        return {
            'pool_size': self.pool_size,
            'connected': self.available is not None,
            'available_connections': self.available.qsize() if self.available else 0,
            'connections': [
                {
                    'client_id': conn.client_id,
                    'state': conn.state.value,
                    'connected': conn.is_connected
                }
                for conn in self.connections
            ]
        }

    async def __aenter__(self):
        """Async context manager entry."""
        await self.connect_all()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close_all()

    def __repr__(self) -> str:
        """String representation."""
        connected = self.available is not None
        return f"ConnectionPool(pool_size={self.pool_size}, connected={connected})"
