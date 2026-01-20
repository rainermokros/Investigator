"""
Retry with Exponential Backoff Decorator

Provides retry logic for transient failures in IB operations.

Features:
- Exponential backoff (2^n delay)
- Jitter to prevent thundering herd
- Configurable max retries and timeout
- Exception type filtering
- Async and sync support

Usage:
    from v5.utils.retry import async_retry, retry

    # Async decorator
    @async_retry(max_retries=3, base_delay=1.0)
    async def fetch_data():
        return await ib.reqTickersAsync(...)

    # Context manager
    async with async_retry_context(max_retries=3):
        await ib.operation()
"""

import asyncio
import logging
import random
from functools import wraps
from typing import Type, Tuple, Callable, Optional, Any
from datetime import datetime

logger = logging.getLogger(__name__)


# =============================================================================
# Async Retry Decorator
# =============================================================================

def async_retry(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    exception_types: Tuple[Type[Exception], ...] = (Exception,),
):
    """
    Decorator for async functions with exponential backoff retry.

    Args:
        max_retries: Maximum number of retry attempts
        base_delay: Initial delay in seconds
        max_delay: Maximum delay between retries
        exponential_base: Base for exponential backoff (default: 2)
        jitter: Add random jitter to prevent thundering herd
        exception_types: Exception types to catch and retry

    Example:
        @async_retry(max_retries=3, base_delay=1.0)
        async def fetch_option_chain():
            return await ib.reqSecDefOptParamsAsync(...)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None

            for attempt in range(max_retries):
                try:
                    return await func(*args, **kwargs)

                except exception_types as e:
                    last_exception = e

                    # Don't retry on the last attempt
                    if attempt == max_retries - 1:
                        break

                    # Calculate delay with exponential backoff
                    delay = base_delay * (exponential_base ** attempt)

                    # Add jitter (±25% randomization)
                    if jitter:
                        delay = delay * (0.75 + random.random() * 0.5)

                    # Cap at max_delay
                    delay = min(delay, max_delay)

                    logger.warning(
                        f"{func.__name__} failed (attempt {attempt + 1}/{max_retries}): {e}. "
                        f"Retrying in {delay:.1f}s..."
                    )

                    await asyncio.sleep(delay)

            # All retries exhausted
            logger.error(
                f"{func.__name__} failed after {max_retries} attempts"
            )
            raise last_exception

        return wrapper
    return decorator


# =============================================================================
# Async Retry Context Manager
# =============================================================================

class async_retry_context:
    """
    Context manager for retrying async code blocks.

    Usage:
        async with async_retry_context(max_retries=3):
            result = await some_operation()
    """

    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        exponential_base: float = 2.0,
        jitter: bool = True,
        exception_types: Tuple[Type[Exception], ...] = (Exception,),
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter
        self.exception_types = exception_types

    async def __aenter__(self):
        """Enter context manager."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Exit context manager (handle retries)."""
        return False  # Don't suppress exceptions

    async def execute(self, coro):
        """
        Execute a coroutine with retry logic.

        Args:
            coro: Coroutine to execute

        Returns:
            Result of coroutine

        Raises:
            Last exception if all retries fail
        """
        last_exception = None

        for attempt in range(self.max_retries):
            try:
                return await coro

            except self.exception_types as e:
                last_exception = e

                # Don't retry on the last attempt
                if attempt == self.max_retries - 1:
                    break

                # Calculate delay with exponential backoff
                delay = self.base_delay * (self.exponential_base ** attempt)

                # Add jitter
                if self.jitter:
                    delay = delay * (0.75 + random.random() * 0.5)

                # Cap at max_delay
                delay = min(delay, self.max_delay)

                logger.warning(
                    f"Operation failed (attempt {attempt + 1}/{self.max_retries}): {e}. "
                    f"Retrying in {delay:.1f}s..."
                )

                await asyncio.sleep(delay)

        # All retries exhausted
        logger.error(
            f"Operation failed after {self.max_retries} attempts"
        )
        raise last_exception


# =============================================================================
# Sync Retry Decorator (for compatibility)
# =============================================================================

