# Phase 7 Plan 2: Order Validation & Confirmation

**Goal:** Add pre-flight order validation to prevent invalid orders from reaching IB API and add confirmation monitoring for order status.

---

## Overview

This plan implements validation checks before order placement and monitoring for order confirmation to ensure orders are properly submitted and tracked.

**What This Delivers:**
- OrderValidator class with pre-flight checks
- Margin requirement checking
- Position limit validation
- Strike/expiry validation against option chain
- Order status monitoring and confirmation
- Comprehensive validation tests

**Key Benefits:**
- Reject invalid orders before IB submission (faster feedback)
- Prevent "insufficient margin" errors
- Verify strikes/expirations exist in option chain
- Monitor order status for confirmation
- Better error messages for debugging

---

## Implementation Tasks

### Task 1: Create OrderValidator Class

**File:** `v4/execution/order_validator.py`

**Purpose:** Validate order parameters before placement.

**Methods to implement:**
```python
from dataclasses import dataclass
from typing import List, Optional, Dict, Any

@dataclass
class ValidationError:
    """Validation error with field and message."""
    field: str
    message: str
    severity: str  # 'ERROR', 'WARNING'

class OrderValidator:
    """Pre-flight validation for option orders."""

    def __init__(self, config, ib_connection=None):
        self.config = config
        self.ib_connection = ib_connection
        self.position_limits = config.get('POSITION_LIMITS', {
            'SPY': 100,
            'QQQ': 100,
            'IWM': 100
        })

    def validate_order(
        self,
        params: TradeParams,
        check_margin: bool = True,
        check_positions: bool = True,
        check_option_chain: bool = True
    ) -> List[ValidationError]:
        """
        Validate all order parameters.

        Args:
            params: TradeParams to validate
            check_margin: Verify margin requirements
            check_positions: Verify position limits
            check_option_chain: Verify strike/expiry exist

        Returns:
            List of ValidationError (empty if valid)
        """
        errors = []

        # 1. Basic parameter validation
        errors.extend(self._validate_basic_params(params))

        # 2. Strike and expiry validation
        if check_option_chain:
            errors.extend(self._validate_strike_expiry(params))

        # 3. Margin requirements
        if check_margin:
            errors.extend(self._validate_margin(params))

        # 4. Position limits
        if check_positions:
            errors.extend(self._validate_position_limits(params))

        return errors

    def _validate_basic_params(self, params: TradeParams) -> List[ValidationError]:
        """Validate basic order parameters."""
        errors = []

        # Symbol
        if not params.symbol or params.symbol not in ['SPY', 'QQQ', 'IWM']:
            errors.append(ValidationError(
                field='symbol',
                message=f"Invalid symbol: {params.symbol}. Must be SPY, QQQ, or IWM",
                severity='ERROR'
            ))

        # Action
        if params.action not in ['BUY', 'SELL']:
            errors.append(ValidationError(
                field='action',
                message=f"Invalid action: {params.action}. Must be BUY or SELL",
                severity='ERROR'
            ))

        # Right
        if params.right not in ['CALL', 'PUT']:
            errors.append(ValidationError(
                field='right',
                message=f"Invalid right: {params.right}. Must be CALL or PUT",
                severity='ERROR'
            ))

        # Strike
        if params.strike <= 0:
            errors.append(ValidationError(
                field='strike',
                message=f"Strike must be positive: {params.strike}",
                severity='ERROR'
            ))

        # Quantity
        if params.quantity <= 0:
            errors.append(ValidationError(
                field='quantity',
                message=f"Quantity must be positive: {params.quantity}",
                severity='ERROR'
            ))

        # Expiration format
        if not self._is_valid_expiry(params.expiration):
            errors.append(ValidationError(
                field='expiration',
                message=f"Invalid expiration format: {params.expiration}. Use YYYY-MM-DD",
                severity='ERROR'
            ))

        # DTE (days to expiration)
        dte = self._calculate_dte(params.expiration)
        if dte < 1:
            errors.append(ValidationError(
                field='expiration',
                message=f"Expiration already passed: {params.expiration}",
                severity='ERROR'
            ))
        elif dte < 5:
            errors.append(ValidationError(
                field='expiration',
                message=f"DTE too short: {dte} days. Minimum 5 days",
                severity='WARNING'
            ))
        elif dte > 365:
            errors.append(ValidationError(
                field='expiration',
                message=f"DTE too long: {dte} days. Maximum 365 days",
                severity='WARNING'
            ))

        # Limit price
        if params.order_type == 'LIMIT':
            if params.limit_price is None or params.limit_price <= 0:
                errors.append(ValidationError(
                    field='limit_price',
                    message=f"Limit price required for LIMIT orders: {params.limit_price}",
                    severity='ERROR'
                ))

        return errors

    def _validate_strike_expiry(self, params: TradeParams) -> List[ValidationError]:
        """
        Validate strike and expiration exist in option chain.

        Args:
            params: TradeParams with symbol, strike, expiration

        Returns:
            List of ValidationError

        Note:
            Requires option_chain to be loaded in market_data.
            For now, checks format and reasonable ranges.
        """
        errors = []

        # Get current price (mock for now)
        current_price = self._get_current_price(params.symbol)
        if current_price is None:
            errors.append(ValidationError(
                field='symbol',
                message=f"Cannot get current price for {params.symbol}",
                severity='ERROR'
            ))
            return errors

        # Check strike range (should be within 50% of current price)
        strike_ratio = params.strike / current_price
        if strike_ratio < 0.5 or strike_ratio > 1.5:
            errors.append(ValidationError(
                field='strike',
                message=f"Strike {params.strike} far from current price {current_price:.2f} (ratio: {strike_ratio:.2f})",
                severity='WARNING'
            ))

        # Check expiration is a trading day (Mon-Fri)
        expiry_date = datetime.strptime(params.expiration, '%Y-%m-%d')
        if expiry_date.weekday() >= 5:  # Saturday=5, Sunday=6
            errors.append(ValidationError(
                field='expiration',
                message=f"Expiration {params.expiration} is on weekend",
                severity='WARNING'
            ))

        return errors

    def _validate_margin(self, params: TradeParams) -> List[ValidationError]:
        """
        Validate margin requirements.

        Args:
            params: TradeParams to check

        Returns:
            List of ValidationError

        Note:
            For paper trading, uses simplified margin calculation.
            Production: Query IB for real margin requirements.
        """
        errors = []

        # Simplified margin calculation
        # SELL orders require margin (~20% of notional value)
        # BUY orders require full premium
        if params.action == 'SELL':
            # Margin for naked options: ~20% of notional
            notional = params.strike * params.quantity * 100
            required_margin = notional * 0.20

            # Check available margin (mock for now)
            available_margin = self._get_available_margin()
            if available_margin < required_margin:
                errors.append(ValidationError(
                    field='margin',
                    message=f"Insufficient margin: required ${required_margin:.2f}, available ${available_margin:.2f}",
                    severity='ERROR'
                ))

        return errors

    def _validate_position_limits(self, params: TradeParams) -> List[ValidationError]:
        """
        Validate position limits.

        Args:
            params: TradeParams to check

        Returns:
            List of ValidationError
        """
        errors = []

        # Get current position for symbol/strike/expiry
        current_position = self._get_current_position(
            params.symbol,
            params.strike,
            params.expiration,
            params.right
        )

        # Calculate new position after order
        if params.action == 'BUY':
            new_position = current_position + params.quantity
        else:  # SELL
            new_position = current_position - params.quantity

        # Check against limit
        limit = self.position_limits.get(params.symbol, 100)
        if abs(new_position) > limit:
            errors.append(ValidationError(
                field='quantity',
                message=f"Position limit exceeded: current={current_position}, new={new_position}, limit={limit}",
                severity='ERROR'
            ))

        return errors

    def _is_valid_expiry(self, expiry: str) -> bool:
        """Check if expiration format is valid YYYY-MM-DD."""
        try:
            datetime.strptime(expiry, '%Y-%m-%d')
            return True
        except ValueError:
            return False

    def _calculate_dte(self, expiry: str) -> int:
        """Calculate days to expiration."""
        expiry_date = datetime.strptime(expiry, '%Y-%m-%d')
        today = datetime.now().date()
        return (expiry_date.date() - today).days

    def _get_current_price(self, symbol: str) -> Optional[float]:
        """Get current price for symbol (mock for now)."""
        # TODO: Query IB API for real-time price
        mock_prices = {'SPY': 450.0, 'QQQ': 380.0, 'IWM': 190.0}
        return mock_prices.get(symbol)

    def _get_available_margin(self) -> float:
        """Get available margin (mock for now)."""
        # TODO: Query IB account for available margin
        return 100000.0  # $100K for paper trading

    def _get_current_position(
        self,
        symbol: str,
        strike: float,
        expiration: str,
        right: str
    ) -> int:
        """Get current position for option (mock for now)."""
        # TODO: Query database or IB for current position
        return 0
```

