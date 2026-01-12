"""
V4 Input Validators

Pure functions for validating trading inputs, parameters, and data.
All validators return (is_valid, error_message) tuples.

Usage:
    from v4.utils.validators import (
        validate_strike,
        validate_dte,
        validate_probability,
        validate_contract
    )

    is_valid, error = validate_strike(150.0, min_strike=100, max_strike=200)
    if not is_valid:
        print(error)
"""

from typing import Tuple, Optional, Dict, Any, List
from datetime import datetime
from v4.config.constants import StrategyParams, Symbols


# ============================================================================
# Strike Validation
# ============================================================================

def validate_strike(
    strike: float,
    min_strike: Optional[float] = None,
    max_strike: Optional[float] = None,
    underlying_price: Optional[float] = None
) -> Tuple[bool, Optional[str]]:
    """
    Validate option strike price.

    Args:
        strike: Strike price to validate
        min_strike: Minimum acceptable strike
        max_strike: Maximum acceptable strike
        underlying_price: Current underlying price (for ITM/OTM validation)

    Returns:
        (is_valid, error_message) tuple

    Example:
        >>> is_valid, error = validate_strike(150.0, min_strike=100, max_strike=200)
        >>> print(is_valid)
        True
    """
    if strike is None:
        return False, "Strike price cannot be None"

    if not isinstance(strike, (int, float)):
        return False, f"Strike must be numeric, got {type(strike).__name__}"

    if strike <= 0:
        return False, f"Strike must be positive, got {strike}"

    if min_strike is not None and strike < min_strike:
        return False, f"Strike {strike} below minimum {min_strike}"

    if max_strike is not None and strike > max_strike:
        return False, f"Strike {strike} above maximum {max_strike}"

    return True, None


def validate_strike_range(
    strikes: List[float],
    min_strike: Optional[float] = None,
    max_strike: Optional[float] = None
) -> Tuple[bool, Optional[str]]:
    """
    Validate a list of strike prices.

    Args:
        strikes: List of strike prices
        min_strike: Minimum acceptable strike
        max_strike: Maximum acceptable strike

    Returns:
        (is_valid, error_message) tuple
    """
    if not strikes:
        return False, "Strike list cannot be empty"

    if not isinstance(strikes, list):
        return False, f"Strikes must be a list, got {type(strikes).__name__}"

    for i, strike in enumerate(strikes):
        is_valid, error = validate_strike(strike, min_strike, max_strike)
        if not is_valid:
            return False, f"Strike at index {i}: {error}"

    return True, None


# ============================================================================
# DTE Validation
# ============================================================================

def validate_dte(
    dte: int,
    min_dte: Optional[int] = None,
    max_dte: Optional[int] = None
) -> Tuple[bool, Optional[str]]:
    """
    Validate days to expiration (DTE).

    Args:
        dte: Days to expiration
        min_dte: Minimum acceptable DTE
        max_dte: Maximum acceptable DTE

    Returns:
        (is_valid, error_message) tuple

    Example:
        >>> is_valid, error = validate_dte(45, min_dte=21, max_dte=60)
        >>> print(is_valid)
        True
    """
    if dte is None:
        return False, "DTE cannot be None"

    if not isinstance(dte, (int, float)):
        return False, f"DTE must be numeric, got {type(dte).__name__}"

    dte_int = int(dte)
    if dte_int < 0:
        return False, f"DTE cannot be negative, got {dte_int}"

    if min_dte is not None and dte_int < min_dte:
        return False, f"DTE {dte_int} below minimum {min_dte}"

    if max_dte is not None and dte_int > max_dte:
        return False, f"DTE {dte_int} above maximum {max_dte}"

    return True, None


def validate_dte_for_strategy(dte: int) -> Tuple[bool, Optional[str]]:
    """
    Validate DTE against strategy parameters.

    Args:
        dte: Days to expiration

    Returns:
        (is_valid, error_message) tuple
    """
    return validate_dte(
        dte,
        min_dte=StrategyParams.DTE_MIN,
        max_dte=StrategyParams.DTE_MAX
    )


