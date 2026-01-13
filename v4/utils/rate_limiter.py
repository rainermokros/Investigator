"""
V4 Rate Limiter Utility

Implements token bucket algorithm for rate limiting IB API requests.

This prevents IB API errors (321, 162, 200) caused by exceeding rate limits.

Usage:
    from v4.utils.rate_limiter import RateLimiter
    import asyncio

    # Create rate limiter: 5 requests per second, burst capacity of 10
    limiter = RateLimiter(requests_per_second=5, burst_capacity=10)

    # Acquire token before making request
    await limiter.acquire()

    # Or acquire multiple tokens
    await limiter.acquire(requests=3)

    # Check wait time without blocking
    wait_time = limiter.get_wait_time()
"""

import asyncio
import time
import logging
from typing import Optional

from v4.utils.logging_setup import get_logger


class RateLimiter:
    """
    Token bucket rate limiter for controlling API request rates.

    Token bucket algorithm allows bursts while maintaining long-term rate limit.
    Perfect for IB's pacing requirements.

    Attributes:
        requests_per_second: Rate limit (tokens refilled per second)
        burst_capacity: Maximum tokens that can accumulate (bucket size)
        tokens: Current token count
        last_refill: Last time tokens were refilled

    Example:
        >>> limiter = RateLimiter(requests_per_second=5, burst_capacity=10)
        >>> await limiter.acquire()  # Blocks if rate limit exceeded
        >>> # Make API request
    """

    def __init__(
        self,
        requests_per_second: float = 5.0,
        burst_capacity: int = 10
    ):
        """
        Initialize rate limiter with token bucket algorithm.

        Args:
            requests_per_second: Rate limit (default: 5 for IB historical data)
            burst_capacity: Maximum burst capacity (default: 10 tokens)
        """
        if requests_per_second <= 0:
            raise ValueError("requests_per_second must be positive")

        if burst_capacity <= 0:
            raise ValueError("burst_capacity must be positive")

        self.requests_per_second = requests_per_second
        self.burst_capacity = burst_capacity
        self.tokens = float(burst_capacity)  # Start with full bucket
        self.last_refill = time.time()

        self.logger = get_logger(__name__)
        self._lock = asyncio.Lock()

        self.logger.info(
            f"RateLimiter initialized: {requests_per_second} req/s, "
            f"burst capacity {burst_capacity}"
        )

    def _refill_tokens(self) -> None:
        """
        Refill tokens based on elapsed time since last refill.

        Uses token bucket algorithm: tokens = min(capacity, old_tokens + elapsed_time * rate)
        """
        now = time.time()
        elapsed = now - self.last_refill

        # Add tokens based on elapsed time
        new_tokens = self.tokens + (elapsed * self.requests_per_second)

        # Cap at burst capacity
        self.tokens = min(new_tokens, float(self.burst_capacity))
        self.last_refill = now

    async def acquire(self, requests: int = 1) -> None:
        """
        Acquire tokens from bucket, blocking if rate limit exceeded.

        Args:
            requests: Number of tokens to acquire (default: 1)

        Raises:
            ValueError: If requests exceeds burst capacity

        Example:
            >>> await limiter.acquire()  # Acquire 1 token
            >>> await limiter.acquire(requests=3)  # Acquire 3 tokens
        """
        if requests <= 0:
            raise ValueError("requests must be positive")

        if requests > self.burst_capacity:
            raise ValueError(
                f"requests ({requests}) exceeds burst capacity ({self.burst_capacity})"
            )

        async with self._lock:
            # Refill tokens first
            self._refill_tokens()

            # Check if we have enough tokens
            if self.tokens >= requests:
                # Enough tokens available - proceed immediately
                self.tokens -= requests
                self.logger.debug(
                    f"Rate limiter: acquired {requests} token(s), "
                    f"{self.tokens:.1f} tokens remaining"
                )
                return

            # Not enough tokens - calculate wait time
            tokens_needed = requests - self.tokens
            wait_time = tokens_needed / self.requests_per_second

            self.logger.info(
                f"Rate limit active: waiting {wait_time:.2f}s before request "
                f"({self.tokens:.1f}/{requests} tokens available)"
            )

            # Wait for tokens to refill
            await asyncio.sleep(wait_time)

            # Refill and consume tokens
            self._refill_tokens()
            self.tokens -= requests

            self.logger.debug(
                f"Rate limiter: acquired {requests} token(s) after wait, "
                f"{self.tokens:.1f} tokens remaining"
            )

    async def wait_until_ready(self, timeout: Optional[float] = None) -> bool:
        """
        Wait until rate limiter is ready for next request.

        Args:
            timeout: Maximum time to wait in seconds (None = wait indefinitely)

        Returns:
            True if ready, False if timeout exceeded

        Example:
            >>> ready = await limiter.wait_until_ready(timeout=5.0)
            >>> if ready:
            ...     # Make request
        """
        async with self._lock:
            self._refill_tokens()

            if self.tokens >= 1:
                return True

            # Calculate wait time
            wait_time = (1 - self.tokens) / self.requests_per_second

            if timeout is not None and wait_time > timeout:
                self.logger.warning(
                    f"Rate limiter timeout: need {wait_time:.2f}s but timeout is {timeout:.2f}s"
                )
                return False

            await asyncio.sleep(wait_time)
            self._refill_tokens()

            return True

    def get_wait_time(self) -> float:
        """
        Get seconds until next request can be made without blocking.

        Returns 0.0 if tokens are available.

        Returns:
            Wait time in seconds

        Example:
            >>> wait = limiter.get_wait_time()
            >>> if wait > 0:
            ...     print(f"Must wait {wait}s before next request")
        """
        self._refill_tokens()

        if self.tokens >= 1:
            return 0.0

        return (1 - self.tokens) / self.requests_per_second

    def set_rate(self, requests_per_second: float) -> None:
        """
        Dynamically adjust rate limit.

        Useful for auto-reducing rate when IB errors detected.

        Args:
            requests_per_second: New rate limit (requests per second)

        Example:
            >>> limiter.set_rate(2.5)  # Reduce to 2.5 req/s
        """
        if requests_per_second <= 0:
            raise ValueError("requests_per_second must be positive")

        old_rate = self.requests_per_second
        self.requests_per_second = requests_per_second

        self.logger.info(
            f"Rate limiter adjusted: {old_rate} -> {requests_per_second} req/s"
        )

    def get_status(self) -> dict:
        """
        Get current rate limiter status.

        Returns:
            Dictionary with rate, tokens, burst_capacity, wait_time

        Example:
            >>> status = limiter.get_status()
            >>> print(f"Tokens: {status['tokens']}")
        """
        self._refill_tokens()

        return {
            'rate': self.requests_per_second,
            'tokens': self.tokens,
            'burst_capacity': self.burst_capacity,
            'wait_time': self.get_wait_time()
        }

    def __repr__(self) -> str:
        """String representation."""
        return (
            f"RateLimiter(rate={self.requests_per_second} req/s, "
            f"tokens={self.tokens:.1f}/{self.burst_capacity})"
        )


