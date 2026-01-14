# Phase 7 Plan 3: TP/SL Automation & Retry Logic

**Goal:** Implement automated position monitoring for take profit/stop loss conditions and add retry logic with exponential backoff for failed orders.

---

## Overview

This plan implements automated position monitoring to close positions when TP/SL conditions are reached, and adds retry logic to handle transient failures in order placement.

**What This Delivers:**
- PositionMonitor class for TP/SL automation
- Daily position monitoring script (runs Tue-Thu)
- Auto-close positions when TP/SL/DTE/Delta conditions met
- Retry logic with exponential backoff (1s, 2s, 4s)
- Lifecycle management (entry → monitoring → exit)
- Comprehensive TP/SL and retry tests

**Key Features:**
- **Take Profit:** Close when premium down to $0.10-$0.20 (80% profit)
- **Stop Loss:** Close when premium up 2x OR |delta| > 0.30
- **Time Exit:** Close when DTE ≤ 5 days
- **Retry:** Exponential backoff for transient failures
- **Logging:** All exits logged to database with reason

---

## Implementation Tasks

### Task 1: Create PositionMonitor Class

**File:** `v4/execution/position_monitor.py`

**Purpose:** Monitor open positions and auto-close when TP/SL conditions met.

```python
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import asyncio
import logging

logger = logging.getLogger(__name__)

class PositionMonitor:
    """
    Monitor open positions and auto-close on TP/SL conditions.

    Conditions:
        - TP (Take Profit): current_premium ≤ entry_premium * 0.20 (80% profit)
        - SL (Stop Loss): current_premium ≥ entry_premium * 2.0 (2x loss)
        - SL (Delta): |current_delta| > 0.30
        - Time Exit: DTE ≤ 5 days

    Runs: Tuesday-Thursday (avoid Monday/Friday expiration volatility)
    """

    def __init__(
        self,
        config,
        strategy_logger,
        order_executor=None,
        tp_percent: float = 0.20,
        sl_multiplier: float = 2.0,
        sl_delta: float = 0.30,
        min_dte: int = 5
    ):
        self.config = config
        self.logger_db = strategy_logger
        self.executor = order_executor

        # TP/SL parameters
        self.tp_percent = tp_percent  # Close at 80% profit
        self.sl_multiplier = sl_multiplier  # Close at 2x loss
        self.sl_delta = sl_delta  # Close if |delta| > 0.30
        self.min_dte = min_dte  # Close if DTE ≤ 5 days

    async def check_and_close_positions(
        self,
        dry_run: bool = False
    ) -> Dict[str, Any]:
        """
        Check all open positions and close those meeting TP/SL conditions.

        Args:
            dry_run: If True, check conditions but don't close

        Returns:
            {
                'positions_checked': int,
                'positions_closed': int,
                'close_reasons': {
                    'TP': int,  # Take profit
                    'SL_PREMIUM': int,  # Stop loss (premium)
                    'SL_DELTA': int,  # Stop loss (delta)
                    'DTE': int  # Time exit
                },
                'errors': List[str]
            }
        """
        # Get all open positions
        open_positions = self._get_open_positions()

        results = {
            'positions_checked': len(open_positions),
            'positions_closed': 0,
            'close_reasons': {
                'TP': 0,
                'SL_PREMIUM': 0,
                'SL_DELTA': 0,
                'DTE': 0
            },
            'errors': []
        }

        for position in open_positions:
            try:
                # Check TP/SL conditions
                close_reason = self._check_exit_conditions(position)

                if close_reason:
                    logger.info(
                        f"Position {position['id']} meets {close_reason} condition. "
                        f"Symbol: {position['symbol']}, Strike: {position['strike']}, "
                        f"Entry: ${position['entry_price']:.2f}, Current: ${position['current_price']:.2f}"
                    )

                    if not dry_run:
                        # Close position
                        await self._close_position(position, close_reason)
                        results['positions_closed'] += 1
                        results['close_reasons'][close_reason] += 1
                    else:
                        logger.info(f"DRY RUN: Would close position {position['id']}")
                else:
                    logger.debug(
                        f"Position {position['id']} holds. "
                        f"Entry: ${position['entry_price']:.2f}, Current: ${position['current_price']:.2f}"
                    )

            except Exception as e:
                error_msg = f"Error checking position {position.get('id')}: {str(e)}"
                logger.error(error_msg)
                results['errors'].append(error_msg)

        # Log summary
        logger.info(
            f"Position check complete: {results['positions_checked']} checked, "
            f"{results['positions_closed']} closed"
        )

        return results

    def _get_open_positions(self) -> List[Dict[str, Any]]:
        """
        Get all open positions from database.

        Returns:
            List of position dicts with keys:
                id, strategy_execution_id, leg_number, symbol, action, right,
                strike, expiration, entry_price, quantity, delta, dte_entry
        """
        query = """
            SELECT
                ol.id,
                ol.strategy_execution_id,
                ol.leg_number,
                se.symbol,
                ol.action,
                ol.right,
                ol.strike,
                ol.expiration,
                ol.entry_price,
                ol.quantity,
                ol.delta,
                ol.dte_entry
            FROM option_legs ol
            JOIN strategy_executions se ON ol.strategy_execution_id = se.id
            WHERE ol.status = 'OPEN'
            ORDER BY se.symbol, ol.expiration
        """

        positions = self.logger_db.execute_query(query)

        # Add current market data to each position
        for pos in positions:
            pos['current_price'] = self._get_current_premium(pos)
            pos['current_dte'] = self._calculate_dte(pos['expiration'])
            pos['current_delta'] = self._get_current_delta(pos)

        return positions

    def _check_exit_conditions(self, position: Dict[str, Any]) -> Optional[str]:
        """
        Check if position meets any exit condition.

        Args:
            position: Position dict with entry_price, current_price, current_delta, current_dte

        Returns:
            Exit reason ('TP', 'SL_PREMIUM', 'SL_DELTA', 'DTE') or None
        """
        entry_price = position['entry_price']
        current_price = position['current_price']
        current_delta = position.get('current_delta', 0.0)
        current_dte = position['current_dte']

        # Take Profit: premium down to 20% of entry (80% profit)
        if current_price <= entry_price * self.tp_percent:
            return 'TP'

        # Stop Loss (Premium): premium up to 2x entry
        if current_price >= entry_price * self.sl_multiplier:
            return 'SL_PREMIUM'

        # Stop Loss (Delta): |delta| > 0.30
        if abs(current_delta) > self.sl_delta:
            return 'SL_DELTA'

        # Time Exit: DTE ≤ 5 days
        if current_dte <= self.min_dte:
            return 'DTE'

        # No exit condition met
        return None

    async def _close_position(
        self,
        position: Dict[str, Any],
        reason: str
    ) -> bool:
        """
        Close position by placing opposite order.

        Args:
            position: Position dict to close
            reason: Exit reason for logging

        Returns:
            True if closed successfully
        """
        # Determine opposite action
        opposite_action = 'SELL' if position['action'] == 'BUY' else 'BUY'

        logger.info(
            f"Closing position {position['id']} ({reason}). "
            f"Order: {opposite_action} {position['quantity']} {position['symbol']} "
            f"{position['strike']} {position['right']} {position['expiration']}"
        )

        # Create closing order
        closing_order = TradeParams(
            symbol=position['symbol'],
            action=opposite_action,
            right=position['right'],
            strike=position['strike'],
            expiration=position['expiration'],
            quantity=position['quantity'],
            order_type='MARKET'  # Use market order for quick exit
        )

        # TODO: Place closing order via executor
        # For now, just log to database as closed
        self._log_exit(position, reason, closing_price=position['current_price'])

        return True

    def _log_exit(
        self,
        position: Dict[str, Any],
        reason: str,
        closing_price: float
    ):
        """Log position exit to database."""
        query = """
            UPDATE option_legs
            SET
                exit_price = ?,
                exit_date = ?,
                exit_reason = ?,
                profit_loss = ?,
                status = 'CLOSED'
            WHERE id = ?
        """

        # Calculate P&L
        if position['action'] == 'SELL':
            profit_loss = (position['entry_price'] - closing_price) * position['quantity'] * 100
        else:  # BUY
            profit_loss = (closing_price - position['entry_price']) * position['quantity'] * 100

        params = (
            closing_price,
            datetime.now().strftime('%Y-%m-%d'),
            reason,
            profit_loss,
            position['id']
        )

        self.logger_db.execute_update(query, params)

        logger.info(
            f"Logged exit for position {position['id']}: "
            f"P&L=${profit_loss:.2f}, Reason={reason}"
        )

    def _get_current_premium(self, position: Dict[str, Any]) -> float:
        """Get current option premium (mock for now)."""
        # TODO: Query IB for current market price
        # For now, simulate decay
        days_held = self._calculate_dte(position['expiration']) - position['dte_entry']
        decay_factor = 0.95 ** days_held  # 5% decay per day
        return position['entry_price'] * decay_factor

    def _get_current_delta(self, position: Dict[str, Any]) -> float:
        """Get current option delta (mock for now)."""
        # TODO: Query IB for current delta
        # For now, return original delta
        return position.get('delta', 0.0)

    def _calculate_dte(self, expiration: str) -> int:
        """Calculate days to expiration."""
        expiry_date = datetime.strptime(expiration, '%Y-%m-%d')
        today = datetime.now().date()
        return (expiry_date.date() - today).days
```

