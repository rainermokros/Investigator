"""
Centralized Underlying Price Service

Provides consistent underlying price estimation across all components
with fallback chain and timestamp validation.

Priority order:
1. Real-time IB data (most accurate)
2. Delta Lake ATM crossover (< 5 minutes old)
3. Error if no valid price available

Features:
- Timestamp validation (5-minute max age for Delta Lake data)
- Caching with TTL to avoid excessive IB calls
- ATM crossover calculation from option snapshots
- Comprehensive logging for debugging
"""

from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Optional

import polars as pl
from deltalake import DeltaTable
from loguru import logger

from v6.utils.ib_connection import IBConnectionManager


logger = logger.bind(component="UnderlyingPriceService")


class UnderlyingPriceService:
    """
    Centralized service for fetching underlying prices.

    Uses a fallback chain:
    1. IB real-time market data (primary)
    2. Delta Lake ATM crossover (fallback, < 5 min old)

    Attributes:
        max_age_minutes: Maximum age for Delta Lake data (default: 5)
        cache_ttl_seconds: Cache TTL for IB prices (default: 30)
        ib_conn: Optional IB connection for real-time prices
    """

    MAX_AGE_MINUTES = 5
    CACHE_TTL_SECONDS = 30
    DATA_LAKE_PATH = "option_snapshots"  # Relative to v6/data/lake/

    def __init__(
        self,
        max_age_minutes: int = MAX_AGE_MINUTES,
        cache_ttl_seconds: int = CACHE_TTL_SECONDS,
        ib_conn: Optional[IBConnectionManager] = None,
    ):
        """
        Initialize price service.

        Args:
            max_age_minutes: Maximum age for Delta Lake fallback data
            cache_ttl_seconds: Cache TTL for IB price lookups
            ib_conn: Optional IB connection (creates one if None)
        """
        self.max_age_minutes = max_age_minutes
        self.cache_ttl_seconds = cache_ttl_seconds
        self.ib_conn = ib_conn

        # Cache for IB prices: {symbol: (price, timestamp)}
        self._price_cache: dict[str, tuple[float, datetime]] = {}

        self.logger = logger

    async def get_price(
        self,
        symbol: str,
        force_refresh: bool = False,
    ) -> float:
        """
        Get current underlying price with fallback chain.

        Priority:
        1. IB real-time (cached if fresh)
        2. Delta Lake ATM crossover (if < 5 min old)

        Args:
            symbol: Underlying symbol (e.g., "SPY")
            force_refresh: Skip cache and force fresh IB lookup

        Returns:
            Current underlying price

        Raises:
            ValueError: If no valid price available from any source
        """
        self.logger.debug(f"Fetching price for {symbol} (force_refresh={force_refresh})")

        # Try IB first (with cache)
        if not force_refresh:
            cached_price, cached_time = self._price_cache.get(symbol, (0, None))
            if cached_price > 0 and cached_time:
                age = (datetime.now() - cached_time).total_seconds()
                if age < self.cache_ttl_seconds:
                    self.logger.debug(
                        f"  Using cached IB price: ${cached_price:.2f} ({age:.1f}s old)"
                    )
                    return cached_price

        # Try fresh IB lookup
        try:
            ib_price = await self._fetch_ib_price(symbol)
            if ib_price > 0:
                self._price_cache[symbol] = (ib_price, datetime.now())
                self.logger.info(f"  ✓ IB price: ${ib_price:.2f}")
                return ib_price
        except Exception as e:
            self.logger.warning(f"  IB lookup failed: {e}")

        # Fallback to Delta Lake ATM crossover
        try:
            atm_price, timestamp = await self._fetch_atm_crossover(symbol)
            if atm_price > 0:
                age_minutes = (datetime.now() - timestamp).total_seconds() / 60

                if age_minutes <= self.max_age_minutes:
                    self.logger.info(
                        f"  ✓ Delta Lake ATM price: ${atm_price:.2f} ({age_minutes:.1f} min old)"
                    )
                    return atm_price
                else:
                    self.logger.warning(
                        f"  ✗ Delta Lake data too stale: {age_minutes:.1f} min "
                        f"(max {self.max_age_minutes} min)"
                    )
        except Exception as e:
            self.logger.warning(f"  Delta Lake lookup failed: {e}")

        # No valid price available
        raise ValueError(
            f"No valid price available for {symbol}. "
            f"IB lookup failed and Delta Lake data is stale or missing."
        )

    async def _fetch_ib_price(self, symbol: str) -> float:
        """
        Fetch real-time price from IB.

        Args:
            symbol: Underlying symbol

        Returns:
            Current price or 0 if unavailable
        """
        # Create connection if needed
        if self.ib_conn is None:
            self.ib_conn = IBConnectionManager(
                host="127.0.0.1",
                port=4002,
                client_id=9999,  # Temporary connection for price lookup
            )

        # Ensure connected (is_connected is a property, not a method)
        if not self.ib_conn.is_connected:
            try:
                await self.ib_conn.connect()
            except Exception as e:
                self.logger.warning(f"Could not connect to IB: {e}")
                return 0

        # Get stock contract
        import ib_async

        contract = ib_async.Stock(
            symbol=symbol,
            exchange="SMART",
            currency="USD",
        )

        # Request market data
        try:
            # Qualify contract to get conId
            await self.ib_conn.ib.qualifyContractsAsync(contract)

            ticker = await self.ib_conn.ib.reqTickersAsync(contract)

            if ticker and len(ticker) > 0:
                price = ticker[0].marketPrice()
                if price and price > 0:
                    return float(price)
                else:
                    # Try last price if marketPrice not available
                    last = ticker[0].last
                    if last and last > 0:
                        return float(last)

        except Exception as e:
            self.logger.warning(f"Failed to fetch IB ticker for {symbol}: {e}")

        return 0

    async def _fetch_atm_crossover(self, symbol: str) -> tuple[float, datetime]:
        """
        Calculate ATM crossover from Delta Lake with timestamp validation.

        The ATM point is where call and put prices are closest, indicating
        the market's consensus of the current underlying price.

        Args:
            symbol: Underlying symbol

        Returns:
            Tuple of (price, timestamp) or (0, None) if unavailable

        Raises:
            ValueError: If no option data found
        """
        # Path to v6/data/lake/option_snapshots
        # __file__ is /home/bigballs/project/bot/v6/src/v6/data/underlying_price.py
        # Split on '/src/v6/' to get the v6 project root: /home/bigballs/project/bot/v6
        # Then add data/lake/option_snapshots
        this_file = Path(__file__)
        project_root = Path(str(this_file).split('/src/v6/')[0])
        table_path = project_root / 'data' / 'lake' / self.DATA_LAKE_PATH

        if not DeltaTable.is_deltatable(str(table_path)):
            raise ValueError(f"Delta Lake table not found: {table_path}")

        dt = DeltaTable(str(table_path))
        df = pl.from_pandas(dt.to_pandas())

        # Filter for symbol with valid prices
        symbol_data = df.filter(
            (pl.col("symbol") == symbol) &
            (pl.col("bid") > 0) & (pl.col("ask") > 0)
        ).sort("timestamp", descending=True)

        if len(symbol_data) == 0:
            raise ValueError(f"No option data found for {symbol}")

        # Get timestamp of latest data
        latest_timestamp = symbol_data.select("timestamp").row(0)[0]

        # Take recent data for ATM calculation
        # Use last 100 rows to ensure we have both calls and puts
        recent_data = symbol_data.head(100)

        # Calculate mid prices
        recent_data = recent_data.with_columns(
            mid_price=(pl.col("bid") + pl.col("ask")) / 2
        )

        # Get calls and puts by strike
        calls = recent_data.filter(pl.col("right") == "CALL").group_by("strike").agg(
            pl.col("mid_price").mean().alias("call_price")
        )
        puts = recent_data.filter(pl.col("right") == "PUT").group_by("strike").agg(
            pl.col("mid_price").mean().alias("put_price")
        )

        # Find ATM strike where call and put prices are closest
        joined = calls.join(puts, on="strike", how="inner")
        joined = joined.with_columns(
            (pl.col("call_price") - pl.col("put_price")).abs().alias("price_diff")
        )

        if len(joined) == 0:
            raise ValueError(f"No matching call/put pairs for {symbol}")

        atm_row = joined.sort("price_diff").row(0, named=True)
        atm_price = float(atm_row["strike"])

        return atm_price, latest_timestamp

    def clear_cache(self, symbol: Optional[str] = None) -> None:
        """
        Clear price cache.

        Args:
            symbol: Specific symbol to clear, or None for all
        """
        if symbol:
            self._price_cache.pop(symbol, None)
            self.logger.debug(f"Cleared cache for {symbol}")
        else:
            self._price_cache.clear()
            self.logger.debug("Cleared all price cache")

    async def close(self) -> None:
        """Close IB connection if created by this service."""
        if self.ib_conn and self.ib_conn.is_connected:
            try:
                await self.ib_conn.disconnect()
                self.logger.debug("Closed IB connection")
            except Exception as e:
                self.logger.warning(f"Error closing IB connection: {e}")

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