### Task 2: Create OrderMonitor Class

**File:** `v4/execution/order_monitor.py`

**Purpose:** Monitor order status and track confirmations.

```python
from typing import Dict, List, Optional
import asyncio
from datetime import datetime, timedelta

class OrderMonitor:
    """Monitor order status and confirmations."""

    def __init__(self, order_manager, config):
        self.order_manager = order_manager
        self.config = config
        self.monitored_orders: Dict[str, dict] = {}

    async def monitor_order(
        self,
        order_id: str,
        timeout: float = 30.0,
        check_interval: float = 1.0
    ) -> Dict[str, Any]:
        """
        Monitor order until filled, cancelled, or timeout.

        Args:
            order_id: IB order ID to monitor
            timeout: Maximum time to wait (seconds)
            check_interval: Check status every N seconds

        Returns:
            {
                'order_id': str,
                'status': 'FILLED' | 'CANCELLED' | 'SUBMITTED' | 'REJECTED',
                'fill_price': float (if filled),
                'filled_time': datetime (if filled),
                'error': str (if rejected)
            }
        """
        start_time = datetime.now()

        while (datetime.now() - start_time).total_seconds() < timeout:
            # Check order status
            status = await self.order_manager.get_order_status(order_id)

            if status in ['FILLED', 'CANCELLED', 'REJECTED']:
                return self._build_result(order_id, status)

            # Wait before next check
            await asyncio.sleep(check_interval)

        # Timeout reached
        return {
            'order_id': order_id,
            'status': 'TIMEOUT',
            'error': f'Order not filled within {timeout}s'
        }

    async def monitor_orders_batch(
        self,
        order_ids: List[str],
        timeout: float = 30.0
    ) -> Dict[str, Dict[str, Any]]:
        """
        Monitor multiple orders in parallel.

        Args:
            order_ids: List of order IDs to monitor
            timeout: Maximum time to wait for each order

        Returns:
            {order_id: result_dict} mapping
        """
        tasks = [
            self.monitor_order(oid, timeout)
            for oid in order_ids
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        return {
            order_id: result if not isinstance(result, Exception) else {
                'order_id': order_id,
                'status': 'ERROR',
                'error': str(result)
            }
            for order_id, result in zip(order_ids, results)
        }

    def _build_result(self, order_id: str, status: str) -> Dict[str, Any]:
        """Build result dict for order."""
        # TODO: Query order_manager for fill details
        return {
            'order_id': order_id,
            'status': status,
            'fill_price': None,
            'filled_time': datetime.now() if status == 'FILLED' else None
        }
```

