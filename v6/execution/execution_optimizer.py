"""
Execution Optimizer Module

Provides order execution optimization with randomized timing and smart placement.
Reduces slippage and avoids predictable patterns that could be exploited.

Key features:
- Randomized entry timing (0-60 second jitter)
- Limit order preference with market order fallback
- Round number avoidance for strike selection
- Optimization decision logging

Usage:
    from v6.execution.execution_optimizer import ExecutionOptimizer
    from v6.utils.ib_connection import IBConnectionManager

    ib_conn = IBConnectionManager()
    optimizer = ExecutionOptimizer(ib_conn, random_range_seconds=60)

    # Optimize entry timing
    signal_time = datetime.now()
    optimized_time = optimizer.optimize_entry_timing(signal_time, strategy_id="iron_condor_1")

    # Check if limit order should be used
    use_limit = optimizer.should_use_limit_order("iron_condor")

    # Calculate optimal limit price
    limit_price = optimizer.calculate_optimal_limit_price(
        entry_price=2.50,
        bid=2.45,
        ask=2.55,
        direction="long"
    )

    # Adjust strike to avoid round numbers
    adjusted_strike = optimizer.adjust_strike_avoid_round_numbers(
        strike=400.0,
        option_type="call"
    )
"""

import logging
import hashlib
from datetime import datetime, time, timedelta
from typing import Any, Optional

import numpy as np


logger = logging.getLogger(__name__)


