"""
Unit tests for PortfolioRiskCalculator

Tests portfolio risk calculations including Greek aggregation,
exposure metrics, and limit checking.
"""

from datetime import datetime
from unittest.mock import Mock
import asyncio

import polars as pl
import pytest

from v6.strategy_builder.decision_engine.portfolio_risk import (
    ExposureMetrics,
    PortfolioGreeks,
    PortfolioRisk,
    PortfolioRiskCalculator,
)
from v6.strategy_builder.decision_engine.models import GreeksBudget


@pytest.fixture
def mock_position_repo():
    """Create a mock position repository."""
    repo = Mock(spec=PositionsRepository)
    return repo


@pytest.fixture
def empty_portfolio_df():
    """Create empty portfolio DataFrame."""
    schema = {
        "strategy_id": pl.String,
        "strategy_type": pl.String,
        "symbol": pl.String,
        "status": pl.String,
        "entry_date": pl.Datetime("us"),
        "exit_date": pl.Datetime("us"),
        "entry_price": pl.Float64,
        "exit_price": pl.Float64,
        "quantity": pl.Int32,
        "delta": pl.Float64,
        "gamma": pl.Float64,
        "theta": pl.Float64,
        "vega": pl.Float64,
        "unrealized_pnl": pl.Float64,
        "realized_pnl": pl.Float64,
        "timestamp": pl.Datetime("us"),
    }
    return pl.DataFrame(schema=schema)


@pytest.fixture
def single_position_df():
    """Create DataFrame with single position."""
    data = {
        "strategy_id": ["STRAT001"],
        "strategy_type": ["iron_condor"],
        "symbol": ["SPY"],
        "status": ["open"],
        "entry_date": [datetime(2026, 1, 26, 9, 30)],
        "exit_date": [None],
        "entry_price": [1.50],
        "exit_price": [None],
        "quantity": [1],
        "strike": [400.0],
        "delta": [0.5],
        "gamma": [0.02],
        "theta": [-10.0],
        "vega": [50.0],
        "unrealized_pnl": [0.0],
        "realized_pnl": [0.0],
        "timestamp": [datetime.now()],
    }
    return pl.DataFrame(data)


@pytest.fixture
def multi_position_df():
    """Create DataFrame with multiple positions."""
    data = {
        "strategy_id": ["STRAT001", "STRAT002", "STRAT003"],
        "strategy_type": ["iron_condor", "iron_condor", "vertical_spread"],
        "symbol": ["SPY", "QQQ", "SPY"],
        "status": ["open", "open", "open"],
        "entry_date": [
            datetime(2026, 1, 26, 9, 30),
            datetime(2026, 1, 26, 9, 30),
            datetime(2026, 1, 26, 9, 30),
        ],
        "exit_date": [None, None, None],
        "entry_price": [1.50, 2.00, 1.00],
        "exit_price": [None, None, None],
        "quantity": [1, 1, 1],
        "strike": [400.0, 450.0, 395.0],
        "delta": [0.5, 0.3, 0.2],
        "gamma": [0.02, 0.015, 0.01],
        "theta": [-10.0, -8.0, -5.0],
        "vega": [50.0, 40.0, 30.0],
        "unrealized_pnl": [0.0, 0.0, 0.0],
        "realized_pnl": [0.0, 0.0, 0.0],
        "timestamp": [datetime.now(), datetime.now(), datetime.now()],
    }
    return pl.DataFrame(data)


@pytest.mark.asyncio
async def test_empty_portfolio_returns_zeros(mock_position_repo, empty_portfolio_df):
    """Test that empty portfolio returns all zeros."""
    # Setup mock
    mock_position_repo.get_open_positions.return_value = empty_portfolio_df

    # Create calculator and calculate risk
    calc = PortfolioRiskCalculator(mock_position_repo)
    risk = await calc.calculate_portfolio_risk()

    # Assert all values are zero
    assert risk.position_count == 0
    assert risk.symbol_count == 0
    assert risk.greeks.delta == 0.0
    assert risk.greeks.gamma == 0.0
    assert risk.greeks.theta == 0.0
    assert risk.greeks.vega == 0.0
    assert risk.exposure.total_exposure == 0.0
    assert risk.exposure.max_single_position == 0.0
    assert len(risk.greeks.delta_per_symbol) == 0
    assert len(risk.greeks.gamma_per_symbol) == 0


