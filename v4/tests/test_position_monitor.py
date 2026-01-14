"""
V4 Position Monitor Tests

Tests for PositionMonitor class TP/SL logic.

Exit conditions:
    - TP (Take Profit): current_premium <= entry_premium * 0.20 (80% profit)
    - SL (Stop Loss): current_premium >= entry_premium * 2.0 (2x loss)
    - DTE (Time Exit): current_dte <= 21 days

Note: Delta is tracked but does NOT trigger auto-close (informational only)
"""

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


def test_dte_exit_condition(monitor, sample_position):
    """Test time exit triggers at DTE <= 21 days."""
    # DTE now 21 days (at threshold)
    sample_position['current_dte'] = 21

    reason = monitor._check_exit_conditions(sample_position)
    assert reason == 'DTE'


def test_no_exit_condition(monitor, sample_position):
    """Test no exit condition when position is fine."""
    # Position is profitable but not at TP
    sample_position['current_price'] = 1.00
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


def test_dte_boundary_exact(monitor, sample_position):
    """Test DTE exit triggers at exactly 21 days."""
    sample_position['current_dte'] = 21

    reason = monitor._check_exit_conditions(sample_position)
    assert reason == 'DTE'


def test_dte_boundary_above(monitor, sample_position):
    """Test DTE doesn't trigger at 22 days."""
    sample_position['current_dte'] = 22

    reason = monitor._check_exit_conditions(sample_position)
    assert reason is None


def test_delta_does_not_trigger_exit(monitor, sample_position):
    """Test that large delta does NOT trigger exit (informational only)."""
    # Even with extreme delta, should NOT trigger exit
    sample_position['current_delta'] = -0.50

    reason = monitor._check_exit_conditions(sample_position)
    assert reason is None  # Delta should not trigger exit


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
        {'id': 1, 'entry_price': 2.00, 'current_price': 0.40, 'current_dte': 25}
    ]

    results = await monitor.check_and_close_positions(dry_run=True)

    assert results['positions_checked'] == 1
    assert results['positions_closed'] == 0  # Dry run
    assert results['close_reasons']['TP'] == 0  # Not closed


@pytest.mark.asyncio
async def test_check_and_close_positions_execute(monitor):
    """Test position check with actual closing."""
    monitor._get_open_positions = lambda: [
        {'id': 1, 'entry_price': 2.00, 'current_price': 0.40, 'current_dte': 25,
         'symbol': 'SPY', 'action': 'SELL', 'right': 'PUT', 'strike': 440, 'expiration': '2026-03-20',
         'quantity': 1, 'strategy_execution_id': 1, 'leg_number': 1, 'dte_entry': 35}
    ]

    # Mock _close_position to avoid actual order (must be async)
    async def mock_close(pos, reason):
        return True
    monitor._close_position = mock_close

    results = await monitor.check_and_close_positions(dry_run=False)

    assert results['positions_checked'] == 1
    assert results['positions_closed'] == 1
    assert results['close_reasons']['TP'] == 1


def test_monitor_initialization(monitor):
    """Test monitor initializes with correct parameters."""
    assert monitor.tp_percent == 0.20  # 80% profit threshold
    assert monitor.sl_multiplier == 2.0  # 2x loss threshold
    assert monitor.min_dte == 21  # 21 day threshold


@pytest.mark.asyncio
async def test_multiple_exit_conditions_priority(monitor, sample_position):
    """Test that first matching condition is returned (priority order)."""
    # Set both TP and DTE conditions - TP should trigger first (checked first)
    sample_position['current_price'] = 0.40  # TP condition
    sample_position['current_dte'] = 15  # DTE condition

    reason = monitor._check_exit_conditions(sample_position)
    assert reason == 'TP'  # TP takes priority (checked first)


@pytest.mark.asyncio
async def test_no_close_reasons_delta_key(monitor):
    """Test that close_reasons dict does NOT contain SL_DELTA key."""
    monitor._get_open_positions = lambda: []

    results = await monitor.check_and_close_positions(dry_run=True)

    # Should only have TP, SL_PREMIUM, DTE keys (no SL_DELTA)
    assert set(results['close_reasons'].keys()) == {'TP', 'SL_PREMIUM', 'DTE'}
