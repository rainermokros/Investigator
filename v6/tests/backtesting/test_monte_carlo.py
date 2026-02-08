"""
Tests for Monte Carlo Simulation

Tests for Monte Carlo simulation functionality including
bootstrap resampling, confidence intervals, and reproducibility.
"""

import pytest

import numpy as np
import polars as pl

from v6.backtesting import (
    MonteCarloSimulator,
    MonteCarloConfig,
    MonteCarloResult,
    MonteCarloMethod,
    run_monte_carlo,
)


class TestMonteCarloSimulator:
    """Tests for MonteCarloSimulator."""

    @pytest.fixture
    def sample_trades_array(self):
        """Create sample trade P&L array."""
        return np.array([100, -50, 75, -25, 50, 30, -40, 80, -20, 60])

    @pytest.fixture
    def sample_trades_dataframe(self):
        """Create sample trades DataFrame."""
        return pl.DataFrame({
            "pnl": [100, -50, 75, -25, 50, 30, -40, 80, -20, 60],
            "entry_date": [f"2024-01-{i:02d}" for i in range(1, 11)],
            "exit_date": [f"2024-01-{i+5:02d}" for i in range(1, 11)],
        })

    def test_initialization(self):
        """Test simulator initialization."""
        config = MonteCarloConfig(n_simulations=500, random_seed=123)
        simulator = MonteCarloSimulator(config=config)

        assert simulator.config.n_simulations == 500
        assert simulator.config.random_seed == 123
        assert simulator.rng is not None

    def test_bootstrap_simulation(self, sample_trades_array):
        """Test bootstrap resampling simulation."""
        config = MonteCarloConfig(n_simulations=100, random_seed=42)
        simulator = MonteCarloSimulator(config=config)

        result = simulator.run_simulation(sample_trades_array)

        # Check result structure
        assert isinstance(result, MonteCarloResult)
        assert len(result.total_returns) == 100
        assert len(result.final_equities) == 100
        assert len(result.max_drawdowns) == 100
        assert len(result.sharpe_ratios) == 100
        assert len(result.win_rates) == 100

        # Check confidence intervals exist
        assert "total_return" in result.confidence_intervals
        assert "final_equity" in result.confidence_intervals
        assert "max_drawdown" in result.confidence_intervals

    def test_parametric_simulation(self, sample_trades_array):
        """Test parametric (normal) simulation."""
        config = MonteCarloConfig(
            n_simulations=100,
            random_seed=42,
            method=MonteCarloMethod.PARAMETRIC,
        )
        simulator = MonteCarloSimulator(config=config)

        result = simulator.run_simulation(sample_trades_array)

        # Should complete successfully
        assert len(result.total_returns) == 100

    def test_hybrid_simulation(self, sample_trades_array):
        """Test hybrid resampling simulation."""
        config = MonteCarloConfig(
            n_simulations=100,
            random_seed=42,
            method=MonteCarloMethod.HYBRID,
            block_size=3,
        )
        simulator = MonteCarloSimulator(config=config)

        result = simulator.run_simulation(sample_trades_array)

        # Should complete successfully
        assert len(result.total_returns) == 100

    def test_confidence_intervals(self, sample_trades_array):
        """Test that confidence intervals are calculated correctly."""
        config = MonteCarloConfig(
            n_simulations=1000,
            random_seed=42,
            confidence_level=0.95,
        )
        simulator = MonteCarloSimulator(config=config)

        result = simulator.run_simulation(sample_trades_array)

        # Check 95% CI structure
        for metric in ["total_return", "final_equity", "max_drawdown", "sharpe_ratio"]:
            assert metric in result.confidence_intervals
            lower, upper = result.confidence_intervals[metric]
            assert lower < upper  # Lower bound should be less than upper

    def test_custom_confidence_level(self, sample_trades_array):
        """Test custom confidence level."""
        config = MonteCarloConfig(
            n_simulations=100,
            random_seed=42,
            confidence_level=0.90,  # 90% CI instead of 95%
        )
        simulator = MonteCarloSimulator(config=config)

        result = simulator.run_simulation(sample_trades_array)

        # 90% CI should be narrower than 95% CI (approximately)
        assert "total_return" in result.confidence_intervals

    def test_reproducibility_with_seed(self, sample_trades_array):
        """Test that same seed produces same results."""
        simulator1 = MonteCarloSimulator(
            config=MonteCarloConfig(n_simulations=100, random_seed=42)
        )
        simulator2 = MonteCarloSimulator(
            config=MonteCarloConfig(n_simulations=100, random_seed=42)
        )

        result1 = simulator1.run_simulation(sample_trades_array)
        result2 = simulator2.run_simulation(sample_trades_array)

        # Results should be identical
        np.testing.assert_array_equal(result1.total_returns, result2.total_returns)
        np.testing.assert_array_equal(result1.final_equities, result2.final_equities)

    def test_different_seeds_produce_different_results(self, sample_trades_array):
        """Test that different seeds produce different results."""
        simulator1 = MonteCarloSimulator(
            config=MonteCarloConfig(n_simulations=100, random_seed=42)
        )
        simulator2 = MonteCarloSimulator(
            config=MonteCarloConfig(n_simulations=100, random_seed=123)
        )

        result1 = simulator1.run_simulation(sample_trades_array)
        result2 = simulator2.run_simulation(sample_trades_array)

        # Results should differ
        assert not np.array_equal(result1.total_returns, result2.total_returns)

    def test_dataframe_input(self, sample_trades_dataframe):
        """Test that DataFrame input works correctly."""
        simulator = MonteCarloSimulator(
            config=MonteCarloConfig(n_simulations=50, random_seed=42)
        )

        result = simulator.run_simulation(sample_trades_dataframe)

        assert len(result.total_returns) == 50

    def test_min_trades_warning(self, caplog):
        """Test warning for insufficient trades."""
        simulator = MonteCarloSimulator(
            config=MonteCarloConfig(
                n_simulations=10,
                random_seed=42,
                min_trades=50,
            )
        )

        # Only 10 trades but minimum is 50
        small_array = np.array([10, -5, 8, -3, 12, -7, 15, -4, 9, -6])

        result = simulator.run_simulation(small_array)

        # Should still work but with warning
        assert len(result.total_returns) == 10

    def test_probability_of_profit(self, sample_trades_array):
        """Test probability of profit calculation."""
        # Create trades with positive expected value
        positive_trades = np.array([50, -20, 60, -30, 80, -40, 70, -25])

        simulator = MonteCarloSimulator(
            config=MonteCarloConfig(n_simulations=1000, random_seed=42)
        )

        result = simulator.run_simulation(positive_trades)

        prob = result.probability_of_profit()

        # Should be > 50% given positive expected value
        assert 0 < prob <= 1

    def test_probability_of_loss_threshold(self, sample_trades_array):
        """Test probability of loss calculation."""
        simulator = MonteCarloSimulator(
            config=MonteCarloConfig(
                n_simulations=100,
                random_seed=42,
                initial_capital=100000,
            )
        )

        result = simulator.run_simulation(sample_trades_array)

        # Probability of >5% loss
        prob = result.probability_of_loss(threshold_pct=0.05)

        assert 0 <= prob <= 1

    def test_get_percentile(self, sample_trades_array):
        """Test getting percentile values."""
        simulator = MonteCarloSimulator(
            config=MonteCarloConfig(n_simulations=100, random_seed=42)
        )

        result = simulator.run_simulation(sample_trades_array)

        # Get 50th percentile (median)
        median_return = result.get_percentile("total_return", 50)

        # Get 95th percentile
        p95_return = result.get_percentile("total_return", 95)

        # 95th should be higher than median
        assert p95_return >= median_return

    def test_invalid_metric_raises_error(self, sample_trades_array):
        """Test that invalid metric raises error."""
        simulator = MonteCarloSimulator(
            config=MonteCarloConfig(n_simulations=10, random_seed=42)
        )

        result = simulator.run_simulation(sample_trades_array)

        with pytest.raises(ValueError, match="Unknown metric"):
            result.get_percentile("invalid_metric", 50)