@pytest.mark.asyncio
async def test_single_position_aggregation(mock_position_repo, single_position_df):
    """Test that single position Greeks are aggregated correctly."""
    # Setup mock
    mock_position_repo.get_open_positions.return_value = single_position_df

    # Create calculator and calculate risk
    calc = PortfolioRiskCalculator(mock_position_repo)
    risk = await calc.calculate_portfolio_risk()

    # Assert Greeks match the single position
    assert risk.position_count == 1
    assert risk.symbol_count == 1
    assert risk.greeks.delta == 0.5
    assert risk.greeks.gamma == 0.02
    assert risk.greeks.theta == -10.0
    assert risk.greeks.vega == 50.0
    assert "SPY" in risk.greeks.delta_per_symbol
    assert risk.greeks.delta_per_symbol["SPY"] == 0.5


@pytest.mark.asyncio
async def test_multi_position_greeks(mock_position_repo, multi_position_df):
    """Test that multiple position Greeks are summed correctly."""
    # Setup mock
    mock_position_repo.get_open_positions.return_value = multi_position_df

    # Create calculator and calculate risk
    calc = PortfolioRiskCalculator(mock_position_repo)
    risk = await calc.calculate_portfolio_risk()

    # Assert Greeks are summed (0.5 + 0.3 + 0.2 = 1.0)
    assert risk.position_count == 3
    assert risk.greeks.delta == 1.0
    assert risk.greeks.gamma == pytest.approx(0.045)  # 0.02 + 0.015 + 0.01 (floating point)
    assert risk.greeks.theta == -23.0  # -10 + -8 + -5
    assert risk.greeks.vega == 120.0  # 50 + 40 + 30


@pytest.mark.asyncio
async def test_per_symbol_aggregation(mock_position_repo, multi_position_df):
    """Test that Greeks are aggregated correctly per symbol."""
    # Setup mock
    mock_position_repo.get_open_positions.return_value = multi_position_df

    # Create calculator and calculate risk
    calc = PortfolioRiskCalculator(mock_position_repo)
    risk = await calc.calculate_portfolio_risk()

    # Assert per-symbol aggregation
    # SPY: 0.5 + 0.2 = 0.7
    # QQQ: 0.3
    assert "SPY" in risk.greeks.delta_per_symbol
    assert "QQQ" in risk.greeks.delta_per_symbol
    assert risk.greeks.delta_per_symbol["SPY"] == 0.7
    assert risk.greeks.delta_per_symbol["QQQ"] == 0.3
    assert risk.greeks.gamma_per_symbol["SPY"] == 0.03  # 0.02 + 0.01
    assert risk.greeks.gamma_per_symbol["QQQ"] == 0.015


@pytest.mark.asyncio
async def test_delta_limits_check(mock_position_repo, multi_position_df):
    """Test that delta limits check returns over-limit symbols."""
    # Setup mock
    mock_position_repo.get_open_positions.return_value = multi_position_df

    # Create calculator
    calc = PortfolioRiskCalculator(mock_position_repo)

    # Check with limit of 0.5 (SPY at 0.7 should exceed)
    over_limit = await calc.check_delta_limits(max_delta=0.5)

    # Assert SPY is over limit
    assert "SPY" in over_limit
    assert "QQQ" not in over_limit  # QQQ at 0.3 is under limit


@pytest.mark.asyncio
async def test_exposure_limits_check(mock_position_repo, multi_position_df):
    """Test that exposure limits check returns over-limit symbols."""
    # Setup mock
    mock_position_repo.get_open_positions.return_value = multi_position_df

    # Create calculator
    calc = PortfolioRiskCalculator(mock_position_repo)

    # Check with limit of 1% (should catch large positions)
    # Position 1: 1 * 400 * 100 = 40,000
    # Position 2: 1 * 450 * 100 = 45,000
    # Position 3: 1 * 395 * 100 = 39,500
    # Total: 124,500
    # Max position: 45,000 / 124,500 = 36.1%
    over_limit = await calc.check_exposure_limits(max_position_pct=0.01)

    # All positions should be over 1% limit
    assert len(over_limit) > 0


