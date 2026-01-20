"""
V4 Strategy Executor

Converts Phase 6 strategy signals to Phase 2 TradeParams and executes
via TransactionalExecutor for real paper trading order execution.

This bridges the strategy generation system with the transactional
execution system to enable real order placement.

Usage:
    from v4.execution.strategy_executor import StrategyExecutor
    from v4.config import Config

    config = Config()
    executor = StrategyExecutor(config)
    result = await executor.execute_strategy(
        signal=signal,
        symbol='SPY',
        ml_probability=0.75
    )
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass

from v4.utils.logging_setup import get_logger
from v4.config import Config
from v4.execution.types import TradeParams
from v4.execution.transactional_executor import TransactionalExecutor
from v4.execution.order_validator import OrderValidator, ValidationError
from v4.data.strategy_logger import StrategyLogger
from v4.strategies.base_strategy import Signal, TradeSignal, TradeAction

# Try to import ib_async
IB_AVAILABLE = False
try:
    from ib_async import IB
    IB_AVAILABLE = True
except ImportError:
    IB = None


@dataclass
class ExecutionResult:
    """
    Result of strategy execution.

    Attributes:
        success: Whether execution was successful
        strategy_execution_id: Database ID of strategy execution
        oca_group: OCA group ID from IB
        order_ids: List of IB order IDs (one per leg)
        error: Error message if failed
    """
    success: bool
    strategy_execution_id: Optional[int] = None
    oca_group: Optional[str] = None
    order_ids: List[str] = None
    error: Optional[str] = None

    def __post_init__(self):
        if self.order_ids is None:
            self.order_ids = []

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'success': self.success,
            'strategy_execution_id': self.strategy_execution_id,
            'oca_group': self.oca_group,
            'order_ids': self.order_ids,
            'error': self.error
        }


class StrategyExecutor:
    """
    Converts strategy signals to executable trades.

    Bridges Phase 6 strategies with Phase 2 transactional execution:
    1. Converts Signal with TradeSignal to List[TradeParams]
    2. Executes via TransactionalExecutor
    3. Logs to database with OCA group and order IDs
    4. Returns execution result

    Attributes:
        config: V4 configuration object
        logger_db: StrategyLogger instance
        executor: TransactionalExecutor instance
    """

    def __init__(self, config: Config, logger_db: Optional[StrategyLogger] = None):
        """
        Initialize strategy executor.

        Args:
            config: V4 configuration object
            logger_db: Optional StrategyLogger (creates default if None)

        Example:
            >>> config = Config()
            >>> executor = StrategyExecutor(config)
            >>> result = await executor.execute_strategy(signal, 'SPY', 0.75)
        """
        self.config = config
        self.logger_db = logger_db or StrategyLogger()
        self.logger = get_logger(__name__)

        # Initialize order validator
        self.validator = OrderValidator(config)

        # Note: TransactionalExecutor requires IB connection
        # Will be created when needed in execute_strategy
        self.executor: Optional[TransactionalExecutor] = None
        self.ib_conn = None

        self.logger.info("StrategyExecutor initialized")

    async def execute_strategy(
        self,
        signal: Signal,
        symbol: str,
        ml_probability: float,
        execution_date: str = None,
        dry_run: bool = False
    ) -> ExecutionResult:
        """
        Execute a strategy signal.

        Converts Signal to TradeParams, executes via TransactionalExecutor,
        and logs to database with OCA group and order IDs.

        Args:
            signal: Signal object with TradeSignal
            symbol: Underlying symbol (SPY, QQQ, IWM)
            ml_probability: ML prediction probability (0.0-1.0)
            execution_date: Execution date (YYYY-MM-DD, defaults to today)
            dry_run: If True, skip actual execution

        Returns:
            ExecutionResult with:
                - success: bool
                - strategy_execution_id: int (database ID)
                - oca_group: str (OCA group ID)
                - order_ids: List[str] (IB order IDs)
                - error: str (if failed)

        Example:
            >>> result = await executor.execute_strategy(
            ...     signal=signal,
            ...     symbol='SPY',
            ...     ml_probability=0.75,
            ...     execution_date='2024-01-15',
            ...     dry_run=False
            ... )
            >>> if result.success:
            ...     print(f"OCA: {result.oca_group}")
            ...     print(f"Orders: {result.order_ids}")
        """
        if execution_date is None:
            execution_date = datetime.now().strftime('%Y-%m-%d')

        self.logger.info(
            f"Executing strategy for {symbol}: "
            f"prob={ml_probability:.2f}, dry_run={dry_run}"
        )

        try:
            # Validate signal
            if not signal or not signal.trade_signal:
                return ExecutionResult(
                    success=False,
                    error="No trade signal in signal"
                )

            # Convert Signal to TradeParams
            trade_params = self._signal_to_trade_params(signal.trade_signal)

            if not trade_params:
                return ExecutionResult(
                    success=False,
                    error="Failed to convert signal to trade params"
                )

            self.logger.info(f"Converted signal to {len(trade_params)} legs")

            # Validate all legs before execution
            all_errors = []
            for leg in trade_params:
                errors = self.validator.validate_order(
                    leg,
                    check_margin=not dry_run,  # Skip margin check for dry runs
                    check_positions=not dry_run,  # Skip position check for dry runs
                    check_option_chain=True
                )
                all_errors.extend(errors)

            # Check for validation errors
            if any(e.severity == 'ERROR' for e in all_errors):
                error_messages = [e.message for e in all_errors if e.severity == 'ERROR']
                self.logger.error(f"Order validation failed: {error_messages}")
                return ExecutionResult(
                    success=False,
                    error='Validation failed: ' + '; '.join(error_messages)
                )

            # Log warnings if any
            warnings = [e.message for e in all_errors if e.severity == 'WARNING']
            if warnings:
                self.logger.warning(f"Validation warnings: {warnings}")

            # Determine strategy type
            strategy_type = self._get_strategy_type(signal.trade_signal)

            # Log to database (initial log without OCA group)
            legs = signal.trade_signal.metadata.get('legs', [])

            # If dry run, just log and return
            if dry_run:
                self.logger.info("DRY RUN: Skipping execution")
                strategy_execution_id = self.logger_db.log_strategy_execution(
                    execution_date=execution_date,
                    symbol=symbol,
                    ml_probability=ml_probability,
                    strategy_type=strategy_type,
                    oca_group='',  # Empty for dry run
                    legs=legs
                )

                return ExecutionResult(
                    success=True,
                    strategy_execution_id=strategy_execution_id,
                    oca_group='',
                    order_ids=[]
                )

            # Real execution: Initialize IB connection if needed
            if not self.executor:
                from v4.execution.ib_connection import IBConnection
                self.ib_conn = IBConnection(self.config)
                await self.ib_conn.connect()
                self.executor = TransactionalExecutor(self.ib_conn, self.config)

            # Get real margin from IB's whatIfOrder API BEFORE executing
            # This captures the actual margin impact of the bracket order
            margin_used = None
            try:
                # Convert legs to format expected by get_margin_for_combo_legs
                margin_legs = []
                for leg in legs:
                    margin_legs.append({
                        'action': leg.get('action', 'BUY'),
                        'right': leg.get('right', 'CALL'),
                        'strike': leg.get('strike', 0.0),
                        'expiration': leg.get('expiration', ''),
                        'quantity': leg.get('quantity', 1),
                        'premium': leg.get('premium', 0.0)
                    })

                margin_used = await self.ib_conn.get_margin_for_combo_legs(
                    symbol=symbol,
                    legs=margin_legs
                )
                self.logger.info(f"Real margin from IB: ${margin_used:.2f}")
            except Exception as e:
                self.logger.warning(f"Failed to get real margin from IB: {e}")
                margin_used = None

            # Execute multi-leg trade
            if len(trade_params) >= 2:
                result = await self.executor.execute_multi_leg_trade(trade_params)
                oca_group = result.oca_group
                order_ids = [str(o.order_id) for o in result.order_results]
            else:
                # Single leg - not supported by TransactionalExecutor
                # For now, return error
                return ExecutionResult(
                    success=False,
                    error="Single-leg execution not yet supported"
                )

            # Update database with OCA group, order IDs, and real margin from IB
            strategy_execution_id = self.logger_db.log_strategy_execution(
                execution_date=execution_date,
                symbol=symbol,
                ml_probability=ml_probability,
                strategy_type=strategy_type,
                oca_group=oca_group,
                legs=legs,
                margin_used=margin_used  # Real margin impact from IB's whatIfOrder API
            )

            # Update legs with order IDs
            self.logger_db.update_option_leg_order_ids(
                strategy_execution_id=strategy_execution_id,
                order_ids=order_ids
            )

            self.logger.info(
                f"✓ Executed {strategy_type} for {symbol}: "
                f"OCA={oca_group}, orders={len(order_ids)}"
            )

            return ExecutionResult(
                success=True,
                strategy_execution_id=strategy_execution_id,
                oca_group=oca_group,
                order_ids=order_ids
            )

        except Exception as e:
            self.logger.error(f"Strategy execution failed: {e}")
            return ExecutionResult(
                success=False,
                error=str(e)
            )

    def _signal_to_trade_params(self, trade_signal: TradeSignal) -> List[TradeParams]:
        """
        Convert TradeSignal with legs metadata to List[TradeParams].

        Extracts legs from trade_signal.metadata['legs'] and converts
        each leg dict to TradeParams for TransactionalExecutor.

        Args:
            trade_signal: TradeSignal from strategy

        Returns:
            List[TradeParams] for TransactionalExecutor

        Example:
            Input: TradeSignal with legs=[
                {'action': 'SELL', 'right': 'PUT', 'strike': 440, ...},
                {'action': 'BUY', 'right': 'PUT', 'strike': 435, ...}
            ]
            Output: [TradeParams(...), TradeParams(...)]
        """
        legs = trade_signal.metadata.get('legs', [])

        if not legs:
            self.logger.warning("No legs in trade signal metadata")
            return []

        trade_params = []

        for leg_dict in legs:
            # Extract leg parameters
            action = leg_dict.get('action', 'BUY')
            right = leg_dict.get('right', 'CALL')

            # Combine action and right (e.g., 'SELL_PUT')
            action_str = f"{action}_{right}"

            # Parse expiration date (YYYY-MM-DD to YYYYMMDD)
            expiration_str = leg_dict.get('expiration', '')
            if '-' in expiration_str:
                expiration = expiration_str.replace('-', '')
            else:
                expiration = expiration_str

            # Create TradeParams with GTT auto-cancel
            # For options, premium is used as the limit price
            premium = leg_dict.get('premium', 1.0)

            params = TradeParams(
                symbol=trade_signal.symbol,
                action=action_str,
                strike=leg_dict.get('strike', 0.0),
                expiration=expiration,
                dte=leg_dict.get('dte', 30),
                premium=premium,
                quantity=leg_dict.get('quantity', 1),
                order_type='LIMIT',
                limit_price=premium,  # For options, premium = limit price
                # GTT with 1-hour auto-cancel
                time_in_force='GTT',
                gtt_expire_time=datetime.now() + timedelta(hours=1)
            )

            trade_params.append(params)

        self.logger.info(f"Converted {len(trade_params)} legs to TradeParams")
        return trade_params

    def _get_strategy_type(self, trade_signal: TradeSignal) -> str:
        """
        Determine strategy type from trade signal.

        Args:
            trade_signal: TradeSignal object

        Returns:
            Strategy type string (IRON_CONDOR, CALL_SPREAD, PUT_SPREAD, etc.)
        """
        action = trade_signal.action

        if action == TradeAction.IRON_CONDOR:
            return 'IRON_CONDOR'
        elif action == TradeAction.SELL_CALL:
            return 'CALL_SPREAD'
        elif action == TradeAction.SELL_PUT:
            return 'PUT_SPREAD'
        else:
            return 'UNKNOWN'

    async def cancel_orders(self, order_ids: List[str]) -> bool:
        """
        Cancel orders by order IDs.

        Args:
            order_ids: List of IB order IDs to cancel

        Returns:
            True if all cancelled successfully
        """
        if not self.executor:
            self.logger.warning("No executor initialized - cannot cancel orders")
            return False

        self.logger.info(f"Cancelling {len(order_ids)} orders...")

        try:
            for order_id in order_ids:
                # Note: TransactionalExecutor doesn't have direct cancel method
                # We need to use OrderManager via executor
                await self.executor.order_mgr.cancel_order(int(order_id))

            self.logger.info(f"✓ Cancelled {len(order_ids)} orders")
            return True

        except Exception as e:
            self.logger.error(f"Failed to cancel orders: {e}")
            return False

    async def close(self):
        """Close IB connection if open."""
        if self.ib_conn:
            await self.ib_conn.disconnect()
            self.logger.info("IB connection closed")
