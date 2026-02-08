"""
Intraday Momentum Detection Module

Uses 15-minute candles to detect short-term momentum and regime shifts.
Calculates z-score over last 3-5 candles (45-75 minutes) for real-time sentiment.

**Z-Score Interpretation:**
- Z > +2: Strong bullish momentum (price 2+ SD above mean)
- Z > +1: Moderate bullish momentum
- Z between -1 and +1: Neutral/sideways
- Z < -1: Moderate bearish momentum
- Z < -2: Strong bearish momentum (price 2+ SD below mean)

**Use Cases:**
1. **Entry Timing**: Avoid entries during extreme momentum (Z > 2 or Z < -2)
2. **Regime Confirmation**: Confirm daily regime with intraday momentum
3. **Reversal Detection**: Extreme z-scores often precede reversals

Usage:
    from v6.strategy_builder.decision_engine.intraday_momentum import IntradayMomentumDetector

    detector = IntradayMomentumDetector(num_candles=5)
    momentum = await detector.detect_momentum(symbol="SPY")

    if momentum.z_score > 2.0:
        print("Strong bullish momentum - avoid entries")
    elif momentum.z_score < -2.0:
        print("Strong bearish momentum - avoid entries")
    else:
        print("Normal momentum - OK to trade")
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional

import numpy as np
import polars as pl
from loguru import logger


class MomentumSignal(str, Enum):
    """Intraday momentum signal classification."""

    STRONG_BULLISH = "strong_bullish"   # Z > +2
    BULLISH = "bullish"                 # Z between +1 and +2
    NEUTRAL = "neutral"                 # Z between -1 and +1
    BEARISH = "bearish"                 # Z between -2 and -1
    STRONG_BEARISH = "strong_bearish"   # Z < -2


@dataclass
class IntradayMomentum:
    """
    Intraday momentum analysis from 15-minute candles.

    Attributes:
        symbol: Underlying symbol
        current_price: Current price
        z_score: Z-score over last N candles
        momentum_signal: Classified momentum signal
        returns: Array of returns over last N candles
        mean_return: Mean return over period
        std_return: Standard deviation of returns
        trend: Price trend direction (up/down/flat)
        timestamp: When momentum was calculated
    """

    symbol: str
    current_price: float
    z_score: float
    momentum_signal: MomentumSignal
    returns: list[float]
    mean_return: float
    std_return: float
    trend: str  # "up", "down", "flat"
    timestamp: datetime

    def __str__(self) -> str:
        """String representation."""
        return (
            f"{self.symbol}: {self.momentum_signal.value.upper()} "
            f"(Z={self.z_score:.2f}, trend={self.trend})"
        )

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "symbol": self.symbol,
            "current_price": self.current_price,
            "z_score": self.z_score,
            "momentum_signal": self.momentum_signal.value,
            "returns": self.returns,
            "mean_return": self.mean_return,
            "std_return": self.std_return,
            "trend": self.trend,
            "timestamp": self.timestamp.isoformat(),
        }


class IntradayMomentumDetector:
    """
    Detect intraday momentum from 15-minute candles using z-score analysis.

    **Method:**
    1. Fetch last N 15-minute candles (default: 5 candles = 75 minutes)
    2. Calculate returns for each candle: (close - prev_close) / prev_close
    3. Compute z-score: (current_return - mean_returns) / std_returns
    4. Classify momentum signal based on z-score thresholds

    **Configuration:**
        num_candles: Number of candles to analyze (3-5 recommended)
        z_threshold: Z-score threshold for strong signals (default: 2.0)

    **Integration with MarketRegime:**
        - Use to confirm daily regime direction
        - Detect regime shifts earlier than daily data
        - Filter entries during extreme momentum
    """

    def __init__(
        self,
        num_candles: int = 5,
        z_threshold: float = 2.0,
    ):
        """
        Initialize intraday momentum detector.

        Args:
            num_candles: Number of 15-min candles to analyze (default: 5)
                - 3 candles = 45 minutes (more sensitive)
                - 5 candles = 75 minutes (more stable, recommended)
                - 10 candles = 150 minutes (slower response)
            z_threshold: Z-score threshold for strong signals
        """
        self.num_candles = num_candles
        self.z_threshold = z_threshold

    async def detect_momentum(
        self,
        symbol: str,
        current_price: float,
        historical_candles: Optional[pl.DataFrame] = None,
    ) -> IntradayMomentum:
        """
        Detect intraday momentum from 15-minute candles.

        Args:
            symbol: Underlying symbol (e.g., "SPY")
            current_price: Current underlying price
            historical_candles: DataFrame with columns:
                - timestamp: DateTime
                - close: Close price
                (Optional: other OHLC fields not used)

        Returns:
            IntradayMomentum with z-score and momentum signal
        """
        logger.debug(f"Detecting intraday momentum for {symbol}")

        if historical_candles is None or len(historical_candles) < self.num_candles:
            logger.warning(
                f"Insufficient candle data for {symbol}: "
                f"need {self.num_candles}, got {len(historical_candles) if historical_candles is not None else 0}"
            )
            # Return neutral momentum with zero z-score
            return self._create_neutral_momentum(symbol, current_price)

        # Extract last N candles
        candles = historical_candles.tail(self.num_candles).sort("timestamp")

        # Calculate returns: (close - prev_close) / prev_close
        returns = []
        closes = candles["close"].to_list()

        for i in range(1, len(closes)):
            ret = (closes[i] - closes[i-1]) / closes[i-1]
            returns.append(ret)

        if len(returns) < 2:
            logger.warning(f"Insufficient returns for {symbol}")
            return self._create_neutral_momentum(symbol, current_price)

        # Calculate statistics
        returns_array = np.array(returns)
        mean_return = float(np.mean(returns_array))
        std_return = float(np.std(returns_array))

        # Current return (last candle)
        current_return = returns[-1] if returns else 0.0

        # Calculate z-score
        if std_return > 0:
            z_score = (current_return - mean_return) / std_return
        else:
            # No volatility, z-score is 0
            z_score = 0.0

        # Classify momentum signal
        momentum_signal = self._classify_momentum(z_score)

        # Detect trend
        trend = self._detect_trend(closes)

        momentum = IntradayMomentum(
            symbol=symbol,
            current_price=current_price,
            z_score=z_score,
            momentum_signal=momentum_signal,
            returns=[float(r) for r in returns],
            mean_return=mean_return,
            std_return=std_return,
            trend=trend,
            timestamp=datetime.now(),
        )

        logger.info(
            f"{symbol} intraday momentum: {momentum_signal.value}, "
            f"Z={z_score:.2f}, trend={trend}"
        )

        return momentum

    def _classify_momentum(self, z_score: float) -> MomentumSignal:
        """Classify momentum signal based on z-score."""
        if z_score > self.z_threshold:
            return MomentumSignal.STRONG_BULLISH
        elif z_score > 1.0:
            return MomentumSignal.BULLISH
        elif z_score > -1.0:
            return MomentumSignal.NEUTRAL
        elif z_score > -self.z_threshold:
            return MomentumSignal.BEARISH
        else:
            return MomentumSignal.STRONG_BEARISH

    def _detect_trend(self, closes: list[float]) -> str:
        """Detect price trend direction from close prices."""
        if len(closes) < 2:
            return "flat"

        # Simple linear regression slope
        x = np.arange(len(closes))
        y = np.array(closes)

        # Calculate slope
        slope = np.polyfit(x, y, 1)[0]

        # Normalize slope by price
        avg_price = np.mean(y)
        normalized_slope = slope / avg_price if avg_price > 0 else 0

        # Classify trend
        if normalized_slope > 0.001:  # 0.1% per candle
            return "up"
        elif normalized_slope < -0.001:
            return "down"
        else:
            return "flat"

    def _create_neutral_momentum(
        self,
        symbol: str,
        current_price: float,
    ) -> IntradayMomentum:
        """Create neutral momentum when insufficient data."""
        return IntradayMomentum(
            symbol=symbol,
            current_price=current_price,
            z_score=0.0,
            momentum_signal=MomentumSignal.NEUTRAL,
            returns=[],
            mean_return=0.0,
            std_return=0.0,
            trend="flat",
            timestamp=datetime.now(),
        )


async def integrate_momentum_with_regime(
    symbol: str,
    current_iv_rank: float,
    current_vix: float,
    underlying_price: float,
    historical_candles: Optional[pl.DataFrame] = None,
    historical_daily: Optional[pl.DataFrame] = None,
) -> dict:
    """
    Combine daily regime detection with intraday momentum.

    This function provides a complete picture:
    - Daily regime (from MarketRegimeDetector): Long-term trend
    - Intraday momentum (from IntradayMomentumDetector): Short-term sentiment

    **Usage Example:**
        result = await integrate_momentum_with_regime(
            symbol="SPY",
            current_iv_rank=45.0,
            current_vix=18.5,
            underlying_price=500.0,
            historical_candles=candles_15min,  # 15-min candles
            historical_daily=daily_data,      # Daily OHLC
        )

        if result["momentum"]["momentum_signal"] in ["strong_bullish", "strong_bearish"]:
            print("Skip entry - extreme momentum")
        else:
            print(f"Entry OK - {result['regime']['outlook']} regime")

    Args:
        symbol: Underlying symbol
        current_iv_rank: Current IV rank (0-100)
        current_vix: Current VIX value
        underlying_price: Current underlying price
        historical_candles: 15-min candles DataFrame
        historical_daily: Daily OHLC DataFrame

    Returns:
        Dict with:
            - regime: MarketRegime from daily data
            - momentum: IntradayMomentum from 15-min candles
            - recommendation: Combined entry recommendation
    """
    from v6.strategy_builder.decision_engine.market_regime import MarketRegimeDetector

    # Detect daily regime
    regime_detector = MarketRegimeDetector()
    regime = await regime_detector.detect_regime(
        symbol=symbol,
        current_iv_rank=current_iv_rank,
        current_vix=current_vix,
        underlying_price=underlying_price,
        historical_data=historical_daily,
    )

    # Detect intraday momentum
    momentum_detector = IntradayMomentumDetector(num_candles=5)
    momentum = await momentum_detector.detect_momentum(
        symbol=symbol,
        current_price=underlying_price,
        historical_candles=historical_candles,
    )

    # Generate combined recommendation
    recommendation = _generate_recommendation(regime, momentum)

    return {
        "regime": regime.to_dict(),
        "momentum": momentum.to_dict(),
        "recommendation": recommendation,
    }


def _generate_recommendation(regime, momentum) -> dict:
    """
    Generate combined entry recommendation from regime and momentum.

    **Rules:**
    1. SKIP entry if momentum is extreme (strong_bullish/strong_bearish)
    2. CONFIRM entry if regime and momentum align
    3. CAUTION if regime and momentum conflict
    """
    momentum_signal = momentum.momentum_signal.value

    # Extreme momentum - skip entries
    if momentum_signal in ["strong_bullish", "strong_bearish"]:
        return {
            "action": "SKIP",
            "reason": f"Extreme {momentum_signal} momentum (Z={momentum.z_score:.2f})",
            "confidence": 0.9,
        }

    # Regime and momentum alignment
    regime_outlook = regime.outlook.value
    if regime_outlook == "bullish" and momentum_signal == "bullish":
        return {
            "action": "ENTER",
            "reason": "Bullish regime confirmed by intraday momentum",
            "confidence": 0.85,
        }
    elif regime_outlook == "bearish" and momentum_signal == "bearish":
        return {
            "action": "ENTER",
            "reason": "Bearish regime confirmed by intraday momentum",
            "confidence": 0.85,
        }
    elif regime_outlook == "neutral" and momentum_signal == "neutral":
        return {
            "action": "ENTER",
            "reason": "Neutral regime with stable momentum",
            "confidence": 0.75,
        }

    # Conflicting signals
    return {
        "action": "CAUTION",
        "reason": f"Regime ({regime_outlook}) conflicts with momentum ({momentum_signal})",
        "confidence": 0.5,
    }