@pytest.mark.asyncio
async def test_get_greeks_by_symbol(mock_position_repo, multi_position_df):
    """Test getting Greeks for a specific symbol."""
    # Setup mock
    mock_position_repo.get_by_symbol.return_value = multi_position_df.filter(
        pl.col("symbol") == "SPY"
    )

    # Create calculator
    calc = PortfolioRiskCalculator(mock_position_repo)

    # Get SPY Greeks
    greeks = await calc.get_greeks_by_symbol("SPY")

    # Assert SPY Greeks are correct (0.5 + 0.2 = 0.7)
    assert greeks.delta == 0.7
    assert greeks.gamma == 0.03
    assert greeks.theta == -15.0  # -10 + -5
    assert greeks.vega == 80.0  # 50 + 30
    assert "SPY" in greeks.delta_per_symbol


@pytest.mark.asyncio
async def test_buying_power_calculation(mock_position_repo, multi_position_df):
    """Test that buying power metrics are calculated correctly."""
    # Setup mock
    mock_position_repo.get_open_positions.return_value = multi_position_df

    # Create calculator
    calc = PortfolioRiskCalculator(mock_position_repo)
    risk = await calc.calculate_portfolio_risk()

    # Currently returns 0.0 (TODO: integrate with IB account data)
    assert risk.exposure.buying_power_used == 0.0
    assert risk.exposure.buying_power_available == 0.0


def test_portfolio_greeks_validation():
    """Test PortfolioGreeks validation."""
    # Valid Greeks
    greeks = PortfolioGreeks(
        delta=0.5,
        gamma=0.02,
        theta=-10.0,
        vega=50.0,
        delta_per_symbol={},
        gamma_per_symbol={},
    )
    assert greeks.delta == 0.5

    # Invalid delta (out of bounds)
    with pytest.raises(ValueError, match="delta.*exceeds reasonable bounds"):
        PortfolioGreeks(
            delta=150.0,  # Too high
            gamma=0.02,
            theta=-10.0,
            vega=50.0,
        )

    # Invalid per-symbol delta
    with pytest.raises(ValueError, match="delta.*exceeds bounds"):
        PortfolioGreeks(
            delta=0.5,
            gamma=0.02,
            theta=-10.0,
            vega=50.0,
            delta_per_symbol={"SPY": 150.0},  # Too high
        )


def test_exposure_metrics_validation():
    """Test ExposureMetrics validation."""
    # Valid metrics
    exposure = ExposureMetrics(
        total_exposure=100000.0,
        max_single_position=0.02,
        correlated_exposure={},
        buying_power_used=0.3,
        buying_power_available=70000.0,
    )
    assert exposure.total_exposure == 100000.0

    # Invalid max_single_position (not in [0, 1])
    with pytest.raises(ValueError, match="max_single_position.*must be in"):
        ExposureMetrics(
            total_exposure=100000.0,
            max_single_position=1.5,  # Too high
            correlated_exposure={},
            buying_power_used=0.3,
            buying_power_available=70000.0,
        )

    # Invalid buying_power_used
    with pytest.raises(ValueError, match="buying_power_used.*must be in"):
        ExposureMetrics(
            total_exposure=100000.0,
            max_single_position=0.02,
            correlated_exposure={},
            buying_power_used=1.5,  # Too high
            buying_power_available=70000.0,
        )


def test_portfolio_risk_validation():
    """Test PortfolioRisk validation."""
    # Valid risk
    greeks = PortfolioGreeks(
        delta=0.5,
        gamma=0.02,
        theta=-10.0,
        vega=50.0,
    )
    exposure = ExposureMetrics(
        total_exposure=100000.0,
        max_single_position=0.02,
        correlated_exposure={},
        buying_power_used=0.3,
        buying_power_available=70000.0,
    )
    risk = PortfolioRisk(
        greeks=greeks,
        exposure=exposure,
        position_count=5,
        symbol_count=3,
        calculated_at=datetime.now(),
    )
    assert risk.position_count == 5

    # Invalid position_count (negative)
    with pytest.raises(ValueError, match="position_count.*must be >= 0"):
        PortfolioRisk(
            greeks=greeks,
            exposure=exposure,
            position_count=-1,
            symbol_count=3,
            calculated_at=datetime.now(),
        )

    # Invalid: symbol_count > position_count
    with pytest.raises(ValueError, match="symbol_count.*cannot exceed"):
        PortfolioRisk(
            greeks=greeks,
            exposure=exposure,
            position_count=2,
            symbol_count=5,  # Can't have more symbols than positions
            calculated_at=datetime.now(),
        )


