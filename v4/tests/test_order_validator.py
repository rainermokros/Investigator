"""
Tests for OrderValidator

Tests pre-flight order validation to ensure invalid orders are
rejected before reaching IB API.
"""

import pytest
from datetime import datetime, timedelta

from v4.execution.order_validator import OrderValidator, ValidationError
from v4.execution.types import TradeParams


class MockConfig:
    """Mock config for testing."""
    def get(self, key, default=None):
        return {
            'POSITION_LIMITS': {
                'SPY': 100,
                'QQQ': 100,
                'IWM': 100
            }
        }.get(key, default)


def test_valid_order():
    """Test valid order passes validation."""
    config = MockConfig()
    validator = OrderValidator(config)

    # Create expiry 30 days from now
    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='SELL_PUT',
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1,
        order_type='LIMIT',
        limit_price=2.50
    )

    errors = validator.validate_order(params)
    assert len(errors) == 0, f"Expected no errors, got: {errors}"


def test_valid_order_buy_call():
    """Test valid BUY_CALL order passes validation."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='QQQ',
        action='BUY_CALL',
        strike=380,
        expiration=expiry,
        dte=30,
        premium=3.00,
        quantity=5,
        order_type='LIMIT',
        limit_price=3.00
    )

    errors = validator.validate_order(params)
    assert len(errors) == 0, f"Expected no errors, got: {errors}"


def test_invalid_symbol():
    """Test invalid symbol is rejected."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='INVALID',
        action='BUY_CALL',
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'symbol' for e in errors)
    assert any('Invalid symbol' in e.message for e in errors)


def test_invalid_strike_negative():
    """Test negative strike is rejected."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=-10,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'strike' for e in errors)
    assert any('must be positive' in e.message for e in errors)


def test_invalid_strike_zero():
    """Test zero strike is rejected."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=0,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'strike' for e in errors)


def test_invalid_quantity_zero():
    """Test zero quantity is rejected."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=0
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'quantity' for e in errors)


def test_invalid_quantity_negative():
    """Test negative quantity is rejected."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=-5
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'quantity' for e in errors)


def test_expired_option():
    """Test past expiration is rejected."""
    config = MockConfig()
    validator = OrderValidator(config)

    # Use date in the past
    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration='20200101',
        dte=-1,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any('already passed' in e.message or 'is today' in e.message for e in errors)


def test_expiration_today():
    """Test expiration today is rejected."""
    config = MockConfig()
    validator = OrderValidator(config)

    # Use today's date
    today = datetime.now().strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=today,
        dte=0,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any('is today' in e.message for e in errors)


def test_dte_too_short():
    """Test short DTE generates warning."""
    config = MockConfig()
    validator = OrderValidator(config)

    # Create expiry 3 days from now
    expiry = (datetime.now() + timedelta(days=3)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=expiry,
        dte=3,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params)
    assert any(e.severity == 'WARNING' and 'DTE too short' in e.message for e in errors), \
        f"Expected DTE warning, got: {errors}"


def test_dte_too_long():
    """Test long DTE generates warning."""
    config = MockConfig()
    validator = OrderValidator(config)

    # Create expiry 400 days from now
    expiry = (datetime.now() + timedelta(days=400)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=expiry,
        dte=400,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params)
    assert any(e.severity == 'WARNING' and 'DTE too long' in e.message for e in errors), \
        f"Expected DTE warning, got: {errors}"


def test_limit_order_without_price():
    """Test LIMIT order without price is rejected."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1,
        order_type='LIMIT',
        limit_price=None
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'limit_price' for e in errors)


def test_limit_order_with_zero_price():
    """Test LIMIT order with zero price is rejected."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1,
        order_type='LIMIT',
        limit_price=0.0
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'limit_price' for e in errors)


def test_strike_far_from_price_high():
    """Test strike far above current price generates warning."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=1000,  # Far from SPY~450
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params, check_option_chain=True)
    assert any(e.severity == 'WARNING' and 'far from current price' in e.message for e in errors), \
        f"Expected strike warning, got: {errors}"


def test_strike_far_from_price_low():
    """Test strike far below current price generates warning."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_PUT',
        strike=100,  # Far from SPY~450
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params, check_option_chain=True)
    assert any(e.severity == 'WARNING' and 'far from current price' in e.message for e in errors), \
        f"Expected strike warning, got: {errors}"


def test_weekend_expiration_saturday():
    """Test Saturday expiration generates warning."""
    config = MockConfig()
    validator = OrderValidator(config)

    # Find next Saturday
    today = datetime.now()
    days_until_saturday = (5 - today.weekday()) % 7
    if days_until_saturday == 0:
        days_until_saturday = 7
    next_saturday = (today + timedelta(days=days_until_saturday)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=next_saturday,
        dte=days_until_saturday,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params, check_option_chain=True)
    assert any(e.severity == 'WARNING' and 'weekend' in e.message for e in errors), \
        f"Expected weekend warning, got: {errors}"


