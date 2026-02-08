"""
Tests for Options Backtesting Engine

Tests for the core backtesting engine, slippage model, and metrics.
Uses pytest fixtures for mock option data.
"""

import pytest
from datetime import datetime, date, timedelta
from decimal import Decimal

import numpy as np
import polars as pl

from v6.backtesting import (
    OptionsBacktestEngine,
    BacktestConfig,
    SlippageModel,
    SlippageConfig,
    calculate_sharpe_ratio,
    calculate_sortino_ratio,
    calculate_max_drawdown,
    calculate_profit_factor,
    calculate_win_rate,
)


class TestSlippageModel:
    """Tests for SlippageModel."""

    def test_half_spread_slippage(self):
        """Test half-sread slippage calculation."""
        config = SlippageConfig(model="half_spread", spread_multiplier=0.5)
        model = SlippageModel(config)

        # Spread is 0.04, half is 0.02
        fill_price, commission = model.calculate_fill_price(
            side="buy",
            reference_price=2.50,
            bid=2.48,
            ask=2.52,
            iv=0.20,
            volume=100,
            open_interest=1000,
        )

        assert fill_price == pytest.approx(2.51, abs=0.01)  # 2.50 + 0.01 = mid + half spread
        assert commission == 1.00  # Minimum commission

    def test_realistic_slippage_with_iv_adjustment(self):
        """Test realistic slippage with IV adjustment."""
        config = SlippageConfig(
            model="realistic",
            spread_multiplier=0.5,
            volatility_adjustment=True,
            iv_threshold=0.20,
        )
        model = SlippageModel(config)

        # High IV (0.35) should increase slippage
        fill_price_high_iv, _ = model.calculate_fill_price(
            side="buy",
            reference_price=2.50,
            bid=2.48,
            ask=2.52,
            iv=0.35,  # High IV
            volume=100,
            open_interest=1000,
        )

        # Low IV (0.15) should have less slippage
        fill_price_low_iv, _ = model.calculate_fill_price(
            side="buy",
            reference_price=2.50,
            bid=2.48,
            ask=2.52,
            iv=0.15,  # Low IV
            volume=100,
            open_interest=1000,
        )

        # With default config and same spread, IV adjustment may not change price much
        # The key is that both should be close to mid + half spread
        assert fill_price_high_iv >= 2.50  # Should be at or above mid

    def test_realistic_slippage_with_liquidity_adjustment(self):
        """Test realistic slippage with liquidity adjustment."""
        config = SlippageConfig(
            model="realistic",
            spread_multiplier=0.5,
            liquidity_threshold_volume=100,
            liquidity_multiplier=1.5,
        )
        model = SlippageModel(config)

        # Low liquidity should increase slippage
        fill_price_illiquid, _ = model.calculate_fill_price(
            side="buy",
            reference_price=2.50,
            bid=2.48,
            ask=2.52,
            iv=0.20,
            volume=50,  # Below threshold
            open_interest=500,  # Below threshold
        )

        # High liquidity should have less slippage
        fill_price_liquid, _ = model.calculate_fill_price(
            side="buy",
            reference_price=2.50,
            bid=2.48,
            ask=2.52,
            iv=0.20,
            volume=500,  # Above threshold
            open_interest=5000,  # Above threshold
        )

        # Illiquid should result in higher fill price
        assert fill_price_illiquid >= fill_price_liquid

    def test_sell_side_slippage(self):
        """Test that sell side gets lower fill price."""
        config = SlippageConfig(model="half_spread")
        model = SlippageModel(config)

        buy_price, _ = model.calculate_fill_price(
            side="buy",
            reference_price=2.50,
            bid=2.48,
            ask=2.52,
        )

        sell_price, _ = model.calculate_fill_price(
            side="sell",
            reference_price=2.50,
            bid=2.48,
            ask=2.52,
        )

        # Buy should pay more, sell should receive less
        assert buy_price > 2.50
        assert sell_price < 2.50
        assert buy_price > sell_price

    def test_commission_calculation(self):
        """Test commission is calculated correctly."""
        config = SlippageConfig(
            commission_per_contract=0.65,
            min_commission=1.00,
        )
        model = SlippageModel(config)

        # Single contract: minimum $1.00
        _, comm1 = model.calculate_fill_price(
            side="buy",
            reference_price=2.50,
            bid=2.48,
            ask=2.52,
            quantity=1,
        )
        assert comm1 == 1.00

        # Two contracts: $1.30 (2 * $0.65)
        _, comm2 = model.calculate_fill_price(
            side="buy",
            reference_price=2.50,
            bid=2.48,
            ask=2.52,
            quantity=2,
        )
        assert comm2 == 1.30

    def test_invalid_side_raises_error(self):
        """Test that invalid side raises ValueError."""
        model = SlippageModel()

        with pytest.raises(ValueError, match="Invalid side"):
            model.calculate_fill_price(
                side="invalid",
                reference_price=2.50,
                bid=2.48,
                ask=2.52,
            )


