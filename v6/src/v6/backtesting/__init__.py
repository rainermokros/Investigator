"""
Backtesting Module for Options Trading Strategies

This module provides comprehensive backtesting capabilities for options strategies:
- OptionsBacktestEngine: Core backtesting engine with historical replay
- SlippageModel: Realistic slippage and commission modeling
- Performance metrics calculation (Sharpe, Sortino, max drawdown, etc.)
- WalkForwardValidator: Time-series cross-validation
- MonteCarloSimulator: Bootstrap Monte Carlo simulation
- RegimePerformanceAnalyzer: Regime-specific performance analysis

Usage:
    from v6.backtesting import OptionsBacktestEngine, SlippageModel

    engine = OptionsBacktestEngine(initial_capital=100000)
    results = engine.run_backtest(strategy_fn, option_snapshots, start_date, end_date)

    print(f"Sharpe Ratio: {results['sharpe_ratio']:.2f}")
    print(f"Max Drawdown: {results['max_drawdown']:.2%}")
"""

# Core backtesting components
from v6.backtesting.slippage import SlippageModel, SlippageConfig
from v6.backtesting.metrics import (
    calculate_sharpe_ratio,
    calculate_sortino_ratio,
    calculate_max_drawdown,
    calculate_profit_factor,
    calculate_calmar_ratio,
    calculate_win_rate,
)
from v6.backtesting.engine import OptionsBacktestEngine, BacktestConfig, BacktestResult

# Advanced validation components
from v6.backtesting.walk_forward import (
    WalkForwardValidator,
    WalkForwardConfig,
    WalkForwardSplit,
    FoldResult,
    WalkForwardResult,
    WindowType,
)
from v6.backtesting.monte_carlo import (
    MonteCarloSimulator,
    MonteCarloResult,
    MonteCarloConfig,
    MonteCarloMethod,
)
from v6.backtesting.regime_analysis import (
    RegimePerformanceAnalyzer,
    RegimeMetrics,
    RegimeAnalysisResult,
    Regime,
)

# Storage
from v6.backtesting.storage import BacktestResultsTable

# Helper functions
from v6.backtesting.monte_carlo import run_monte_carlo, compare_simulations
from v6.backtesting.walk_forward import create_walk_forward_splits
from v6.backtesting.engine import run_simple_backtest
from v6.backtesting.slippage import calculate_expected_slippage
from v6.backtesting.regime_analysis import analyze_simple_regime_performance

__all__ = [
    # Core
    "OptionsBacktestEngine",
    "BacktestConfig",
    "BacktestResult",
    "SlippageModel",
    "SlippageConfig",
    # Metrics
    "calculate_sharpe_ratio",
    "calculate_sortino_ratio",
    "calculate_max_drawdown",
    "calculate_profit_factor",
    "calculate_calmar_ratio",
    "calculate_win_rate",
    # Validation
    "WalkForwardValidator",
    "WalkForwardConfig",
    "WalkForwardSplit",
    "FoldResult",
    "WalkForwardResult",
    "WindowType",
    "MonteCarloSimulator",
    "MonteCarloResult",
    "MonteCarloConfig",
    "MonteCarloMethod",
    "RegimePerformanceAnalyzer",
    "RegimeMetrics",
    "RegimeAnalysisResult",
    "Regime",
    # Storage
    "BacktestResultsTable",
    # Helpers
    "run_monte_carlo",
    "compare_simulations",
    "create_walk_forward_splits",
    "run_simple_backtest",
    "calculate_expected_slippage",
    "analyze_simple_regime_performance",
]
