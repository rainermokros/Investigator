"""Combo order manager for BAG contract creation and execution.

Builds and executes multi-leg combo orders (all-or-nothing fills).

Pattern reference: RESEARCH.md "Pattern 2: IB Combo Order for Atomic Execution"
"""

from typing import Dict, List, Tuple, Optional
from datetime import datetime
import warnings


class ComboOrderError(Exception):
    """Raised when combo order creation or execution fails."""
    pass


class ComboOrderManager:
    """
    Manager for building and executing IB combo orders (BAG type).

    Multi-leg strategies execute as single combo orders - all legs fill
    or none fill (no partial fill risk).

    Example:
        >>> manager = ComboOrderManager()
        >>> combo, order = manager.build_combo(strategy, legs_data)
        >>> trade = manager.execute_combo(
        ...     ib=ib_connection,
        ...     combo=combo,
        ...     order=order,
        ...     max_margin=10000.0,
        ...     strategy_id=strat.strategy_id
        ... )
    """

    def __init__(self, validator=None):
        """
        Initialize combo order manager.

        Args:
            validator: WhatIfValidator instance (creates default if None)
        """
        from v5.trading.execution.what_if_validator import WhatIfValidator
        self.validator = validator or WhatIfValidator()

    def build_combo(
        self,
        strategy,
        legs_data: Dict
    ) -> Tuple:
        """
        Build BAG combo contract and order from strategy and legs.

        Args:
            strategy: Strategy object (from Plan 1, e.g., IronCondorStrategy)
            legs_data: Dict of leg details from strategy.select_strikes()
                Format: {
                    'short_call': {'strike': 495, 'delta': 16, ...},
                    'long_call': {'strike': 500, 'delta': 10, ...},
                    'short_put': {'strike': 470, 'delta': -16, ...},
                    'long_put': {'strike': 465, 'delta': -10, ...}
                }

        Returns:
            Tuple of (combo_contract, order_obj)

        Raises:
            ComboOrderError: If combo or order creation fails
        """
        try:
            # Import ib_async (may not be available in all environments)
            try:
                from ib_async import Contract, Order, ComboLeg
            except ImportError:
                raise ImportError(
                    "ib_async is required for ComboOrderManager. "
                    "Install: pip install ib_async"
                )

            # Step 1: Create ComboLeg objects
            combo_legs = []

            # Leg order and action mapping
            leg_mapping = self._get_leg_mapping(strategy.strategy_type)

            for leg_name, leg_details in legs_data.items():
                if leg_name not in leg_mapping:
                    warnings.warn(f"Unknown leg type: {leg_name}")
                    continue

                # Get action (BUY/SELL) and ratio
                action, ratio = leg_mapping[leg_name]

                # Create ComboLeg
                # Note: conId requires IB contract lookup - using placeholder
                # In production, call ib.qualifyContracts() to get conId
                combo_leg = ComboLeg(
                    conId=leg_details.get('conId', 0),  # Will be filled by IB
                    ratio=ratio,
                    action=action,
                    exchange='SMART'
                )
                combo_legs.append(combo_leg)

            if not combo_legs:
                raise ComboOrderError("No valid legs found in legs_data")

            # Step 2: Create BAG (combo) contract
            combo = Contract()
            combo.symbol = strategy.underlying
            combo.secType = 'BAG'  # Combo order type
            combo.currency = 'USD'
            combo.exchange = 'SMART'
            combo.comboLegs = combo_legs

            # Step 3: Create Order object
            order = Order()

            # Determine net debit or credit
            net_credit = self._calculate_net_credit(legs_data, leg_mapping)

            if net_credit > 0:
                # Net credit (selling premium)
                order.action = 'SELL'
                order.lmtPrice = net_credit  # Minimum credit to receive
            else:
                # Net debit (paying for strategy)
                order.action = 'BUY'
                order.lmtPrice = abs(net_credit)  # Max debit to pay

            order.totalQuantity = 1
            order.orderType = 'LMT'  # Limit order
            order.tif = 'DAY'  # Day order

            return combo, order

        except ImportError as e:
            raise ComboOrderError(f"Failed to import ib_async: {e}")
        except Exception as e:
            raise ComboOrderError(f"Failed to build combo: {e}")

    def execute_combo(
        self,
        ib,
        combo,
        order,
        max_margin: float,
        strategy_id: str,
        on_fill=None,
        on_status_update=None,
        on_error=None
    ):
        """
        Execute combo order with validation and callbacks.

        Flow:
        1. Validate margin using whatIf
        2. Submit order via ib.placeOrder
        3. Register callbacks for fill/status/error tracking
        4. Return trade object

        Args:
            ib: IB connection (ib_async IB object)
            combo: BAG combo contract
            order: Order object
            max_margin: Maximum margin allowed
            strategy_id: Strategy ID for logging
            on_fill: Callback function for fill events
            on_status_update: Callback function for status changes
            on_error: Callback function for errors

        Returns:
            Trade object with order_id

        Raises:
            ComboOrderError: If validation fails or order submission fails
        """
        try:
            # Step 1: Validate margin using whatIf
            print(f"[{strategy_id}] Validating margin with whatIf...")
            validation_result = self.validator.validate_order(
                ib=ib,
                combo=combo,
                order=order,
                max_margin_allowed=max_margin
            )

            print(f"[{strategy_id}] Margin validation passed:")
            print(f"  Margin Required: ${validation_result['init_margin_change']:,.2f}")
            print(f"  Max Profit: ${validation_result['max_profit']:,.2f}")
            print(f"  Max Loss: ${validation_result['max_loss']:,.2f}")

            # Step 2: Submit order
            print(f"[{strategy_id}] Submitting combo order...")
            trade = ib.placeOrder(combo, order)

            order_id = trade.order.orderId
            print(f"[{strategy_id}] Order submitted: ID {order_id}")

            # Step 3: Register callbacks
            if on_fill:
                trade.fillEvent += on_fill
                print(f"[{strategy_id}] Registered fill callback")

            if on_status_update:
                trade.statusEvent += on_status_update
                print(f"[{strategy_id}] Registered status callback")

            # Note: ib_async doesn't have a dedicated error callback
            # Errors are handled via status updates to 'Cancelled' or 'Inactive'

            return trade

        except Exception as e:
            error_msg = f"Failed to execute combo order: {str(e)}"
            print(f"[{strategy_id}] {error_msg}")

            # Call error callback if provided
            if on_error:
                on_error(trade if 'trade' in locals() else None, str(e))

            raise ComboOrderError(error_msg) from e

    def _get_leg_mapping(self, strategy_type: str) -> Dict[str, Tuple[str, int]]:
        """
        Get leg action mapping for strategy type.

        Returns dict mapping leg names to (action, ratio) tuples.

        Args:
            strategy_type: Strategy type (iron_condor, call_spread, etc.)

        Returns:
            Dict with leg mappings
        """
        mappings = {
            'iron_condor': {
                'short_call': ('SELL', 1),
                'long_call': ('BUY', 1),
                'short_put': ('SELL', 1),
                'long_put': ('BUY', 1)
            },
            'call_spread': {
                'long_call': ('BUY', 1),
                'short_call': ('SELL', 1)
            },
            'put_spread': {
                'long_put': ('BUY', 1),
                'short_put': ('SELL', 1)
            },
            'iron_butterfly': {
                'short_call': ('SELL', 1),
                'long_call': ('BUY', 1),
                'short_put': ('SELL', 1),
                'long_put': ('BUY', 1)
            },
            'bull_call_spread': {
                'long_call': ('BUY', 1),
                'short_call': ('SELL', 1)
            },
            'bull_put_spread': {
                'short_put': ('SELL', 1),
                'long_put': ('BUY', 1)
            },
            'bear_call_spread': {
                'short_call': ('SELL', 1),
                'long_call': ('BUY', 1)
            },
            'bear_put_spread': {
                'long_put': ('BUY', 1),
                'short_put': ('SELL', 1)
            }
        }

        return mappings.get(strategy_type, {})

    def _calculate_net_credit(
        self,
        legs_data: Dict,
        leg_mapping: Dict[str, Tuple[str, int]]
    ) -> float:
        """
        Calculate net credit or debit for combo order.

        Positive = net credit (receive money)
        Negative = net debit (pay money)

        Args:
            legs_data: Dict of leg details with 'mid_price' or 'entry_price'
            leg_mapping: Dict mapping leg names to (action, ratio)

        Returns:
            Net credit (positive) or debit (negative)
        """
        net_total = 0.0

        for leg_name, leg_details in legs_data.items():
            if leg_name not in leg_mapping:
                continue

            action, ratio = leg_mapping[leg_name]

            # Get price (mid_price or entry_price)
            price = leg_details.get('mid_price') or leg_details.get('entry_price', 0.0)

            # BUY actions are negative (debit), SELL are positive (credit)
            if action == 'BUY':
                net_total -= price * ratio
            else:  # SELL
                net_total += price * ratio

        return net_total

    def qualify_contracts(
        self,
        ib,
        combo,
        legs_data: Dict
    ) -> Tuple:
        """
        Qualify combo contract with IB to get conIds for all legs.

        In production, call this before building combo to get real conIds.

        Args:
            ib: IB connection
            combo: BAG combo contract
            legs_data: Dict of leg details

        Returns:
            Tuple of (qualified_combo, qualified_legs)
        """
        try:
            # Qualify combo contract
            qualified_contracts = ib.qualifyContracts(combo)

            if not qualified_contracts:
                raise ComboOrderError("Failed to qualify combo contract")

            qualified_combo = qualified_contracts[0]

            # Update legs_data with conIds
            if hasattr(qualified_combo, 'comboLegs') and qualified_combo.comboLegs:
                for i, leg in enumerate(qualified_combo.comboLegs):
                    leg_name = list(legs_data.keys())[i]
                    if leg_name in legs_data:
                        legs_data[leg_name]['conId'] = leg.conId

            return qualified_combo, legs_data

        except Exception as e:
            raise ComboOrderError(f"Failed to qualify contracts: {e}")
