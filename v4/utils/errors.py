"""
V4 Custom Exceptions

Hierarchy of custom exceptions for the trading bot.
Provides clear error types for better error handling and logging.

Usage:
    from v4.utils.errors import (
        TradingBotError,
        ConfigurationError,
        ValidationError,
        DataError,
        IBConnectionError,
        TradeExecutionError
    )

    try:
        execute_trade(...)
    except ValidationError as e:
        logger.error(f"Invalid trade parameters: {e}")
    except TradeExecutionError as e:
        logger.error(f"Failed to execute trade: {e}")
"""

from typing import List


# ============================================================================
# Base Exception
# ============================================================================

class TradingBotError(Exception):
    """
    Base exception for all trading bot errors.

    All custom exceptions inherit from this class,
    allowing broad catching of trading bot errors.

    Example:
        >>> try:
        ...     risky_operation()
        ... except TradingBotError as e:
        ...     logger.error(f"Trading bot error: {e}")
    """

    def __init__(self, message: str, details: dict = None):
        """
        Initialize trading bot error.

        Args:
            message: Error message
            details: Optional dictionary with additional error details
        """
        self.message = message
        self.details = details or {}
        super().__init__(self.message)

    def __str__(self) -> str:
        """String representation of error."""
        if self.details:
            details_str = ", ".join(f"{k}={v}" for k, v in self.details.items())
            return f"{self.message} ({details_str})"
        return self.message


# ============================================================================
# Configuration Errors
# ============================================================================

class ConfigurationError(TradingBotError):
    """
    Raised when configuration is invalid or missing.

    Example:
        >>> raise ConfigurationError("Missing IB connection settings")
    """

    pass


class ConfigValidationError(TradingBotError):
    """
    Raised when configuration validation fails.

    Example:
        >>> raise ConfigValidationError(
        ...     "Invalid risk limits",
        ...     details={"max_delta": 100, "recommended_max": 50}
        ... )
    """

    pass


class MissingConfigError(ConfigurationError):
    """
    Raised when required configuration is missing.

    Example:
        >>> raise MissingConfigError("config.yaml", "IB connection settings")
    """

    def __init__(self, config_file: str, missing_section: str = None):
        message = f"Configuration file not found: {config_file}"
        if missing_section:
            message += f" (missing: {missing_section})"
        super().__init__(message)


# ============================================================================
# Validation Errors
# ============================================================================

class ValidationError(TradingBotError):
    """
    Raised when input validation fails.

    Example:
        >>> raise ValidationError("Invalid strike price", {"strike": -1})
    """

    pass


class ParameterValidationError(ValidationError):
    """
    Raised when function parameter validation fails.

    Example:
        >>> raise ParameterValidationError(
        ...     "dte", -5, "DTE cannot be negative"
        ... )
    """

    def __init__(self, parameter_name: str, value, reason: str = None):
        details = {"parameter": parameter_name, "value": value}
        message = f"Invalid parameter '{parameter_name}': {value}"
        if reason:
            message += f" - {reason}"
        super().__init__(message, details)


class TradeValidationError(ValidationError):
    """
    Raised when trade parameters fail validation.

    Example:
        >>> raise TradeValidationError(
        ...     "Strike price 450 exceeds maximum 400",
        ...     details={"strike": 450, "max_strike": 400}
        ... )
    """

    pass


class GreeksValidationError(ValidationError):
    """
    Raised when Greeks values are invalid.

    Example:
        >>> raise GreeksValidationError("Delta out of range [-1, 1]", {"delta": 1.5})
    """

    pass


# ============================================================================
# Data Errors
# ============================================================================

class DataError(TradingBotError):
    """
    Raised when data retrieval or processing fails.

    Example:
        >>> raise DataError("Failed to fetch market data")
    """

    pass


class DatabaseError(DataError):
    """
    Raised when database operation fails.

    Example:
        >>> raise DatabaseError("Failed to connect to database")
    """

    pass


class MarketDataError(DataError):
    """
    Raised when market data is missing or invalid.

    Example:
        >>> raise MarketDataError("No option data available for SPY")
    """

    pass


class StaleDataError(DataError):
    """
    Raised when data is too old to be useful.

    Example:
        >>> raise StaleDataError(
        ...     "Market data is 2 hours old",
        ...     details={"data_age_hours": 2, "max_age_hours": 0.5}
        ... )
    """

    pass


