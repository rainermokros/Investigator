"""WhatIf order validator for pre-execution margin/cost validation.

Uses IB's whatIfOrder API to validate margin requirements, commission,
max profit, and max loss before order submission.

Pattern reference: RESEARCH.md "Pattern 2: IB Combo Order for Atomic Execution"
"""

from typing import Dict, Optional
import warnings


class MarginExceededException(Exception):
    """Raised when whatIf validation shows margin exceeds limit."""
    pass


class WhatIfValidator:
    """
    Pre-execution validator using IB's whatIfOrder API.

    Validates margin requirements, commission, profit, and loss BEFORE
    submitting order to prevent rejected orders and margin deficiencies.

    CRITICAL: whatIfOrder consumes API capacity - cache results for
    similar strategies if needed.

    Example:
        >>> validator = WhatIfValidator()
        >>> result = validator.validate_order(
        ...     ib=ib_connection,
        ...     combo=combo_contract,
        ...     order=order_obj,
        ...     max_margin_allowed=10000.0
        ... )
        >>> if result['passed']:
        ...     # Safe to submit order
        ...     trade = ib.placeOrder(combo, order)
    """

    def __init__(self):
        """Initialize whatIf validator."""
        self._cache = {}  # Cache for validation results

    def validate_order(
        self,
        ib,
        combo,
        order,
        max_margin_allowed: float
    ) -> Dict:
        """
        Validate order using IB's whatIfOrder API.

        Args:
            ib: IB connection (ib_async IB object)
            combo: BAG contract (combo order)
            order: Order object
            max_margin_allowed: Maximum margin allowed (raises exception if exceeded)

        Returns:
            Dict with validation results:
                - init_margin_change (float): Margin requirement
                - commission (float): Estimated commission
                - max_profit (float): Maximum profit
                - max_loss (float): Maximum loss
                - passed (bool): True if margin < max_margin_allowed

        Raises:
            MarginExceededException: If initMarginChange > max_margin_allowed
        """
        # Check cache first
        cache_key = self._get_cache_key(combo, order)
        if cache_key in self._cache:
            return self._cache[cache_key]

        try:
            # Call IB's whatIf API
            wif = ib.whatIf(combo, order)

            # Extract validation results
            result = {
                'init_margin_change': getattr(wif, 'initMarginChange', 0.0),
                'commission': getattr(wif, 'commission', 0.0),
                'max_profit': getattr(wif, 'maxProfit', 0.0),
                'max_loss': getattr(wif, 'maxLoss', 0.0),
                'equity_with_loan': getattr(wif, 'equityWithLoan', 0.0),
                'maint_margin_change': getattr(wif, 'maintMarginChange', 0.0),
            }

            # Validate margin requirement
            margin_required = result['init_margin_change']
            passed = margin_required < max_margin_allowed
            result['passed'] = passed

            # Raise exception if margin exceeds limit
            if not passed:
                error_msg = (
                    f"Margin validation FAILED: ${margin_required:,.2f} "
                    f"exceeds limit ${max_margin_allowed:,.2f}"
                )
                raise MarginExceededException(error_msg)

            # Cache result
            self._cache[cache_key] = result

            return result

        except MarginExceededException:
            # Re-raise margin exceptions
            raise
        except Exception as e:
            # Handle IB API errors
            error_msg = f"whatIf validation failed: {str(e)}"
            warnings.warn(error_msg)
            raise RuntimeError(error_msg) from e

    def validate_order_safe(
        self,
        ib,
        combo,
        order,
        max_margin_allowed: float
    ) -> Dict:
        """
        Validate order without raising exception on margin exceeded.

        Same as validate_order() but returns passed=False instead of raising
        MarginExceededException.

        Args:
            ib: IB connection
            combo: BAG contract
            order: Order object
            max_margin_allowed: Maximum margin allowed

        Returns:
            Dict with validation results (including 'passed' bool)
        """
        try:
            return self.validate_order(ib, combo, order, max_margin_allowed)
        except MarginExceededException as e:
            # Return result with passed=False
            return {
                'init_margin_change': 0.0,
                'commission': 0.0,
                'max_profit': 0.0,
                'max_loss': 0.0,
                'passed': False,
                'error': str(e)
            }

    def _get_cache_key(self, combo, order) -> str:
        """
        Generate cache key for whatIf result.

        Caches based on contract symbol and order parameters to avoid
        redundant whatIf calls.

        Args:
            combo: BAG contract
            order: Order object

        Returns:
            Cache key string
        """
        # Extract combo legs for key
        leg_keys = []
        if hasattr(combo, 'comboLegs') and combo.comboLegs:
            for leg in combo.comboLegs:
                leg_key = f"{leg.conId}:{leg.action}:{leg.ratio}"
                leg_keys.append(leg_key)

        legs_str = ','.join(leg_keys)

        # Extract order parameters
        order_key = f"{order.action}:{order.totalQuantity}:{order.orderType}"
        if hasattr(order, 'lmtPrice'):
            order_key += f":{order.lmtPrice}"

        return f"{combo.symbol}:{legs_str}:{order_key}"

    def clear_cache(self) -> None:
        """Clear cached validation results."""
        self._cache.clear()

    def get_validation_summary(self, result: Dict) -> str:
        """
        Get human-readable validation summary.

        Args:
            result: Validation result dict from validate_order()

        Returns:
            Formatted summary string
        """
        if not result['passed']:
            return "Validation FAILED"

        summary = [
            "whatIf Validation Results:",
            f"  Margin Required: ${result['init_margin_change']:,.2f}",
            f"  Commission: ${result['commission']:,.2f}",
            f"  Max Profit: ${result['max_profit']:,.2f}",
            f"  Max Loss: ${result['max_loss']:,.2f}",
            f"  Status: {'✓ PASSED' if result['passed'] else '✗ FAILED'}"
        ]

        return '\n'.join(summary)
