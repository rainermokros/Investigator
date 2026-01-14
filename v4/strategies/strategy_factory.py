"""
V4 Strategy Factory

Factory pattern for creating strategy instances.

Provides centralized strategy instantiation with registration system.
Strategies can be created by name or class, with automatic parameter
validation and error handling.

Usage:
    from v4.strategies.strategy_factory import StrategyFactory, create_strategy

    # Using factory
    factory = StrategyFactory(config)
    strategy = factory.create('wheel_strategy', target_delta=-0.30)

    # Using convenience function
    strategy = create_strategy('binary_prediction', config, model_path='model.pkl')
"""

from typing import Dict, Type, Optional, Any, List
from pathlib import Path

from v4.strategies.base_strategy import AbstractStrategy, StrategyError
from v4.utils.logging_setup import get_logger
from v4.config import Config


class StrategyFactory:
    """
    Factory for creating strategy instances.

    Implements registration pattern for strategy classes.
    Strategies are registered by name and can be instantiated
    with custom parameters.

    Attributes:
        config: V4 configuration object
        _strategies: Registered strategy classes
    """

    def __init__(self, config: Config):
        """
        Initialize strategy factory.

        Args:
            config: V4 configuration object

        Example:
            >>> factory = StrategyFactory(config)
            >>> strategy = factory.create('wheel_strategy')
        """
        self.config = config
        self.logger = get_logger(__name__)
        self._strategies: Dict[str, Type[AbstractStrategy]] = {}

        # Register built-in strategies
        self._register_builtin_strategies()

        self.logger.info(
            f"StrategyFactory initialized with {len(self._strategies)} strategies"
        )

    def register(
        self,
        name: str,
        strategy_class: Type[AbstractStrategy]
    ) -> None:
        """
        Register a strategy class.

        Args:
            name: Strategy name (e.g., 'wheel_strategy')
            strategy_class: Strategy class (must inherit from AbstractStrategy)

        Raises:
            StrategyError: If strategy_class doesn't inherit from AbstractStrategy

        Example:
            >>> factory.register('my_strategy', MyStrategy)
        """
        if not issubclass(strategy_class, AbstractStrategy):
            raise StrategyError(
                f"{strategy_class.__name__} must inherit from AbstractStrategy"
            )

        self._strategies[name] = strategy_class
        self.logger.info(f"Registered strategy: {name}")

    def create(
        self,
        strategy_name: str,
        **kwargs
    ) -> AbstractStrategy:
        """
        Create a strategy instance.

        Args:
            strategy_name: Name of registered strategy
            **kwargs: Strategy-specific parameters

        Returns:
            Strategy instance

        Raises:
            StrategyError: If strategy not registered or instantiation fails

        Example:
            >>> strategy = factory.create(
            ...     'wheel_strategy',
            ...     target_delta=-0.30,
            ...     min_premium=0.50
            ... )
        """
        if strategy_name not in self._strategies:
            available = ', '.join(self.list_strategies())
            raise StrategyError(
                f"Strategy '{strategy_name}' not registered. "
                f"Available: {available}"
            )

        strategy_class = self._strategies[strategy_name]

        try:
            # Merge config with kwargs
            # Config takes precedence, then kwargs
            strategy = strategy_class(self.config, **kwargs)

            self.logger.info(
                f"Created strategy: {strategy_name} "
                f"(v{strategy.version})"
            )

            return strategy

        except Exception as e:
            self.logger.error(f"Failed to create {strategy_name}: {e}")
            raise StrategyError(
                f"Strategy instantiation failed: {e}"
            )

    def list_strategies(self) -> List[str]:
        """
        List registered strategy names.

        Returns:
            List of strategy names

        Example:
            >>> strategies = factory.list_strategies()
            >>> print(strategies)
            ['wheel_strategy', 'binary_prediction_strategy', 'cluster_strategy']
        """
        return sorted(self._strategies.keys())

    def get_strategy_info(self, strategy_name: str) -> Dict[str, Any]:
        """
        Get information about a registered strategy.

        Args:
            strategy_name: Name of registered strategy

        Returns:
            Dictionary with strategy information

        Raises:
            StrategyError: If strategy not registered

        Example:
            >>> info = factory.get_strategy_info('wheel_strategy')
            >>> print(info['description'])
            Classic wheel strategy selling cash-secured puts
        """
        if strategy_name not in self._strategies:
            raise StrategyError(f"Strategy '{strategy_name}' not registered")

        # Create temporary instance to get info
        strategy = self.create(strategy_name)
        return strategy.get_info()

    def _register_builtin_strategies(self) -> None:
        """Register built-in strategy classes."""
        try:
            from v4.strategies.wheel_strategy import WheelStrategy
            self.register('wheel_strategy', WheelStrategy)
            self.register('wheel', WheelStrategy)  # Alias
        except ImportError as e:
            self.logger.warning(f"Could not import WheelStrategy: {e}")

        try:
            from v4.strategies.binary_prediction_strategy import BinaryPredictionStrategy
            self.register('binary_prediction_strategy', BinaryPredictionStrategy)
            self.register('binary_prediction', BinaryPredictionStrategy)  # Alias
            self.register('binary', BinaryPredictionStrategy)  # Short alias
        except ImportError as e:
            self.logger.warning(f"Could not import BinaryPredictionStrategy: {e}")

        try:
            from v4.strategies.cluster_strategy import ClusterStrategy
            self.register('cluster_strategy', ClusterStrategy)
            self.register('cluster', ClusterStrategy)  # Alias
        except ImportError as e:
            self.logger.warning(f"Could not import ClusterStrategy: {e}")

        try:
            from v4.strategies.iron_condor_strategy import IronCondorStrategy
            self.register('iron_condor_strategy', IronCondorStrategy)
            self.register('iron_condor', IronCondorStrategy)  # Alias
        except ImportError as e:
            self.logger.warning(f"Could not import IronCondorStrategy: {e}")

        try:
            from v4.strategies.call_spread_strategy import CallSpreadStrategy
            self.register('call_spread_strategy', CallSpreadStrategy)
            self.register('call_spread', CallSpreadStrategy)  # Alias
        except ImportError as e:
            self.logger.warning(f"Could not import CallSpreadStrategy: {e}")

        try:
            from v4.strategies.put_spread_strategy import PutSpreadStrategy
            self.register('put_spread_strategy', PutSpreadStrategy)
            self.register('put_spread', PutSpreadStrategy)  # Alias
        except ImportError as e:
            self.logger.warning(f"Could not import PutSpreadStrategy: {e}")