class MissingDataError(DataError):
    """
    Raised when required data is missing.

    Example:
        >>> raise MissingDataError("strike", "No strike price provided")
    """

    def __init__(self, field_name: str, message: str = None):
        self.field_name = field_name
        details = {"field": field_name}
        msg = message or f"Missing required field: {field_name}"
        super().__init__(msg, details)


# ============================================================================
# Model Errors
# ============================================================================

class ModelError(TradingBotError):
    """
    Raised when model operation fails.

    Example:
        >>> raise ModelError("Failed to load model")
    """

    pass


class ModelLoadError(ModelError):
    """
    Raised when model file cannot be loaded.

    Example:
        >>> raise ModelLoadError("spy_model.pkl", "File not found")
    """

    def __init__(self, model_path: str, reason: str = None):
        details = {"model_path": model_path}
        message = f"Failed to load model: {model_path}"
        if reason:
            message += f" - {reason}"
        super().__init__(message, details)


class ModelPredictionError(ModelError):
    """
    Raised when model prediction fails.

    Example:
        >>> raise ModelPredictionError(
        ...     "Invalid feature dimensions",
        ...     details={"expected": 50, "received": 45}
        ... )
    """

    pass


class FeatureValidationError(ModelError):
    """
    Raised when feature validation fails.

    Example:
        >>> raise FeatureValidationError(
        ...     "Missing required features",
        ...     details={"missing": ["RSI", "MACD"]}
        ... )
    """

    pass


# ============================================================================
# Interactive Brokers Errors
# ============================================================================

class IBError(TradingBotError):
    """
    Base class for Interactive Brokers related errors.

    Example:
        >>> raise IBError("IB operation failed")
    """

    pass


class IBConnectionError(IBError):
    """
    Raised when IB connection fails.

    Example:
        >>> raise IBConnectionError(
        ...     "Failed to connect to IB Gateway",
        ...     details={"host": "127.0.0.1", "port": 4002}
        ... )
    """

    pass


class IBAuthenticationError(IBConnectionError):
    """
    Raised when IB authentication fails.

    Example:
        >>> raise IBAuthenticationError("Invalid API credentials")
    """

    pass


class IBTimeoutError(IBError):
    """
    Raised when IB operation times out.

    Example:
        >>> raise IBTimeoutError(
        ...     "Order submission timed out",
        ...     details={"timeout_seconds": 30}
        ... )
    """

    pass


class IBOrderError(IBError):
    """
    Raised when IB order operation fails.

    Example:
        >>> raise IBOrderError("Order rejected by IB", {"order_id": 12345})
    """

    pass


class IBMarketDataError(IBError):
    """
    Raised when IB market data request fails.

    Example:
        >>> raise IBMarketDataError("No market data available for contract")
    """

    pass


# ============================================================================
# Trading Errors
# ============================================================================

class TradingError(TradingBotError):
    """
    Base class for trading execution errors.

    Example:
        >>> raise TradingError("Trading operation failed")
    """

    pass


class TradeExecutionError(TradingError):
    """
    Raised when trade execution fails.

    Example:
        >>> raise TradeExecutionError(
        ...     "Order not filled",
        ...     details={"symbol": "SPY", "action": "SELL_PUT"}
        ... )
    """

    pass


class OrderRejectedError(TradeExecutionError):
    """
    Raised when order is rejected by broker.

    Example:
        >>> raise OrderRejectedError(
        ...     "Insufficient buying power",
        ...     details={"required": 10000, "available": 5000}
        ... )
    """

    pass


class PositionLimitError(TradingError):
    """
    Raised when position would exceed limits.

    Example:
        >>> raise PositionLimitError(
        ...     "Maximum positions reached",
        ...     details={"current": 3, "max": 3}
        ... )
    """

    pass


class RiskLimitError(TradingError):
    """
    Raised when trade would exceed risk limits.

    Example:
        >>> raise RiskLimitError(
        ...     "Portfolio delta exceeds limit",
        ...     details={"current_delta": 20, "max_delta": 15}
        ... )
    """

    pass


