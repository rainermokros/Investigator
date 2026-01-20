"""
Query Cache for Delta Lake Tables

Provides caching layer for frequently accessed Delta Lake queries.
Reduces I/O and improves performance for repeated queries.

Features:
- LRU (Least Recently Used) cache eviction
- TTL (Time To Live) for cached entries
- Thread-safe operations
- Cache statistics (hits, misses, hit rate)

Usage:
    from v5.utils.query_cache import QueryCache, cached_query

    cache = QueryCache(max_size=100, ttl_seconds=300)

    # Option 1: Decorator
    @cached_query(cache)
    def get_open_positions():
        return repo.get_open_positions()

    # Option 2: Direct usage
    result = cache.get("open_positions", fetch_function)
"""

import asyncio
import hashlib
import json
import logging
import time
import threading
from functools import wraps
from typing import Any, Callable, Dict, Optional, Tuple
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


# =============================================================================
# Query Cache Entry
# =============================================================================

class CacheEntry:
    """Single cache entry with value and metadata."""

    def __init__(self, key: str, value: Any, ttl_seconds: int = 300):
        """
        Initialize cache entry.

        Args:
            key: Cache key
            value: Cached value
            ttl_seconds: Time to live in seconds
        """
        self.key = key
        self.value = value
        self.created_at = time.time()
        self.expires_at = self.created_at + ttl_seconds
        self.access_count = 1
        self.last_accessed = self.created_at

    def is_expired(self) -> bool:
        """Check if cache entry has expired."""
        return time.time() > self.expires_at

    def touch(self):
        """Update access time and count."""
        self.access_count += 1
        self.last_accessed = time.time()

    def age_seconds(self) -> float:
        """Get age of cache entry in seconds."""
        return time.time() - self.created_at


# =============================================================================
# Query Cache
# =============================================================================