# ============================================================================
# Probability Validation
# ============================================================================

def validate_probability(probability: float) -> Tuple[bool, Optional[str]]:
    """
    Validate probability value is between 0 and 1.

    Args:
        probability: Probability value (0.0 to 1.0)

    Returns:
        (is_valid, error_message) tuple

    Example:
        >>> is_valid, error = validate_probability(0.75)
        >>> print(is_valid)
        True
    """
    if probability is None:
        return False, "Probability cannot be None"

    if not isinstance(probability, (int, float)):
        return False, f"Probability must be numeric, got {type(probability).__name__}"

    if not 0.0 <= probability <= 1.0:
        return False, f"Probability must be between 0 and 1, got {probability}"

    return True, None


def validate_probability_threshold(
    probability: float,
    threshold: float,
    operator: str = 'gte'
) -> Tuple[bool, Optional[str]]:
    """
    Validate probability against threshold.

    Args:
        probability: Probability value
        threshold: Threshold value
        operator: Comparison operator ('gte', 'lte', 'gt', 'lt', 'eq')

    Returns:
        (is_valid, error_message) tuple

    Example:
        >>> is_valid, error = validate_probability_threshold(0.75, 0.70, 'gte')
        >>> print(is_valid)
        True
    """
    # First validate probability is valid
    is_valid, error = validate_probability(probability)
    if not is_valid:
        return False, error

    # Validate threshold
    is_valid, error = validate_probability(threshold)
    if not is_valid:
        return False, f"Invalid threshold: {error}"

    # Apply operator
    if operator == 'gte':
        valid = probability >= threshold
        op_desc = "greater than or equal to"
    elif operator == 'lte':
        valid = probability <= threshold
        op_desc = "less than or equal to"
    elif operator == 'gt':
        valid = probability > threshold
        op_desc = "greater than"
    elif operator == 'lt':
        valid = probability < threshold
        op_desc = "less than"
    elif operator == 'eq':
        valid = probability == threshold
        op_desc = "equal to"
    else:
        return False, f"Unknown operator: {operator}"

    if not valid:
        return False, f"Probability {probability:.2f} not {op_desc} {threshold:.2f}"

    return True, None


# ============================================================================
# Price Validation
# ============================================================================

def validate_price(
    price: float,
    min_price: float = 0.01,
    max_price: Optional[float] = None,
    name: str = "Price"
) -> Tuple[bool, Optional[str]]:
    """
    Validate price value.

    Args:
        price: Price value to validate
        min_price: Minimum acceptable price
        max_price: Maximum acceptable price
        name: Name for error message

    Returns:
        (is_valid, error_message) tuple
    """
    if price is None:
        return False, f"{name} cannot be None"

    if not isinstance(price, (int, float)):
        return False, f"{name} must be numeric, got {type(price).__name__}"

    if price < min_price:
        return False, f"{name} {price} below minimum {min_price}"

    if max_price is not None and price > max_price:
        return False, f"{name} {price} above maximum {max_price}"

    return True, None


def validate_premium(premium: float) -> Tuple[bool, Optional[str]]:
    """
    Validate option premium.

    Args:
        premium: Option premium received/paid

    Returns:
        (is_valid, error_message) tuple
    """
    return validate_price(premium, min_price=0.01, name="Premium")


def validate_underlying_price(price: float) -> Tuple[bool, Optional[str]]:
    """
    Validate underlying asset price.

    Args:
        price: Underlying price

    Returns:
        (is_valid, error_message) tuple
    """
    return validate_price(price, min_price=1.00, name="Underlying price")


# ============================================================================
# Greeks Validation
# ============================================================================

