"""
V4 Market Data Handler

Handles market data retrieval from multiple sources (IB, yfinance).
Provides caching and fallback mechanisms for reliability.

This module only handles data retrieval - no trading logic.

Usage:
    from v4.data.market_data import MarketDataHandler
    from v4.config import load_config

    config = load_config()
    handler = MarketDataHandler(config)
    quote = handler.get_quote('SPY')
"""

import asyncio
import logging
from typing import Dict, Optional, List, Any
from datetime import datetime, timedelta
from pathlib import Path

from v4.utils.logging_setup import get_logger
from v4.utils.errors import DataError, MarketDataError, StaleDataError
from v4.config import Config


class MarketDataCache:
    """
    Simple in-memory cache for market data.

    Cache entries expire after a specified TTL.
    """

    def __init__(self, ttl_seconds: int = 60):
        """
        Initialize market data cache.

        Args:
            ttl_seconds: Time-to-live for cache entries
        """
        self.cache: Dict[str, tuple] = {}
        self.ttl_seconds = ttl_seconds
        self.logger = get_logger(__name__)

    def get(self, key: str) -> Optional[Any]:
        """
        Get cached value if not expired.

        Args:
            key: Cache key

        Returns:
            Cached value or None if not found/expired
        """
        if key not in self.cache:
            return None

        value, timestamp = self.cache[key]
        age = (datetime.now() - timestamp).total_seconds()

        if age > self.ttl_seconds:
            # Expired
            del self.cache[key]
            self.logger.debug(f"Cache expired for key: {key}")
            return None

        self.logger.debug(f"Cache hit for key: {key} (age: {age:.1f}s)")
        return value

    def set(self, key: str, value: Any) -> None:
        """
        Set cached value with current timestamp.

        Args:
            key: Cache key
            value: Value to cache
        """
        self.cache[key] = (value, datetime.now())
        self.logger.debug(f"Cached data for key: {key}")

    def clear(self) -> None:
        """Clear all cached data."""
        self.cache.clear()
        self.logger.debug("Cache cleared")