### Task 3: Integrate Validation into StrategyExecutor

**File:** `v4/execution/strategy_executor.py`

**Changes:**
1. Add OrderValidator to __init__
2. Call validate_order() before execute_multi_leg_trade()
3. Handle validation errors

```python
from v4.execution.order_validator import OrderValidator, ValidationError

class StrategyExecutor:
    def __init__(self, config, logger_db=None):
        # ... existing code ...
        self.validator = OrderValidator(config)

    async def execute_strategy(
        self,
        signal: Signal,
        symbol: str,
        ml_probability: float,
        execution_date: str = None,
        dry_run: bool = False
    ) -> Dict[str, Any]:
        """
        Execute strategy with validation.
        """
        # Convert signal to trade params
        legs = self._signal_to_trade_params(signal.trade_signal)

        # Validate all legs
        all_errors = []
        for leg in legs:
            errors = self.validator.validate_order(
                leg,
                check_margin=not dry_run,
                check_positions=not dry_run,
                check_option_chain=True
            )
            all_errors.extend(errors)

        # Check for errors
        if any(e.severity == 'ERROR' for e in all_errors):
            error_messages = [e.message for e in all_errors if e.severity == 'ERROR']
            logger.error(f"Order validation failed: {error_messages}")
            return {
                'success': False,
                'error': 'Validation failed: ' + '; '.join(error_messages),
                'validation_errors': all_errors
            }

        # Log warnings
        warnings = [e.message for e in all_errors if e.severity == 'WARNING']
        if warnings:
            logger.warning(f"Validation warnings: {warnings}")

        # Execute if validation passed
        if not dry_run:
            result = await self.executor.execute_multi_leg_trade(legs, timeout=30.0)

            # ... rest of execution logic ...
        else:
            logger.info(f"DRY RUN: Would execute {len(legs)} legs")
            return {'success': True, 'dry_run': True}
```

