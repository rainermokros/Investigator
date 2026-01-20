"""
Circuit Breaker Pattern for IB API Operations

Prevents cascading failures by temporarily disabling operations
that are failing repeatedly.

States:
- CLOSED: Normal operation (requests pass through)
- OPEN: Circuit is tripped (requests fail immediately)
- HALF_OPEN: Testing if service has recovered

Usage:
    from v5.utils.circuit_breaker import CircuitBreaker, cb_decorator

    breaker = CircuitBreaker(
        name="ib_api",
        failure_threshold=5,
        timeout=60.0,
        half_open_attempts=1
    )

    # Option 1: Context manager
    with breaker:
        result = await ib.someOperation()

    # Option 2: Decorator
    @cb_decorator(breaker)
    async def fetch_data():
        return await ib.reqTickersAsync(...)
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, Callable, Any, Dict
from functools import wraps
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class CircuitBreakerConfig:
    """Circuit breaker configuration."""
    name: str
    failure_threshold: int = 5  # Number of failures before tripping
    timeout: float = 60.0  # Seconds to wait before trying again (OPEN -> HALF_OPEN)
    half_open_attempts: int = 1  # Number of successful attempts needed (HALF_OPEN -> CLOSED)
    exception_types: tuple = (Exception,)  # Exceptions that count as failures


class CircuitBreakerState:
    """Circuit breaker state enum."""
    CLOSED = "CLOSED"  # Normal operation
    OPEN = "OPEN"  # Circuit tripped, rejecting requests
    HALF_OPEN = "HALF_OPEN"  # Testing if service recovered


class CircuitBreakerError(Exception):
    """Raised when circuit breaker is OPEN."""
    pass


class CircuitBreaker:
    """
    Circuit breaker for preventing cascading failures.

    Protects against:
    - Repeated API failures
    - Network timeouts
    - Service unavailability

    Example:
        breaker = CircuitBreaker("ib_api", failure_threshold=5, timeout=60)

        try:
            with breaker:
                result = await ib.operation()
        except CircuitBreakerError:
            logger.error("Circuit breaker is OPEN, skipping request")
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        timeout: float = 60.0,
        half_open_attempts: int = 1,
        exception_types: tuple = (Exception,),
    ):
        """
        Initialize circuit breaker.

        Args:
            name: Circuit breaker name (for logging)
            failure_threshold: Failures before tripping (default: 5)
            timeout: Seconds before trying again (default: 60)
            half_open_attempts: Successes needed to close (default: 1)
            exception_types: Exceptions that count as failures
        """
        self.name = name
        self.config = CircuitBreakerConfig(
            name=name,
            failure_threshold=failure_threshold,
            timeout=timeout,
            half_open_attempts=half_open_attempts,
            exception_types=exception_types,
        )

        # State
        self._state = CircuitBreakerState.CLOSED
        self._failure_count = 0
        self._success_count = 0  # For HALF_OPEN state
        self._last_failure_time: Optional[datetime] = None
        self._opened_at: Optional[datetime] = None

        # Lock for thread safety
        self._lock = asyncio.Lock()

        logger.info(
            f"CircuitBreaker '{name}' initialized: "
            f"threshold={failure_threshold}, timeout={timeout}s"
        )

    @property
    def state(self) -> str:
        """Get current state."""
        return self._state

    @property
    def is_open(self) -> bool:
        """Check if circuit is OPEN (rejecting requests)."""
        return self._state == CircuitBreakerState.OPEN

    async def __aenter__(self):
        """Enter context manager (raises if OPEN)."""
        await self._check_state()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Exit context manager (record success/failure)."""
        if exc_type is not None:
            await self.on_failure(exc_val)
        else:
            await self.on_success()
        return False  # Don't suppress exceptions

    def __enter__(self):
        """Synchronous context manager entry."""
        # For compatibility with sync code (though primarily designed for async)
        raise NotImplementedError("Use async context manager: 'async with breaker:'")

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Synchronous context manager exit."""
        return False

    async def _check_state(self) -> None:
        """
        Check if circuit is open and raise if so.

        Raises:
            CircuitBreakerError: If circuit is OPEN
        """
        async with self._lock:
            # If OPEN, check if timeout has elapsed
            if self._state == CircuitBreakerState.OPEN:
                if self._opened_at:
                    elapsed = (datetime.now() - self._opened_at).total_seconds()
                    if elapsed >= self.config.timeout:
                        # Transition to HALF_OPEN
                        self._state = CircuitBreakerState.HALF_OPEN
                        self._success_count = 0
                        logger.info(
                            f"CircuitBreaker '{self.name}': "
                            f"OPEN → HALF_OPEN (timeout elapsed after {elapsed:.1f}s)"
                        )
                    else:
                        # Still in cooldown period
                        raise CircuitBreakerError(
                            f"CircuitBreaker '{self.name}' is OPEN "
                            f"(rejecting requests for {self.config.timeout - elapsed:.1f}s more)"
                        )

    async def on_success(self) -> None:
        """Record successful operation."""
        async with self._lock:
            if self._state == CircuitBreakerState.HALF_OPEN:
                self._success_count += 1

                if self._success_count >= self.config.half_open_attempts:
                    # Close the circuit
                    self._state = CircuitBreakerState.CLOSED
                    self._failure_count = 0
                    self._success_count = 0
                    self._opened_at = None
                    logger.info(
                        f"CircuitBreaker '{self.name}': "
                        f"HALF_OPEN → CLOSED (service recovered)"
                    )
                else:
                    logger.debug(
                        f"CircuitBreaker '{self.name}': "
                        f"HALF_OPEN success {self._success_count}/{self.config.half_open_attempts}"
                    )

            elif self._state == CircuitBreakerState.CLOSED:
                # Reset failure count on success
                if self._failure_count > 0:
                    logger.debug(
                        f"CircuitBreaker '{self.name}': "
                        f"resetting failure count ({self._failure_count} → 0)"
                    )
                    self._failure_count = 0

    async def on_failure(self, exception: Exception) -> None:
        """
        Record failed operation.

        Args:
            exception: Exception that occurred
        """
        # Check if this exception type should be tracked
        if not isinstance(exception, self.config.exception_types):
            return

        async with self._lock:
            self._failure_count += 1
            self._last_failure_time = datetime.now()

            logger.warning(
                f"CircuitBreaker '{self.name}': "
                f"failure recorded ({self._failure_count}/{self.config.failure_threshold})"
            )

            # Check if threshold exceeded
            if (self._state == CircuitBreakerState.CLOSED and
                self._failure_count >= self.config.failure_threshold):

                # Trip the circuit
                self._state = CircuitBreakerState.OPEN
                self._opened_at = datetime.now()

                logger.error(
                    f"CircuitBreaker '{self.name}': "
                    f"CLOSED → OPEN (threshold reached: {self._failure_count} failures)"
                )

            elif self._state == CircuitBreakerState.HALF_OPEN:
                # Service still failing, go back to OPEN
                self._state = CircuitBreakerState.OPEN
                self._opened_at = datetime.now()
                self._success_count = 0

                logger.error(
                    f"CircuitBreaker '{self.name}': "
                    f"HALF_OPEN → OPEN (service not recovered)"
                )

    def get_stats(self) -> Dict[str, Any]:
        """Get circuit breaker statistics."""
        return {
            "name": self.name,
            "state": self._state,
            "failure_count": self._failure_count,
            "success_count": self._success_count,
            "last_failure_time": self._last_failure_time.isoformat() if self._last_failure_time else None,
            "opened_at": self._opened_at.isoformat() if self._opened_at else None,
            "config": {
                "failure_threshold": self.config.failure_threshold,
                "timeout": self.config.timeout,
                "half_open_attempts": self.config.half_open_attempts,
            }
        }

    def reset(self) -> None:
        """Reset circuit breaker to CLOSED state (for testing/recovery)."""
        self._state = CircuitBreakerState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time = None
        self._opened_at = None
        logger.info(f"CircuitBreaker '{self.name}': reset to CLOSED")


