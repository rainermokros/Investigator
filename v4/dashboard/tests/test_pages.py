"""Tests for Planned Orders and Open Strategies pages."""

import pytest
import pandas as pd
from v4.dashboard.components.strategy_planner import StrategyPlanner
from v4.dashboard.components.charts import (
    create_greeks_heatmap,
    create_pnl_by_strategy_chart,
    create_delta_exposure_chart
)


def test_strategy_planner_call_spread():
    """Test call spread selection for UP prediction."""
    planner = StrategyPlanner()

    predictions = pd.DataFrame({
        'symbol': ['SPY'],
        'predicted_class': [1],  # UP
        'confidence': [0.75]
    })

    result = planner.plan_strategies(predictions)
    assert result.iloc[0]['strategy_type'] == 'CALL_SPREAD'
    assert result.iloc[0]['confidence'] == 0.75


def test_strategy_planner_put_spread():
    """Test put spread selection for DOWN prediction."""
    planner = StrategyPlanner()

    predictions = pd.DataFrame({
        'symbol': ['QQQ'],
        'predicted_class': [0],  # DOWN
        'confidence': [0.80]
    })

    result = planner.plan_strategies(predictions)
    assert result.iloc[0]['strategy_type'] == 'PUT_SPREAD'


def test_strategy_planner_iron_condor():
    """Test iron condor for medium confidence."""
    planner = StrategyPlanner()

    predictions = pd.DataFrame({
        'symbol': ['IWM'],
        'predicted_class': [1],
        'confidence': [0.60]  # Medium confidence
    })

    result = planner.plan_strategies(predictions)
    assert result.iloc[0]['strategy_type'] == 'IRON_CONDOR'


def test_strategy_planner_no_trade():
    """Test no trade for low confidence."""
    planner = StrategyPlanner()

    predictions = pd.DataFrame({
        'symbol': ['SPY'],
        'predicted_class': [1],
        'confidence': [0.40]  # Low confidence
    })

    result = planner.plan_strategies(predictions)
    assert result.iloc[0]['strategy_type'] == 'NONE'


def test_margin_estimation():
    """Test margin requirement estimation."""
    planner = StrategyPlanner()

    ic_margin = planner.estimate_margin_requirement('IRON_CONDOR', 'SPY', 2)
    assert ic_margin == 10000.0  # 5000 * 2

    spread_margin = planner.estimate_margin_requirement('CALL_SPREAD', 'QQQ', 1)
    assert spread_margin == 2000.0

    none_margin = planner.estimate_margin_requirement('NONE', 'SPY', 1)
    assert none_margin == 0.0


def test_strategy_planner_multiple_predictions():
    """Test strategy planner with multiple predictions."""
    planner = StrategyPlanner()

    predictions = pd.DataFrame({
        'symbol': ['SPY', 'QQQ', 'IWM'],
        'predicted_class': [1, 0, 1],
        'confidence': [0.75, 0.80, 0.60]
    })

    result = planner.plan_strategies(predictions)

    assert len(result) == 3
    assert result.iloc[0]['strategy_type'] == 'CALL_SPREAD'
    assert result.iloc[1]['strategy_type'] == 'PUT_SPREAD'
    assert result.iloc[2]['strategy_type'] == 'IRON_CONDOR'


def test_strategy_planner_empty_predictions():
    """Test strategy planner with empty predictions."""
    planner = StrategyPlanner()

    predictions = pd.DataFrame()
    result = planner.plan_strategies(predictions)

    assert result.empty


def test_greeks_heatmap():
    """Test Greeks heatmap creation."""
    test_df = pd.DataFrame({
        'execution_date': [pd.Timestamp('2026-01-14'), pd.Timestamp('2026-01-14')],
        'strategy_type': ['IRON_CONDOR', 'CALL_SPREAD'],
        'symbol': ['SPY', 'QQQ'],
        'count': [4, 2],
        'net_delta': [-0.5, 0.3]
    })

    fig = create_greeks_heatmap(test_df)
    assert fig is not None
    assert len(fig.data) == 1  # Heatmap trace


def test_greeks_heatmap_empty():
    """Test Greeks heatmap with empty data."""
    test_df = pd.DataFrame({
        'execution_date': [],
        'strategy_type': [],
        'symbol': [],
        'count': [],
        'net_delta': []
    })

    # Should still create a figure even with empty data
    fig = create_greeks_heatmap(test_df)
    assert fig is not None


