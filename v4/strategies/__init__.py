"""
V4 Strategies Package

Implements option trading strategies with clean architecture.

All strategies inherit from AbstractStrategy and implement:
- analyze(): Generate signals from market data
- calculate_position_size(): Determine position sizing
- validate_signal(): Check signal validity

Strategies are self-contained and receive data via dependency injection.
They return signals, not execute trades directly.

Modules:
- base_strategy: AbstractStrategy base class and signal containers
- wheel_strategy: Classic wheel strategy (cash-secured puts)
- binary_prediction_strategy: XGBoost binary classifier with probability zones
- cluster_strategy: HDBSCAN clustering-based regime detection
- strategy_factory: Factory pattern for strategy instantiation

Usage:
    from v4.strategies import (
        AbstractStrategy,
        WheelStrategy,
        BinaryPredictionStrategy,
        ClusterStrategy,
        create_strategy,
        StrategyFactory
    )

    # Using factory
    factory = StrategyFactory(config)
    strategy = factory.create('wheel_strategy', target_delta=-0.30)

    # Using convenience function
    strategy = create_strategy('binary_prediction', config, model_path='model.pkl')

    # Direct instantiation
    strategy = WheelStrategy(config, target_delta=-0.30, min_premium=0.50)
    signals = strategy.analyze(market_data)
"""

# =============================================================================
# Base Strategy
# =============================================================================
from v4.strategies.base_strategy import (
    AbstractStrategy,
    Signal,
    SignalType,
    TradeSignal,
    TradeAction,
    StrategyError,
    SignalGenerationError,
    InvalidSignalError,
    ParameterError,
)

__all__ = [
    "AbstractStrategy",
    "Signal",
    "SignalType",
    "TradeSignal",
    "TradeAction",
    "StrategyError",
    "SignalGenerationError",
    "InvalidSignalError",
    "ParameterError",
]

# =============================================================================
# Concrete Strategies
# =============================================================================
from v4.strategies.wheel_strategy import WheelStrategy
from v4.strategies.binary_prediction_strategy import BinaryPredictionStrategy
from v4.strategies.cluster_strategy import ClusterStrategy
from v4.strategies.iron_condor_strategy import IronCondorStrategy
from v4.strategies.call_spread_strategy import CallSpreadStrategy
from v4.strategies.put_spread_strategy import PutSpreadStrategy

__all__ += [
    "WheelStrategy",
    "BinaryPredictionStrategy",
    "ClusterStrategy",
    "IronCondorStrategy",
    "CallSpreadStrategy",
    "PutSpreadStrategy",
]

# =============================================================================
# Strategy Factory
# =============================================================================
from v4.strategies.strategy_factory import (
    StrategyFactory,
    create_strategy,
    get_factory,
    list_available_strategies,
    get_strategy_descriptions,
    validate_strategy_name,
    StrategyParameters,
)

__all__ += [
    "StrategyFactory",
    "create_strategy",
    "get_factory",
    "list_available_strategies",
    "get_strategy_descriptions",
    "validate_strategy_name",
    "StrategyParameters",
]

__version__ = "4.0.0"
