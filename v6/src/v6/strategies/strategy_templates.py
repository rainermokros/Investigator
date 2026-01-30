"""
Strategy Templates Library

Provides reusable strategy templates for common options strategies.
Templates reduce code duplication and ensure consistent strategy generation.

Key patterns:
- StrategyTemplate: Abstract base class defining template interface
- StrategyTemplateRegistry: Template registration and creation
- Templates: IronCondor, CallSpread, PutSpread, Wheel
- Integration: Compatible with existing Strategy and LegSpec models
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Type
from uuid import uuid4

from loguru import logger

from v6.strategies.models import (
    LegAction,
    LegSpec,
    OptionRight,
    Strategy,
    StrategyType,
)


@dataclass
class Greeks:
    """Options Greeks data model."""
    delta: float
    gamma: float
    theta: float
    vega: float

    def __add__(self, other: 'Greeks') -> 'Greeks':
        """Add two Greeks objects together."""
        return Greeks(
            delta=self.delta + other.delta,
            gamma=self.gamma + other.gamma,
            theta=self.theta + other.theta,
            vega=self.vega + other.vega
        )

    def __repr__(self) -> str:
        """Return string representation of Greeks."""
        return (
            f"Greeks(Δ={self.delta:.3f}, Γ={self.gamma:.3f}, "
            f"Θ={self.theta:.3f}, ν={self.vega:.3f})"
        )


class StrategyTemplate(ABC):
    """
    Abstract base class for strategy templates.

    Defines the interface that all strategy templates must implement.
    Templates encapsulate the logic for generating common options strategies.
    """

    @abstractmethod
    def generate_legs(
        self,
        symbol: str,
        direction: str,
        params: Dict[str, Any]
    ) -> List[LegSpec]:
        """
        Generate legs for this strategy template.

        Args:
            symbol: Underlying symbol (e.g., "SPY")
            direction: Trade direction ('bullish', 'bearish', 'neutral')
            params: Strategy-specific parameters

        Returns:
            List of LegSpec objects

        Raises:
            ValueError: If parameters are invalid
        """
        pass

    @abstractmethod
    def calculate_greeks(self, legs: List[LegSpec]) -> Greeks:
        """
        Calculate aggregate Greeks for all legs.

        Args:
            legs: List of LegSpec objects

        Returns:
            Greeks object with aggregate greeks
        """
        pass

    @abstractmethod
    def validate_params(self, params: Dict[str, Any]) -> bool:
        """
        Validate strategy parameters.

        Args:
            params: Strategy-specific parameters

        Returns:
            True if valid

        Raises:
            ValueError: If parameters are invalid
        """
        pass

    @abstractmethod
    def get_default_params(self) -> Dict[str, Any]:
        """
        Get default parameters for this strategy.

        Returns:
            Dict of default parameters
        """
        pass

    @abstractmethod
    def estimate_risk_reward(self, params: Dict[str, Any]) -> tuple[float, float]:
        """
        Estimate maximum profit and maximum loss for this strategy.

        Args:
            params: Strategy-specific parameters

        Returns:
            Tuple of (max_profit, max_loss)
        """
        pass

    def create_strategy(
        self,
        symbol: str,
        direction: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Strategy:
        """
        Create a Strategy object from this template.

        Args:
            symbol: Underlying symbol
            direction: Trade direction
            params: Strategy parameters (uses defaults if None)

        Returns:
            Strategy object

        Raises:
            ValueError: If parameters are invalid
        """
        # Use default params if none provided
        if params is None:
            params = self.get_default_params()

        # Validate params
        self.validate_params(params)

        # Generate legs
        legs = self.generate_legs(symbol, direction, params)

        # Create strategy
        strategy = Strategy(
            strategy_id=str(uuid4()),
            symbol=symbol,
            strategy_type=self.get_strategy_type(),
            legs=legs,
            entry_time=datetime.now(),
            metadata={'template': self.__class__.__name__, 'params': params}
        )

        logger.info(
            f"Created {self.__class__.__name__} strategy: "
            f"{symbol} {direction} with {len(legs)} legs"
        )

        return strategy

    @abstractmethod
    def get_strategy_type(self) -> StrategyType:
        """
        Get the StrategyType enum for this template.

        Returns:
            StrategyType enum value
        """
        pass


class StrategyTemplateRegistry:
    """
    Registry for strategy templates.

    Provides template registration, retrieval, and strategy creation.
    """

    def __init__(self):
        """Initialize registry with empty template mapping."""
        self._templates: Dict[str, Type[StrategyTemplate]] = {}

    def register_template(
        self,
        name: str,
        template_class: Type[StrategyTemplate]
    ) -> None:
        """
        Register a strategy template.

        Args:
            name: Template name (e.g., "iron_condor")
            template_class: StrategyTemplate subclass

        Raises:
            ValueError: If template already registered or not a StrategyTemplate
        """
        # Check if already registered
        if name in self._templates:
            raise ValueError(f"Template '{name}' already registered")

        # Check if it's a StrategyTemplate subclass
        if not issubclass(template_class, StrategyTemplate):
            raise ValueError(
                f"Template class must inherit from StrategyTemplate, "
                f"got {template_class}"
            )

        # Register
        self._templates[name] = template_class
        logger.info(f"✓ Registered strategy template: {name}")

    def get_template(self, name: str) -> StrategyTemplate:
        """
        Get a template instance by name.

        Args:
            name: Template name

        Returns:
            StrategyTemplate instance

        Raises:
            ValueError: If template not found
        """
        if name not in self._templates:
            available = ", ".join(self._templates.keys())
            raise ValueError(
                f"Template '{name}' not found. Available: {available}"
            )

        template_class = self._templates[name]
        return template_class()

    def list_templates(self) -> List[str]:
        """
        List all registered template names.

        Returns:
            List of template names
        """
        return list(self._templates.keys())

    def create_strategy(
        self,
        template_name: str,
        symbol: str,
        direction: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Strategy:
        """
        Create a strategy from a registered template.

        Args:
            template_name: Name of registered template
            symbol: Underlying symbol
            direction: Trade direction
            params: Strategy parameters (uses defaults if None)

        Returns:
            Strategy object

        Raises:
            ValueError: If template not found or parameters invalid
        """
        # Get template
        template = self.get_template(template_name)

        # Create strategy
        return template.create_strategy(symbol, direction, params)


# Global registry instance
_registry = StrategyTemplateRegistry()


def get_registry() -> StrategyTemplateRegistry:
    """
    Get the global strategy template registry.

    Returns:
        Global StrategyTemplateRegistry instance
    """
    return _registry


def register_template(name: str, template_class: Type[StrategyTemplate]) -> None:
    """
    Register a template in the global registry.

    Convenience function for registering templates.

    Args:
        name: Template name
        template_class: StrategyTemplate subclass
    """
    _registry.register_template(name, template_class)