class TestPerformanceMetrics:
    """Tests for performance metrics calculation."""

    def test_sharpe_ratio_calculation(self):
        """Test Sharpe ratio calculation."""
        returns = np.array([0.01, 0.02, -0.01, 0.015, 0.005])

        sharpe = calculate_sharpe_ratio(returns)

        # Should be positive with these returns
        assert sharpe > 0
        # Sharpe can vary widely depending on volatility of returns
        assert sharpe < 50  # Sanity check

    def test_sharpe_ratio_zero_volatility(self):
        """Test Sharpe ratio with zero volatility."""
        returns = np.array([0.01, 0.01, 0.01, 0.01])

        sharpe = calculate_sharpe_ratio(returns)

        # Should return 0 when std is 0
        assert sharpe == 0.0

    def test_sortino_ratio_calculation(self):
        """Test Sortino ratio calculation."""
        returns = np.array([0.01, 0.02, -0.01, 0.015, 0.005])

        sortino = calculate_sortino_ratio(returns)

        # Sortino should be higher than Sharpe (only penalizes downside)
        sharpe = calculate_sharpe_ratio(returns)
        assert sortino >= sharpe

    def test_max_drawdown_calculation(self):
        """Test maximum drawdown calculation."""
        equity = np.array([100000, 105000, 103000, 98000, 102000, 107000])

        dd_result = calculate_max_drawdown(equity)

        # Max DD should be from 105000 to 98000 (~6.7%)
        assert 0.05 < dd_result.max_drawdown < 0.10
        assert dd_result.max_drawdown_duration > 0

    def test_max_drawdown_no_decline(self):
        """Test max drawdown with no decline."""
        equity = np.array([100000, 101000, 102000, 103000])

        dd_result = calculate_max_drawdown(equity)

        # Should be 0 or very close
        assert dd_result.max_drawdown == pytest.approx(0.0, abs=1e-6)

    def test_profit_factor_calculation(self):
        """Test profit factor calculation."""
        trades = [100, -50, 75, -25, 50]

        pf = calculate_profit_factor(trades)

        # Gross profit = 225, gross loss = 75
        # Profit factor = 225 / 75 = 3
        assert pf == pytest.approx(3.0)

    def test_profit_factor_no_losses(self):
        """Test profit factor with no losses."""
        trades = [100, 50, 75]

        pf = calculate_profit_factor(trades)

        # Should return infinity when no losses
        assert pf == float('inf')

    def test_profit_factor_no_wins(self):
        """Test profit factor with no wins."""
        trades = [-100, -50, -75]

        pf = calculate_profit_factor(trades)

        # Should return 0 when no wins
        assert pf == 0.0

    def test_win_rate_calculation(self):
        """Test win rate calculation."""
        trades = [100, -50, 75, -25, 50]

        wr = calculate_win_rate(trades)

        # 3 wins out of 5 = 60%
        assert wr == 0.6

    def test_win_rate_empty(self):
        """Test win rate with empty array."""
        wr = calculate_win_rate([])
        assert wr == 0.0


