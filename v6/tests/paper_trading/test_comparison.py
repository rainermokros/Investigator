"""
Tests for Backtest Comparator

Tests the BacktestComparator class functionality including:
- Loading backtest results
- Loading paper trades
- Calculating deltas
- Identifying deviations
- Generating comparison reports
"""

import pytest
from datetime import datetime, date
from unittest.mock import MagicMock, patch
import polars as pl

from v6.paper_trading.comparison import (
    BacktestComparator,
    ComparisonResult,
    compare_performance,
    calculate_deltas,
)


class TestBacktestComparator:
    """Test BacktestComparator functionality."""

    def test_comparator_initialization(self):
        """Test comparator initialization with default parameters."""
        comparator = BacktestComparator()

        assert comparator.deviation_threshold == BacktestComparator.DEFAULT_DEVIATION_THRESHOLD

    def test_comparator_custom_initialization(self):
        """Test comparator initialization with custom parameters."""
        comparator = BacktestComparator(
            backtest_path="custom/backtest",
            paper_trades_path="custom/paper",
            deviation_threshold=0.15,
        )

        assert comparator.deviation_threshold == 0.15

    @patch('v6.paper_trading.comparison.BacktestResultsTable')
    def test_load_backtest_results_most_recent(self, mock_backtest):
        """Test loading most recent backtest results."""
        # Create a simple mock that returns expected data
        mock_df = pl.DataFrame({
            'backtest_id': ['bt_001'],
            'timestamp': [datetime(2024, 1, 1, 0, 0, 0)],
            'strategy_type': ['iron_condor'],
            'symbol': ['SPY'],
            'start_date': [date(2024, 1, 1)],
            'end_date': [date(2024, 12, 31)],
            'initial_capital': [100000.0],
            'final_capital': [110000.0],
            'total_return': [0.10],
            'sharpe_ratio': [1.2],
            'sortino_ratio': [0.08],
            'max_drawdown': [0.05],
            'win_rate': [0.65],
            'profit_factor': [2.5],
            'num_trades': [100],
            'monte_carlo_results': ['{"confidence_intervals": {"sharpe_ratio": [1.0, 1.4]}}'],
            'walk_forward_results': [None],
            'config': ['{}'],
        })

        mock_backtest.return_value.load_backtest_history.return_value = mock_df

        comparator = BacktestComparator()
        result = comparator.load_backtest_results(most_recent=True)

        assert result is not None
        assert result["sharpe_ratio"] == 1.2
        assert result["win_rate"] == 0.65
        assert result["max_drawdown"] == 0.05

    @patch('v6.paper_trading.comparison.BacktestResultsTable')
    def test_load_backtest_results_empty(self, mock_backtest):
        """Test loading backtest results when none exist."""
        mock_df = MagicMock()
        mock_df.height = 0
        mock_backtest.return_value.load_backtest_history.return_value = mock_df

        comparator = BacktestComparator()
        result = comparator.load_backtest_results()

        assert result is None

    @patch('v6.paper_trading.comparison.PaperMetricsTracker')
    def test_load_paper_trades(self, mock_paper):
        """Test loading paper trades."""
        # Mock paper metrics
        mock_tracker = MagicMock()
        mock_tracker.get_trade_summary.return_value = {
            "total_trades": 25,
            "winning_trades": 15,
            "losing_trades": 10,
            "win_rate": 0.60,
            "avg_pnl": 50.0,
            "avg_winning_pnl": 150.0,
            "avg_losing_pnl": -100.0,
            "avg_duration": 14.0,
        }
        mock_tracker.get_sharpe_ratio.return_value = 0.8
        mock_tracker.get_max_drawdown.return_value = {
            "max_drawdown": 0.06,
            "max_drawdown_abs": -300.0,
            "max_drawdown_date": None,
        }
        # Mock equity curve
        mock_eq = pl.DataFrame({'equity': [0, 100, 200, 250]})
        mock_tracker.get_equity_curve.return_value = mock_eq
        mock_paper.return_value = mock_tracker

        comparator = BacktestComparator()
        result = comparator.load_paper_trades()

        assert result is not None
        assert result["total_trades"] == 25
        assert result["win_rate"] == 0.60
        assert result["sharpe_ratio"] == 0.8

    def test_calculate_deltas(self):
        """Test delta calculation between paper and backtest."""
        comparator = BacktestComparator()

        paper_metrics = {
            "sharpe_ratio": 0.8,
            "win_rate": 0.60,
            "max_drawdown": 0.06,
            "total_return": 0.12,
        }

        backtest_metrics = {
            "sharpe_ratio": 1.0,
            "win_rate": 0.65,
            "max_drawdown": 0.05,
            "total_return": 0.15,
        }

        deltas = comparator.calculate_deltas(paper_metrics, backtest_metrics)

        assert deltas["sharpe_delta"] == pytest.approx(-0.2)
        assert deltas["win_rate_delta"] == pytest.approx(-0.05)
        assert deltas["drawdown_delta"] == pytest.approx(0.01)
        assert deltas["return_delta"] == pytest.approx(-0.03)

    def test_identify_deviations_within_threshold(self):
        """Test deviation identification when within threshold."""
        comparator = BacktestComparator(deviation_threshold=0.20)

        comparison = ComparisonResult(
            paper_sharpe=0.95,
            backtest_sharpe=1.0,
            sharpe_delta=-0.05,
            sharpe_deviation=0.05,  # 5% - within threshold
            paper_win_rate=0.62,
            backtest_win_rate=0.65,
            win_rate_delta=-0.03,
            win_rate_deviation=0.046,  # Within threshold
            paper_max_dd=0.06,
            backtest_max_dd=0.05,
            max_dd_delta=0.01,
            max_dd_deviation=0.20,  # At threshold
            paper_return=0.14,
            backtest_return=0.15,
            return_delta=-0.01,
            return_deviation=0.067,
            fill_rate=0.98,
            avg_slippage=0.02,
            paper_trades=25,
            backtest_trades=100,
            overall_assessment="within_expected_range",
            deviations=[],  # No significant deviations
        )

        deviations = comparator.identify_deviations(comparison)

        assert len(deviations) == 0

    def test_identify_deviations_exceeds_threshold(self):
        """Test deviation identification when exceeds threshold."""
        comparator = BacktestComparator(deviation_threshold=0.20)

        comparison = ComparisonResult(
            paper_sharpe=0.5,  # 50% worse than backtest
            backtest_sharpe=1.0,
            sharpe_delta=-0.5,
            sharpe_deviation=0.50,  # 50% - exceeds threshold
            paper_win_rate=0.45,
            backtest_win_rate=0.65,
            win_rate_delta=-0.20,
            win_rate_deviation=0.308,
            paper_max_dd=0.10,
            backtest_max_dd=0.05,
            max_dd_delta=0.05,
            max_dd_deviation=1.0,  # Exceeds threshold
            paper_return=0.05,
            backtest_return=0.15,
            return_delta=-0.10,
            return_deviation=0.667,
            fill_rate=0.98,
            avg_slippage=0.02,
            paper_trades=25,
            backtest_trades=100,
            overall_assessment="worse",
            deviations=["sharpe", "max_drawdown"],
        )

        deviations = comparator.identify_deviations(comparison)

        assert len(deviations) == 2
        assert "sharpe" in deviations
        assert "max_drawdown" in deviations

    def test_comparison_result_to_dict(self):
        """Test ComparisonResult to_dict conversion."""
        comparison = ComparisonResult(
            paper_sharpe=0.8,
            backtest_sharpe=1.0,
            sharpe_delta=-0.2,
            sharpe_deviation=0.20,
            paper_win_rate=0.60,
            backtest_win_rate=0.65,
            win_rate_delta=-0.05,
            win_rate_deviation=0.077,
            paper_max_dd=0.06,
            backtest_max_dd=0.05,
            max_dd_delta=0.01,
            max_dd_deviation=0.20,
            paper_return=0.12,
            backtest_return=0.15,
            return_delta=-0.03,
            return_deviation=0.20,
            fill_rate=0.98,
            avg_slippage=0.02,
            paper_trades=25,
            backtest_trades=100,
            overall_assessment="within_expected_range",
            deviations=[],
        )

        result_dict = comparison.to_dict()

        assert "sharpe" in result_dict
        assert "win_rate" in result_dict
        assert "max_drawdown" in result_dict
        assert "total_return" in result_dict
        assert "execution" in result_dict
        assert "assessment" in result_dict

        assert result_dict["sharpe"]["paper"] == 0.8
        assert result_dict["sharpe"]["delta"] == -0.2


class TestConvenienceFunctions:
    """Test convenience functions."""

    def test_calculate_deltas_function(self):
        """Test calculate_deltas convenience function."""
        paper_metrics = {
            "sharpe_ratio": 0.8,
            "win_rate": 0.60,
        }

        backtest_metrics = {
            "sharpe_ratio": 1.0,
            "win_rate": 0.65,
        }

        deltas = calculate_deltas(paper_metrics, backtest_metrics)

        assert deltas["sharpe_delta"] == pytest.approx(-0.2)
        assert deltas["win_rate_delta"] == pytest.approx(-0.05)