### Task 2: Create Daily Monitoring Script

**File:** `v4/scripts/monitor_positions.py`

**Purpose:** Daily script to check positions and auto-close on TP/SL.

```python
#!/usr/bin/env python3
"""
Monitor open positions and auto-close on TP/SL conditions.

Usage:
    python v4/scripts/monitor_positions.py [--dry-run]

Schedule:
    Run Tuesday-Thursday (avoid Mon/Fri volatility)
    Recommended: 9:30 AM ET (market open)

Conditions:
    - TP: Premium down to 20% of entry (80% profit)
    - SL: Premium up to 2x entry OR |delta| > 0.30
    - Time Exit: DTE ≤ 5 days
"""

import sys
import os
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import argparse
import asyncio
import logging
from datetime import datetime

from v4.config import Config
from v4.data.strategy_logger import StrategyLogger
from v4.execution.position_monitor import PositionMonitor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def should_run_today() -> bool:
    """
    Check if monitoring should run today.

    Returns:
        True if Tuesday-Thursday
    """
    today = datetime.now().weekday()  # Monday=0, Sunday=6

    # Run on Tue (1), Wed (2), Thu (3)
    # Skip Mon (0), Fri (4), Sat (5), Sun (6)
    return today in [1, 2, 3]


async def main():
    """Main monitoring flow."""
    parser = argparse.ArgumentParser(description='Monitor and close positions on TP/SL')
    parser.add_argument('--dry-run', action='store_true',
                        help='Check conditions but don\'t close positions')
    parser.add_argument('--force', action='store_true',
                        help='Run even if not Tue-Thu')
    args = parser.parse_args()

    logger.info("=" * 60)
    logger.info("Position Monitoring Started")
    logger.info("=" * 60)

    # Check day of week
    if not should_run_today() and not args.force:
        logger.info("Skipping monitoring (not Tue-Thu). Use --force to override.")
        return

    if args.dry_run:
        logger.info("DRY RUN MODE - No positions will be closed")

    # Load config
    config = Config()

    # Initialize monitor
    logger_db = StrategyLogger()
    monitor = PositionMonitor(config, logger_db)

    # Check and close positions
    results = await monitor.check_and_close_positions(dry_run=args.dry_run)

    # Print summary
    logger.info("=" * 60)
    logger.info("Monitoring Results")
    logger.info("=" * 60)
    logger.info(f"Positions checked: {results['positions_checked']}")
    logger.info(f"Positions closed: {results['positions_closed']}")
    logger.info("Close reasons:")
    for reason, count in results['close_reasons'].items():
        logger.info(f"  {reason}: {count}")
    if results['errors']:
        logger.info(f"Errors: {len(results['errors'])}")
        for error in results['errors']:
            logger.error(f"  - {error}")
    logger.info("=" * 60)


if __name__ == '__main__':
    asyncio.run(main())
```