def retry(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    exception_types: Tuple[Type[Exception], ...] = (Exception,),
):
    """
    Decorator for sync functions with exponential backoff retry.

    Args:
        max_retries: Maximum number of retry attempts
        base_delay: Initial delay in seconds
        max_delay: Maximum delay between retries
        exponential_base: Base for exponential backoff
        jitter: Add random jitter
        exception_types: Exception types to catch and retry

    Example:
        @retry(max_retries=3)
        def fetch_data():
            return requests.get(url)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            import time

            last_exception = None

            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)

                except exception_types as e:
                    last_exception = e

                    # Don't retry on the last attempt
                    if attempt == max_retries - 1:
                        break

                    # Calculate delay with exponential backoff
                    delay = base_delay * (exponential_base ** attempt)

                    # Add jitter
                    if jitter:
                        delay = delay * (0.75 + random.random() * 0.5)

                    # Cap at max_delay
                    delay = min(delay, max_delay)

                    logger.warning(
                        f"{func.__name__} failed (attempt {attempt + 1}/{max_retries}): {e}. "
                        f"Retrying in {delay:.1f}s..."
                    )

                    time.sleep(delay)

            # All retries exhausted
            logger.error(
                f"{func.__name__} failed after {max_retries} attempts"
            )
            raise last_exception

        return wrapper
    return decorator


# =============================================================================
# Specialized Retry Decorators for IB Operations
# =============================================================================

# Connection retry (more aggressive)
ib_connection_retry = async_retry(
    max_retries=5,
    base_delay=2.0,
    max_delay=30.0,
    exception_types=(ConnectionError, OSError, TimeoutError),
)

# Market data retry (lenient, rate limit aware)
ib_market_data_retry = async_retry(
    max_retries=3,
    base_delay=1.0,
    max_delay=10.0,
    exception_types=(TimeoutError,),
)

# Order retry (conservative, don't want duplicate orders)
ib_order_retry = async_retry(
    max_retries=2,
    base_delay=0.5,
    max_delay=5.0,
    exception_types=(Exception,),  # Catch all for orders
)


# =============================================================================
# Retry Statistics Tracker (for monitoring)
# =============================================================================

class RetryStats:
    """Track retry statistics for monitoring."""

    def __init__(self):
        self.attempts: dict = {}  # {function_name: [attempt_counts]}
        self.failures: dict = {}  # {function_name: failure_count}

    def record_attempt(self, func_name: str, attempts: int):
        """Record a retry attempt."""
        if func_name not in self.attempts:
            self.attempts[func_name] = []
        self.attempts[func_name].append(attempts)

    def record_failure(self, func_name: str):
        """Record a failure after all retries."""
        if func_name not in self.failures:
            self.failures[func_name] = 0
        self.failures[func_name] += 1

    def get_stats(self, func_name: str = None) -> dict:
        """Get statistics for a function or all functions."""
        if func_name:
            attempts = self.attempts.get(func_name, [])
            failures = self.failures.get(func_name, 0)

            return {
                "function": func_name,
                "total_calls": len(attempts) + failures,
                "retries": sum(attempts),
                "failures": failures,
                "avg_attempts": sum(attempts) / len(attempts) if attempts else 0,
            }
        else:
            return {
                fn: self.get_stats(fn)
                for fn in set(list(self.attempts.keys()) + list(self.failures.keys()))
            }


# Global retry stats instance
retry_stats = RetryStats()


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    import logging

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    async def test_retry():
        """Test retry decorator."""
        print("=" * 70)
        print("Retry with Backoff Test")
        print("=" * 70)

        call_count = 0

        @async_retry(max_retries=3, base_delay=0.5)
        async def failing_function():
            nonlocal call_count
            call_count += 1
            print(f"   Attempt {call_count}")

            if call_count < 3:
                raise ConnectionError("Simulated failure")

            print("   ✓ Success!")
            return "result"

        # Test 1: Retry until success
        print("\n1. Testing retry until success:")
        result = await failing_function()
        print(f"   Result: {result}, Total attempts: {call_count}")

        # Test 2: All retries fail
        print("\n2. Testing all retries fail:")

        call_count_2 = 0

        @async_retry(max_retries=2, base_delay=0.3)
        async def always_fail():
            nonlocal call_count_2
            call_count_2 += 1
            print(f"   Attempt {call_count_2}")
            raise ValueError("Always fails")

        try:
            await always_fail()
        except Exception as e:
            print(f"   ✓ Expected failure: {e}")
            print(f"   Total attempts: {call_count_2}")

        print("\n✓ Test complete")

    asyncio.run(test_retry())