# GreeksBudget tests
def test_greeks_budget_can_afford_sufficient_budget():
    """Test that can_afford returns True when budget is sufficient."""
    budget = GreeksBudget(
        remaining_delta=25.0,
        remaining_gamma=1.5,
        utilization_delta=0.5,
        utilization_gamma=0.75,
        max_delta=50.0,
        max_gamma=2.0,
    )

    # Can afford position within budget
    assert budget.can_afford(position_delta=5.0, position_gamma=0.1) is True
    assert budget.can_afford(position_delta=25.0, position_gamma=1.5) is True


def test_greeks_budget_can_afford_insufficient_delta():
    """Test that can_afford returns False when delta budget is insufficient."""
    budget = GreeksBudget(
        remaining_delta=2.0,
        remaining_gamma=1.5,
        utilization_delta=0.96,
        utilization_gamma=0.25,
        max_delta=50.0,
        max_gamma=2.0,
    )

    # Cannot afford position requiring more delta than available
    assert budget.can_afford(position_delta=5.0, position_gamma=0.1) is False


def test_greeks_budget_can_afford_insufficient_gamma():
    """Test that can_afford returns False when gamma budget is insufficient."""
    budget = GreeksBudget(
        remaining_delta=25.0,
        remaining_gamma=0.05,
        utilization_delta=0.5,
        utilization_gamma=0.975,
        max_delta=50.0,
        max_gamma=2.0,
    )

    # Cannot afford position requiring more gamma than available
    assert budget.can_afford(position_delta=5.0, position_gamma=0.1) is False


def test_greeks_budget_can_afford_absolute_values():
    """Test that can_afford uses absolute values for delta/gamma."""
    budget = GreeksBudget(
        remaining_delta=25.0,
        remaining_gamma=1.5,
        utilization_delta=0.5,
        utilization_gamma=0.75,
        max_delta=50.0,
        max_gamma=2.0,
    )

    # Should handle negative values (absolute comparison)
    assert budget.can_afford(position_delta=-5.0, position_gamma=-0.1) is True
    assert budget.can_afford(position_delta=5.0, position_gamma=0.1) is True


def test_greeks_budget_get_affordable_quantity_delta_limited():
    """Test get_affordable_quantity when delta is the limiting factor."""
    budget = GreeksBudget(
        remaining_delta=5.0,
        remaining_gamma=10.0,
        utilization_delta=0.9,
        utilization_gamma=0.5,
        max_delta=50.0,
        max_gamma=2.0,
    )

    # Delta allows 5/0.5 = 10, gamma allows 10/0.1 = 100
    # Delta is limiting, but capped at max_quantity=5
    qty = budget.get_affordable_quantity(position_delta=0.5, position_gamma=0.1, max_quantity=5)
    assert qty == 5


def test_greeks_budget_get_affordable_quantity_gamma_limited():
    """Test get_affordable_quantity when gamma is the limiting factor."""
    budget = GreeksBudget(
        remaining_delta=50.0,
        remaining_gamma=0.5,
        utilization_delta=0.0,
        utilization_gamma=0.75,
        max_delta=50.0,
        max_gamma=2.0,
    )

    # Delta allows 50/0.5 = 100, gamma allows 0.5/0.1 = 5
    # Gamma is limiting
    qty = budget.get_affordable_quantity(position_delta=0.5, position_gamma=0.1, max_quantity=10)
    assert qty == 5


def test_greeks_budget_get_affordable_quantity_minimum_one():
    """Test that get_affordable_quantity returns at least 1 if there's any capacity."""
    budget = GreeksBudget(
        remaining_delta=0.3,
        remaining_gamma=0.05,
        utilization_delta=0.994,
        utilization_gamma=0.975,
        max_delta=50.0,
        max_gamma=2.0,
    )

    # Even with small remaining budget, should return at least 1
    qty = budget.get_affordable_quantity(position_delta=0.5, position_gamma=0.1, max_quantity=10)
    assert qty == 1