class MarketDataHandler:
    """
    Handles market data retrieval from multiple sources.

    Supports:
    - Interactive Brokers (real-time)
    - yfinance (free fallback)
    - In-memory caching

    Attributes:
        config: V4 configuration object
        logger: Logger instance
        cache: Market data cache
    """

    def __init__(
        self,
        config: Config,
        cache_ttl_seconds: int = 60,
        use_ib: bool = True,
        use_yfinance: bool = True
    ):
        """
        Initialize market data handler.

        Args:
            config: V4 configuration object
            cache_ttl_seconds: Cache time-to-live in seconds
            use_ib: Whether to use Interactive Brokers
            use_yfinance: Whether to use yfinance fallback
        """
        self.config = config
        self.logger = get_logger(__name__)
        self.cache = MarketDataCache(ttl_seconds=cache_ttl_seconds)
        self.use_ib = use_ib
        self.use_yfinance = use_yfinance

        # IB connection (initialized lazily)
        self._ib_client = None

        self.logger.info("MarketDataHandler initialized")

    def get_quote(
        self,
        symbol: str,
        use_cache: bool = True,
        preferred_source: str = 'auto'
    ) -> Optional[float]:
        """
        Get current market price for a symbol.

        Args:
            symbol: Ticker symbol (e.g., 'SPY')
            use_cache: Whether to use cached data
            preferred_source: 'ib', 'yfinance', or 'auto'

        Returns:
            Current price or None if unavailable

        Raises:
            MarketDataError: If all data sources fail

        Example:
            >>> handler = MarketDataHandler(config)
            >>> price = handler.get_quote('SPY')
            >>> print(f"SPY price: ${price:.2f}")
        """
        cache_key = f"quote_{symbol}"

        # Check cache first
        if use_cache:
            cached_price = self.cache.get(cache_key)
            if cached_price is not None:
                return cached_price

        # Try different sources
        price = None

        if preferred_source in ['auto', 'ib'] and self.use_ib:
            price = self._get_quote_ib(symbol)

        if price is None and preferred_source in ['auto', 'yfinance'] and self.use_yfinance:
            price = self._get_quote_yfinance(symbol)

        if price is None:
            self.logger.warning(f"Failed to fetch quote for {symbol}")
            raise MarketDataError(f"Unable to fetch quote for {symbol}")

        # Cache the result
        if use_cache:
            self.cache.set(cache_key, price)

        return price

    def get_quotes(
        self,
        symbols: List[str],
        use_cache: bool = True
    ) -> Dict[str, Optional[float]]:
        """
        Get current market prices for multiple symbols.

        Args:
            symbols: List of ticker symbols
            use_cache: Whether to use cached data

        Returns:
            Dictionary mapping symbols to prices

        Example:
            >>> quotes = handler.get_quotes(['SPY', 'QQQ', 'IWM'])
            >>> print(quotes)
            {'SPY': 475.50, 'QQQ': 512.30, 'IWM': 195.75}
        """
        quotes = {}

        for symbol in symbols:
            try:
                quotes[symbol] = self.get_quote(symbol, use_cache=use_cache)
            except MarketDataError as e:
                self.logger.warning(f"Failed to fetch {symbol}: {e}")
                quotes[symbol] = None

        return quotes

    def get_historical_data(
        self,
        symbol: str,
        days: int = 30,
        use_cache: bool = True
    ) -> Optional[List[Dict]]:
        """
        Get historical price data for a symbol.

        Args:
            symbol: Ticker symbol
            days: Number of days of history
            use_cache: Whether to use cached data

        Returns:
            List of dictionaries with OHLCV data

        Example:
            >>> data = handler.get_historical_data('SPY', days=30)
            >>> print(len(data))
            30
        """
        cache_key = f"history_{symbol}_{days}d"

        # Check cache first
        if use_cache:
            cached_data = self.cache.get(cache_key)
            if cached_data is not None:
                return cached_data

        # Fetch from source
        data = None

        if self.use_yfinance:
            data = self._get_historical_yfinance(symbol, days)

        if data is None and self.use_ib:
            data = self._get_historical_ib(symbol, days)

        if data is None:
            self.logger.warning(f"Failed to fetch historical data for {symbol}")
            return None

        # Cache the result
        if use_cache:
            self.cache.set(cache_key, data)

        return data

    def clear_cache(self) -> None:
        """Clear all cached market data."""
        self.cache.clear()
        self.logger.info("Market data cache cleared")

    def _get_quote_ib(self, symbol: str) -> Optional[float]:
        """
        Get quote from Interactive Brokers.

        Args:
            symbol: Ticker symbol

        Returns:
            Current price or None
        """
        try:
            # Lazy import of IB client
            if self._ib_client is None:
                self.logger.info("Initializing IB client for market data")
                # IB client would be imported and initialized here
                # For now, return None to trigger fallback
                self.logger.warning("IB client not yet implemented")
                return None

            # Fetch quote from IB
            # price = await self._ib_client.get_market_price(symbol)
            # return price
            return None

        except Exception as e:
            self.logger.error(f"Error fetching IB quote for {symbol}: {e}")
            return None

    def _get_quote_yfinance(self, symbol: str) -> Optional[float]:
        """
        Get quote from yfinance.

        Args:
            symbol: Ticker symbol

        Returns:
            Current price or None
        """
        try:
            import yfinance as yf

            ticker = yf.Ticker(symbol)
            info = ticker.info

            # Try multiple price fields
            price = (
                info.get('currentPrice') or
                info.get('regularMarketPrice') or
                info.get('previousClose')
            )

            if price and price > 0:
                self.logger.debug(f"Fetched {symbol} price from yfinance: ${price:.2f}")
                return round(price, 2)

            return None

        except ImportError:
            self.logger.warning("yfinance not installed")
            return None
        except Exception as e:
            self.logger.error(f"Error fetching yfinance quote for {symbol}: {e}")
            return None

    def _get_historical_yfinance(
        self,
        symbol: str,
        days: int
    ) -> Optional[List[Dict]]:
        """
        Get historical data from yfinance.

        Args:
            symbol: Ticker symbol
            days: Number of days

        Returns:
            List of OHLCV dictionaries
        """
        try:
            import yfinance as yf
            import pandas as pd

            ticker = yf.Ticker(symbol)
            end_date = datetime.now()
            start_date = end_date - timedelta(days=days)

            df = ticker.history(start=start_date, end=end_date)

            if df.empty:
                return None

            # Convert to list of dicts
            data = []
            for date, row in df.iterrows():
                data.append({
                    'date': date.strftime('%Y-%m-%d'),
                    'open': round(float(row['Open']), 2),
                    'high': round(float(row['High']), 2),
                    'low': round(float(row['Low']), 2),
                    'close': round(float(row['Close']), 2),
                    'volume': int(row['Volume'])
                })

            self.logger.debug(f"Fetched {len(data)} days of history for {symbol}")
            return data

        except ImportError:
            self.logger.warning("yfinance not installed")
            return None
        except Exception as e:
            self.logger.error(f"Error fetching historical data from yfinance: {e}")
            return None

    def _get_historical_ib(
        self,
        symbol: str,
        days: int
    ) -> Optional[List[Dict]]:
        """
        Get historical data from Interactive Brokers.

        Args:
            symbol: Ticker symbol
            days: Number of days

        Returns:
            List of OHLCV dictionaries
        """
        # IB historical data implementation would go here
        # For now, return None
        return None

    def check_data_freshness(
        self,
        symbol: str,
        max_age_minutes: int = 15
    ) -> bool:
        """
        Check if cached data is fresh enough.

        Args:
            symbol: Ticker symbol
            max_age_minutes: Maximum acceptable data age

        Returns:
            True if data is fresh or not cached

        Raises:
            StaleDataError: If data is too old
        """
        cache_key = f"quote_{symbol}"

        if cache_key not in self.cache.cache:
            # No cached data - this is OK, will fetch fresh
            return True

        value, timestamp = self.cache.cache[cache_key]
        age_minutes = (datetime.now() - timestamp).total_seconds() / 60

        if age_minutes > max_age_minutes:
            raise StaleDataError(
                f"Data for {symbol} is {age_minutes:.1f} minutes old (max {max_age_minutes})",
                details={'symbol': symbol, 'age_minutes': age_minutes}
            )

        return True

    def get_market_status(self) -> Dict[str, Any]:
        """
        Get current market status.

        Returns:
            Dictionary with market status info

        Example:
            >>> status = handler.get_market_status()
            >>> print(status['is_open'])
            True
        """
        now = datetime.now()

        # Simple market hours check (NYSE)
        # Monday = 0, Friday = 5
        is_weekday = now.weekday() < 5

        # Market hours: 9:30 AM - 4:00 PM ET
        market_open = now.replace(hour=9, minute=30, second=0, microsecond=0)
        market_close = now.replace(hour=16, minute=0, second=0, microsecond=0)

        is_market_hours = is_weekday and market_open <= now <= market_close

        return {
            'is_open': is_market_hours,
            'is_weekday': is_weekday,
            'timestamp': now.isoformat(),
            'market_open': market_open.isoformat(),
            'market_close': market_close.isoformat()
        }
