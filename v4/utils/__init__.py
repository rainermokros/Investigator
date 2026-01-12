"""
V4 Utils Package

Pure utility functions for the trading bot.
All utilities are deterministic with no side effects where possible.

Modules:
- logging_setup: Structured logging configuration
- validators: Input validation functions
- calculations: Mathematical and Greeks calculations
- formatters: Data formatting and display helpers
- errors: Custom exception hierarchy

Usage:
    from v4.utils import (
        # Logging
        setup_logging, get_logger,
        # Validators
        validate_strike, validate_dte, validate_probability,
        # Calculations
        calculate_black_scholes_greeks, calculate_pnl,
        # Formatters
        format_price, format_pnl, format_position,
        # Errors
        TradingBotError, ValidationError, DataError
    )
"""

# =============================================================================
# Logging Setup
# =============================================================================
from v4.utils.logging_setup import (
    setup_logging,
    get_logger,
    set_log_level,
    LoggingContext,
    log_trade,
    log_error_with_context,
)

__all__ = [
    # Logging
    "setup_logging",
    "get_logger",
    "set_log_level",
    "LoggingContext",
    "log_trade",
    "log_error_with_context",
]

# =============================================================================
# Validators
# =============================================================================
from v4.utils.validators import (
    # Strike validation
    validate_strike,
    validate_strike_range,
    # DTE validation
    validate_dte,
    validate_dte_for_strategy,
    # Probability validation
    validate_probability,
    validate_probability_threshold,
    # Price validation
    validate_price,
    validate_premium,
    validate_underlying_price,
    # Greeks validation
    validate_delta,
    validate_greek,
    # Contract validation
    validate_symbol,
    validate_option_type,
    validate_expiration_date,
    # Portfolio validation
    validate_position_size,
    validate_portfolio_count,
    # Data validation
    validate_dataframe_not_empty,
    validate_required_columns,
    # Model validation
    validate_prediction,
    # Parameter validation helpers
    validate_config_parameters,
    validate_required_fields,
)

__all__ += [
    # Strike
    "validate_strike",
    "validate_strike_range",
    # DTE
    "validate_dte",
    "validate_dte_for_strategy",
    # Probability
    "validate_probability",
    "validate_probability_threshold",
    # Price
    "validate_price",
    "validate_premium",
    "validate_underlying_price",
    # Greeks
    "validate_delta",
    "validate_greek",
    # Contract
    "validate_symbol",
    "validate_option_type",
    "validate_expiration_date",
    # Portfolio
    "validate_position_size",
    "validate_portfolio_count",
    # Data
    "validate_dataframe_not_empty",
    "validate_required_columns",
    # Model
    "validate_prediction",
    # Config
    "validate_config_parameters",
    "validate_required_fields",
]

# =============================================================================
# Calculations
# =============================================================================
from v4.utils.calculations import (
    # Black-Scholes Greeks
    calculate_black_scholes_greeks,
    calculate_delta_neutral_hedge_ratio,
    calculate_portfolio_delta,
    # P&L Calculations
    calculate_pnl,
    calculate_pnl_percent,
    calculate_max_profit,
    calculate_max_loss,
    calculate_breakeven,
    # Performance Calculations
    calculate_win_rate,
    calculate_profit_factor,
    calculate_average_pnl,
    calculate_sharpe_ratio,
    calculate_max_drawdown,
    # Time Calculations
    calculate_dte,
    calculate_trading_days,
    # Position Sizing
    calculate_position_size,
    calculate_option_contracts,
    # Utility Calculations
    calculate_percentage_change,
    calculate_standard_deviation,
    calculate_correlation,
    annualize_volatility,
)

__all__ += [
    # Greeks
    "calculate_black_scholes_greeks",
    "calculate_delta_neutral_hedge_ratio",
    "calculate_portfolio_delta",
    # P&L
    "calculate_pnl",
    "calculate_pnl_percent",
    "calculate_max_profit",
    "calculate_max_loss",
    "calculate_breakeven",
    # Performance
    "calculate_win_rate",
    "calculate_profit_factor",
    "calculate_average_pnl",
    "calculate_sharpe_ratio",
    "calculate_max_drawdown",
    # Time
    "calculate_dte",
    "calculate_trading_days",
    # Sizing
    "calculate_position_size",
    "calculate_option_contracts",
    # Utilities
    "calculate_percentage_change",
    "calculate_standard_deviation",
    "calculate_correlation",
    "annualize_volatility",
]

