"""
Regime-Aware Position Sizing

Adjusts position quantities based on market regime to reduce risk
during volatile conditions.

Usage:
    from v6.risk_manager.trading_workflows.regime_sizing import RegimeAwarePositionSizer
    from v6.strategy_builder.decision_engine.enhanced_market_regime import EnhancedMarketRegimeDetector

    sizer = RegimeAwarePositionSizer(
        regime_detector=EnhancedMarketRegimeDetector(),
        config_path="config/regime_sizing.yaml"
    )

    base_quantity = 2
    adjusted = await sizer.adjust_position_size(
        symbol="SPY",
        base_quantity=base_quantity
    )
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import yaml
from loguru import logger

from v6.strategy_builder.decision_engine.enhanced_market_regime import (
    EnhancedMarketRegimeDetector,
    EnhancedMarketRegime,
)
from v6.strategy_builder.decision_engine.market_regime import MarketOutlook


logger = logger.bind(component="RegimeAwarePositionSizer")


@dataclass
class RegimeSizeConfig:
    """Configuration for regime-based size multipliers."""
    multipliers: dict[str, float]

    # Default multipliers if config missing
    DEFAULT_MULTIPLIERS = {
        "low_volatility": 1.0,
        "normal": 1.0,
        "high_volatility": 0.5,
        "crash": 0.25,
        "bullish_trend": 1.0,
        "bearish_trend": 0.75,
        "transition": 0.75,
    }

    @classmethod
    def load(cls, config_path: Optional[Path] = None) -> "RegimeSizeConfig":
        """Load configuration from YAML file."""
        if config_path is None:
            config_path = Path("config/regime_sizing.yaml")

        if not config_path.exists():
            logger.warning(f"Config not found: {config_path}, using defaults")
            return cls(multipliers=cls.DEFAULT_MULTIPLIERS.copy())

        try:
            with open(config_path) as f:
                data = yaml.safe_load(f)

            multipliers = data.get("regime_size_multipliers", {})
            # Merge with defaults to ensure all regimes have values
            merged = cls.DEFAULT_MULTIPLIERS.copy()
            merged.update(multipliers)

            logger.info(f"Loaded regime sizing config from {config_path}")
            return cls(multipliers=merged)

        except Exception as e:
            logger.error(f"Failed to load config: {e}, using defaults")
            return cls(multipliers=cls.DEFAULT_MULTIPLIERS.copy())

    def get_multiplier(self, regime: EnhancedMarketRegime) -> float:
        """Get size multiplier for a given regime."""
        # Try derived regime first
        derived_key = regime.derived_regime.lower().replace(" ", "_")
        if derived_key in self.multipliers:
            return self.multipliers[derived_key]

        # Fall back to outlook-based mapping
        outlook = regime.outlook
        iv_level = regime.iv_level

        # High IV + bearish = crash
        if iv_level.value in ("extreme", "high") and outlook == MarketOutlook.BEARISH:
            return self.multipliers.get("crash", 0.25)

        # High volatility
        if iv_level.value == "extreme":
            return self.multipliers.get("high_volatility", 0.5)

        # Bearish trend
        if outlook == MarketOutlook.BEARISH:
            return self.multipliers.get("bearish_trend", 0.75)

        # Bullish trend
        if outlook == MarketOutlook.BULLISH:
            return self.multipliers.get("bullish_trend", 1.0)

        # Default
        return self.multipliers.get("normal", 1.0)


class RegimeAwarePositionSizer:
    """
    Adjusts position sizes based on market regime.

    Uses EnhancedMarketRegimeDetector to determine current market
    conditions and applies size multipliers to reduce risk during
    volatile periods.

    Attributes:
        regime_detector: EnhancedMarketRegimeDetector instance
        config: RegimeSizeConfig with multipliers
    """

    def __init__(
        self,
        regime_detector: Optional[EnhancedMarketRegimeDetector] = None,
        config_path: Optional[Path] = None,
    ):
        """
        Initialize position sizer.

        Args:
            regime_detector: EnhancedMarketRegimeDetector instance
            config_path: Path to regime_sizing.yaml config
        """
        self.regime_detector = regime_detector or EnhancedMarketRegimeDetector()
        self.config = RegimeSizeConfig.load(config_path)

    async def adjust_position_size(
        self,
        symbol: str,
        base_quantity: int,
        current_iv_rank: float = 50.0,
        current_vix: float = 18.0,
        underlying_price: float = 0.0,
    ) -> int:
        """
        Adjust base quantity based on current regime.

        Args:
            symbol: Underlying symbol
            base_quantity: Original quantity before adjustment
            current_iv_rank: Current IV rank (0-100)
            current_vix: Current VIX value
            underlying_price: Current underlying price

        Returns:
            Adjusted quantity (never less than 1 if base_quantity > 0)
        """
        if base_quantity <= 0:
            return 0

        # Detect current regime
        try:
            regime = await self.regime_detector.detect_regime(
                symbol=symbol,
                current_iv_rank=current_iv_rank,
                current_vix=current_vix,
                underlying_price=underlying_price,
            )
        except Exception as e:
            logger.warning(f"Failed to detect regime for {symbol}: {e}, using full size")
            return base_quantity

        # Get multiplier
        multiplier = self.config.get_multiplier(regime)
        adjusted_quantity = max(1, int(base_quantity * multiplier))

        logger.info(
            f"Regime-aware sizing for {symbol}: "
            f"{regime.derived_regime} / {regime.outlook.value} / {regime.iv_level.value} | "
            f"base={base_quantity}, multiplier={multiplier:.2f}, adjusted={adjusted_quantity}"
        )

        return adjusted_quantity