### Task 3: Create Retry Logic Helper

**File:** `v4/execution/retry_helper.py`

**Purpose:** Retry failed operations with exponential backoff.

```python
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
```

### Task 4: Integrate Retry into OrderManager

**File:** `v4/execution/order_manager.py`

**Changes:**
1. Import AsyncRetryExecutor
2. Wrap place_order() with retry logic
3. Add retry configuration to Config

```python
# Add import
from v4.execution.retry_helper import AsyncRetryExecutor

class OrderManager:
    def __init__(self, config):
        # ... existing code ...

        # Add retry executor
        self.retry_executor = AsyncRetryExecutor(
            max_retries=config.get('ORDER_MAX_RETRIES', 3),
            base_delay=config.get('ORDER_RETRY_DELAY', 1.0),
            max_delay=config.get('ORDER_RETRY_MAX_DELAY', 10.0)
        )

    async def place_order_with_retry(
        self,
        order: Order,
        retryable_exceptions: List[Type[Exception]] = None
    ) -> OrderResult:
        """
        Place order with automatic retry on transient failures.

        Args:
            order: Order to place
            retryable_exceptions: Exception types to retry (default: ConnectionError, TimeoutError)

        Returns:
            OrderResult with order_id and status

        Raises:
            RetryError: If all retries exhausted
        """
        return await self.retry_executor.execute(
            self.place_order,
            order,
            retryable_exceptions=retryable_exceptions or [ConnectionError, TimeoutError]
        )
```

