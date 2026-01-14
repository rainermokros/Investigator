"""
V4 Retry Helper

Retry failed operations with exponential backoff.

Usage:
    from v4.execution.retry_helper import retry_with_backoff, AsyncRetryExecutor

    # Decorator approach
    @retry_with_backoff(max_retries=3, base_delay=1.0)
    async def place_order(order):
        return await ib_api.place_order(order)

    # Executor approach
    executor = AsyncRetryExecutor(max_retries=3)
    result = await executor.execute(place_order, order)
"""

import asyncio
import logging
from typing import Callable, Any, Type, Tuple, List
from functools import wraps

logger = logging.getLogger(__name__)


class RetryError(Exception):
    """Raised when all retry attempts exhausted."""
    pass


def retry_with_backoff(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 10.0,
    retryable_errors: Tuple[Type[Exception], ...] = (Exception,),
    non_retryable_errors: Tuple[Type[Exception], ...] = ()
):
    """
    Decorator to retry function with exponential backoff.

    Args:
        max_retries: Maximum number of retry attempts
        base_delay: Initial delay in seconds (doubles each retry)
        max_delay: Maximum delay between retries
        retryable_errors: Exception types that trigger retry
        non_retryable_errors: Exception types that skip retry

    Example:
        @retry_with_backoff(max_retries=3, base_delay=1.0)
        async def place_order(order):
            # May raise ConnectionError (retryable)
            # May raise ValueError (non-retryable)
            return await ib_api.place_order(order)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)

                except non_retryable_errors as e:
                    # Don't retry these errors
                    logger.error(f"Non-retryable error in {func.__name__}: {str(e)}")
                    raise

                except retryable_errors as e:
                    last_exception = e

                    if attempt < max_retries:
                        # Calculate delay with exponential backoff
                        delay = min(base_delay * (2 ** attempt), max_delay)

                        logger.warning(
                            f"Retryable error in {func.__name__} "
                            f"(attempt {attempt + 1}/{max_retries}): {str(e)}. "
                            f"Retrying in {delay:.1f}s..."
                        )

                        await asyncio.sleep(delay)
                    else:
                        # All retries exhausted
                        logger.error(
                            f"All retries exhausted for {func.__name__}: {str(e)}"
                        )
                        raise RetryError(
                            f"Failed after {max_retries} retries: {str(e)}"
                        ) from e

            # Should never reach here
            raise RetryError("Unexpected error in retry logic")

        return wrapper
    return decorator


class AsyncRetryExecutor:
    """
    Execute async operations with retry logic.

    Use case: Retry order placement, IB API calls, etc.
    """

    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 10.0
    ):
        """
        Initialize retry executor.

        Args:
            max_retries: Maximum number of retry attempts
            base_delay: Initial delay in seconds
            max_delay: Maximum delay between retries

        Example:
            >>> executor = AsyncRetryExecutor(max_retries=3)
            >>> result = await executor.execute(place_order, order)
        """
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay

    async def execute(
        self,
        func: Callable,
        *args,
        retryable_exceptions: List[Type[Exception]] = None,
        non_retryable_exceptions: List[Type[Exception]] = None,
        **kwargs
    ) -> Any:
        """
        Execute function with retry logic.

        Args:
            func: Async function to execute
            *args: Function arguments
            retryable_exceptions: Exception types that trigger retry
            non_retryable_exceptions: Exception types that skip retry
            **kwargs: Function keyword arguments

        Returns:
            Function return value

        Raises:
            RetryError: If all retries exhausted
            Exception: If non-retryable error raised

        Example:
            >>> result = await executor.execute(
            ...     place_order,
            ...     order,
            ...     retryable_exceptions=[ConnectionError, TimeoutError]
            ... )
        """
        retryable = tuple(retryable_exceptions or [ConnectionError, TimeoutError])
        non_retryable = tuple(non_retryable_exceptions or [ValueError, TypeError])

        @retry_with_backoff(
            max_retries=self.max_retries,
            base_delay=self.base_delay,
            max_delay=self.max_delay,
            retryable_errors=retryable,
            non_retryable_errors=non_retryable
        )
        async def _execute():
            return await func(*args, **kwargs)

        return await _execute()