def test_pnl_chart():
    """Test P&L chart creation."""
    test_df = pd.DataFrame({
        'strategy_type': ['IRON_CONDOR', 'CALL_SPREAD'],
        'symbol': ['SPY', 'QQQ'],
        'execution_date': [pd.Timestamp('2026-01-14'), pd.Timestamp('2026-01-14')],
        'total_pnl': [150.0, -50.0]
    })

    fig = create_pnl_by_strategy_chart(test_df)
    assert fig is not None
    assert len(fig.data) == 1  # Bar trace


def test_pnl_chart_colors():
    """Test P&L chart uses correct colors."""
    test_df = pd.DataFrame({
        'strategy_type': ['IRON_CONDOR', 'CALL_SPREAD'],
        'symbol': ['SPY', 'QQQ'],
        'execution_date': [pd.Timestamp('2026-01-14'), pd.Timestamp('2026-01-14')],
        'total_pnl': [150.0, -50.0]
    })

    fig = create_pnl_by_strategy_chart(test_df)

    # Check that colors are applied (green for positive, red for negative)
    colors = fig.data[0].marker.color
    assert colors[0] == '#26A69A'  # Green for positive P&L
    assert colors[1] == '#EF5350'  # Red for negative P&L


def test_delta_chart():
    """Test delta exposure chart creation."""
    test_df = pd.DataFrame({
        'strategy_type': ['IRON_CONDOR', 'PUT_SPREAD'],
        'symbol': ['SPY', 'IWM'],
        'net_delta': [-0.5, -0.3]
    })

    fig = create_delta_exposure_chart(test_df)
    assert fig is not None
    assert len(fig.data) == 1  # Bar trace


def test_delta_chart_colors():
    """Test delta chart uses correct colors."""
    test_df = pd.DataFrame({
        'strategy_type': ['IRON_CONDOR', 'CALL_SPREAD'],
        'symbol': ['SPY', 'QQQ'],
        'net_delta': [-0.5, 0.3]
    })

    fig = create_delta_exposure_chart(test_df)

    # Check that colors are applied (green for positive, red for negative)
    colors = fig.data[0].marker.color
    assert colors[0] == '#EF5350'  # Red for negative delta
    assert colors[1] == '#26A69A'  # Green for positive delta


def test_strategy_planner_custom_thresholds():
    """Test strategy planner with custom thresholds."""
    planner = StrategyPlanner(
        call_spread_threshold=0.80,
        put_spread_threshold=0.80,
        iron_condor_min=0.60,
        iron_condor_max=0.80
    )

    # Test UP prediction with confidence between default and custom threshold
    predictions = pd.DataFrame({
        'symbol': ['SPY'],
        'predicted_class': [1],
        'confidence': [0.75]  # Would be CALL_SPREAD with default, IRON_CONDOR with custom
    })

    result = planner.plan_strategies(predictions)
    # With custom threshold, 0.75 falls into iron condor range
    assert result.iloc[0]['strategy_type'] == 'IRON_CONDOR'


def test_margin_estimation_multiple_contracts():
    """Test margin estimation for multiple contracts."""
    planner = StrategyPlanner()

    # Test iron condor with 5 contracts
    margin = planner.estimate_margin_requirement('IRON_CONDOR', 'SPY', 5)
    assert margin == 25000.0  # 5000 * 5

    # Test call spread with 3 contracts
    margin = planner.estimate_margin_requirement('CALL_SPREAD', 'QQQ', 3)
    assert margin == 6000.0  # 2000 * 3


def test_strategy_planner_edge_cases():
    """Test strategy planner with edge case confidence values."""
    planner = StrategyPlanner()

    # Test exactly at threshold
    predictions = pd.DataFrame({
        'symbol': ['SPY', 'QQQ', 'IWM'],
        'predicted_class': [1, 1, 1],
        'confidence': [0.70, 0.50, 0.69]
    })

    result = planner.plan_strategies(predictions)

    # 0.70 should be CALL_SPREAD (>= threshold)
    assert result.iloc[0]['strategy_type'] == 'CALL_SPREAD'

    # 0.50 should be IRON_CONDOR (>= min, < max)
    assert result.iloc[1]['strategy_type'] == 'IRON_CONDOR'

    # 0.69 should be IRON_CONDOR (>= min, < max)
    assert result.iloc[2]['strategy_type'] == 'IRON_CONDOR'
