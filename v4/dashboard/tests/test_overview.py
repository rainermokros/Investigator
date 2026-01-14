"""Tests for Overview page functionality."""

import pytest
import pandas as pd
from datetime import datetime, timedelta
from v4.dashboard.pages.overview import calculate_freshness


def test_calculate_freshness_fresh():
    """Test freshness calculation for fresh data (< 24h)."""
    last_update = datetime.now() - timedelta(hours=12)
    status, emoji, hours = calculate_freshness(last_update)
    assert status == 'Fresh'
    assert emoji == '🟢'
    assert abs(hours - 12.0) < 0.01  # Allow floating point tolerance


def test_calculate_freshness_stale():
    """Test freshness calculation for stale data (24-48h)."""
    last_update = datetime.now() - timedelta(hours=30)
    status, emoji, hours = calculate_freshness(last_update)
    assert status == 'Stale'
    assert emoji == '🟡'
    assert abs(hours - 30.0) < 0.01  # Allow floating point tolerance


def test_calculate_freshness_critical():
    """Test freshness calculation for critical data (> 48h)."""
    last_update = datetime.now() - timedelta(hours=60)
    status, emoji, hours = calculate_freshness(last_update)
    assert status == 'Critical'
    assert emoji == '🔴'
    assert abs(hours - 60.0) < 0.01  # Allow floating point tolerance


def test_calculate_freshness_boundary_24h():
    """Test freshness calculation at 24 hour boundary."""
    # Just under 24h should be Fresh
    last_update = datetime.now() - timedelta(hours=23.9)
    status, emoji, hours = calculate_freshness(last_update)
    assert status == 'Fresh'
    assert emoji == '🟢'

    # Exactly 24h should be Stale
    last_update = datetime.now() - timedelta(hours=24)
    status, emoji, hours = calculate_freshness(last_update)
    assert status == 'Stale'
    assert emoji == '🟡'


def test_calculate_freshness_boundary_48h():
    """Test freshness calculation at 48 hour boundary."""
    # Just under 48h should be Stale
    last_update = datetime.now() - timedelta(hours=47.9)
    status, emoji, hours = calculate_freshness(last_update)
    assert status == 'Stale'
    assert emoji == '🟡'

    # Exactly 48h should be Critical
    last_update = datetime.now() - timedelta(hours=48)
    status, emoji, hours = calculate_freshness(last_update)
    assert status == 'Critical'
    assert emoji == '🔴'


def test_probability_bar_chart():
    """Test probability bar chart creation."""
    from v4.dashboard.components.charts import create_probability_bar_chart

    fig = create_probability_bar_chart(0.65, 0.35, 'SPY')
    assert fig is not None
    assert len(fig.data) == 2  # UP and DOWN bars

    # Check bar colors
    assert fig.data[0].marker.color == '#26A69A'  # Green for UP
    assert fig.data[1].marker.color == '#EF5350'  # Red for DOWN

    # Check values
    assert fig.data[0].x[0] == 65.0  # 65% UP
    assert fig.data[1].x[0] == 35.0  # 35% DOWN


def test_probability_bar_chart_extremes():
    """Test probability bar chart with extreme values."""
    from v4.dashboard.components.charts import create_probability_bar_chart

    # 100% UP, 0% DOWN
    fig = create_probability_bar_chart(1.0, 0.0, 'SPY')
    assert fig.data[0].x[0] == 100.0
    assert fig.data[1].x[0] == 0.0

    # 0% UP, 100% DOWN
    fig = create_probability_bar_chart(0.0, 1.0, 'QQQ')
    assert fig.data[0].x[0] == 0.0
    assert fig.data[1].x[0] == 100.0


def test_freshness_gauge():
    """Test freshness gauge chart creation."""
    from v4.dashboard.components.charts import create_freshness_gauge

    # Excellent freshness
    fig = create_freshness_gauge(95.0)
    assert fig is not None
    # Title is set in the indicator, not the layout
    assert len(fig.data) == 1
    assert fig.data[0].mode == 'gauge+number'

    # Poor freshness
    fig = create_freshness_gauge(30.0)
    assert fig is not None
    assert fig.data[0].value == 30.0

    # Boundary values
    fig = create_freshness_gauge(0.0)
    assert fig is not None
    assert fig.data[0].value == 0.0

    fig = create_freshness_gauge(100.0)
    assert fig is not None
    assert fig.data[0].value == 100.0


def test_probability_trend_chart():
    """Test probability trend chart creation."""
    from v4.dashboard.components.charts import create_probability_trend_chart

    test_df = pd.DataFrame({
        'date': pd.date_range('2026-01-01', periods=5),
        'symbol': ['SPY'] * 5,
        'prob_UP': [0.5, 0.6, 0.7, 0.65, 0.8]
    })

    fig = create_probability_trend_chart(test_df, ['SPY'])
    assert fig is not None
    assert len(fig.data) == 1  # One line for SPY


def test_probability_trend_chart_multiple_symbols():
    """Test probability trend chart with multiple symbols."""
    from v4.dashboard.components.charts import create_probability_trend_chart

    # Create data with multiple symbols
    dates = list(pd.date_range('2026-01-01', periods=5)) * 3

    test_df = pd.DataFrame({
        'date': dates,
        'symbol': ['SPY'] * 5 + ['QQQ'] * 5 + ['IWM'] * 5,
        'prob_UP': [0.5, 0.6, 0.7, 0.65, 0.8] * 3
    })

    fig = create_probability_trend_chart(test_df, ['SPY', 'QQQ', 'IWM'])
    assert fig is not None
    assert len(fig.data) == 3  # Three lines


def test_probability_trend_chart_empty():
    """Test probability trend chart with empty data."""
    from v4.dashboard.components.charts import create_probability_trend_chart

    empty_df = pd.DataFrame({
        'date': [],
        'symbol': [],
        'prob_UP': []
    })

    fig = create_probability_trend_chart(empty_df, ['SPY'])
    assert fig is not None
    # Should have annotation instead of data
    assert len(fig.data) == 0


def test_probability_trend_chart_filtered():
    """Test that trend chart filters by selected symbols."""
    from v4.dashboard.components.charts import create_probability_trend_chart

    # Create data with multiple symbols
    dates = list(pd.date_range('2026-01-01', periods=5)) * 3

    test_df = pd.DataFrame({
        'date': dates,
        'symbol': ['SPY'] * 5 + ['QQQ'] * 5 + ['IWM'] * 5,
        'prob_UP': [0.5, 0.6, 0.7, 0.65, 0.8] * 3
    })

    # Only request SPY and IWM
    fig = create_probability_trend_chart(test_df, ['SPY', 'IWM'])
    assert fig is not None
    assert len(fig.data) == 2  # Only SPY and IWM


def test_freshness_hours_precision():
    """Test that freshness calculation returns precise hours."""
    # Test with fractional hours
    last_update = datetime.now() - timedelta(hours=12.5)
    status, emoji, hours = calculate_freshness(last_update)
    assert abs(hours - 12.5) < 0.01  # Allow floating point tolerance

    # Test with minutes
    last_update = datetime.now() - timedelta(hours=1, minutes=30)
    status, emoji, hours = calculate_freshness(last_update)
    assert abs(hours - 1.5) < 0.01  # Allow floating point tolerance