def test_weekend_expiration_sunday():
    """Test Sunday expiration generates warning."""
    config = MockConfig()
    validator = OrderValidator(config)

    # Find next Sunday
    today = datetime.now()
    days_until_sunday = (6 - today.weekday()) % 7
    if days_until_sunday == 0:
        days_until_sunday = 7
    next_sunday = (today + timedelta(days=days_until_sunday)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=next_sunday,
        dte=days_until_sunday,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params, check_option_chain=True)
    assert any(e.severity == 'WARNING' and 'weekend' in e.message for e in errors), \
        f"Expected weekend warning, got: {errors}"


def test_insufficient_margin():
    """Test insufficient margin is rejected for SELL orders."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    # Mock low available margin
    validator._get_available_margin = lambda: 100.0  # Only $100

    params = TradeParams(
        symbol='SPY',
        action='SELL_PUT',  # Requires margin
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=10  # Large quantity requiring more margin
    )

    errors = validator.validate_order(params, check_margin=True)
    assert any(e.field == 'margin' and 'Insufficient margin' in e.message for e in errors), \
        f"Expected margin error, got: {errors}"


def test_buy_order_no_margin_check():
    """Test BUY orders don't require margin check."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    # Mock low available margin
    validator._get_available_margin = lambda: 100.0

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',  # Doesn't require margin
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=10
    )

    errors = validator.validate_order(params, check_margin=True)
    # Should not have margin errors for BUY orders
    assert not any(e.field == 'margin' for e in errors), \
        f"BUY order should not have margin errors, got: {errors}"


def test_position_limit_exceeded_buy():
    """Test position limit exceeded is rejected for BUY orders."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    # Mock existing position near limit
    validator._get_current_position = lambda *args: 95  # Already have 95

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=10  # Would exceed limit of 100
    )

    errors = validator.validate_order(params, check_positions=True)
    assert any(e.field == 'quantity' and 'limit exceeded' in e.message for e in errors), \
        f"Expected position limit error, got: {errors}"


def test_position_limit_exceeded_sell():
    """Test position limit exceeded is rejected for SELL orders."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    # Mock existing short position near limit
    validator._get_current_position = lambda *args: -95  # Already short 95

    params = TradeParams(
        symbol='SPY',
        action='SELL_PUT',
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=10  # Would exceed limit of 100
    )

    errors = validator.validate_order(params, check_positions=True)
    assert any(e.field == 'quantity' and 'limit exceeded' in e.message for e in errors), \
        f"Expected position limit error, got: {errors}"


def test_position_limit_not_exceeded():
    """Test order within position limit passes."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    # Mock existing position
    validator._get_current_position = lambda *args: 50

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=10  # New position = 60, within limit of 100
    )

    errors = validator.validate_order(params, check_positions=True)
    # Should not have position limit errors
    assert not any(e.field == 'quantity' and 'limit exceeded' in e.message for e in errors), \
        f"Position should be within limit, got: {errors}"


def test_invalid_action_format():
    """Test invalid action format is rejected."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='INVALID',  # Missing underscore
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params)
    assert len(errors) > 0
    assert any(e.field == 'action' for e in errors)


def test_multiple_errors():
    """Test order with multiple validation errors."""
    config = MockConfig()
    validator = OrderValidator(config)

    params = TradeParams(
        symbol='BAD_SYMBOL',
        action='INVALID_ACTION',
        strike=-100,
        expiration='bad_date',
        dte=-1,
        premium=2.50,
        quantity=0
    )

    errors = validator.validate_order(params)
    # Should have multiple errors
    assert len(errors) >= 4, f"Expected multiple errors, got {len(errors)}: {errors}"


def test_error_vs_warning_severity():
    """Test distinction between ERROR and WARNING severity."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    # Create order with both errors and warnings
    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=1000,  # Warning: far from price
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1,
        order_type='LIMIT',
        limit_price=None  # Error: missing limit price
    )

    errors = validator.validate_order(params, check_option_chain=True)

    error_count = sum(1 for e in errors if e.severity == 'ERROR')
    warning_count = sum(1 for e in errors if e.severity == 'WARNING')

    assert error_count > 0, "Expected at least one ERROR"
    assert warning_count > 0, "Expected at least one WARNING"


def test_expiration_format_yyyymmdd():
    """Test YYYYMMDD expiration format is accepted."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y%m%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params)
    # Should not have expiration format errors
    assert not any(e.field == 'expiration' and 'Invalid expiration format' in e.message for e in errors)


def test_expiration_format_yyyy_mm_dd():
    """Test YYYY-MM-DD expiration format is accepted."""
    config = MockConfig()
    validator = OrderValidator(config)

    expiry = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration=expiry,
        dte=30,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params)
    # Should not have expiration format errors
    assert not any(e.field == 'expiration' and 'Invalid expiration format' in e.message for e in errors)


def test_expiration_format_invalid():
    """Test invalid expiration format is rejected."""
    config = MockConfig()
    validator = OrderValidator(config)

    params = TradeParams(
        symbol='SPY',
        action='BUY_CALL',
        strike=450,
        expiration='01/15/2024',  # Wrong format
        dte=30,
        premium=2.50,
        quantity=1
    )

    errors = validator.validate_order(params)
    assert any(e.field == 'expiration' and 'Invalid expiration format' in e.message for e in errors)