# Global factory instance (lazy initialization)
_global_factory: Optional[StrategyFactory] = None


def get_factory(config: Config = None) -> StrategyFactory:
    """
    Get global strategy factory instance.

    Args:
        config: V4 configuration object (required on first call)

    Returns:
        StrategyFactory instance

    Example:
        >>> factory = get_factory(config)
        >>> strategy = factory.create('wheel_strategy')
    """
    global _global_factory

    if _global_factory is None:
        if config is None:
            raise StrategyError("Config required for first factory initialization")
        _global_factory = StrategyFactory(config)

    return _global_factory


def create_strategy(
    strategy_name: str,
    config: Config,
    **kwargs
) -> AbstractStrategy:
    """
    Convenience function to create a strategy.

    Args:
        strategy_name: Name of strategy to create
        config: V4 configuration object
        **kwargs: Strategy-specific parameters

    Returns:
        Strategy instance

    Raises:
        StrategyError: If strategy creation fails

    Example:
        >>> strategy = create_strategy(
        ...     'wheel_strategy',
        ...     config,
        ...     target_delta=-0.30
        ... )
    """
    factory = get_factory(config)
    return factory.create(strategy_name, **kwargs)


def list_available_strategies() -> List[str]:
    """
    List all available strategy names.

    Returns:
        List of strategy names

    Example:
        >>> strategies = list_available_strategies()
        >>> for s in strategies:
        ...     print(s)
        wheel_strategy
        binary_prediction_strategy
        cluster_strategy
    """
    # Import and create dummy config for listing
    from v4.config.loader import load_config
    try:
        config = load_config()
        factory = get_factory(config)
        return factory.list_strategies()
    except:
        # If config loading fails, return empty list
        return []