# =============================================================================
# Decorator
# =============================================================================

def cb_decorator(circuit_breaker: CircuitBreaker):
    """
    Decorator to wrap async functions with circuit breaker.

    Usage:
        @cb_decorator(breaker)
        async def my_function():
            return await risky_operation()
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            async with circuit_breaker:
                return await func(*args, **kwargs)
        return wrapper
    return decorator


# =============================================================================
# Pre-configured Breakers
# =============================================================================

# IB API circuit breakers
IB_TWS_BREAKER = CircuitBreaker(
    name="ib_tws",
    failure_threshold=3,
    timeout=30.0,
    half_open_attempts=2,
    exception_types=(ConnectionError, TimeoutError),
)

IB_MARKET_DATA_BREAKER = CircuitBreaker(
    name="ib_market_data",
    failure_threshold=10,
    timeout=60.0,
    half_open_attempts=3,
    exception_types=(TimeoutError,),
)

IB_ORDER_BREAKER = CircuitBreaker(
    name="ib_orders",
    failure_threshold=2,  # More aggressive for orders
    timeout=120.0,  # Longer cooldown
    half_open_attempts=1,
    exception_types=(Exception,),  # All exceptions count for orders
)


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    import logging

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    async def test_circuit_breaker():
        """Test circuit breaker behavior."""
        print("=" * 70)
        print("Circuit Breaker Test")
        print("=" * 70)

        breaker = CircuitBreaker(
            name="test",
            failure_threshold=3,
            timeout=5.0,
            half_open_attempts=1,
        )

        # Test 1: Successful operations
        print("\n1. Testing successful operations...")
        for i in range(2):
            async with breaker:
                print(f"   Operation {i+1} succeeded")
                await breaker.on_success()

        print(f"   State: {breaker.state}, Failures: {breaker._failure_count}")

        # Test 2: Failures until trip
        print("\n2. Testing failures...")
        for i in range(3):
            try:
                async with breaker:
                    raise Exception("Simulated failure")
            except CircuitBreakerError:
                print(f"   Circuit breaker OPEN (as expected)")
                break
            except Exception as e:
                print(f"   Operation {i+1} failed: {e}")
                await breaker.on_failure(e)
            print(f"   State: {breaker.state}, Failures: {breaker._failure_count}")

        # Test 3: Try to use while OPEN
        print("\n3. Testing while OPEN...")
        try:
            async with breaker:
                print("   This should not execute")
        except CircuitBreakerError as e:
            print(f"   ✓ Blocked: {e}")

        # Test 4: Wait for timeout and HALF_OPEN
        print("\n4. Waiting for timeout (5s)...")
        await asyncio.sleep(5)

        print("   Testing HALF_OPEN...")
        async with breaker:
            print("   Operation succeeded in HALF_OPEN")
            await breaker.on_success()

        print(f"   State: {breaker.state}")

        # Test 5: Stats
        print("\n5. Circuit breaker stats:")
        import json
        print(json.dumps(breaker.get_stats(), indent=2, default=str))

        print("\n✓ Test complete")

    asyncio.run(test_circuit_breaker())