# =============================================================================
# Formatters
# =============================================================================
from v4.utils.formatters import (
    # Price Formatters
    format_price,
    format_price_change,
    # P&L Formatters
    format_pnl,
    format_pnl_with_percent,
    # Greeks Formatters
    format_greeks,
    format_delta,
    format_portfolio_greeks,
    # Position Formatters
    format_position,
    format_position_with_pnl,
    # Prediction Formatters
    format_probability,
    format_probability_zone,
    format_prediction,
    # Trade Formatters
    format_trade_summary,
    format_trade_record,
    # Date/Time Formatters
    format_date,
    format_datetime,
    format_duration,
    # Table/List Formatters
    format_table,
    format_list,
    # Status Formatters
    format_status,
    format_alert,
    # Performance Formatters
    format_performance_summary,
)

__all__ += [
    # Price
    "format_price",
    "format_price_change",
    # P&L
    "format_pnl",
    "format_pnl_with_percent",
    # Greeks
    "format_greeks",
    "format_delta",
    "format_portfolio_greeks",
    # Position
    "format_position",
    "format_position_with_pnl",
    # Prediction
    "format_probability",
    "format_probability_zone",
    "format_prediction",
    # Trade
    "format_trade_summary",
    "format_trade_record",
    # Date/Time
    "format_date",
    "format_datetime",
    "format_duration",
    # Table/List
    "format_table",
    "format_list",
    # Status
    "format_status",
    "format_alert",
    # Performance
    "format_performance_summary",
]

# =============================================================================
# Errors
# =============================================================================
from v4.utils.errors import (
    # Base Exception
    TradingBotError,
    # Configuration Errors
    ConfigurationError,
    ConfigValidationError,
    MissingConfigError,
    # Validation Errors
    ValidationError,
    ParameterValidationError,
    TradeValidationError,
    GreeksValidationError,
    # Data Errors
    DataError,
    DatabaseError,
    MarketDataError,
    StaleDataError,
    MissingDataError,
    # Model Errors
    ModelError,
    ModelLoadError,
    ModelPredictionError,
    FeatureValidationError,
    # IB Errors
    IBError,
    IBConnectionError,
    IBAuthenticationError,
    IBTimeoutError,
    IBOrderError,
    IBMarketDataError,
    # Trading Errors
    TradingError,
    TradeExecutionError,
    OrderRejectedError,
    PositionLimitError,
    RiskLimitError,
    InsufficientCapitalError,
    # Strategy Errors
    StrategyError,
    NoSignalError,
    AssignmentRiskError,
    # Backtesting Errors
    BacktestError,
    InsufficientHistoryError,
    # Risk Management Errors
    RiskManagementError,
    CorrelationError,
    GreeksExposureError,
    # Utility Functions
    format_error,
    get_error_details,
)

__all__ += [
    # Base
    "TradingBotError",
    # Configuration
    "ConfigurationError",
    "ConfigValidationError",
    "MissingConfigError",
    # Validation
    "ValidationError",
    "ParameterValidationError",
    "TradeValidationError",
    "GreeksValidationError",
    # Data
    "DataError",
    "DatabaseError",
    "MarketDataError",
    "StaleDataError",
    "MissingDataError",
    # Model
    "ModelError",
    "ModelLoadError",
    "ModelPredictionError",
    "FeatureValidationError",
    # IB
    "IBError",
    "IBConnectionError",
    "IBAuthenticationError",
    "IBTimeoutError",
    "IBOrderError",
    "IBMarketDataError",
    # Trading
    "TradingError",
    "TradeExecutionError",
    "OrderRejectedError",
    "PositionLimitError",
    "RiskLimitError",
    "InsufficientCapitalError",
    # Strategy
    "StrategyError",
    "NoSignalError",
    "AssignmentRiskError",
    # Backtesting
    "BacktestError",
    "InsufficientHistoryError",
    # Risk
    "RiskManagementError",
    "CorrelationError",
    "GreeksExposureError",
    # Utilities
    "format_error",
    "get_error_details",
]