def validate_delta(
    delta: float,
    min_delta: float = -1.0,
    max_delta: float = 1.0
) -> Tuple[bool, Optional[str]]:
    """
    Validate delta value.

    Args:
        delta: Delta value
        min_delta: Minimum acceptable delta
        max_delta: Maximum acceptable delta

    Returns:
        (is_valid, error_message) tuple
    """
    if delta is None:
        return False, "Delta cannot be None"

    if not isinstance(delta, (int, float)):
        return False, f"Delta must be numeric, got {type(delta).__name__}"

    if not min_delta <= delta <= max_delta:
        return False, f"Delta {delta} not in range [{min_delta}, {max_delta}]"

    return True, None


def validate_greek(greek_name: str, value: float) -> Tuple[bool, Optional[str]]:
    """
    Validate any Greek value.

    Args:
        greek_name: Name of the Greek (delta, gamma, theta, vega)
        value: Greek value

    Returns:
        (is_valid, error_message) tuple
    """
    if value is None:
        return False, f"{greek_name.capitalize()} cannot be None"

    if not isinstance(value, (int, float)):
        return False, f"{greek_name.capitalize()} must be numeric, got {type(value).__name__}"

    # Delta is bounded [-1, 1]
    if greek_name.lower() == 'delta':
        if not -1.0 <= value <= 1.0:
            return False, f"Delta must be in [-1, 1], got {value}"

    # All other Greeks are unbounded but should be finite
    if not (-1e10 <= value <= 1e10):
        return False, f"{greek_name.capitalize()} value {value} is out of reasonable range"

    return True, None


# ============================================================================
# Contract Validation
# ============================================================================

def validate_symbol(symbol: str) -> Tuple[bool, Optional[str]]:
    """
    Validate trading symbol.

    Args:
        symbol: Symbol to validate

    Returns:
        (is_valid, error_message) tuple
    """
    if not symbol:
        return False, "Symbol cannot be empty"

    if not isinstance(symbol, str):
        return False, f"Symbol must be string, got {type(symbol).__name__}"

    symbol = symbol.strip().upper()

    if len(symbol) < 1 or len(symbol) > 5:
        return False, f"Symbol length must be 1-5 characters, got '{symbol}'"

    if not symbol.isalpha():
        return False, f"Symbol must contain only letters, got '{symbol}'"

    return True, None


def validate_option_type(option_type: str) -> Tuple[bool, Optional[str]]:
    """
    Validate option type.

    Args:
        option_type: Option type ('call' or 'put')

    Returns:
        (is_valid, error_message) tuple
    """
    valid_types = ['call', 'put', 'CALL', 'PUT', Symbols.CALL, Symbols.PUT]
    option_type_upper = option_type.upper() if isinstance(option_type, str) else ""

    if option_type_upper not in [v.upper() for v in valid_types]:
        return False, f"Invalid option type: {option_type}. Must be 'call' or 'put'"

    return True, None


def validate_expiration_date(expiry: str) -> Tuple[bool, Optional[str]]:
    """
    Validate expiration date string.

    Args:
        expiry: Expiration date string (YYYYMMDD or ISO format)

    Returns:
        (is_valid, error_message) tuple
    """
    if not expiry:
        return False, "Expiration date cannot be empty"

    if not isinstance(expiry, str):
        return False, f"Expiration must be string, got {type(expiry).__name__}"

    # Try different formats
    formats = ['%Y%m%d', '%Y-%m-%d', '%Y%m%d %H:%M:%S']
    parsed = None

    for fmt in formats:
        try:
            parsed = datetime.strptime(expiry, fmt)
            break
        except ValueError:
            continue

    if parsed is None:
        return False, f"Invalid date format: {expiry}"

    # Check if date is in the future
    if parsed < datetime.now():
        return False, f"Expiration date {expiry} is in the past"

    return True, None


# ============================================================================
# Portfolio Validation
# ============================================================================

def validate_position_size(
    quantity: int,
    max_quantity: int = 100
) -> Tuple[bool, Optional[str]]:
    """
    Validate position size.

    Args:
        quantity: Number of contracts
        max_quantity: Maximum allowed quantity

    Returns:
        (is_valid, error_message) tuple
    """
    if quantity is None:
        return False, "Quantity cannot be None"

    if not isinstance(quantity, int):
        return False, f"Quantity must be integer, got {type(quantity).__name__}"

    if quantity <= 0:
        return False, f"Quantity must be positive, got {quantity}"

    if quantity > max_quantity:
        return False, f"Quantity {quantity} exceeds maximum {max_quantity}"

    return True, None


