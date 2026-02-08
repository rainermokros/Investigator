"""
Strategy Builder Factory

Maps StrategyType to the appropriate builder instance.

This allows EntryWorkflow to dynamically select the right builder
based on the strategy type being executed.
"""

from typing import Dict, Optional, Set, Type

from loguru import logger

from v6.strategy_builder.builders import (
    StrategyBuilder,
    IronCondorBuilder,
    VerticalSpreadBuilder,
)
from v6.strategy_builder.models import StrategyType


class StrategyBuilderFactory:
    """
    Factory that returns the appropriate builder for a given StrategyType.

    This allows dynamic builder selection based on strategy type,
    rather than hardcoding a single builder in EntryWorkflow.

    **Safety Features:**
    - Hard ban on unlimited-risk strategies for SPY/QQQ/IWM
    - Validates strategy type before returning builder
    """

    # Registry of strategy type to builder class
    _builders: Dict[StrategyType, Type[StrategyBuilder]] = {
        StrategyType.IRON_CONDOR: IronCondorBuilder,
        StrategyType.VERTICAL_SPREAD: VerticalSpreadBuilder,
        # Add more builders here as needed
        # StrategyType.CUSTOM: CustomStrategyBuilder,
    }

    # Hard-banned unlimited-risk strategies for ETF trading
    # These strategies have uncapped downside and are prohibited
    UNLIMITED_RISK_STRATEGIES: Set[StrategyType] = {
        StrategyType.SHORT_CALL,   # Naked short calls - uncapped upside risk
        StrategyType.SHORT_PUT,    # Naked short puts - substantial downside risk
        # Note: SHORT_STRADDLE and SHORT_STRANGLE would be here if added to StrategyType
    }

    # Symbols that enforce the unlimited-risk ban
    PROTECTED_SYMBOLS: Set[str] = {"SPY", "QQQ", "IWM"}

    @classmethod
    def get_builder(
        cls,
        strategy_type: StrategyType,
        symbol: Optional[str] = None
    ) -> Optional[StrategyBuilder]:
        """
        Get the appropriate builder instance for a strategy type.

        Args:
            strategy_type: The type of strategy to build
            symbol: Optional symbol for safety checks (e.g., "SPY")

        Returns:
            StrategyBuilder: Builder instance for this strategy type
            None: If strategy is banned for this symbol

        Raises:
            ValueError: If strategy_type is not supported
        """
        # Safety check: Block unlimited-risk strategies for protected symbols
        if symbol and symbol in cls.PROTECTED_SYMBOLS:
            if strategy_type in cls.UNLIMITED_RISK_STRATEGIES:
                logger.warning(
                    f"[SAFETY] Blocked unlimited-risk strategy {strategy_type.value} "
                    f"for protected symbol {symbol}. "
                    f"Naked short options are prohibited for ETF trading."
                )
                return None

        builder_class = cls._builders.get(strategy_type)

        if builder_class is None:
            raise ValueError(
                f"No builder registered for strategy type: {strategy_type}. "
                f"Supported types: {list(cls._builders.keys())}"
            )

        return builder_class()

    @classmethod
    def is_strategy_allowed(
        cls,
        strategy_type: StrategyType,
        symbol: str
    ) -> bool:
        """
        Check if a strategy type is allowed for a given symbol.

        Args:
            strategy_type: The strategy type to check
            symbol: The symbol to check against

        Returns:
            True if strategy is allowed, False if banned
        """
        if symbol in cls.PROTECTED_SYMBOLS:
            return strategy_type not in cls.UNLIMITED_RISK_STRATEGIES
        return True

    @classmethod
    def register_builder(
        cls,
        strategy_type: StrategyType,
        builder_class: Type[StrategyBuilder]
    ) -> None:
        """
        Register a new builder for a strategy type.

        Args:
            strategy_type: The strategy type this builder handles
            builder_class: The builder class to register
        """
        cls._builders[strategy_type] = builder_class

    @classmethod
    def supported_types(cls) -> list[StrategyType]:
        """Return list of supported strategy types."""
        return list(cls._builders.keys())

    @classmethod
    def get_banned_strategies(cls, symbol: str) -> list[StrategyType]:
        """
        Get list of banned strategy types for a symbol.

        Args:
            symbol: The symbol to check

        Returns:
            List of banned strategy types for this symbol
        """
        if symbol in cls.PROTECTED_SYMBOLS:
            return list(cls.UNLIMITED_RISK_STRATEGIES)
        return []