### Task 5: Create TP/SL Tests

**File:** `v4/tests/test_position_monitor.py`

```python
import pytest
from datetime import datetime, timedelta
from v4.execution.position_monitor import PositionMonitor
from v4.data.strategy_logger import StrategyLogger
from v4.config import Config

@pytest.fixture
def monitor():
    """Create PositionMonitor for testing."""
    config = Config()
    logger_db = StrategyLogger()
    return PositionMonitor(config, logger_db)

@pytest.fixture
def sample_position():
    """Create sample position for testing."""
    return {
        'id': 1,
        'strategy_execution_id': 1,
        'leg_number': 1,
        'symbol': 'SPY',
        'action': 'SELL',
        'right': 'PUT',
        'strike': 440,
        'expiration': '2026-03-20',
        'entry_price': 2.00,
        'quantity': 1,
        'delta': -0.15,
        'dte_entry': 35,
        'current_price': 2.00,
        'current_delta': -0.15,
        'current_dte': 35
    }

def test_take_profit_condition(monitor, sample_position):
    """Test take profit triggers at 80% profit."""
    # Premium down to $0.40 (80% profit)
    sample_position['current_price'] = 0.40

    reason = monitor._check_exit_conditions(sample_position)
    assert reason == 'TP'

def test_stop_loss_premium_condition(monitor, sample_position):
    """Test stop loss triggers at 2x premium."""
    # Premium up to $4.00 (2x loss)
    sample_position['current_price'] = 4.00

    reason = monitor._check_exit_conditions(sample_position)
    assert reason == 'SL_PREMIUM'

def test_stop_loss_delta_condition(monitor, sample_position):
    """Test stop loss triggers when |delta| > 0.30."""
    # Delta moved to -0.35
    sample_position['current_delta'] = -0.35

    reason = monitor._check_exit_conditions(sample_position)
    assert reason == 'SL_DELTA'

def test_dte_exit_condition(monitor, sample_position):
    """Test time exit triggers at DTE ≤ 5."""
    # DTE now 3 days
    sample_position['current_dte'] = 3

    reason = monitor._check_exit_conditions(sample_position)
    assert reason == 'DTE'

def test_no_exit_condition(monitor, sample_position):
    """Test no exit condition when position is fine."""
    # Position is profitable but not at TP
    sample_position['current_price'] = 1.00
    sample_position['current_delta'] = -0.20
    sample_position['current_dte'] = 25

    reason = monitor._check_exit_conditions(sample_position)
    assert reason is None

def test_tp_boundary_exact(monitor, sample_position):
    """Test TP triggers at exactly 20% of entry."""
    sample_position['current_price'] = 0.40  # Exactly 20% of $2.00

    reason = monitor._check_exit_conditions(sample_position)
    assert reason == 'TP'

def test_tp_boundary_below(monitor, sample_position):
    """Test TP doesn't trigger just above 20%."""
    sample_position['current_price'] = 0.41  # Just above 20% of $2.00

    reason = monitor._check_exit_conditions(sample_position)
    assert reason is None

def test_sl_premium_boundary_exact(monitor, sample_position):
    """Test SL triggers at exactly 2x entry."""
    sample_position['current_price'] = 4.00  # Exactly 2x $2.00

    reason = monitor._check_exit_conditions(sample_position)
    assert reason == 'SL_PREMIUM'

def test_sl_delta_boundary_exact(monitor, sample_position):
    """Test SL triggers at |delta| = 0.31."""
    sample_position['current_delta'] = 0.31

    reason = monitor._check_exit_conditions(sample_position)
    assert reason == 'SL_DELTA'

def test_dte_boundary_exact(monitor, sample_position):
    """Test DTE exit triggers at exactly 5 days."""
    sample_position['current_dte'] = 5

    reason = monitor._check_exit_conditions(sample_position)
    assert reason == 'DTE'

def test_calculate_dte(monitor):
    """Test DTE calculation."""
    # 30 days from now
    future_date = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
    dte = monitor._calculate_dte(future_date)
    assert dte == 30

    # Past date
    past_date = (datetime.now() - timedelta(days=10)).strftime('%Y-%m-%d')
    dte = monitor._calculate_dte(past_date)
    assert dte == -10

@pytest.mark.asyncio
async def test_check_and_close_positions_dry_run(monitor):
    """Test position check in dry run mode."""
    # Mock _get_open_positions to return sample positions
    monitor._get_open_positions = lambda: [
        {'id': 1, 'entry_price': 2.00, 'current_price': 0.40, 'current_delta': -0.15, 'current_dte': 25}
    ]

    results = await monitor.check_and_close_positions(dry_run=True)

    assert results['positions_checked'] == 1
    assert results['positions_closed'] == 0  # Dry run
    assert results['close_reasons']['TP'] == 0  # Not closed

@pytest.mark.asyncio
async def test_check_and_close_positions_execute(monitor):
    """Test position check with actual closing."""
    monitor._get_open_positions = lambda: [
        {'id': 1, 'entry_price': 2.00, 'current_price': 0.40, 'current_delta': -0.15, 'current_dte': 25,
         'symbol': 'SPY', 'action': 'SELL', 'right': 'PUT', 'strike': 440, 'expiration': '2026-03-20',
         'quantity': 1, 'strategy_execution_id': 1, 'leg_number': 1, 'dte_entry': 35}
    ]

    # Mock _close_position to avoid actual order
    monitor._close_position = lambda pos, reason: True

    results = await monitor.check_and_close_positions(dry_run=False)

    assert results['positions_checked'] == 1
    assert results['positions_closed'] == 1
    assert results['close_reasons']['TP'] == 1
```