# ============================================================================
# Test Function
# ============================================================================

async def _test_rate_limiter():
    """Test rate limiter with simulated requests."""
    print("Testing RateLimiter...")

    # Test 1: Basic rate limiting
    print("\n1. Testing basic rate limiting (5 req/s, 3 requests)...")
    limiter = RateLimiter(requests_per_second=5, burst_capacity=10)

    start = time.time()
    for i in range(3):
        await limiter.acquire()
        print(f"  Request {i+1} completed at {time.time() - start:.2f}s")

    elapsed = time.time() - start
    print(f"  Total time: {elapsed:.2f}s (expected ~0.4s for burst)")
    assert elapsed < 1.0, "Burst should be fast"

    # Test 2: Rate limit activation
    print("\n2. Testing rate limit activation (5 req/s, burst=5, 15 requests)...")
    limiter = RateLimiter(requests_per_second=5, burst_capacity=5)

    start = time.time()
    for i in range(15):
        await limiter.acquire()
        if i == 4:
            print(f"  Request {i+1} (burst exhausted) at {time.time() - start:.2f}s")
        elif i == 5:
            print(f"  Request {i+1} (first limited) at {time.time() - start:.2f}s")

    elapsed = time.time() - start
    print(f"  Total time: {elapsed:.2f}s (expected ~2.0s with rate limiting)")
    assert elapsed >= 1.8, "Should take at least 2s due to rate limiting"

    # Test 3: get_wait_time
    print("\n3. Testing get_wait_time()...")
    limiter = RateLimiter(requests_per_second=5, burst_capacity=3)

    # Exhaust burst
    for _ in range(3):
        await limiter.acquire()

    wait_time = limiter.get_wait_time()
    print(f"  Wait time after burst: {wait_time:.2f}s (expected ~0.2s)")
    assert wait_time > 0, "Should need to wait after burst exhausted"

    # Test 4: Dynamic rate adjustment
    print("\n4. Testing dynamic rate adjustment...")
    limiter = RateLimiter(requests_per_second=10, burst_capacity=10)

    # Exhaust some tokens
    for _ in range(5):
        await limiter.acquire()

    print(f"  Tokens before reduction: {limiter.get_status()['tokens']:.1f}")
    limiter.set_rate(5.0)
    print(f"  Rate reduced to 5 req/s")

    # Test 5: Token refill over time
    print("\n5. Testing token refill over time...")
    limiter = RateLimiter(requests_per_second=5, burst_capacity=10)

    # Exhaust all tokens
    for _ in range(10):
        await limiter.acquire()

    print(f"  Tokens exhausted: {limiter.get_status()['tokens']:.1f}")

    # Wait 0.5 seconds (should refill ~2.5 tokens)
    await asyncio.sleep(0.5)

    tokens_after_wait = limiter.get_status()['tokens']
    print(f"  Tokens after 0.5s wait: {tokens_after_wait:.1f} (expected ~2.5)")
    assert 2.0 <= tokens_after_wait <= 3.0, "Should have refilled some tokens"

    print("\n✓ All tests passed!")


if __name__ == "__main__":
    asyncio.run(_test_rate_limiter())