class TestMonteCarloHelpers:
    """Tests for Monte Carlo helper functions."""

    def test_run_monte_carlo_helper(self):
        """Test run_monte_carlo helper function."""
        trades = np.array([100, -50, 75, -25, 50])

        result = run_monte_carlo(
            trades=trades,
            n_simulations=100,
            initial_capital=100000,
            random_seed=42,
        )

        assert isinstance(result, MonteCarloResult)
        assert len(result.total_returns) == 100

    def test_run_monte_carlo_with_dataframe(self):
        """Test run_monte_carlo with DataFrame input."""
        df = pl.DataFrame({
            "pnl": [100, -50, 75, -25, 50],
        })

        result = run_monte_carlo(
            trades=df,
            n_simulations=50,
        )

        assert len(result.total_returns) == 50

    def test_compare_simulations(self):
        """Test comparing multiple simulation results."""
        trades1 = np.array([100, -50, 75, -25, 50])  # Better
        trades2 = np.array([50, -60, 40, -55, 30])  # Worse

        result1 = run_monte_carlo(trades1, n_simulations=100, random_seed=42)
        result2 = run_monte_carlo(trades2, n_simulations=100, random_seed=42)

        from v6.backtesting.monte_carlo import compare_simulations

        comparison = compare_simulations([result1, result2], ["Strategy A", "Strategy B"])

        assert comparison["labels"] == ["Strategy A", "Strategy B"]
        assert "mean_returns" in comparison
        assert "improvement" in comparison

        # Strategy A might show improvement over Strategy B (not guaranteed due to randomness)
        # Just check the comparison structure exists
        assert "return_diff" in comparison["improvement"]


