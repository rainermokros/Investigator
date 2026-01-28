"""Order lifecycle tracker via ib_async callbacks.

Monitors order status changes, fills, and errors via event callbacks.
Updates Delta Lake tables and logs all events for audit trail.

Pattern reference: RESEARCH.md lines 65-67 (ib_async callbacks)
"""

from typing import Dict, Optional, List
from datetime import datetime
import json
import warnings


class OrderTracker:
    """
    Order lifecycle tracker using ib_async callbacks.

    Monitors:
    - Fill events: Update leg fill prices, calculate slippage
    - Status updates: Map IB status to internal status
    - Errors: Log rejection reasons

    Callbacks registered in ComboOrderManager.execute_combo().

    Example:
        >>> tracker = OrderTracker(
        ...     spark=spark_session,
        ...     strategies_table=strategies_tbl,
        ...     legs_table=legs_tbl
        ... )
        >>> # Register callbacks in execute_combo()
        >>> trade.fillEvent += tracker.on_fill
        >>> trade.statusEvent += tracker.on_status_update
    """

    # IB status to internal status mapping
    STATUS_MAP = {
        'Submitted': 'submitted',
        'Filled': 'filled',
        'Cancelled': 'cancelled',
        'Rejected': 'rejected',
        'Inactive': 'cancelled',
        'PendingSubmit': 'pending',
        'PendingCancel': 'pending',
        'PreSubmitted': 'pending'
    }

    def __init__(
        self,
        spark=None,
        strategies_table=None,
        legs_table=None,
        executions_table=None
    ):
        """
        Initialize order tracker.

        Args:
            spark: PySpark session (for Delta Lake updates)
            strategies_table: StrategiesTable instance
            legs_table: LegsTable instance
            executions_table: ExecutionsTable instance (optional)
        """
        self.spark = spark
        self.strategies_table = strategies_table
        self.legs_table = legs_table
        self.executions_table = executions_table

        # Track fills per strategy (to detect when all legs filled)
        self._strategy_fills = {}  # strategy_id -> {leg_id: fill_price}

    def on_fill(self, trade, fill):
        """
        Handle fill event from ib_async.

        Args:
            trade: Trade object from ib_async
            fill: Fill object with fill details

        Updates:
            - legs table: leg_status='filled', entry_price=fill.price
            - strategies table: strategy_status='filled' (when all legs filled)
            - executions table: fill record with slippage
        """
        try:
            # Extract fill data
            fill_time = getattr(fill, 'time', datetime.now())
            fill_price = getattr(fill, 'price', 0.0)
            fill_qty = getattr(fill, 'quantity', 0)

            # Get strategy_id from trade (stored in order reference)
            strategy_id = self._get_strategy_id_from_trade(trade)

            if not strategy_id:
                warnings.warn("Cannot process fill: no strategy_id found")
                return

            print(f"[{strategy_id}] Fill event: {fill_qty} @ ${fill_price:.2f}")

            # Get leg_id from fill (map to leg)
            leg_id = self._get_leg_id_from_fill(trade, fill)

            if leg_id and self.legs_table:
                # Update leg in legs table
                self.legs_table.update_leg_status(
                    leg_id=leg_id,
                    new_status='filled',
                    fill_price=fill_price
                )

                print(f"[{strategy_id}] Updated leg {leg_id}: filled @ ${fill_price:.2f}")

                # Track fill
                if strategy_id not in self._strategy_fills:
                    self._strategy_fills[strategy_id] = {}

                self._strategy_fills[strategy_id][leg_id] = fill_price

                # Check if all legs filled
                if self._all_legs_filled(strategy_id):
                    if self.strategies_table:
                        self.strategies_table.update_strategy_status(strategy_id, 'filled')
                        print(f"[{strategy_id}] All legs filled → strategy status = 'filled'")

            # Log to executions table
            if self.executions_table:
                self._log_fill_execution(trade, fill, strategy_id, leg_id)

        except Exception as e:
            error_msg = f"Error handling fill event: {str(e)}"
            warnings.warn(error_msg)

    def on_status_update(self, trade):
        """
        Handle status update event from ib_async.

        Args:
            trade: Trade object with updated status

        Updates:
            - strategies table: strategy_status
            - executions table: status change log
        """
        try:
            # Get IB status
            ib_status = trade.orderStatus.status

            # Map to internal status
            internal_status = self.STATUS_MAP.get(ib_status, ib_status)

            # Get strategy_id
            strategy_id = self._get_strategy_id_from_trade(trade)

            if not strategy_id:
                warnings.warn(f"Cannot process status update: no strategy_id found (status: {ib_status})")
                return

            print(f"[{strategy_id}] Status update: {ib_status} → {internal_status}")

            # Update strategy status
            if self.strategies_table and internal_status:
                self.strategies_table.update_strategy_status(strategy_id, internal_status)

            # Log status change to executions table
            if self.executions_table:
                self._log_status_change(trade, strategy_id, ib_status, internal_status)

            # Handle rejection/cancellation
            if internal_status in ['rejected', 'cancelled']:
                self._handle_rejected_cancelled(strategy_id, internal_status)

        except Exception as e:
            error_msg = f"Error handling status update: {str(e)}"
            warnings.warn(error_msg)

    def on_error(self, trade, error):
        """
        Handle error event (custom callback, not built-in ib_async).

        Args:
            trade: Trade object (or None if order failed before submission)
            error: Error message or exception

        Updates:
            - legs table: all legs → 'rejected'
            - strategies table: strategy_status='rejected'
            - executions table: error record
        """
        try:
            strategy_id = self._get_strategy_id_from_trade(trade) if trade else 'unknown'

            print(f"[{strategy_id}] Error: {error}")

            # Update all legs to rejected
            if self.legs_table and strategy_id != 'unknown':
                self.legs_table.update_strategy_legs_status(strategy_id, 'rejected')

            # Update strategy status
            if self.strategies_table and strategy_id != 'unknown':
                self.strategies_table.update_strategy_status(strategy_id, 'rejected')

            # Log error to executions table
            if self.executions_table:
                self._log_error(trade, error, strategy_id)

        except Exception as e:
            error_msg = f"Error handling error event: {str(e)}"
            warnings.warn(error_msg)

    def _get_strategy_id_from_trade(self, trade) -> Optional[str]:
        """
        Extract strategy_id from trade object.

        Strategy ID should be stored in order reference when executing.
        """
        try:
            # Try to get from order reference (stored during execute_combo)
            if hasattr(trade, 'order') and hasattr(trade.order, 'referenceId'):
                ref_id = trade.order.referenceId
                if ref_id and ref_id.startswith('strat_'):
                    return ref_id

            # Alternative: extract from order object
            if hasattr(trade, 'order') and hasattr(trade.order, 'orderId'):
                # Look up strategy_id from executions table by order_id
                if self.executions_table:
                    execution = self.executions_table.read_by_order_id(trade.order.orderId)
                    if execution:
                        return execution.get('strategy_id')

            return None
        except Exception:
            return None

    def _get_leg_id_from_fill(self, trade, fill) -> Optional[str]:
        """
        Map fill event to specific leg_id.

        This is tricky - ib_async doesn't directly tell us which leg filled.
        We need to match by execution details or track pending fills.

        Simplified approach: assume fills arrive in leg_sequence order.
        """
        try:
            strategy_id = self._get_strategy_id_from_trade(trade)

            if not strategy_id or not self.legs_table:
                return None

            # Get all legs for strategy
            legs = self.legs_table.read_legs_by_strategy(strategy_id)

            # Find first unfilled leg
            for leg in legs:
                if leg['leg_status'] != 'filled':
                    return leg['leg_id']

            # If all filled, return last filled leg
            if legs:
                return legs[-1]['leg_id']

            return None
        except Exception:
            return None

    def _all_legs_filled(self, strategy_id: str) -> bool:
        """
        Check if all legs for strategy are filled.

        Args:
            strategy_id: Strategy ID

        Returns:
            True if all legs filled
        """
        if not self.legs_table:
            return False

        try:
            legs = self.legs_table.read_legs_by_strategy(strategy_id)

            for leg in legs:
                if leg['leg_status'] != 'filled':
                    return False

            return True
        except Exception:
            return False

    def _handle_rejected_cancelled(self, strategy_id: str, status: str) -> None:
        """
        Handle rejected or cancelled strategy.

        Args:
            strategy_id: Strategy ID
            status: 'rejected' or 'cancelled'
        """
        try:
            # Update all legs to same status
            if self.legs_table:
                self.legs_table.update_strategy_legs_status(strategy_id, status)

            print(f"[{strategy_id}] Strategy {status} - all legs updated")

        except Exception as e:
            warnings.warn(f"Error handling rejected/cancelled: {e}")

    def _log_fill_execution(self, trade, fill, strategy_id: str, leg_id: Optional[str]) -> None:
        """Log fill execution to executions table."""
        if not self.executions_table:
            return

        try:
            # Calculate slippage (if we have expected price)
            slippage = 0.0
            expected_price = getattr(trade.order, 'lmtPrice', None) if hasattr(trade, 'order') else None
            actual_price = getattr(fill, 'price', 0.0)

            if expected_price and actual_price:
                slippage = actual_price - expected_price

            execution_record = {
                'strategy_id': strategy_id,
                'order_id': getattr(trade.order, 'orderId', None) if hasattr(trade, 'order') else None,
                'ib_status': 'Filled',
                'fill_time': getattr(fill, 'time', datetime.now()),
                'fill_prices': json.dumps([actual_price]),
                'slippage': slippage,
                'commission': 0.0,  # Not available in fill event
                'execution_timestamp': datetime.now(),
                'error_code': None,
                'error_message': None
            }

            self.executions_table.write_execution(execution_record)

        except Exception as e:
            warnings.warn(f"Failed to log fill execution: {e}")

    def _log_status_change(self, trade, strategy_id: str, ib_status: str, internal_status: str) -> None:
        """Log status change to executions table."""
        if not self.executions_table:
            return

        try:
            execution_record = {
                'strategy_id': strategy_id,
                'order_id': getattr(trade.order, 'orderId', None) if hasattr(trade, 'order') else None,
                'ib_status': ib_status,
                'fill_time': None,
                'fill_prices': None,
                'slippage': None,
                'commission': None,
                'execution_timestamp': datetime.now(),
                'error_code': None,
                'error_message': f"Status changed to {internal_status}"
            }

            self.executions_table.write_execution(execution_record)

        except Exception as e:
            warnings.warn(f"Failed to log status change: {e}")

    def _log_error(self, trade, error, strategy_id: str) -> None:
        """Log error to executions table."""
        if not self.executions_table:
            return

        try:
            execution_record = {
                'strategy_id': strategy_id,
                'order_id': getattr(trade.order, 'orderId', None) if trade and hasattr(trade, 'order') else None,
                'ib_status': 'Rejected',
                'fill_time': None,
                'fill_prices': None,
                'slippage': None,
                'commission': None,
                'execution_timestamp': datetime.now(),
                'error_code': getattr(error, 'code', None),
                'error_message': str(error)
            }

            self.executions_table.write_execution(execution_record)

        except Exception as e:
            warnings.warn(f"Failed to log error: {e}")

    def reset_tracking(self, strategy_id: str) -> None:
        """
        Reset fill tracking for a strategy.

        Args:
            strategy_id: Strategy ID to reset
        """
        if strategy_id in self._strategy_fills:
            del self._strategy_fills[strategy_id]
