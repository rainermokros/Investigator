"""Tests for dashboard data loading and KPI calculation."""

import pytest
import pandas as pd
from v4.dashboard.components.data_loader import DashboardDataLoader
from v4.dashboard.components.kpi_calculator import KPICalculator


def test_data_loader_initialization():
    """Test DashboardDataLoader initializes correctly."""
    loader = DashboardDataLoader()
    assert loader.db_path is not None


def test_get_last_updates():
    """Test loading last_updates view."""
    loader = DashboardDataLoader()
    df = loader.get_last_updates()
    assert isinstance(df, pd.DataFrame)
    assert 'symbol' in df.columns
    assert 'last_update' in df.columns


def test_get_latest_predictions():
    """Test loading latest ML predictions."""
    loader = DashboardDataLoader()
    df = loader.get_latest_predictions()
    assert isinstance(df, pd.DataFrame)
    if not df.empty:
        assert 'symbol' in df.columns
        assert 'prob_UP' in df.columns
        assert 'prob_DOWN' in df.columns


def test_kpi_calculator_net_delta():
    """Test net delta calculation."""
    test_df = pd.DataFrame({
        'delta': [0.5, -0.3, 0.2],
        'quantity': [1, 2, 1]
    })

    result = KPICalculator.calculate_net_delta(test_df)
    assert result == 0.5 * 1 + (-0.3) * 2 + 0.2 * 1  # = 0.1


def test_kpi_calculator_pnl():
    """Test P&L calculation."""
    test_df = pd.DataFrame({
        'status': ['CLOSED', 'CLOSED', 'OPEN'],
        'profit_loss': [100.0, -50.0, None],
        'premium': [1.0, 2.0, 1.5],
        'entry_price': [2.0, 1.5, 1.0],
        'quantity': [1, 2, 1]
    })

    result = KPICalculator.calculate_total_pnl(test_df)
    assert result['realized'] == 50.0  # 100 + (-50)
    assert result['unrealized'] == 50.0  # (1.5 - 1.0) * 1 * 100
    assert result['total'] == 100.0


def test_kpi_calculator_empty_dataframe():
    """Test KPI calculations handle empty DataFrames."""
    empty_df = pd.DataFrame()

    assert KPICalculator.calculate_net_delta(empty_df) == 0.0
    pnl = KPICalculator.calculate_total_pnl(empty_df)
    assert pnl['realized'] == 0.0
    assert pnl['unrealized'] == 0.0
    assert pnl['total'] == 0.0


def test_kpi_calculator_greeks_exposure():
    """Test Greeks exposure calculation."""
    test_df = pd.DataFrame({
        'delta': [0.5, -0.3],
        'gamma': [0.1, 0.05],
        'theta': [-0.05, -0.02],
        'vega': [0.2, 0.1],
        'quantity': [1, 2]
    })

    result = KPICalculator.calculate_greeks_exposure(test_df)
    assert result['delta'] == 0.5 * 1 + (-0.3) * 2  # = -0.1
    assert result['gamma'] == 0.1 * 1 + 0.05 * 2  # = 0.2
    assert result['theta'] == -0.05 * 1 + (-0.02) * 2  # = -0.09
    assert result['vega'] == 0.2 * 1 + 0.1 * 2  # = 0.4


def test_kpi_calculator_margin_requirement():
    """Test margin requirement calculation."""
    test_df = pd.DataFrame({
        'delta': [0.5, -0.3],
        'quantity': [1, 2]
    })

    result = KPICalculator.calculate_margin_requirement(test_df)
    # Using placeholder underlying_price = 500.0
    # margin = (0.5 * 500 * 100) + (0.3 * 500 * 100 * 2)
    #        = 25000 + 30000 = 55000
    expected = (0.5 * 500.0 * 100.0 * 1) + (0.3 * 500.0 * 100.0 * 2)
    assert result == expected