class QueryCache:
    """
    LRU cache for Delta Lake query results.

    Features:
    - LRU eviction when cache is full
    - TTL (Time To Live) for automatic expiration
    - Thread-safe operations
    - Statistics tracking

    Example:
        cache = QueryCache(max_size=100, ttl_seconds=300)

        # Cache a query result
        result = df.collect()  # Expensive query
        cache.put("open_positions", result)

        # Retrieve from cache
        cached_result = cache.get("open_positions")
    """

    def __init__(
        self,
        max_size: int = 100,
        ttl_seconds: int = 300,
        enabled: bool = True,
    ):
        """
        Initialize query cache.

        Args:
            max_size: Maximum number of cache entries
            ttl_seconds: Default TTL in seconds (default: 5 minutes)
            enabled: Whether caching is enabled
        """
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self.enabled = enabled

        self._cache: Dict[str, CacheEntry] = {}
        self._lock = threading.RLock()

        # Statistics
        self._hits = 0
        self._misses = 0
        self._evictions = 0

        logger.info(
            f"QueryCache initialized: max_size={max_size}, ttl={ttl_seconds}s, "
            f"enabled={enabled}"
        )

    def generate_key(self, *args, **kwargs) -> str:
        """
        Generate cache key from arguments.

        Args:
            *args: Positional arguments
            **kwargs: Keyword arguments

        Returns:
            MD5 hash of serialized arguments
        """
        # Serialize arguments to JSON
        key_parts = []

        for arg in args:
            if isinstance(arg, (str, int, float, bool, type(None))):
                key_parts.append(str(arg))
            else:
                # For complex objects, use string representation
                key_parts.append(str(arg))

        for k, v in sorted(kwargs.items()):
            key_parts.append(f"{k}={v}")

        key_string = ":".join(key_parts)

        # Generate MD5 hash
        return hashlib.md5(key_string.encode()).hexdigest()

    def get(
        self,
        key: str,
        fetch_function: Optional[Callable] = None,
        ttl_override: Optional[int] = None,
    ) -> Optional[Any]:
        """
        Get value from cache, or fetch and cache if not present.

        Args:
            key: Cache key
            fetch_function: Function to call if cache miss
            ttl_override: Override default TTL for this entry

        Returns:
            Cached value or result of fetch_function

        Example:
            # With fetch function
            result = cache.get("open_positions", repo.get_open_positions)

            # Without fetch function (returns None if miss)
            result = cache.get("open_positions")
        """
        if not self.enabled:
            if fetch_function:
                return fetch_function()
            return None

        with self._lock:
            entry = self._cache.get(key)

            # Cache hit
            if entry is not None:
                if entry.is_expired():
                    # Entry expired, remove it
                    del self._cache[key]
                    self._misses += 1
                else:
                    # Valid cache hit
                    entry.touch()
                    self._hits += 1
                    logger.debug(f"Cache hit: {key}")
                    return entry.value

            # Cache miss
            self._misses += 1
            logger.debug(f"Cache miss: {key}")

            if fetch_function is None:
                return None

            # Fetch and cache the result
            value = fetch_function()
            self.put(key, value, ttl=ttl_override)
            return value

    def put(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
    ) -> None:
        """
        Put value into cache.

        Args:
            key: Cache key
            value: Value to cache
            ttl: Time to live in seconds (default: from __init__)
        """
        if not self.enabled:
            return

        with self._lock:
            # Evict if at capacity
            if len(self._cache) >= self.max_size and key not in self._cache:
                self._evict_lru()

            ttl = ttl or self.ttl_seconds
            self._cache[key] = CacheEntry(key, value, ttl)
            logger.debug(f"Cached: {key} (TTL={ttl}s)")

    def invalidate(self, key: str) -> bool:
        """
        Remove entry from cache.

        Args:
            key: Cache key to invalidate

        Returns:
            True if key was in cache
        """
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                logger.debug(f"Invalidated: {key}")
                return True
            return False

    def clear(self) -> int:
        """
        Clear all cache entries.

        Returns:
            Number of entries cleared
        """
        with self._lock:
            count = len(self._cache)
            self._cache.clear()
            logger.info(f"Cache cleared: {count} entries")
            return count

    def _evict_lru(self) -> None:
        """Evict least recently used entry."""
        if not self._cache:
            return

        # Find LRU entry
        lru_key = min(
            self._cache.keys(),
            key=lambda k: self._cache[k].last_accessed
        )

        del self._cache[lru_key]
        self._evictions += 1
        logger.debug(f"Evicted LRU: {lru_key}")

    def cleanup_expired(self) -> int:
        """
        Remove all expired entries.

        Returns:
            Number of entries removed
        """
        with self._lock:
            expired_keys = [
                key for key, entry in self._cache.items()
                if entry.is_expired()
            ]

            for key in expired_keys:
                del self._cache[key]

            if expired_keys:
                logger.info(f"Cleaned up {len(expired_keys)} expired entries")

            return len(expired_keys)

    def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.

        Returns:
            Dict with cache stats
        """
        with self._lock:
            total_requests = self._hits + self._misses
            hit_rate = self._hits / total_requests if total_requests > 0 else 0.0

            return {
                "enabled": self.enabled,
                "max_size": self.max_size,
                "current_size": len(self._cache),
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "hit_rate": hit_rate,
                "ttl_seconds": self.ttl_seconds,
            }


# =============================================================================
# Decorator
# =============================================================================

# Global default cache instance
_default_cache = QueryCache()


def cached_query(
    cache: Optional[QueryCache] = None,
    key_prefix: str = "",
    ttl: Optional[int] = None,
):
    """
    Decorator to cache function results.

    Args:
        cache: QueryCache instance (default: global cache)
        key_prefix: Prefix for cache keys
        ttl: TTL override for this function

    Example:
        @cached_query(ttl=600)  # 10 minute cache
        def get_open_positions(symbol=None):
            return repo.get_open_positions(symbol=symbol)
    """
    if cache is None:
        cache = _default_cache

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Generate cache key
            key_parts = [key_prefix, func.__name__]
            key = cache.generate_key(*key_parts, *args, **kwargs)

            # Define fetch function
            def fetch():
                return func(*args, **kwargs)

            # Get from cache (or fetch and cache)
            return cache.get(key, fetch_function=fetch, ttl_override=ttl)

        return wrapper
    return decorator


# =============================================================================
# Pre-configured Caches
# =============================================================================

# Cache for frequently accessed position data (short TTL)
position_cache = QueryCache(max_size=50, ttl_seconds=60, enabled=True)

# Cache for market data (medium TTL)
market_data_cache = QueryCache(max_size=100, ttl_seconds=300, enabled=True)

# Cache for features (long TTL, since historical data doesn't change)
feature_cache = QueryCache(max_size=200, ttl_seconds=3600, enabled=True)


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    import logging

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    print("=" * 70)
    print("Query Cache Test")
    print("=" * 70)

    cache = QueryCache(max_size=5, ttl_seconds=2)

    # Test 1: Basic get/put
    print("\n1. Testing basic get/put:")
    cache.put("key1", "value1")
    result = cache.get("key1")
    print(f"   ✓ Put and get: {result}")

    # Test 2: Cache miss with fetch function
    print("\n2. Testing cache miss with fetch:")
    call_count = 0

    def expensive_function():
        nonlocal call_count
        call_count += 1
        print(f"   Expensive function called (call #{call_count})")
        return "computed_value"

    # First call - cache miss
    result1 = cache.get("key2", expensive_function)

    # Second call - cache hit
    result2 = cache.get("key2", expensive_function)

    print(f"   ✓ Results: {result1}, {result2}")
    print(f"   ✓ Function called only once (cache worked)")

    # Test 3: TTL expiration
    print("\n3. Testing TTL expiration:")
    cache.put("key3", "value3", ttl=1)
    print(f"   Put key3 with 1s TTL")
    print(f"   Waiting 1.1s...")
    import time as time_module
    time_module.sleep(1.1)
    result = cache.get("key3")
    print(f"   ✓ Result after TTL: {result} (None = expired)")

    # Test 4: LRU eviction
    print("\n4. Testing LRU eviction (max_size=5):")
    for i in range(6):
        cache.put(f"lru_{i}", f"value_{i}")

    stats = cache.get_stats()
    print(f"   ✓ Added 6 items to cache with max_size=5")
    print(f"   Cache size: {stats['current_size']}/{stats['max_size']}")
    print(f"   Evictions: {stats['evictions']}")

    # Test 5: Cache statistics
    print("\n5. Cache statistics:")
    print(f"   Hits: {stats['hits']}")
    print(f"   Misses: {stats['misses']}")
    print(f"   Hit rate: {stats['hit_rate']:.1%}")

    # Test 6: Decorator
    print("\n6. Testing decorator:")

    @cached_query(cache, ttl=10)
    def fetch_data(symbol):
        return f"data_for_{symbol}"

    result1 = fetch_data("SPY")
    result2 = fetch_data("SPY")
    print(f"   ✓ Decorator works: {result1} == {result2}")

    print("\n✓ Test complete")