class ExecutionOptimizer:
    """
    Optimize order execution to reduce slippage and avoid predictable patterns.

    Randomizes entry timing, prefers limit orders, and avoids obvious
    support/resistance levels like round numbers.

    Attributes:
        ib_connection: IB connection manager (optional for some operations)
        random_range_seconds: Range for random jitter (default: 60)
        max_delay_seconds: Maximum delay for time-sensitive strategies (default: 120)
        market_open: Market open time (default: 9:30 AM ET)
        market_close: Market close time (default: 4:00 PM ET)
        limit_order_timeout_seconds: Timeout before falling back to market order (default: 30)
    """

    # Market hours (ET)
    MARKET_OPEN = time(9, 30)
    MARKET_CLOSE = time(16, 0)

    # Round number increments to avoid
    ROUND_NUMBER_INCREMENTS = [5.0, 10.0, 25.0, 50.0]
    OPTION_QUARTERS = [0.0, 0.25, 0.50, 0.75]

    def __init__(
        self,
        ib_connection: Optional[Any] = None,
        random_range_seconds: int = 60,
        max_delay_seconds: int = 120,
        limit_order_timeout_seconds: int = 30,
    ):
        """
        Initialize execution optimizer.

        Args:
            ib_connection: Optional IB connection manager
            random_range_seconds: Range for random jitter in seconds (default: 60)
            max_delay_seconds: Maximum delay for time-sensitive strategies (default: 120)
            limit_order_timeout_seconds: Timeout before market order fallback (default: 30)
        """
        self.ib_connection = ib_connection
        self.random_range_seconds = random_range_seconds
        self.max_delay_seconds = max_delay_seconds
        self.limit_order_timeout_seconds = limit_order_timeout_seconds

        logger.info(
            f"ExecutionOptimizer initialized: jitter range={random_range_seconds}s, "
            f"max delay={max_delay_seconds}s, limit timeout={limit_order_timeout_seconds}s"
        )

    def optimize_entry_timing(
        self,
        signal_time: datetime,
        strategy_id: Optional[str] = None,
        time_sensitive: bool = False,
    ) -> datetime:
        """
        Add random jitter to entry time to avoid predictable execution patterns.

        Uses strategy_id as seed for reproducibility (logging/debugging).
        Different strategies get different random offsets to avoid correlation.

        Args:
            signal_time: Original signal time
            strategy_id: Optional strategy identifier for seeded randomization
            time_sensitive: If True, limit max delay to max_delay_seconds

        Returns:
            Optimized execution time with random jitter

        Raises:
            ValueError: If optimized time would be after market close
        """
        # Determine max delay based on time sensitivity
        max_delay = self.max_delay_seconds if time_sensitive else self.random_range_seconds

        # Generate random jitter
        # Use strategy_id for consistent randomization if provided
        if strategy_id:
            # Create seeded random generator for reproducibility
            seed = int(hashlib.md5(f"{strategy_id}_{signal_time.date()}".encode()).hexdigest(), 16) % (2**32)
            rng = np.random.RandomState(seed)
            jitter_seconds = rng.integers(0, max_delay)
        else:
            jitter_seconds = np.random.randint(0, max_delay)

        # Calculate optimized time
        optimized_time = signal_time + timedelta(seconds=jitter_seconds)

        # Check if optimized time is within market hours
        if not self._is_within_market_hours(optimized_time):
            # Clamp to market close if delay would push past close
            market_close_datetime = datetime.combine(optimized_time.date(), self.MARKET_CLOSE)
            if optimized_time > market_close_datetime:
                logger.warning(
                    f"Optimized time {optimized_time} is after market close, "
                    f"using immediate execution instead"
                )
                optimized_time = signal_time
                jitter_seconds = 0

        logger.info(
            f"Entry timing optimized: added {jitter_seconds}s jitter "
            f"(strategy={strategy_id or 'unknown'}, time_sensitive={time_sensitive})"
        )

        return optimized_time

    def should_use_limit_order(
        self,
        strategy_type: str,
        liquidity_score: float = 0.8,
    ) -> bool:
        """
        Determine if limit order should be used for entry.

        Defaults to limit orders for most strategies, but may use market
        orders for illiquid options or time-sensitive situations.

        Args:
            strategy_type: Strategy type (iron_condor, put_spread, call_spread, wheel, etc.)
            liquidity_score: Liquidity score from 0-1 (higher = more liquid)

        Returns:
            True if limit order should be used, False for market order
        """
        # Strategies that should always use limit orders
        limit_order_strategies = {
            "iron_condor",
            "put_spread",
            "call_spread",
            "vertical_spread",
            "wheel",
            "iron_butterfly",
            "credit_spread",
            "debit_spread",
        }

        # Use market orders for very illiquid options (liquidity_score < 0.3)
        if liquidity_score < 0.3:
            logger.info(
                f"Low liquidity ({liquidity_score:.2f}) for {strategy_type}, "
                f"using market order"
            )
            return False

        # Default to limit orders for known strategies
        if strategy_type.lower() in limit_order_strategies:
            return True

        # Default to limit order for unknown strategies (safer)
        logger.info(f"Unknown strategy type '{strategy_type}', defaulting to limit order")
        return True

    def calculate_optimal_limit_price(
        self,
        entry_price: float,
        bid: float,
        ask: float,
        direction: str = "long",
        wiggle_room_cents: int = 5,
    ) -> float:
        """
        Calculate optimal limit price based on bid-ask midpoint.

        Uses midpoint for better fill probability while still getting
        a good price. Adds small wiggle room for liquid ETF options.

        Args:
            entry_price: Signal/target entry price
            bid: Current bid price
            ask: Current ask price
            direction: 'long' or 'short'
            wiggle_room_cents: Cents to adjust from midpoint (default: 5)

        Returns:
            Optimal limit price
        """
        # Calculate midpoint
        midpoint = (bid + ask) / 2

        # For long: slightly above midpoint to increase fill probability
        # For short: slightly below midpoint to increase fill probability
        if direction.lower() == "long":
            # Buy at slightly above midpoint
            limit_price = midpoint + (wiggle_room_cents / 100)
        else:
            # Sell at slightly below midpoint
            limit_price = midpoint - (wiggle_room_cents / 100)

        # Ensure limit price is within bid-ask
        limit_price = max(bid, min(ask, limit_price))

        logger.debug(
            f"Optimal limit price calculated: ${limit_price:.2f} "
            f"(midpoint=${midpoint:.2f}, direction={direction})"
        )

        return limit_price

    def adjust_strike_avoid_round_numbers(
        self,
        strike: float,
        option_type: str = "call",
        delta_target: Optional[float] = None,
        tolerance: float = 0.10,
    ) -> float:
        """
        Adjust strike selection to avoid obvious round numbers.

        Round numbers and $0.25 increments are often support/resistance levels.
        This function adjusts the strike slightly to avoid these levels.

        Priority: delta target > round number avoidance (don't hurt strategy).

        Args:
            strike: Original strike from signal
            option_type: 'call' or 'put'
            delta_target: Target delta (if provided, takes priority)
            tolerance: Maximum adjustment in dollars (default: $0.10)

        Returns:
            Adjusted strike avoiding round numbers if possible
        """
        # If delta target is specified, it takes priority
        if delta_target is not None:
            logger.debug(
                f"Delta target {delta_target} specified, using original strike ${strike:.2f}"
            )
            return strike

        # Check if strike is at a round number increment
        is_round_number = any(
            abs(strike % increment) < 0.01 or abs(strike % increment - increment) < 0.01
            for increment in self.ROUND_NUMBER_INCREMENTS
        )

        # Check if strike is at $0.25 increment
        quarter_mod = strike % 1.0
        is_quarter = any(abs(quarter_mod - q) < 0.01 for q in self.OPTION_QUARTERS)

        if not (is_round_number or is_quarter):
            # Strike is already away from obvious levels
            return strike

        # Adjust strike by small amount within tolerance
        # Use +/- $0.05 to $0.10 adjustment
        adjustment = np.random.choice([-0.05, -0.10, 0.05, 0.10])

        # Ensure adjustment doesn't exceed tolerance
        adjustment = max(-tolerance, min(tolerance, adjustment))

        adjusted_strike = strike + adjustment

        logger.info(
            f"Adjusted strike: ${strike:.2f} -> ${adjusted_strike:.2f} "
            f"(avoided round number, adjustment=${adjustment:.2f})"
        )

        return adjusted_strike

    def get_market_order_fallback_time(
        self,
        limit_order_time: datetime,
    ) -> datetime:
        """
        Calculate when to fall back to market order if limit doesn't fill.

        Args:
            limit_order_time: When limit order was placed

        Returns:
            Datetime when market order fallback should trigger
        """
        fallback_time = limit_order_time + timedelta(seconds=self.limit_order_timeout_seconds)

        logger.debug(
            f"Market order fallback scheduled for {fallback_time} "
            f"({self.limit_order_timeout_seconds}s after limit order)"
        )

        return fallback_time

    def should_fallback_to_market(
        self,
        order_placed_time: datetime,
        current_time: datetime,
        is_filled: bool = False,
    ) -> bool:
        """
        Determine if order should fall back to market order.

        Args:
            order_placed_time: When the limit order was placed
            current_time: Current time
            is_filled: Whether the order has already filled

        Returns:
            True if should fall back to market order
        """
        # Don't fall back if already filled
        if is_filled:
            return False

        # Check if timeout has elapsed
        elapsed = (current_time - order_placed_time).total_seconds()
        should_fallback = elapsed >= self.limit_order_timeout_seconds

        if should_fallback:
            logger.info(
                f"Limit order timeout after {elapsed:.1f}s, falling back to market order"
            )

        return should_fallback

    def _is_within_market_hours(self, dt: datetime) -> bool:
        """
        Check if datetime is within regular market hours.

        Args:
            dt: Datetime to check

        Returns:
            True if within market hours (9:30 AM - 4:00 PM ET)
        """
        # Check if it's a weekday
        if dt.weekday() >= 5:  # Saturday = 5, Sunday = 6
            return False

        # Check if time is within market hours
        current_time = dt.time()
        return self.MARKET_OPEN <= current_time <= self.MARKET_CLOSE

    def calculate_execution_delay(self, signal_time: datetime, execution_time: datetime) -> float:
        """
        Calculate actual delay from signal to execution.

        Useful for tracking optimization effectiveness.

        Args:
            signal_time: Original signal time
            execution_time: Actual execution time

        Returns:
            Delay in seconds
        """
        delay = (execution_time - signal_time).total_seconds()
        return delay

    def log_optimization_decision(
        self,
        strategy_id: str,
        decision_type: str,
        details: dict,
    ) -> None:
        """
        Log optimization decision for audit trail.

        Args:
            strategy_id: Strategy identifier
            decision_type: Type of decision (timing, order_type, price, strike)
            details: Decision details dictionary
        """
        logger.info(
            f"Execution optimization decision: strategy={strategy_id}, "
            f"type={decision_type}, details={details}"
        )


def optimize_entry_timing(
    signal_time: datetime,
    strategy_id: Optional[str] = None,
    random_range_seconds: int = 60,
) -> datetime:
    """
    Convenience function for optimizing entry timing.

    Args:
        signal_time: Original signal time
        strategy_id: Optional strategy identifier
        random_range_seconds: Range for random jitter

    Returns:
        Optimized execution time
    """
    optimizer = ExecutionOptimizer(random_range_seconds=random_range_seconds)
    return optimizer.optimize_entry_timing(signal_time, strategy_id=strategy_id)