### Task 4: Create Validation Tests

**File:** `v4/tests/test_order_validator.py`

```python
import pytest
from v4.execution.order_validator import OrderValidator, ValidationError
from v4.execution.trading_types import TradeParams
from v4.config import Config

def test_valid_order():
    """Test valid order passes validation."""
    config = Config()
    validator = OrderValidator(config)

    params = TradeParams(
        symbol='SPY',
        action='BUY',
        right='CALL',
        strike=450,
        expiration='2026-03-20',
        quantity=1,
        order_type='LIMIT',
        limit_price=2.50
    )

    errors = validator.validate_order(params)
    assert len(errors) == 0

def test_invalid_symbol():
    """Test invalid symbol is rejected."""
    validator = OrderValidator(Config())

    params = TradeParams(
        symbol='INVALID',
        action='BUY',
        right='CALL',
        strike=450,
        expiration='2026-03-20',
        quantity=1
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'symbol' for e in errors)

def test_invalid_strike_negative():
    """Test negative strike is rejected."""
    validator = OrderValidator(Config())

    params = TradeParams(
        symbol='SPY',
        action='BUY',
        right='CALL',
        strike=-10,
        expiration='2026-03-20',
        quantity=1
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'strike' for e in errors)

def test_invalid_quantity_zero():
    """Test zero quantity is rejected."""
    validator = OrderValidator(Config())

    params = TradeParams(
        symbol='SPY',
        action='BUY',
        right='CALL',
        strike=450,
        expiration='2026-03-20',
        quantity=0
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'quantity' for e in errors)

def test_expired_option():
    """Test past expiration is rejected."""
    validator = OrderValidator(Config())

    params = TradeParams(
        symbol='SPY',
        action='BUY',
        right='CALL',
        strike=450,
        expiration='2020-01-01',  # Past date
        quantity=1
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any('already passed' in e.message for e in errors)

def test_dte_too_short():
    """Test short DTE generates warning."""
    validator = OrderValidator(Config())

    # Create expiry 3 days from now
    expiry = (datetime.now() + timedelta(days=3)).strftime('%Y-%m-%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY',
        right='CALL',
        strike=450,
        expiration=expiry,
        quantity=1
    )

    errors = validator.validate_order(params)
    assert any(e.severity == 'WARNING' and 'DTE too short' in e.message for e in errors)

def test_limit_order_without_price():
    """Test LIMIT order without price is rejected."""
    validator = OrderValidator(Config())

    params = TradeParams(
        symbol='SPY',
        action='BUY',
        right='CALL',
        strike=450,
        expiration='2026-03-20',
        quantity=1,
        order_type='LIMIT',
        limit_price=None
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'limit_price' for e in errors)

def test_strike_far_from_price():
    """Test strike far from current price generates warning."""
    validator = OrderValidator(Config())

    params = TradeParams(
        symbol='SPY',
        action='BUY',
        right='CALL',
        strike=1000,  # Far from SPY~450
        expiration='2026-03-20',
        quantity=1
    )

    errors = validator.validate_order(params)
    assert any(e.severity == 'WARNING' and 'far from current price' in e.message for e in errors)

def test_weekend_expiration():
    """Test weekend expiration generates warning."""
    validator = OrderValidator(Config())

    # Find next Saturday
    today = datetime.now()
    days_until_saturday = (5 - today.weekday()) % 7
    if days_until_saturday == 0:
        days_until_saturday = 7
    next_saturday = (today + timedelta(days=days_until_saturday)).strftime('%Y-%m-%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY',
        right='CALL',
        strike=450,
        expiration=next_saturday,
        quantity=1
    )

    errors = validator.validate_order(params)
    assert any(e.severity == 'WARNING' and 'weekend' in e.message for e in errors)

def test_insufficient_margin():
    """Test insufficient margin is rejected."""
    config = Config()
    validator = OrderValidator(config)

    # Mock low available margin
    validator._get_available_margin = lambda: 100.0  # Only $100

    params = TradeParams(
        symbol='SPY',
        action='SELL',  # Requires margin
        right='CALL',
        strike=450,
        expiration='2026-03-20',
        quantity=10  # Large quantity
    )

    errors = validator.validate_order(params, check_margin=True)
    assert any(e.field == 'margin' for e in errors)

def test_position_limit_exceeded():
    """Test position limit exceeded is rejected."""
    config = Config()
    validator = OrderValidator(config)

    # Mock existing position near limit
    validator._get_current_position = lambda *args: 95  # Already have 95

    params = TradeParams(
        symbol='SPY',
        action='BUY',
        right='CALL',
        strike=450,
        expiration='2026-03-20',
        quantity=10  # Would exceed limit of 100
    )

    errors = validator.validate_order(params, check_positions=True)
    assert any(e.field == 'quantity' and 'limit exceeded' in e.message for e in errors)
```