def get_strategy_descriptions() -> Dict[str, str]:
    """
    Get descriptions of all available strategies.

    Returns:
        Dictionary mapping strategy names to descriptions

    Example:
        >>> descriptions = get_strategy_descriptions()
        >>> for name, desc in descriptions.items():
        ...     print(f"{name}: {desc}")
    """
    descriptions = {
        'wheel_strategy': 'Classic wheel strategy selling cash-secured puts',
        'wheel': 'Alias for wheel_strategy',
        'binary_prediction_strategy': 'XGBoost binary classifier with probability zones',
        'binary_prediction': 'Alias for binary_prediction_strategy',
        'binary': 'Short alias for binary_prediction_strategy',
        'cluster_strategy': 'HDBSCAN clustering-based regime detection',
        'cluster': 'Alias for cluster_strategy',
        'iron_condor_strategy': 'Iron Condor strategy for neutral market conditions',
        'iron_condor': 'Alias for iron_condor_strategy'
    }

    return descriptions


def validate_strategy_name(strategy_name: str) -> bool:
    """
    Validate that a strategy name is registered.

    Args:
        strategy_name: Name to validate

    Returns:
        True if strategy is registered

    Example:
        >>> if validate_strategy_name('wheel_strategy'):
        ...     strategy = create_strategy('wheel_strategy', config)
    """
    try:
        available = list_available_strategies()
        return strategy_name in available
    except:
        return False


class StrategyParameters:
    """
    Strategy parameter validator and builder.

    Helps construct strategy parameters with validation.

    Usage:
        >>> params = StrategyParameters()
        >>> params.add('target_delta', -0.30, required=True, type=float)
        >>> params.add('min_premium', 0.50, required=True, type=float)
        >>> validated = params.validate()
    """

    def __init__(self):
        """Initialize parameter builder."""
        self.parameters: Dict[str, Any] = {}
        self.validations: Dict[str, Dict[str, Any]] = {}

    def add(
        self,
        name: str,
        value: Any,
        required: bool = False,
        param_type: Type = None,
        choices: List[Any] = None,
        min_value: float = None,
        max_value: float = None
    ) -> 'StrategyParameters':
        """
        Add a parameter.

        Args:
            name: Parameter name
            value: Parameter value
            required: Whether parameter is required
            param_type: Expected type
            choices: List of valid choices
            min_value: Minimum value (for numeric)
            max_value: Maximum value (for numeric)

        Returns:
            Self for chaining
        """
        self.parameters[name] = value
        self.validations[name] = {
            'required': required,
            'type': param_type,
            'choices': choices,
            'min_value': min_value,
            'max_value': max_value
        }

        return self

    def validate(self) -> Dict[str, Any]:
        """
        Validate all parameters.

        Returns:
            Validated parameters dictionary

        Raises:
            StrategyError: If validation fails
        """
        errors = []

        for name, validation in self.validations.items():
            value = self.parameters.get(name)

            # Check required
            if validation['required'] and value is None:
                errors.append(f"Parameter '{name}' is required")
                continue

            # Skip further validation if not provided and not required
            if value is None:
                continue

            # Check type
            if validation['type'] and not isinstance(value, validation['type']):
                errors.append(
                    f"Parameter '{name}' must be {validation['type'].__name__}, "
                    f"got {type(value).__name__}"
                )
                continue

            # Check choices
            if validation['choices'] and value not in validation['choices']:
                errors.append(
                    f"Parameter '{name}' must be one of {validation['choices']}, "
                    f"got {value}"
                )

            # Check min/max for numeric types
            if isinstance(value, (int, float)):
                if validation['min_value'] is not None and value < validation['min_value']:
                    errors.append(
                        f"Parameter '{name}' must be >= {validation['min_value']}, "
                        f"got {value}"
                    )
                if validation['max_value'] is not None and value > validation['max_value']:
                    errors.append(
                        f"Parameter '{name}' must be <= {validation['max_value']}, "
                        f"got {value}"
                    )

        if errors:
            raise StrategyError(
                f"Parameter validation failed:\n" + "\n".join(errors)
            )

        return self.parameters.copy()