def validate_portfolio_count(
    current_positions: int,
    max_positions: int
) -> Tuple[bool, Optional[str]]:
    """
    Validate portfolio position count.

    Args:
        current_positions: Current number of positions
        max_positions: Maximum allowed positions

    Returns:
        (is_valid, error_message) tuple
    """
    if current_positions < 0:
        return False, f"Position count cannot be negative, got {current_positions}"

    if current_positions >= max_positions:
        return False, f"Position count {current_positions} at maximum {max_positions}"

    return True, None


# ============================================================================
# Data Validation
# ============================================================================

def validate_dataframe_not_empty(df) -> Tuple[bool, Optional[str]]:
    """
    Validate pandas DataFrame is not empty.

    Args:
        df: pandas DataFrame to validate

    Returns:
        (is_valid, error_message) tuple
    """
    if df is None:
        return False, "DataFrame is None"

    if df.empty:
        return False, "DataFrame is empty"

    return True, None


def validate_required_columns(
    df,
    required_columns: List[str]
) -> Tuple[bool, Optional[str]]:
    """
    Validate DataFrame has required columns.

    Args:
        df: pandas DataFrame to validate
        required_columns: List of required column names

    Returns:
        (is_valid, error_message) tuple
    """
    is_valid, error = validate_dataframe_not_empty(df)
    if not is_valid:
        return False, error

    missing = [col for col in required_columns if col not in df.columns]

    if missing:
        return False, f"Missing required columns: {', '.join(missing)}"

    return True, None


# ============================================================================
# Model Validation
# ============================================================================

def validate_prediction(
    prediction: Any,
    num_classes: int = 2
) -> Tuple[bool, Optional[str]]:
    """
    Validate model prediction.

    Args:
        prediction: Model prediction value
        num_classes: Expected number of classes

    Returns:
        (is_valid, error_message) tuple
    """
    if prediction is None:
        return False, "Prediction cannot be None"

    if isinstance(prediction, (int, float)):
        if not 0 <= prediction < num_classes:
            return False, f"Prediction {prediction} not in valid range [0, {num_classes})"

    elif isinstance(prediction, list):
        if len(prediction) != num_classes:
            return False, f"Prediction length {len(prediction)} doesn't match classes {num_classes}"

        # Check if probabilities sum to ~1
        if abs(sum(prediction) - 1.0) > 0.01:
            return False, f"Prediction probabilities don't sum to 1: {sum(prediction)}"

    else:
        return False, f"Invalid prediction type: {type(prediction).__name__}"

    return True, None


# ============================================================================
# Parameter Validation Helpers
# ============================================================================

def validate_config_parameters(config_dict: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """
    Validate configuration parameters dictionary.

    Args:
        config_dict: Configuration dictionary

    Returns:
        (is_valid, error_message) tuple
    """
    if not isinstance(config_dict, dict):
        return False, f"Config must be dict, got {type(config_dict).__name__}"

    # Check for required top-level keys
    required_keys = ['ib', 'trading', 'risk', 'strategy']
    missing = [key for key in required_keys if key not in config_dict]

    if missing:
        return False, f"Config missing required keys: {', '.join(missing)}"

    return True, None


def validate_required_fields(
    data: Dict[str, Any],
    required_fields: List[str]
) -> Tuple[bool, Optional[str]]:
    """
    Validate dictionary has required fields.

    Args:
        data: Dictionary to validate
        required_fields: List of required field names

    Returns:
        (is_valid, error_message) tuple
    """
    if not isinstance(data, dict):
        return False, f"Data must be dict, got {type(data).__name__}"

    missing = [field for field in required_fields if field not in data or data[field] is None]

    if missing:
        return False, f"Missing required fields: {', '.join(missing)}"

    return True, None