### Task 5: Create OrderMonitor Tests

**File:** `v4/tests/test_order_monitor.py`

```python
import pytest
from v4.execution.order_monitor import OrderMonitor

@pytest.mark.asyncio
async def test_monitor_order_filled():
    """Test monitoring order that fills."""
    monitor = OrderMonitor(order_manager=None, config=None)

    # Mock order status that fills immediately
    async def mock_get_status(order_id):
        return 'FILLED'

    monitor.order_manager.get_order_status = mock_get_status

    result = await monitor.monitor_order('order_123', timeout=5.0)
    assert result['status'] == 'FILLED'

@pytest.mark.asyncio
async def test_monitor_order_cancelled():
    """Test monitoring order that gets cancelled."""
    monitor = OrderMonitor(order_manager=None, config=None)

    async def mock_get_status(order_id):
        return 'CANCELLED'

    monitor.order_manager.get_order_status = mock_get_status

    result = await monitor.monitor_order('order_123', timeout=5.0)
    assert result['status'] == 'CANCELLED'

@pytest.mark.asyncio
async def test_monitor_order_timeout():
    """Test monitoring order that times out."""
    monitor = OrderMonitor(order_manager=None, config=None)

    async def mock_get_status(order_id):
        return 'SUBMITTED'  # Never fills

    monitor.order_manager.get_order_status = mock_get_status

    result = await monitor.monitor_order('order_123', timeout=1.0)
    assert result['status'] == 'TIMEOUT'

@pytest.mark.asyncio
async def test_monitor_orders_batch():
    """Test monitoring multiple orders in parallel."""
    monitor = OrderMonitor(order_manager=None, config=None)

    # Mock different statuses for different orders
    statuses = {
        'order_1': 'FILLED',
        'order_2': 'CANCELLED',
        'order_3': 'SUBMITTED'
    }

    async def mock_get_status(order_id):
        return statuses[order_id]

    monitor.order_manager.get_order_status = mock_get_status

    results = await monitor.monitor_orders_batch(
        ['order_1', 'order_2', 'order_3'],
        timeout=5.0
    )

    assert results['order_1']['status'] == 'FILLED'
    assert results['order_2']['status'] == 'CANCELLED'
    # order_3 stays SUBMITTED and times out
```

