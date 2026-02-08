"""
Tests for ParameterTuner module.

Tests the calculation of optimal execution parameters from
historical execution data.
"""

import pytest
import polars as pl
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, AsyncMock

from v6.strategy_builder.decision_engine.parameter_tuner import (
    ParameterTuner,
    ExecutionStats,
)


@pytest.fixture
def mock_execution_data():
    """Mock execution data for testing."""
    # Create mock execution data with known statistics
    return pl.DataFrame([
        # High fill rate, low slippage (SPY-like)
        {
            "execution_id": "test1",
            "symbol": "SPY",
            "strategy_type": "IRON_CONDOR",
            "filled": True,
            "filled_at_limit": True,
            "filled_at_or_better_mid": True,
            "slippage_pct": 0.08,
            "fill_time_sec": 2.0,
        },
        {
            "execution_id": "test2",
            "symbol": "SPY",
            "strategy_type": "IRON_CONDOR",
            "filled": True,
            "filled_at_limit": True,
            "filled_at_or_better_mid": True,
            "slippage_pct": 0.10,
            "fill_time_sec": 2.5,
        },
        {
            "execution_id": "test3",
            "symbol": "SPY",
            "strategy_type": "IRON_CONDOR",
            "filled": True,
            "filled_at_limit": False,
            "filled_at_or_better_mid": True,
            "slippage_pct": 0.15,
            "fill_time_sec": 3.0,
        },
        # Higher slippage (IWM-like)
        {
            "execution_id": "test4",
            "symbol": "IWM",
            "strategy_type": "IRON_CONDOR",
            "filled": True,
            "filled_at_limit": True,
            "filled_at_or_better_mid": False,
            "slippage_pct": 0.25,
            "fill_time_sec": 4.0,
        },
        {
            "execution_id": "test5",
            "symbol": "IWM",
            "strategy_type": "IRON_CONDOR",
            "filled": True,
            "filled_at_limit": False,
            "filled_at_or_better_mid": False,
            "slippage_pct": 0.30,
            "fill_time_sec": 5.0,
        },
    ])