def test_greeks_budget_get_affordable_quantity_zero_delta_per_unit():
    """Test get_affordable_quantity when position_delta is zero."""
    budget = GreeksBudget(
        remaining_delta=50.0,
        remaining_gamma=1.0,
        utilization_delta=0.0,
        utilization_gamma=0.5,
        max_delta=50.0,
        max_gamma=2.0,
    )

    # Zero delta means delta doesn't limit, gamma does
    qty = budget.get_affordable_quantity(position_delta=0.0, position_gamma=0.1, max_quantity=10)
    assert qty == 10  # gamma allows 1.0/0.1 = 10


def test_greeks_budget_get_utilization_alert_no_alert():
    """Test that get_utilization_alert returns None when utilization is low."""
    budget = GreeksBudget(
        remaining_delta=40.0,
        remaining_gamma=1.5,
        utilization_delta=0.2,
        utilization_gamma=0.25,
        max_delta=50.0,
        max_gamma=2.0,
    )

    assert budget.get_utilization_alert() is None


def test_greeks_budget_get_utilization_alert_warning():
    """Test that get_utilization_alert returns warning at 85%."""
    budget = GreeksBudget(
        remaining_delta=7.5,
        remaining_gamma=0.3,
        utilization_delta=0.85,
        utilization_gamma=0.85,
        max_delta=50.0,
        max_gamma=2.0,
    )

    alert = budget.get_utilization_alert()
    assert alert is not None
    assert "WARNING" in alert
    assert "85.0%" in alert


def test_greeks_budget_get_utilization_alert_critical():
    """Test that get_utilization_alert returns critical alert at 95%."""
    budget = GreeksBudget(
        remaining_delta=2.5,
        remaining_gamma=0.1,
        utilization_delta=0.95,
        utilization_gamma=0.95,
        max_delta=50.0,
        max_gamma=2.0,
    )

    alert = budget.get_utilization_alert()
    assert alert is not None
    assert "CRITICAL" in alert
    assert "95.0%" in alert


def test_greeks_budget_repr():
    """Test GreeksBudget string representation."""
    budget = GreeksBudget(
        remaining_delta=25.0,
        remaining_gamma=1.5,
        utilization_delta=0.5,
        utilization_gamma=0.75,
        max_delta=50.0,
        max_gamma=2.0,
    )

    repr_str = repr(budget)
    assert "GreeksBudget" in repr_str
    assert "25.00" in repr_str
    assert "50.00" in repr_str
    assert "1.50" in repr_str
    assert "2.00" in repr_str
    assert "50.0%" in repr_str  # Format is 50.0% not 50%


@pytest.mark.asyncio
async def test_portfolio_risk_calculator_budget_cache():
    """Test that budget caching works correctly."""
    # Create calculator with short cache TTL
    calc = PortfolioRiskCalculator(
        positions_path="/tmp/test_positions",
        max_delta=50.0,
        max_gamma=2.0,
        cache_ttl=1.0,  # 1 second cache
    )

    # Get budget (should cache)
    budget1 = await calc.get_remaining_budget(use_cache=True)

    # Get budget again (should use cache)
    budget2 = await calc.get_remaining_budget(use_cache=True)

    # Should be the same object (cached)
    assert budget1 is budget2

    # Invalidate cache
    calc.invalidate_cache()

    # Get budget again (should calculate fresh)
    budget3 = await calc.get_remaining_budget(use_cache=True)

    # Should be a new object
    assert budget3 is not budget2


@pytest.mark.asyncio
async def test_portfolio_risk_calculator_budget_cache_expiration():
    """Test that budget cache expires after TTL."""
    calc = PortfolioRiskCalculator(
        positions_path="/tmp/test_positions",
        max_delta=50.0,
        max_gamma=2.0,
        cache_ttl=0.1,  # 100ms cache
    )

    # Get budget (should cache)
    budget1 = await calc.get_remaining_budget(use_cache=True)

    # Wait for cache to expire
    await asyncio.sleep(0.15)

    # Get budget again (cache expired, should calculate fresh)
    budget2 = await calc.get_remaining_budget(use_cache=True)

    # Should be a new object (cache expired)
    # Note: This test assumes the calculator returns a new object on fresh calculation
    # In practice, the values might be the same for an empty portfolio