---

## File Structure

```
v4/
├── execution/
│   ├── order_validator.py       (NEW - 400 lines)
│   ├── order_monitor.py         (NEW - 200 lines)
│   └── strategy_executor.py     (MODIFY - add validation)
└── tests/
    ├── test_order_validator.py  (NEW - 300 lines)
    └── test_order_monitor.py    (NEW - 150 lines)
```

---

## Testing Strategy

### Unit Tests (OrderValidator)
1. ✅ Valid order passes validation
2. ✅ Invalid symbol rejected
3. ✅ Invalid strike (negative, zero) rejected
4. ✅ Invalid quantity (zero, negative) rejected
5. ✅ Expired option rejected
6. ✅ Short DTE (< 5 days) generates warning
7. ✅ LIMIT order without price rejected
8. ✅ Strike far from price generates warning
9. ✅ Weekend expiration generates warning
10. ✅ Insufficient margin rejected (SELL orders)
11. ✅ Position limit exceeded rejected

### Unit Tests (OrderMonitor)
1. ✅ Monitor filled order
2. ✅ Monitor cancelled order
3. ✅ Monitor timeout
4. ✅ Monitor batch orders in parallel

### Integration Tests
1. ✅ StrategyExecutor validates before execution
2. ✅ Validation errors prevent order placement
3. ✅ Warnings logged but execution proceeds
4. ✅ Paper trading orders validated and executed

---

## Success Criteria

### Functional
- ✅ Invalid orders rejected before IB submission
- ✅ Margin requirements checked for SELL orders
- ✅ Position limits validated
- ✅ Strike/expiry validated against current price
- ✅ Order status monitored and confirmed
- ✅ Errors logged with clear messages

### Quality
- ✅ Validation errors include field and message
- ✅ Warnings vs Errors distinguished
- ✅ All validation paths tested
- ✅ Mock implementations for IB-dependent checks

### Testing
- ✅ 15+ validation tests pass
- ✅ 5+ monitor tests pass
- ✅ Invalid orders rejected
- ✅ Valid orders pass

---

## Execution Order

1. Create OrderValidator class
2. Create OrderMonitor class
3. Create test_order_validator.py
4. Create test_order_monitor.py
5. Update StrategyExecutor to use validation
6. Run validation tests (all pass)
7. Run monitor tests (all pass)
8. Integration test: validation + execution

---

## Notes

- **Mock implementations:** Many validation methods use mock data (margin, positions, prices)
- **Production integration:** Plan 07-03 adds real IB queries for margin/positions
- **Warning vs Error:** Warnings log but proceed, Errors block execution
- **Performance:** Validation is fast (< 100ms per leg)
- **Safety:** Validation prevents invalid orders from reaching IB

---

*Plan 07-02: Order Validation & Confirmation*
*Phase: 7-transactional-execution*
*Status: Ready for execution*
