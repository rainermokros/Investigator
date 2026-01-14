"""
V4 Retry Helper Tests

Tests for retry_with_backoff decorator and AsyncRetryExecutor.
"""

import pytest
import asyncio
import time
from v4.execution.retry_helper import retry_with_backoff, AsyncRetryExecutor, RetryError


@pytest.mark.asyncio
async def test_retry_success_on_second_attempt():
    """Test retry succeeds after initial failure."""
    attempt_count = 0

    @retry_with_backoff(max_retries=3, base_delay=0.1)
    async def flaky_function():
        nonlocal attempt_count
        attempt_count += 1
        if attempt_count == 1:
            raise ConnectionError("Temporary failure")
        return "success"

    result = await flaky_function()
    assert result == "success"
    assert attempt_count == 2


@pytest.mark.asyncio
async def test_retry_all_attempts_failed():
    """Test all retry attempts exhausted."""
    @retry_with_backoff(max_retries=2, base_delay=0.1)
    async def always_failing_function():
        raise ConnectionError("Always fails")

    with pytest.raises(RetryError):
        await always_failing_function()


@pytest.mark.asyncio
async def test_no_retry_for_non_retryable_error():
    """Test non-retryable errors skip retry logic."""
    attempt_count = 0

    @retry_with_backoff(
        max_retries=3,
        base_delay=0.1,
        non_retryable_errors=(ValueError,)
    )
    async def function_with_value_error():
        nonlocal attempt_count
        attempt_count += 1
        raise ValueError("Invalid input")

    with pytest.raises(ValueError):
        await function_with_value_error()

    # Should only attempt once (no retry for ValueError)
    assert attempt_count == 1


@pytest.mark.asyncio
async def test_retry_executor_success():
    """Test AsyncRetryExecutor executes successfully."""
    executor = AsyncRetryExecutor(max_retries=3, base_delay=0.1)

    async def working_function(x, y):
        return x + y

    result = await executor.execute(working_function, 2, 3)
    assert result == 5


@pytest.mark.asyncio
async def test_retry_executor_with_retry():
    """Test AsyncRetryExecutor retries on failure."""
    attempt_count = 0
    executor = AsyncRetryExecutor(max_retries=3, base_delay=0.1)

    async def flaky_function():
        nonlocal attempt_count
        attempt_count += 1
        if attempt_count < 3:
            raise ConnectionError("Temporary failure")
        return "success"

    result = await executor.execute(flaky_function)
    assert result == "success"
    assert attempt_count == 3


@pytest.mark.asyncio
async def test_exponential_backoff_delays():
    """Test exponential backoff increases delay."""
    delays = []

    async def track_delay():
        start = time.time()
        await asyncio.sleep(0.01)  # Minimal sleep
        return time.time() - start

    @retry_with_backoff(max_retries=3, base_delay=0.1)
    async def failing_function():
        raise ConnectionError("Fail")

    start_time = time.time()
    with pytest.raises(RetryError):
        await failing_function()
    total_time = time.time() - start_time

    # Should have delays: ~0.1, ~0.2, ~0.4 (exponential)
    assert total_time >= 0.6  # At least 0.1+0.2+0.4 seconds


@pytest.mark.asyncio
async def test_max_delay_cap():
    """Test max_delay parameter caps exponential backoff."""
    executor = AsyncRetryExecutor(
        max_retries=5,
        base_delay=1.0,
        max_delay=2.0  # Cap at 2 seconds
    )

    # With base_delay=1.0, exponential would be: 1, 2, 4, 8, 16
    # But max_delay=2.0 caps at: 1, 2, 2, 2, 2
    # Total should be ~9 seconds (not 31)

    async def always_failing():
        raise ConnectionError("Fail")

    start_time = time.time()
    with pytest.raises(RetryError):
        await executor.execute(always_failing)
    total_time = time.time() - start_time

    # Should be approximately: 0 (initial) + 1 + 2 + 2 + 2 + 2 = ~9 seconds
    # Allow some tolerance for execution time
    assert 8.0 <= total_time <= 11.0