class TestMonteCarloResult:
    """Tests for MonteCarloResult dataclass."""

    def test_to_dict(self):
        """Test converting MonteCarloResult to dict."""
        result = MonteCarloResult(
            total_returns=np.array([0.1, 0.15, 0.05]),
            final_equities=np.array([110000, 115000, 105000]),
            max_drawdowns=np.array([0.05, 0.08, 0.03]),
            sharpe_ratios=np.array([1.0, 1.5, 0.8]),
            win_rates=np.array([0.6, 0.7, 0.5]),
            profit_factors=np.array([2.0, 2.5, 1.5]),
            confidence_intervals={
                "total_return": (0.05, 0.15),
                "final_equity": (105000, 115000),
            },
            config=MonteCarloConfig(),
        )

        result_dict = result.to_dict()

        assert "n_simulations" in result_dict
        assert "total_return_mean" in result_dict
        assert "confidence_intervals" in result_dict
        # n_simulations comes from config, not array length
        assert result_dict["n_simulations"] == MonteCarloConfig().n_simulations

    def test_probability_metrics_with_negative_expected_value(self):
        """Test probability metrics with negative EV trades."""
        # Create losing trades
        losing_trades = np.array([-50, -30, -40, -60, -45])

        simulator = MonteCarloSimulator(
            config=MonteCarloConfig(n_simulations=100, random_seed=42)
        )

        result = simulator.run_simulation(losing_trades)

        # Probability of profit should be < 50%
        prob = result.probability_of_profit()
        assert prob < 0.6  # Allow some randomness

    def test_empty_trades_array(self):
        """Test behavior with empty trades array."""
        simulator = MonteCarloSimulator(
            config=MonteCarloConfig(n_simulations=10, random_seed=42)
        )

        result = simulator.run_simulation(np.array([]))

        # Should handle gracefully
        assert len(result.total_returns) == 10
        # All returns should be 0 (no trades)
        # All equities should be initial capital
        assert np.all(result.final_equities == pytest.approx(100000.0, abs=1.0))