class TransactionalError(TradeExecutionError):
    """
    Raised when multi-leg transactional execution fails.

    Used when atomic multi-leg execution encounters issues like:
    - Partial fills (multiple legs filled when should be 0 or 1)
    - OCA group failures
    - Rollback failures
    - Timeout waiting for atomic execution

    Attributes:
        oca_group: OCA group ID
        partial_fills: Number of legs that filled
        failed_legs: List of leg indices that failed

    Example:
        >>> raise TransactionalError(
        ...     "Non-atomic execution detected",
        ...     details={"oca_group": "OCA_123", "partial_fills": 2}
        ... )
    """

    def __init__(
        self,
        message: str,
        oca_group: str = None,
        partial_fills: int = 0,
        failed_legs: List[int] = None,
        details: dict = None
    ):
        """
        Initialize transactional error.

        Args:
            message: Error message
            oca_group: OCA group ID
            partial_fills: Number of legs that filled
            failed_legs: List of failed leg indices
            details: Additional error details
        """
        self.oca_group = oca_group
        self.partial_fills = partial_fills
        self.failed_legs = failed_legs or []

        transaction_details = {
            "oca_group": oca_group,
            "partial_fills": partial_fills,
            "failed_legs": self.failed_legs
        }

        if details:
            transaction_details.update(details)

        super().__init__(message, details=transaction_details)


class InsufficientCapitalError(TradingError):
    """
    Raised when insufficient capital for trade.

    Example:
        >>> raise InsufficientCapitalError(
        ...     "Not enough capital for trade",
        ...     details={"required": 2000, "available": 1500}
        ... )
    """

    pass


# ============================================================================
# Strategy Errors
# ============================================================================

class StrategyError(TradingBotError):
    """
    Raised when strategy logic fails.

    Example:
        >>> raise StrategyError("Strategy signal generation failed")
    """

    pass


class NoSignalError(StrategyError):
    """
    Raised when strategy generates no trading signal.

    Example:
        >>> raise NoSignalError(
        ...     "Probability in no-trade zone",
        ...     details={"probability": 0.55, "zone": "SIDEWAYS"}
        ... )
    """

    pass


class AssignmentRiskError(StrategyError):
    """
    Raised when assignment risk is too high.

    Example:
        >>> raise AssignmentRiskError(
        ...     "High assignment risk",
        ...     details={"dte": 2, "min_dte": 5}
        ... )
    """

    pass


# ============================================================================
# Backtesting Errors
# ============================================================================

class BacktestError(TradingBotError):
    """
    Raised when backtesting operation fails.

    Example:
        >>> raise BacktestError("Insufficient historical data")
    """

    pass


class InsufficientHistoryError(BacktestError):
    """
    Raised when not enough historical data for backtest.

    Example:
        >>> raise InsufficientHistoryError(
        ...     "Need at least 252 trading days",
        ...     details={"available_days": 100, "required_days": 252}
        ... )
    """

    pass


# ============================================================================
# Risk Management Errors
# ============================================================================

class RiskManagementError(TradingBotError):
    """
    Raised when risk management check fails.

    Example:
        >>> raise RiskManagementError("Position size too large")
    """

    pass


class CorrelationError(RiskManagementError):
    """
    Raised when correlation check fails.

    Example:
        >>> raise CorrelationError(
        ...     "High correlation with existing position",
        ...     details={"existing": "SPY", "new": "QQQ", "correlation": 0.95}
        ... )
    """

    pass


class GreeksExposureError(RiskManagementError):
    """
    Raised when Greeks exposure exceeds limits.

    Example:
        >>> raise GreeksExposureError(
        ...     "Portfolio delta too high",
        ...     details={"current": 25, "limit": 15}
        ... )
    """

    pass


# ============================================================================
# Utility Functions
# ============================================================================

def format_error(error: Exception) -> str:
    """
    Format exception with details for logging.

    Args:
        error: Exception to format

    Returns:
        Formatted error string

    Example:
        >>> try:
        ...     risky_operation()
        ... except TradingBotError as e:
        ...     logger.error(format_error(e))
    """
    if isinstance(error, TradingBotError):
        if error.details:
            details_str = " | " + ", ".join(f"{k}={v}" for k, v in error.details.items())
            return f"{error.__class__.__name__}: {error.message}{details_str}"
        return f"{error.__class__.__name__}: {error.message}"
    else:
        return f"{error.__class__.__name__}: {str(error)}"


def get_error_details(error: Exception) -> dict:
    """
    Extract error details for logging/monitoring.

    Args:
        error: Exception to extract details from

    Returns:
        Dictionary with error type, message, and details

    Example:
        >>> try:
        ...     risky_operation()
        ... except TradingBotError as e:
        ...     details = get_error_details(e)
        ...     send_alert(details)
    """
    if isinstance(error, TradingBotError):
        return {
            'error_type': error.__class__.__name__,
            'message': error.message,
            'details': error.details
        }
    else:
        return {
            'error_type': error.__class__.__name__,
            'message': str(error),
            'details': {}
        }
