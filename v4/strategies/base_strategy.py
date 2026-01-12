"""
V4 Base Strategy

Abstract base class for all trading strategies.

Defines the common interface that all strategies must implement.
Strategies receive data and return signals/orders - no direct IB interaction.

Usage:
    from v4.strategies.base_strategy import AbstractStrategy, Signal, TradeSignal

    class MyStrategy(AbstractStrategy):
        def analyze(self, market_data):
            # Implementation here
            return signals
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum

from v4.utils.logging_setup import get_logger
from v4.config import Config


class SignalType(Enum):
    """Trading signal types."""
    ENTRY = "entry"
    EXIT = "exit"
    ADJUST = "adjust"
    HOLD = "hold"


class TradeAction(Enum):
    """Trade action types."""
    SELL_PUT = "SELL_PUT"
    BUY_PUT = "BUY_PUT"
    SELL_CALL = "SELL_CALL"
    BUY_CALL = "BUY_CALL"
    IRON_CONDOR = "IRON_CONDOR"
    NO_TRADE = "NO_TRADE"


@dataclass
class TradeSignal:
    """
    Trading signal container.

    Attributes:
        symbol: Underlying symbol
        action: Trade action (SELL_PUT, BUY_CALL, etc.)
        strike: Strike price
        expiration: Expiration date (YYYYMMDD)
        dte: Days to expiration
        premium: Expected premium per share
        quantity: Number of contracts
        probability: Model probability (if applicable)
        confidence: Signal confidence (0.0 to 1.0)
        zone: Prediction zone (if applicable)
        reason: Human-readable explanation
        metadata: Additional signal metadata
    """

    symbol: str
    action: TradeAction
    strike: float
    expiration: str
    dte: int
    premium: float
    quantity: int = 1
    probability: Optional[float] = None
    confidence: float = 0.5
    zone: Optional[str] = None
    reason: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'symbol': self.symbol,
            'action': self.action.value if isinstance(self.action, TradeAction) else self.action,
            'strike': self.strike,
            'expiration': self.expiration,
            'dte': self.dte,
            'premium': self.premium,
            'quantity': self.quantity,
            'probability': self.probability,
            'confidence': self.confidence,
            'zone': self.zone,
            'reason': self.reason,
            'metadata': self.metadata
        }


@dataclass
class Signal:
    """
    Generic signal container for non-trade signals.

    Attributes:
        signal_type: Signal type (ENTRY, EXIT, ADJUST, HOLD)
        symbol: Underlying symbol
        confidence: Signal confidence (0.0 to 1.0)
        reason: Human-readable explanation
        trade_signal: Optional TradeSignal if action required
        metadata: Additional signal metadata
    """

    signal_type: SignalType
    symbol: str
    confidence: float
    reason: str
    trade_signal: Optional[TradeSignal] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'signal_type': self.signal_type.value,
            'symbol': self.symbol,
            'confidence': self.confidence,
            'reason': self.reason,
            'trade_signal': self.trade_signal.to_dict() if self.trade_signal else None,
            'metadata': self.metadata
        }


class AbstractStrategy(ABC):
    """
    Abstract base class for all trading strategies.

    All strategies must inherit from this class and implement
    the required methods.

    Strategies should:
    - Be self-contained and testable
    - Use dependency injection for data and execution
    - Store parameters from config
    - Return signals, not execute trades directly

    Attributes:
        config: V4 configuration object
        name: Strategy name
        description: Strategy description
        parameters: Strategy parameters
    """

    def __init__(self, config: Config):
        """
        Initialize strategy.

        Args:
            config: V4 configuration object

        Example:
            >>> strategy = MyStrategy(config)
            >>> signals = strategy.analyze(market_data)
        """
        self.config = config
        self.logger = get_logger(__name__)

        # Strategy metadata (to be overridden by subclasses)
        self.name: str = self.__class__.__name__
        self.description: str = "Base strategy class"
        self.parameters: Dict[str, Any] = {}

        self.logger.info(f"{self.name} initialized")

    @property
    def version(self) -> str:
        """Get strategy version."""
        return "1.0.0"

    @abstractmethod
    def analyze(
        self,
        market_data: Dict[str, Any],
        positions: List[Dict[str, Any]] = None
    ) -> List[Signal]:
        """
        Analyze market data and generate signals.

        This is the main method that all strategies must implement.
        It receives market data and current positions, then returns
        a list of signals.

        Args:
            market_data: Dictionary with market data including:
                - symbol: Underlying symbol
                - price: Current price
                - features: Feature vector (for ML strategies)
                - option_chain: Option chain data
                - greeks: Option Greeks
                - timestamps: Data timestamps
            positions: List of current positions

        Returns:
            List of Signal objects

        Example:
            >>> signals = strategy.analyze({
            ...     'symbol': 'QQQ',
            ...     'price': 450.0,
            ...     'features': {...},
            ...     'option_chain': {...}
            ... })
        """
        pass

    def generate_signals(
        self,
        symbol: str,
        features: Dict[str, Any],
        current_positions: List[Dict[str, Any]] = None
    ) -> List[Signal]:
        """
        Generate trading signals from features.

        Convenience method that wraps analyze() with common parameters.

        Args:
            symbol: Underlying symbol
            features: Feature dictionary
            current_positions: Current positions

        Returns:
            List of Signal objects
        """
        market_data = {
            'symbol': symbol,
            'features': features,
            'timestamp': datetime.now().isoformat()
        }

        return self.analyze(market_data, current_positions)

    def calculate_position_size(
        self,
        account_value: float,
        risk_per_trade: float,
        entry_price: float,
        stop_loss: float = None
    ) -> int:
        """
        Calculate position size based on risk parameters.

        Default implementation uses fixed fractional risk.
        Override in subclass for custom position sizing.

        Args:
            account_value: Total account value
            risk_per_trade: Risk amount per trade (e.g., 0.01 = 1%)
            entry_price: Entry price per share
            stop_loss: Stop loss price (optional)

        Returns:
            Number of contracts/shares

        Example:
            >>> quantity = strategy.calculate_position_size(
            ...     account_value=100000,
            ...     risk_per_trade=0.01,
            ...     entry_price=1.50,
            ...     stop_loss=2.70
            ... )
            >>> print(quantity)
            1
        """
        # Fixed risk per trade
        risk_amount = account_value * risk_per_trade

        # If stop loss provided, calculate based on risk distance
        if stop_loss:
            risk_per_share = abs(stop_loss - entry_price)
            if risk_per_share > 0:
                shares = int(risk_amount / risk_per_share)
                return max(1, shares)

        # Otherwise, use capital_per_trade from config
        capital_per_trade = self.config.trading.capital_per_trade
        contracts = int(capital_per_trade / (entry_price * 100))

        return max(1, contracts)

    def validate_signal(self, signal: Signal) -> Tuple[bool, List[str]]:
        """
        Validate a trading signal.

        Checks that signal has all required fields and valid values.

        Args:
            signal: Signal to validate

        Returns:
            (is_valid, list_of_errors) tuple

        Example:
            >>> valid, errors = strategy.validate_signal(signal)
            >>> if not valid:
            ...     print(errors)
        """
        errors = []

        # Check required fields
        if not signal.symbol:
            errors.append("Signal missing symbol")

        if signal.confidence < 0 or signal.confidence > 1:
            errors.append(f"Invalid confidence: {signal.confidence}")

        # Validate trade signal if present
        if signal.trade_signal:
            trade = signal.trade_signal

            if not trade.symbol:
                errors.append("Trade signal missing symbol")

            if trade.strike <= 0:
                errors.append(f"Invalid strike: {trade.strike}")

            if trade.dte <= 0:
                errors.append(f"Invalid DTE: {trade.dte}")

            if trade.premium <= 0:
                errors.append(f"Invalid premium: {trade.premium}")

            if trade.quantity <= 0:
                errors.append(f"Invalid quantity: {trade.quantity}")

        is_valid = len(errors) == 0
        return is_valid, errors

    def filter_signals(
        self,
        signals: List[Signal],
        min_confidence: float = 0.5,
        max_signals: int = None
    ) -> List[Signal]:
        """
        Filter signals by confidence and limit count.

        Args:
            signals: List of signals to filter
            min_confidence: Minimum confidence threshold
            max_signals: Maximum number of signals to return

        Returns:
            Filtered list of signals

        Example:
            >>> filtered = strategy.filter_signals(
            ...     signals, min_confidence=0.7, max_signals=3
            ... )
        """
        # Filter by confidence
        filtered = [s for s in signals if s.confidence >= min_confidence]

        # Sort by confidence (descending)
        filtered.sort(key=lambda x: x.confidence, reverse=True)

        # Limit count
        if max_signals and len(filtered) > max_signals:
            filtered = filtered[:max_signals]

        return filtered

    def get_info(self) -> Dict[str, Any]:
        """
        Get strategy information.

        Returns:
            Dictionary with strategy metadata

        Example:
            >>> info = strategy.get_info()
            >>> print(info['name'])
            MyStrategy
        """
        return {
            'name': self.name,
            'description': self.description,
            'version': self.version,
            'parameters': self.parameters,
            'config': {
                'max_positions': self.config.trading.max_positions,
                'capital_per_trade': self.config.trading.capital_per_trade,
                'min_probability': self.config.strategy.min_probability_threshold
            }
        }

    def __repr__(self) -> str:
        """String representation."""
        return f"{self.__class__.__name__}(name={self.name}, version={self.version})"


class StrategyError(Exception):
    """Base exception for strategy errors."""
    pass


class SignalGenerationError(StrategyError):
    """Exception raised when signal generation fails."""
    pass


class InvalidSignalError(StrategyError):
    """Exception raised when signal is invalid."""
    pass


class ParameterError(StrategyError):
    """Exception raised when strategy parameters are invalid."""
    pass