### Task 6: Create Retry Tests

**File:** `v4/tests/test_retry_helper.py`

```python
import pytest
import asyncio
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
    import time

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

    import time

    async def always_failing():
        raise ConnectionError("Fail")

    start_time = time.time()
    with pytest.raises(RetryError):
        await executor.execute(always_failing)
    total_time = time.time() - start_time

    # Should be approximately: 0 (initial) + 1 + 2 + 2 + 2 + 2 = ~9 seconds
    # Allow some tolerance for execution time
    assert 8.0 <= total_time <= 11.0
```

---

## File Structure

```
v4/
├── execution/
│   ├── position_monitor.py       (NEW - 350 lines)
│   ├── retry_helper.py           (NEW - 200 lines)
│   └── order_manager.py          (MODIFY - add retry wrapper)
├── scripts/
│   └── monitor_positions.py      (NEW - 150 lines)
└── tests/
    ├── test_position_monitor.py  (NEW - 300 lines)
    └── test_retry_helper.py      (NEW - 200 lines)
```

---

## Testing Strategy

### Unit Tests (PositionMonitor)
1. ✅ Take profit condition at 80% profit
2. ✅ Stop loss (premium) at 2x loss
3. ✅ Stop loss (delta) at |delta| > 0.30
4. ✅ DTE exit at ≤ 5 days
5. ✅ No exit when position is fine
6. ✅ Boundary conditions (exact TP/SL/DTE triggers)
7. ✅ DTE calculation (future, past)
8. ✅ Dry run doesn't close positions
9. ✅ Execute mode closes positions

