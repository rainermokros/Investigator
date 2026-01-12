"""
V4 Risk Management

Pre-trade risk checks to prevent dangerous trades.

This module only performs risk validation - no trading logic.

Usage:
    from v4.execution.risk_manager import RiskManager
    from v4.execution.ib_connection import IBConnection

    ib_conn = IBConnection(config)
    risk_mgr = RiskManager(ib_conn, config)
    is_safe, errors = risk_mgr.validate_trade(symbol, action, quantity)
"""

import logging
from typing import Dict, List, Tuple, Optional, Any
from datetime import datetime

from v4.utils.logging_setup import get_logger
from v4.utils.errors import RiskLimitError, PositionLimitError, InsufficientCapitalError
from v4.utils.validators import (
    validate_strike,
    validate_dte,
    validate_probability,
    validate_probability_threshold,
    validate_position_size,
    validate_portfolio_count,
)
from v4.config import Config


class RiskManager:
    """
    Pre-trade risk validation.

    Checks trade parameters against risk limits before execution.

    Attributes:
        ib_conn: IBConnection instance
        config: V4 configuration object
    """

    def __init__(self, ib_conn, config: Config):
        """
        Initialize risk manager.

        Args:
            ib_conn: IBConnection instance
            config: V4 configuration object

        Example:
            >>> ib_conn = IBConnection(config)
            >>> risk_mgr = RiskManager(ib_conn, config)
        """
        self.ib_conn = ib_conn
        self.config = config
        self.logger = get_logger(__name__)

        self.logger.info("RiskManager initialized")

    async def validate_trade(
        self,
        symbol: str,
        action: str,
        strike: float,
        dte: int,
        premium: float,
        quantity: int = 1,
        probability: Optional[float] = None,
        **kwargs
    ) -> Tuple[bool, List[str]]:
        """
        Validate trade against all risk limits.

        Args:
            symbol: Underlying symbol
            action: Trade action (SELL_PUT, BUY_CALL, etc.)
            strike: Strike price
            dte: Days to expiration
            premium: Premium per share
            quantity: Number of contracts
            probability: Model probability (if applicable)
            **kwargs: Additional parameters

        Returns:
            (is_valid, list_of_error_messages) tuple

        Example:
            >>> is_safe, errors = await risk_mgr.validate_trade(
            ...     'SPY', 'SELL_PUT', 450, 45, 1.50, 1, 0.75
            ... )
            >>> if not is_safe:
            ...     print(errors)
        """
        errors = []

        # 1. Validate basic parameters
        param_errors = self._validate_parameters(
            symbol, action, strike, dte, premium, quantity
        )
        errors.extend(param_errors)

        # 2. Check position limits
        position_errors = await self._check_position_limits(
            symbol, action, quantity
        )
        errors.extend(position_errors)

        # 3. Check capital requirements
        capital_errors = await self._check_capital(
            premium, quantity, action
        )
        errors.extend(capital_errors)

        # 4. Check probability threshold (if provided)
        if probability is not None:
            prob_errors = self._check_probability_threshold(probability)
            errors.extend(prob_errors)

        # 5. Check portfolio Greeks limits
        greeks_errors = await self._check_portfolio_greeks_limits()
        errors.extend(greeks_errors)

        is_valid = len(errors) == 0

        if is_valid:
            self.logger.info(f"✓ Trade validation passed: {symbol} {action}")
        else:
            self.logger.warning(f"✗ Trade validation failed: {errors}")

        return is_valid, errors

    def _validate_parameters(
        self,
        symbol: str,
        action: str,
        strike: float,
        dte: int,
        premium: float,
        quantity: int
    ) -> List[str]:
        """
        Validate basic trade parameters.

        Returns:
            List of error messages (empty if all valid)
        """
        errors = []

        # Validate strike
        is_valid, error = validate_strike(strike)
        if not is_valid:
            errors.append(f"Invalid strike: {error}")

        # Validate DTE
        is_valid, error = validate_dte(
            dte,
            min_dte=self.config.strategy.dte_min,
            max_dte=self.config.strategy.dte_max
        )
        if not is_valid:
            errors.append(f"Invalid DTE: {error}")

        # Validate premium
        if premium <= 0:
            errors.append(f"Premium must be positive: {premium}")

        # Validate quantity
        is_valid, error = validate_position_size(quantity)
        if not is_valid:
            errors.append(f"Invalid quantity: {error}")

        return errors

    async def _check_position_limits(
        self,
        symbol: str,
        action: str,
        quantity: int
    ) -> List[str]:
        """
        Check if trade would exceed position limits.

        Returns:
            List of error messages (empty if within limits)
        """
        errors = []

        # Check total position count
        max_positions = self.config.trading.max_positions
        current_positions = 0  # Would query from portfolio tracker

        if current_positions >= max_positions:
            errors.append(
                PositionLimitError(
                    f"Maximum positions reached ({max_positions})",
                    details={'current': current_positions, 'max': max_positions}
                ).message
            )

        # Check single-symbol concentration
        # (In production, would query from portfolio tracker)

        return errors

    async def _check_capital(
        self,
        premium: float,
        quantity: int,
        action: str
    ) -> List[str]:
        """
        Check if sufficient capital for trade.

        Returns:
            List of error messages (empty if sufficient capital)
        """
        errors = []

        capital_required = premium * quantity * 100  # Standard multiplier
        available_capital = self._get_available_capital()

        if capital_required > available_capital:
            errors.append(
                InsufficientCapitalError(
                    f"Insufficient capital for trade",
                    details={
                        'required': capital_required,
                        'available': available_capital
                    }
                ).message
            )

        return errors

    def _check_probability_threshold(self, probability: float) -> List[str]:
        """
        Check if probability meets threshold.

        Returns:
            List of error messages (empty if threshold met)
        """
        errors = []

        min_prob = self.config.strategy.min_probability_threshold

        is_valid, error = validate_probability_threshold(
            probability,
            min_prob,
            operator='gte'
        )

        if not is_valid:
            errors.append(f"Probability too low: {error}")

        return errors

    async def _check_portfolio_greeks_limits(self) -> List[str]:
        """
        Check if trade would exceed portfolio Greeks limits.

        Returns:
            List of error messages (empty if within limits)
        """
        errors = []

        # In production, would query current portfolio Greeks
        # and check against limits from config.risk

        # Example checks:
        # if total_delta + new_delta > config.risk.max_total_delta:
        #     errors.append("Portfolio delta would exceed limit")

        return errors

    def _get_available_capital(self) -> float:
        """
        Get available capital for new trades.

        Returns:
            Available capital in dollars

        Example:
            >>> capital = risk_mgr._get_available_capital()
            >>> print(f"Available: ${capital:.2f}")
        """
        # In production, would query from portfolio tracker
        # For now, return from config
        capital_per_trade = self.config.trading.capital_per_trade
        max_positions = self.config.trading.max_positions

        # Simple calculation (would be more sophisticated in production)
        return capital_per_trade * max_positions

    async def validate_position_size(
        self,
        account_value: float,
        risk_amount: float,
        stop_loss_distance: float
    ) -> Tuple[bool, int, str]:
        """
        Calculate and validate position size based on risk.

        Args:
            account_value: Total account value
            risk_amount: Amount willing to risk (e.g., 1% of account)
            stop_loss_distance: Distance to stop loss per share

        Returns:
            (is_valid, suggested_quantity, message) tuple

        Example:
            >>> valid, qty, msg = await risk_mgr.validate_position_size(
            ...     100000, 1000, 2.00
            ... )
            >>> print(f"Trade {qty} shares")
        """
        # Calculate position size
        shares = int(risk_amount / stop_loss_distance) if stop_loss_distance > 0 else 0

        if shares <= 0:
            return False, 0, "Risk parameters would result in zero or negative position size"

        # Check if position size is reasonable
        if shares > 10000:  # Arbitrary sanity check
            return False, 0, f"Calculated position size ({shares}) is too large"

        return True, shares, f"Recommended position size: {shares} shares"

    async def check_max_loss(
        self,
        entry_price: float,
        stop_price: float,
        quantity: int,
        action: str
    ) -> Tuple[bool, float]:
        """
        Check maximum potential loss for trade.

        Args:
            entry_price: Entry price
            stop_price: Stop loss price
            quantity: Number of contracts
            action: Trade action

        Returns:
            (is_acceptable, max_loss) tuple

        Example:
            >>> ok, loss = await risk_mgr.check_max_loss(1.50, 2.70, 1, 'SELL_PUT')
            >>> print(f"Max loss: ${loss:.2f}")
        """
        if action.startswith('SELL'):
            # For short options, max loss is spread width - credit
            max_loss = abs(stop_price - entry_price) * quantity * 100
        else:
            # For long options, max loss is premium paid
            max_loss = entry_price * quantity * 100

        # Check against max loss limit (could be in config)
        max_loss_limit = self.config.trading.capital_per_trade * 0.5  # Example: 50% of capital

        is_acceptable = max_loss <= max_loss_limit

        if not is_acceptable:
            self.logger.warning(
                f"Max loss ${max_loss:.2f} exceeds limit ${max_loss_limit:.2f}"
            )

        return is_acceptable, max_loss

    async def validate_correlation(
        self,
        new_symbol: str,
        existing_positions: List[str]
    ) -> Tuple[bool, List[str]]:
        """
        Check correlation with existing positions.

        Args:
            new_symbol: Symbol to trade
            existing_positions: List of current position symbols

        Returns:
            (is_valid, warnings) tuple

        Example:
            >>> valid, warnings = await risk_mgr.validate_correlation('QQQ', ['SPY'])
        """
        warnings = []

        # In production, would calculate actual correlations
        # For now, just check for duplicate symbols
        if new_symbol in existing_positions:
            warnings.append(f"Already have position in {new_symbol} - correlated exposure")

        # Check if adding would exceed correlated position limit
        max_correlated = self.config.risk.max_correlated_positions
        correlated_count = sum(1 for s in existing_positions if s == new_symbol)

        if correlated_count >= max_correlated:
            warnings.append(f"Maximum correlated positions in {new_symbol} reached")

        is_valid = len(warnings) == 0

        return is_valid, warnings

    async def validate_assignment_risk(
        self,
        dte: int,
        action: str,
        strike: float,
        underlying_price: float
    ) -> Tuple[bool, str]:
        """
        Check assignment risk for option position.

        Args:
            dte: Days to expiration
            action: Trade action
            strike: Strike price
            underlying_price: Current underlying price

        Returns:
            (is_safe, message) tuple

        Example:
            >>> safe, msg = await risk_mgr.validate_assignment_risk(
            ...     5, 'SELL_PUT', 450, 448
            ... )
        """
        # Check DTE threshold
        if dte <= self.config.strategy.dte_exit:
            return False, f"DTE ({dte}) too close to expiration, high assignment risk"

        # Check if ITM for puts (short puts are assigned if ITM)
        if action == 'SELL_PUT' and underlying_price < strike:
            days_to_expiry = dte
            if days_to_expiry < 10:  # Close to expiration and ITM
                return False, (
                    f"Short put is ITM with {dte} DTE - high assignment risk. "
                    f"Consider exiting position."
                )

        return True, "Assignment risk acceptable"

    def get_risk_summary(self) -> Dict[str, Any]:
        """
        Get summary of current risk limits.

        Returns:
            Dictionary with risk limit information

        Example:
            >>> summary = risk_mgr.get_risk_summary()
            >>> print(summary['max_positions'])
            3
        """
        return {
            'max_positions': self.config.trading.max_positions,
            'max_daily_trades': self.config.trading.max_daily_trades,
            'capital_per_trade': self.config.trading.capital_per_trade,
            'max_total_delta': self.config.risk.max_total_delta,
            'max_total_theta': self.config.risk.max_total_theta,
            'max_total_vega': self.config.risk.max_total_vega,
            'max_correlated_positions': self.config.risk.max_correlated_positions,
            'correlation_threshold': self.config.risk.correlation_threshold,
        }