class TestParameterTuner:
    """Test ParameterTuner class."""

    def test_init(self):
        """Test ParameterTuner initialization."""
        tuner = ParameterTuner(
            lookback_days=30,
            min_samples=10,
            confidence_level=0.90
        )

        assert tuner.lookback_days == 30
        assert tuner.min_samples == 10
        assert tuner.confidence_level == 0.90

    @pytest.mark.asyncio
    async def test_analyze_symbol_insufficient_data(self):
        """Test analyze_symbol returns defaults when insufficient data."""
        tuner = ParameterTuner(min_samples=10)

        with patch('v6.system_monitor.data.executions.ExecutionsTable') as MockTable:
            mock_instance = Mock()
            mock_instance.get_execution_stats = AsyncMock(return_value=pl.DataFrame([]))
            MockTable.return_value = mock_instance

            stats = await tuner.analyze_symbol("SPY")

            # Should return conservative defaults
            assert stats.symbol == "SPY"
            assert stats.sample_count == 0
            assert stats.fill_rate == 0.95
            assert stats.recommended_limit_tolerance == 0.15

    @pytest.mark.asyncio
    async def test_analyze_symbol_with_data(self, mock_execution_data):
        """Test analyze_symbol calculates correct statistics."""
        tuner = ParameterTuner(min_samples=3)

        with patch('v6.system_monitor.data.executions.ExecutionsTable') as MockTable:
            mock_instance = Mock()
            mock_instance.get_execution_stats = AsyncMock(return_value=mock_execution_data)
            MockTable.return_value = mock_instance

            stats = await tuner.analyze_symbol("SPY")

            # Verify statistics calculated
            assert stats.symbol == "SPY"
            assert stats.sample_count == 5  # All rows
            assert stats.fill_rate == 1.0  # All filled
            # Average slippage should be around 0.176
            assert 0.15 < stats.avg_slippage_pct < 0.20

    def test_calculate_tolerance_poor_fill_quality(self):
        """Test tolerance calculation with poor fill quality."""
        tuner = ParameterTuner()

        # Poor fill quality: low fill_rate_mid
        stats = ExecutionStats(
            symbol="TEST",
            strategy_type="ALL",
            sample_count=10,
            fill_rate=0.90,
            fill_rate_limit=0.85,
            fill_rate_mid=0.60,  # Poor
            avg_slippage_pct=0.20,
            p90_slippage_pct=0.25,
            max_slippage_pct=0.50,
            avg_fill_time_sec=5.0,
            recommended_limit_tolerance=0.0,
            recommended_min_fill_rate=0.0,
        )

        tolerance = tuner._calculate_tolerance(stats)

        # Should tighten tolerance (0.8 * base)
        assert tolerance == 0.25 * 0.8  # p90 * 0.8

    def test_calculate_tolerance_excellent_fill_quality(self):
        """Test tolerance calculation with excellent fill quality."""
        tuner = ParameterTuner()

        # Excellent fill quality: high fill_rate_mid
        stats = ExecutionStats(
            symbol="TEST",
            strategy_type="ALL",
            sample_count=10,
            fill_rate=0.98,
            fill_rate_limit=0.95,
            fill_rate_mid=0.95,  # Excellent
            avg_slippage_pct=0.10,
            p90_slippage_pct=0.15,
            max_slippage_pct=0.30,
            avg_fill_time_sec=3.0,
            recommended_limit_tolerance=0.0,
            recommended_min_fill_rate=0.0,
        )

        tolerance = tuner._calculate_tolerance(stats)

        # Should relax tolerance (1.2 * base)
        assert tolerance == 0.15 * 1.2  # p90 * 1.2

    def test_calculate_min_fill_rate_high(self):
        """Test min fill rate calculation with high fill rate."""
        tuner = ParameterTuner()

        stats = ExecutionStats(
            symbol="TEST",
            strategy_type="ALL",
            sample_count=10,
            fill_rate=0.99,
            fill_rate_limit=0.95,
            fill_rate_mid=0.90,
            avg_slippage_pct=0.10,
            p90_slippage_pct=0.15,
            max_slippage_pct=0.30,
            avg_fill_time_sec=3.0,
            recommended_limit_tolerance=0.0,
            recommended_min_fill_rate=0.0,
        )

        min_fill = tuner._calculate_min_fill_rate(stats)

        # High fill rate -> high threshold
        assert min_fill == 0.95

    def test_calculate_min_fill_rate_low(self):
        """Test min fill rate calculation with low fill rate."""
        tuner = ParameterTuner()

        stats = ExecutionStats(
            symbol="TEST",
            strategy_type="ALL",
            sample_count=10,
            fill_rate=0.85,
            fill_rate_limit=0.80,
            fill_rate_mid=0.70,
            avg_slippage_pct=0.15,
            p90_slippage_pct=0.20,
            max_slippage_pct=0.40,
            avg_fill_time_sec=4.0,
            recommended_limit_tolerance=0.0,
            recommended_min_fill_rate=0.0,
        )

        min_fill = tuner._calculate_min_fill_rate(stats)

        # Low fill rate -> conservative threshold
        assert min_fill == 0.75

    @pytest.mark.asyncio
    async def test_get_tolerance_for_symbol(self, mock_execution_data):
        """Test get_tolerance_for_symbol returns dict with correct keys."""
        tuner = ParameterTuner(min_samples=3)

        with patch('v6.system_monitor.data.executions.ExecutionsTable') as MockTable:
            mock_instance = Mock()
            mock_instance.get_execution_stats = AsyncMock(return_value=mock_execution_data)
            MockTable.return_value = mock_instance

            params = await tuner.get_tolerance_for_symbol("SPY")

            # Check dict structure
            assert "limit_tolerance" in params
            assert "min_fill_rate" in params
            assert "order_timeout" in params

            # Check types
            assert isinstance(params["limit_tolerance"], float)
            assert isinstance(params["min_fill_rate"], float)
            assert isinstance(params["order_timeout"], float)

            # Check order timeout capped at 30
            assert params["order_timeout"] <= 30

    @pytest.mark.asyncio
    async def test_analyze_all_symbols(self, mock_execution_data):
        """Test analyze_all_symbols processes multiple symbols."""
        tuner = ParameterTuner(min_samples=3)

        with patch('v6.system_monitor.data.executions.ExecutionsTable') as MockTable:
            mock_instance = Mock()
            mock_instance.get_execution_stats = AsyncMock(return_value=mock_execution_data)
            MockTable.return_value = mock_instance

            symbols = ["SPY", "QQQ", "IWM"]
            results = await tuner.analyze_all_symbols(symbols)

            # Should return results for all symbols
            assert len(results) == 3
            assert "SPY" in results
            assert "QQQ" in results
            assert "IWM" in results

            # Each result should be ExecutionStats
            for stats in results.values():
                assert isinstance(stats, ExecutionStats)