### Unit Tests (RetryHelper)
1. ✅ Retry succeeds after initial failure
2. ✅ All retry attempts exhausted
3. ✅ Non-retryable errors skip retry
4. ✅ AsyncRetryExecutor executes successfully
5. ✅ AsyncRetryExecutor retries on failure
6. ✅ Exponential backoff delays correct
7. ✅ Max delay cap works

### Integration Tests
1. ✅ Position monitor checks all open positions
2. ✅ TP/SL conditions trigger closes
3. ✅ Exits logged to database with reason
4. ✅ Order placement retries on transient failures
5. ✅ Non-retryable errors fail immediately

---

## Success Criteria

### Functional
- ✅ TP triggers at 80% profit (premium → 20% of entry)
- ✅ SL triggers at 2x loss OR |delta| > 0.30
- ✅ DTE exit at ≤ 5 days
- ✅ Positions close via market orders
- ✅ Exits logged to database (exit_price, exit_date, exit_reason)
- ✅ Retry logic with exponential backoff (1s, 2s, 4s)

### Quality
- ✅ Monitoring runs Tue-Thu (configurable)
- ✅ Dry run mode for testing
- ✅ Comprehensive error logging
- ✅ P&L calculated correctly

### Testing
- ✅ 15+ TP/SL tests pass
- ✅ 8+ retry tests pass
- ✅ Boundary conditions verified
- ✅ Integration tests pass

---

## Execution Order

1. Create retry_helper.py
2. Create position_monitor.py
3. Create monitor_positions.py script
4. Update order_manager.py with retry wrapper
5. Create test_position_monitor.py
6. Create test_retry_helper.py
7. Run retry tests (all pass)
8. Run TP/SL tests (all pass)
9. Integration test: monitor + close positions
10. Manual test: run monitor_positions.py --dry-run

---

## Notes

- **Market data for monitoring:** Uses mock _get_current_premium() for now
- **Closing orders:** Uses MARKET orders for quick exit (can be LIMIT in production)
- **Schedule:** Run Tue-Thu to avoid Mon/Friday expiration volatility
- **Retry delays:** Exponential backoff (1s, 2s, 4s) with max delay cap
- **Non-retryable errors:** Validation errors, insufficient margin fail immediately
- **Logging:** All exits logged with reason (TP, SL_PREMIUM, SL_DELTA, DTE)

---

*Plan 07-03: TP/SL Automation & Retry Logic*
*Phase: 7-transactional-execution*
*Status: Ready for execution*
