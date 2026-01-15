"""
V4 Order Validator

Pre-flight validation for option orders to prevent invalid orders
from reaching IB API. This reduces errors and provides faster feedback.

Usage:
    from v4.execution.order_validator import OrderValidator, ValidationError
    from v4.config import Config

    config = Config()
    validator = OrderValidator(config)

    errors = validator.validate_order(trade_params)
    if errors:
        for error in errors:
            print(f"{error.severity}: {error.message}")
"""

from dataclasses import dataclass
from typing import List, Optional
from datetime import datetime, timedelta
import logging

from v4.execution.types import TradeParams


@dataclass
class ValidationError:
    """
    Validation error with field and message.

    Attributes:
        field: Field name that failed validation
        message: Human-readable error message
        severity: 'ERROR' (blocks execution) or 'WARNING' (logs but proceeds)
    """
    field: str
    message: str
    severity: str  # 'ERROR', 'WARNING'

    def __str__(self) -> str:
        return f"[{self.severity}] {self.field}: {self.message}"


class OrderValidator:
    """
    Pre-flight validation for option orders.

    Validates orders before submission to IB API to:
    - Catch invalid parameters early
    - Prevent "insufficient margin" errors
    - Verify strikes/expirations exist
    - Check position limits

    Attributes:
        config: V4 configuration object
        ib_connection: Optional IB connection for real-time data
        position_limits: Position limits per symbol
    """

    def __init__(self, config, ib_connection=None):
        """
        Initialize order validator.

        Args:
            config: V4 configuration object
            ib_connection: Optional IB connection for real-time data
        """
        self.config = config
        self.ib_connection = ib_connection
        # Default position limits per symbol
        self.position_limits = {
            'SPY': 100,
            'QQQ': 100,
            'IWM': 100
        }
        self.logger = logging.getLogger(__name__)

    def validate_order(
        self,
        params: TradeParams,
        check_margin: bool = True,
        check_positions: bool = True,
        check_option_chain: bool = True
    ) -> List[ValidationError]:
        """
        Validate all order parameters.

        Args:
            params: TradeParams to validate
            check_margin: Verify margin requirements
            check_positions: Verify position limits
            check_option_chain: Verify strike/expiry exist

        Returns:
            List of ValidationError (empty if valid)
        """
        errors = []

        # 1. Basic parameter validation
        errors.extend(self._validate_basic_params(params))

        # 2. Strike and expiry validation
        if check_option_chain:
            errors.extend(self._validate_strike_expiry(params))

        # 3. Margin requirements
        if check_margin:
            errors.extend(self._validate_margin(params))

        # 4. Position limits
        if check_positions:
            errors.extend(self._validate_position_limits(params))

        return errors

    def _validate_basic_params(self, params: TradeParams) -> List[ValidationError]:
        """
        Validate basic order parameters.

        Checks:
        - Symbol is valid (SPY, QQQ, IWM)
        - Action is valid (BUY/SELL)
        - Right is valid (CALL/PUT)
        - Strike is positive
        - Quantity is positive
        - Expiration format is valid
        - DTE is within range
        - Limit price for LIMIT orders
        """
        errors = []

        # Parse action (e.g., "SELL_PUT" -> "SELL", "PUT")
        action_parts = params.action.split('_')
        if len(action_parts) >= 2:
            action = action_parts[0]
            right = action_parts[1]
        else:
            # Invalid action format
            errors.append(ValidationError(
                field='action',
                message=f"Invalid action format: {params.action}. Expected format: BUY_CALL, SELL_PUT, etc.",
                severity='ERROR'
            ))
            return errors

        # Symbol
        if not params.symbol or params.symbol not in ['SPY', 'QQQ', 'IWM']:
            errors.append(ValidationError(
                field='symbol',
                message=f"Invalid symbol: {params.symbol}. Must be SPY, QQQ, or IWM",
                severity='ERROR'
            ))

        # Action
        if action not in ['BUY', 'SELL']:
            errors.append(ValidationError(
                field='action',
                message=f"Invalid action: {action}. Must be BUY or SELL",
                severity='ERROR'
            ))

        # Right
        if right not in ['CALL', 'PUT']:
            errors.append(ValidationError(
                field='right',
                message=f"Invalid right: {right}. Must be CALL or PUT",
                severity='ERROR'
            ))

        # Strike
        if params.strike <= 0:
            errors.append(ValidationError(
                field='strike',
                message=f"Strike must be positive: {params.strike}",
                severity='ERROR'
            ))

        # Quantity
        if params.quantity <= 0:
            errors.append(ValidationError(
                field='quantity',
                message=f"Quantity must be positive: {params.quantity}",
                severity='ERROR'
            ))

        # Expiration format
        if not self._is_valid_expiry(params.expiration):
            errors.append(ValidationError(
                field='expiration',
                message=f"Invalid expiration format: {params.expiration}. Use YYYYMMDD or YYYY-MM-DD",
                severity='ERROR'
            ))
            return errors  # Can't calculate DTE without valid format

        # DTE (days to expiration)
        dte = self._calculate_dte(params.expiration)
        if dte < 0:
            errors.append(ValidationError(
                field='expiration',
                message=f"Expiration already passed: {params.expiration}",
                severity='ERROR'
            ))
        elif dte == 0:
            errors.append(ValidationError(
                field='expiration',
                message=f"Expiration is today: {params.expiration}. Options must expire >= 1 day out",
                severity='ERROR'
            ))
        elif dte < 5:
            errors.append(ValidationError(
                field='expiration',
                message=f"DTE too short: {dte} days. Minimum 5 days recommended",
                severity='WARNING'
            ))
        elif dte > 365:
            errors.append(ValidationError(
                field='expiration',
                message=f"DTE too long: {dte} days. Maximum 365 days",
                severity='WARNING'
            ))

        # Limit price
        if params.order_type == 'LIMIT':
            if params.limit_price is None or params.limit_price <= 0:
                errors.append(ValidationError(
                    field='limit_price',
                    message=f"Limit price required for LIMIT orders: {params.limit_price}",
                    severity='ERROR'
                ))

        return errors

    def _validate_strike_expiry(self, params: TradeParams) -> List[ValidationError]:
        """
        Validate strike and expiration exist in option chain.

        Args:
            params: TradeParams with symbol, strike, expiration

        Returns:
            List of ValidationError

        Note:
            For now, checks format and reasonable ranges.
            Production: Query IB for real option chain data.
        """
        errors = []

        # Get current price (mock for now)
        current_price = self._get_current_price(params.symbol)
        if current_price is None:
            errors.append(ValidationError(
                field='symbol',
                message=f"Cannot get current price for {params.symbol}",
                severity='ERROR'
            ))
            return errors

        # Check strike range (should be within 50% of current price)
        strike_ratio = params.strike / current_price
        if strike_ratio < 0.5 or strike_ratio > 1.5:
            errors.append(ValidationError(
                field='strike',
                message=f"Strike {params.strike} far from current price {current_price:.2f} (ratio: {strike_ratio:.2f})",
                severity='WARNING'
            ))

        # Check expiration is a trading day (Mon-Fri)
        expiry_date = self._parse_expiry_date(params.expiration)
        if expiry_date and expiry_date.weekday() >= 5:  # Saturday=5, Sunday=6
            errors.append(ValidationError(
                field='expiration',
                message=f"Expiration {params.expiration} is on weekend",
                severity='WARNING'
            ))

        return errors

    def _validate_margin(self, params: TradeParams) -> List[ValidationError]:
        """
        Validate margin requirements.

        Args:
            params: TradeParams to check

        Returns:
            List of ValidationError

        Note:
            For paper trading, uses simplified margin calculation.
            Production: Query IB for real margin requirements.
        """
        errors = []

        # Parse action
        action_parts = params.action.split('_')
        action = action_parts[0] if len(action_parts) >= 1 else 'BUY'

        # Simplified margin calculation
        # SELL orders require margin (~20% of notional value)
        # BUY orders require full premium
        if action == 'SELL':
            # Margin for naked options: ~20% of notional
            notional = params.strike * params.quantity * 100
            required_margin = notional * 0.20

            # Check available margin (mock for now)
            available_margin = self._get_available_margin()
            if available_margin < required_margin:
                errors.append(ValidationError(
                    field='margin',
                    message=f"Insufficient margin: required ${required_margin:.2f}, available ${available_margin:.2f}",
                    severity='ERROR'
                ))

        return errors

    def _validate_position_limits(self, params: TradeParams) -> List[ValidationError]:
        """
        Validate position limits.

        Args:
            params: TradeParams to check

        Returns:
            List of ValidationError
        """
        errors = []

        # Parse action and right
        action_parts = params.action.split('_')
        action = action_parts[0] if len(action_parts) >= 1 else 'BUY'
        right = action_parts[1] if len(action_parts) >= 2 else 'CALL'

        # Get current position for symbol/strike/expiry
        current_position = self._get_current_position(
            params.symbol,
            params.strike,
            params.expiration,
            right
        )

        # Calculate new position after order
        if action == 'BUY':
            new_position = current_position + params.quantity
        else:  # SELL
            new_position = current_position - params.quantity

        # Check against limit
        limit = self.position_limits.get(params.symbol, 100)
        if abs(new_position) > limit:
            errors.append(ValidationError(
                field='quantity',
                message=f"Position limit exceeded: current={current_position}, new={new_position}, limit={limit}",
                severity='ERROR'
            ))

        return errors

    def _is_valid_expiry(self, expiry: str) -> bool:
        """
        Check if expiration format is valid YYYYMMDD or YYYY-MM-DD.
        """
        # Try YYYY-MM-DD format
        try:
            datetime.strptime(expiry, '%Y-%m-%d')
            return True
        except ValueError:
            pass

        # Try YYYYMMDD format
        try:
            datetime.strptime(expiry, '%Y%m%d')
            return True
        except ValueError:
            return False

    def _parse_expiry_date(self, expiry: str) -> Optional[datetime]:
        """
        Parse expiration string to datetime.
        """
        # Try YYYY-MM-DD format
        try:
            return datetime.strptime(expiry, '%Y-%m-%d')
        except ValueError:
            pass

        # Try YYYYMMDD format
        try:
            return datetime.strptime(expiry, '%Y%m%d')
        except ValueError:
            return None

    def _calculate_dte(self, expiry: str) -> int:
        """
        Calculate days to expiration.
        """
        expiry_date = self._parse_expiry_date(expiry)
        if not expiry_date:
            return -1

        today = datetime.now().date()
        return (expiry_date.date() - today).days

    def _get_current_price(self, symbol: str) -> Optional[float]:
        """
        Get current price for symbol (mock for now).

        TODO: Query IB API for real-time price
        """
        mock_prices = {
            'SPY': 450.0,
            'QQQ': 380.0,
            'IWM': 190.0
        }
        return mock_prices.get(symbol)

    def _get_available_margin(self) -> float:
        """
        Get available margin (mock for now).

        TODO: Query IB account for available margin
        """
        return 100000.0  # $100K for paper trading

    def _get_current_position(
        self,
        symbol: str,
        strike: float,
        expiration: str,
        right: str
    ) -> int:
        """
        Get current position for option (mock for now).

        TODO: Query database or IB for current position
        """
        return 0