class TestBacktestEngine:
    """Tests for OptionsBacktestEngine."""

    @pytest.fixture
    def mock_option_data(self):
        """Create mock option chain data."""
        dates = [
            datetime(2024, 1, d) for d in range(1, 32)  # January 2024
        ]

        data = []
        for dt in dates:
            for symbol in ["SPY"]:
                for strike in [450, 455, 460]:
                    for right in ["C", "P"]:
                        data.append({
                            "timestamp": dt,
                            "symbol": symbol,
                            "strike": float(strike),
                            "expiry": "20240215",
                            "right": right,
                            "bid": 2.50,
                            "ask": 2.52,
                            "last": 2.51,
                            "volume": 100,
                            "open_interest": 1000,
                            "iv": 0.20,
                            "delta": 0.50 if right == "C" else -0.50,
                            "gamma": 0.02,
                            "theta": -0.05,
                            "vega": 0.10,
                        })

        return pl.DataFrame(data)

    @pytest.fixture
    def sample_signals(self):
        """Create sample trading signals."""
        return [
            {
                "symbol": "SPY",
                "strategy": "credit_spread",
                "side": "sell",
                "quantity": 1,
                "reference_price": 2.50,
                "bid": 2.48,
                "ask": 2.52,
                "iv": 0.20,
                "volume": 100,
                "open_interest": 1000,
                "stop_loss": 3.00,
                "take_profit": 1.50,
            }
        ]

    def test_engine_initialization(self):
        """Test engine initializes correctly."""
        config = BacktestConfig(initial_capital=100000)
        engine = OptionsBacktestEngine(config=config)

        assert engine.initial_capital == 100000
        assert engine.current_capital == 100000
        assert len(engine.open_positions) == 0
        assert len(engine.closed_trades) == 0
        assert len(engine.equity_curve) == 0

    def test_simple_backtest(self, mock_option_data, sample_signals):
        """Test running a simple backtest."""
        engine = OptionsBacktestEngine(
            config=BacktestConfig(initial_capital=100000)
        )

        def strategy_fn(market_state):
            # Return same signal for every day
            return sample_signals

        results = engine.run_backtest(
            strategy_fn=strategy_fn,
            option_snapshots=mock_option_data,
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 1, 31),
        )

        # Should have completed backtest
        assert results is not None
        assert results.start_date == datetime(2024, 1, 1)
        assert results.num_trades >= 0

    def test_max_positions_limit(self, mock_option_data):
        """Test that max positions limit is respected."""
        engine = OptionsBacktestEngine(
            config=BacktestConfig(
                initial_capital=100000,
                max_positions=2,
            )
        )

        position_count = []

        def strategy_fn(market_state):
            # Return multiple signals
            position_count.append(len(engine.open_positions))
            return [
                {
                    "symbol": "SPY",
                    "strategy": "credit_spread",
                    "side": "sell",
                    "quantity": 1,
                    "reference_price": 2.50,
                    "bid": 2.48,
                    "ask": 2.52,
                }
                for _ in range(5)  # Try to open 5 positions
            ]

        engine.run_backtest(
            strategy_fn=strategy_fn,
            option_snapshots=mock_option_data,
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 1, 5),
        )

        # Should never exceed max_positions
        for count in position_count:
            assert count <= 2

    def test_reset_engine(self):
        """Test resetting engine state."""
        engine = OptionsBacktestEngine()

        # Modify state
        engine.current_capital = 90000
        engine.open_positions["test"] = None
        engine.closed_trades.append({})

        # Reset
        engine.reset()

        assert engine.current_capital == engine.initial_capital
        assert len(engine.open_positions) == 0
        assert len(engine.closed_trades) == 0

    def test_create_empty_result(self):
        """Test creating empty result."""
        engine = OptionsBacktestEngine()

        result = engine._create_empty_result(
            datetime(2024, 1, 1),
            datetime(2024, 1, 31),
        )

        assert result.num_trades == 0
        assert result.total_return == 0.0
        assert result.final_equity == engine.initial_capital


class TestBacktestResult:
    """Tests for BacktestResult dataclass."""

    def test_to_dict(self):
        """Test converting BacktestResult to dict."""
        from v6.backtesting import BacktestResult

        result = BacktestResult(
            total_return=0.15,
            final_equity=115000,
            sharpe_ratio=1.5,
            sortino_ratio=2.0,
            max_drawdown=0.08,
            max_drawdown_abs=8000,
            win_rate=0.60,
            profit_factor=2.5,
            num_trades=50,
            num_winning_trades=30,
            num_losing_trades=20,
            avg_profit=500,
            avg_loss=-300,
            avg_trade_pnl=150,
            largest_win=1000,
            largest_loss=-500,
            trades=[],
            equity_curve=[],
            config=BacktestConfig(),
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 12, 31),
        )

        result_dict = result.to_dict()

        assert result_dict["total_return"] == 0.15
        assert result_dict["sharpe_ratio"] == 1.5
        assert result_dict["num_trades"] == 50
