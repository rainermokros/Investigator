"""
V5 Strategy Repository - Delta Lake-based Strategy Logger

Replaces V4's SQLite-based StrategyLogger with Delta Lake implementation.
Provides all methods needed by CaretakerBot and ExecutionEngine.

Classes:
    StrategyRepository: Delta Lake-based repository for trading strategies

Usage:
    from v5.data.strategy_repository import StrategyRepository

    repo = StrategyRepository()
    open_positions = repo.get_open_positions()
    legs = repo.get_legs_by_execution(execution_id=123)
"""

import logging
from datetime import datetime, date
from pathlib import Path
from typing import List, Dict, Any, Optional

import deltalake as dl
import polars as pl

from v5.config.constants import DELTA_TABLES, TARGET_SYMBOLS

logger = logging.getLogger(__name__)


class StrategyRepository:
    """
    V5 Strategy Repository using Delta Lake.

    Replaces V4's StrategyLogger (SQLite-based) with Delta Lake implementation.
    Provides read/write operations for strategy_executions and option_legs tables.

    Methods mirror V4's StrategyLogger API for compatibility:
    - get_open_positions()
    - get_legs_by_execution()
    - update_leg_exit()
    - update_strategy_status()
    - log_strategy_execution()
    """

    def __init__(self, lake_dir: Optional[Path] = None):
        """
        Initialize StrategyRepository.

        Args:
            lake_dir: Path to Delta Lake directory (default: from constants)
        """
        if lake_dir is None:
            lake_dir = DELTA_TABLES["strategy_executions"].parent

        self.lake_dir = lake_dir
        self.executions_path = self.lake_dir / "strategy_executions"
        self.legs_path = self.lake_dir / "option_legs"

        # Verify tables exist
        if not (self.executions_path / "_delta_log").exists():
            logger.warning(f"strategy_executions table not found at {self.executions_path}")

        if not (self.legs_path / "_delta_log").exists():
            logger.warning(f"option_legs table not found at {self.legs_path}")

        logger.info(f"StrategyRepository initialized: {self.lake_dir}")

    def _validate_symbol(self, symbol: Optional[str]) -> None:
        """
        Validate symbol against whitelist.

        Args:
            symbol: Symbol to validate (SPY, QQQ, IWM)

        Raises:
            ValueError: If symbol is not in TARGET_SYMBOLS whitelist
        """
        if symbol is None:
            return

        if symbol not in TARGET_SYMBOLS:
            raise ValueError(
                f"Invalid symbol: '{symbol}'. "
                f"Must be one of {TARGET_SYMBOLS}"
            )

    def get_open_positions(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Retrieve all open strategy executions.

        Mirrors V4's StrategyLogger.get_open_positions().

        Args:
            symbol: Optional symbol filter (SPY, QQQ, IWM)

        Returns:
            List of dicts with keys: id, symbol, strategy_type, total_premium,
                                   execution_date, ml_probability, status, legs

        Raises:
            ValueError: If symbol is not in TARGET_SYMBOLS whitelist
        """
        # Validate symbol to prevent SQL injection
        self._validate_symbol(symbol)

        if not (self.executions_path / "_delta_log").exists():
            logger.warning("strategy_executions table doesn't exist yet")
            return []

        try:
            # Read open executions from Delta Lake
            dt_executions = dl.DeltaTable(str(self.executions_path))

            # Build filter
            filters = "status = 'OPEN'"
            if symbol:
                filters += f" AND symbol = '{symbol}'"

            executions_df = pl.from_pandas(
                dt_executions.to_pandas(filters=filters)
            )

            if executions_df.is_empty():
                logger.debug(f"No open positions found (symbol={symbol})")
                return []

            # Read legs
            dt_legs = dl.DeltaTable(str(self.legs_path))
            legs_df = pl.from_pandas(
                dt_legs.to_pandas(filters="status = 'OPEN'")
            )

            # Build result list with legs joined
            result = []
            for exec_row in executions_df.iter_rows(named=True):
                execution_id = exec_row['id']

                # Filter legs for this execution
                exec_legs = legs_df.filter(
                    pl.col("strategy_execution_id") == execution_id
                )

                # Convert legs to list of dicts
                legs_list = []
                for leg in exec_legs.iter_rows(named=True):
                    legs_list.append({
                        'id': leg['id'],
                        'leg_number': leg['leg_number'],
                        'action': leg['action'],
                        'right': leg['right'],
                        'strike': leg['strike'],
                        'expiration': leg['expiration'],
                        'dte_entry': leg['dte_entry'],
                        'entry_price': leg['entry_price'],
                        'premium': leg['premium'],
                        'quantity': leg['quantity'],
                        'delta': leg['delta'],
                        'gamma': leg['gamma'],
                        'theta': leg['theta'],
                        'vega': leg['vega'],
                        'current_premium': leg['current_premium'],
                        'status': leg['status'],
                    })

                result.append({
                    'id': exec_row['id'],
                    'symbol': exec_row['symbol'],
                    'strategy_type': exec_row['strategy_type'],
                    'total_premium': exec_row['total_premium'],
                    'execution_date': exec_row['execution_date'],
                    'ml_probability': exec_row['ml_probability'],
                    'status': exec_row['status'],
                    'legs': legs_list,
                })

            logger.info(f"Retrieved {len(result)} open positions from Delta Lake")
            return result

        except Exception as e:
            logger.error(f"Failed to get open positions: {e}", exc_info=True)
            return []

    def get_legs_by_execution(self, strategy_execution_id: int) -> List[Dict[str, Any]]:
        """
        Retrieve all legs for a strategy execution.

        Mirrors V4's StrategyLogger.get_legs_by_execution().

        Args:
            strategy_execution_id: Primary key of strategy_executions record

        Returns:
            List of leg dicts with all leg fields
        """
        if not (self.legs_path / "_delta_log").exists():
            logger.warning("option_legs table doesn't exist yet")
            return []

        try:
            dt_legs = dl.DeltaTable(str(self.legs_path))

            legs_df = pl.from_pandas(
                dt_legs.to_pandas(
                    filters=f"strategy_execution_id = {strategy_execution_id}"
                )
            )

            if legs_df.is_empty():
                logger.warning(f"No legs found for execution {strategy_execution_id}")
                return []

            # Convert to list of dicts (matching V4 format)
            result = []
            for leg in legs_df.iter_rows(named=True):
                result.append({
                    'id': leg['id'],
                    'strategy_execution_id': leg['strategy_execution_id'],
                    'leg_number': leg['leg_number'],
                    'action': leg['action'],
                    'right': leg['right'],
                    'strike': leg['strike'],
                    'expiration': leg['expiration'],
                    'dte_entry': leg['dte_entry'],
                    'entry_price': leg['entry_price'],
                    'premium': leg['premium'],
                    'quantity': leg['quantity'],
                    'exit_price': leg['exit_price'],
                    'exit_date': leg['exit_date'],
                    'exit_reason': leg['exit_reason'],
                    'profit_loss': leg['profit_loss'],
                    'delta': leg['delta'],
                    'vega': leg['vega'],
                    'theta': leg['theta'],
                    'gamma': leg['gamma'],
                    'current_premium': leg['current_premium'],
                    'status': leg['status'],
                })

            logger.debug(f"Retrieved {len(result)} legs for execution {strategy_execution_id}")
            return result

        except Exception as e:
            logger.error(f"Failed to get legs for execution {strategy_execution_id}: {e}")
            return []

    def update_leg_exit(
        self,
        leg_id: int,
        exit_price: float,
        exit_date: str,
        exit_reason: str
    ) -> bool:
        """
        Update leg when closed (atomic operation using Delta Lake merge).

        Mirrors V4's StrategyLogger.update_leg_exit().

        Uses atomic merge pattern to prevent race conditions:
        - Read current leg
        - Calculate new values
        - Atomic merge operation (single transaction)

        Args:
            leg_id: Leg ID to update
            exit_price: Filled exit price
            exit_date: Exit date (YYYY-MM-DD)
            exit_reason: Reason for exit (TP, SL, DTE, DELTA, MANUAL)

        Returns:
            True if successful, False otherwise
        """
        try:
            dt_legs = dl.DeltaTable(str(self.legs_path))

            # Read current data
            legs_df = pl.from_pandas(
                dt_legs.to_pandas(filters=f"id = {leg_id}")
            )

            if legs_df.is_empty():
                logger.error(f"Leg {leg_id} not found")
                return False

            # Get the leg record
            leg = legs_df.row(0, named=True)

            # Calculate P/L
            profit_loss = self._calculate_profit_loss(
                leg['action'],
                leg['entry_price'],
                exit_price,
                leg['quantity']
            )

            # Prepare new data as pandas DataFrame for merge
            import pandas as pd
            new_data = pd.DataFrame([{
                'id': leg_id,
                'strategy_execution_id': leg['strategy_execution_id'],
                'leg_number': leg['leg_number'],
                'action': leg['action'],
                'right': leg['right'],
                'strike': leg['strike'],
                'expiration': leg['expiration'],
                'dte_entry': leg['dte_entry'],
                'entry_price': leg['entry_price'],
                'premium': leg['premium'],
                'quantity': leg['quantity'],
                'delta': leg['delta'],
                'gamma': leg['gamma'],
                'theta': leg['theta'],
                'vega': leg['vega'],
                'iv': leg.get('iv', 0.0),
                'conid': leg.get('conid'),
                'exit_price': exit_price,
                'exit_date': exit_date,
                'exit_reason': exit_reason,
                'profit_loss': profit_loss,
                'current_premium': leg.get('current_premium', leg['premium']),
                'status': 'CLOSED',
                'updated_at': datetime.now(),
            }])

            # ATOMIC: Use Delta Lake merge operation (single transaction)
            # This prevents race conditions - no separate delete + append
            (
                dt_legs.merge(
                    source=new_data,
                    predicate=f"source.id = target.id AND target.id = {leg_id}",
                    source_alias="source",
                    target_alias="target"
                )
                .when_matched_update_all()
                .execute()
            )

            logger.info(f"Updated leg {leg_id} exit: {exit_reason} @ {exit_price}, P/L: ${profit_loss:.2f}")
            return True

        except Exception as e:
            logger.error(f"Failed to update leg {leg_id} exit: {e}", exc_info=True)
            return False

    def update_strategy_status(
        self,
        strategy_id: int,
        status: str,
        close_reason: Optional[str] = None
    ) -> bool:
        """
        Update strategy execution status (atomic operation using Delta Lake merge).

        Mirrors V4's StrategyLogger.update_strategy_status().

        Uses atomic merge pattern to prevent race conditions.

        Args:
            strategy_id: Strategy execution ID
            status: New status (OPEN, CLOSED)
            close_reason: Optional close reason

        Returns:
            True if successful, False otherwise
        """
        try:
            dt_executions = dl.DeltaTable(str(self.executions_path))

            # Read current execution
            exec_df = pl.from_pandas(
                dt_executions.to_pandas(filters=f"id = {strategy_id}")
            )

            if exec_df.is_empty():
                logger.error(f"Strategy {strategy_id} not found")
                return False

            # Get the execution record
            exec_record = exec_df.row(0, named=True)

            # Prepare new data as pandas DataFrame for merge
            import pandas as pd
            new_data = pd.DataFrame([{
                'id': strategy_id,
                'execution_date': exec_record['execution_date'],
                'symbol': exec_record['symbol'],
                'strategy_type': exec_record['strategy_type'],
                'total_premium': exec_record['total_premium'],
                'ml_probability': exec_record['ml_probability'],
                'status': status,
                'oca_group': exec_record.get('oca_group'),
                'close_reason': close_reason,
                'created_at': exec_record.get('created_at'),
                'updated_at': datetime.now(),
            }])

            # ATOMIC: Use Delta Lake merge operation (single transaction)
            # This prevents race conditions - no separate delete + append
            (
                dt_executions.merge(
                    source=new_data,
                    predicate=f"source.id = target.id AND target.id = {strategy_id}",
                    source_alias="source",
                    target_alias="target"
                )
                .when_matched_update_all()
                .execute()
            )

            logger.info(f"Updated strategy {strategy_id} status to {status}")
            return True

        except Exception as e:
            logger.error(f"Failed to update strategy {strategy_id} status: {e}", exc_info=True)
            return False

    def log_strategy_execution(
        self,
        execution_date: str,
        symbol: str,
        ml_probability: float,
        strategy_type: str,
        legs: List[Dict[str, Any]],
        oca_group: Optional[str] = None,
        total_premium: Optional[float] = None,
    ) -> int:
        """
        Log a new strategy execution.

        Mirrors V4's StrategyLogger.log_strategy_execution().

        Args:
            execution_date: Execution date (YYYY-MM-DD)
            symbol: Underlying symbol
            ml_probability: ML model probability
            strategy_type: Strategy type (IRON_CONDOR, CALL_SPREAD, PUT_SPREAD)
            legs: List of leg dicts with contract details
            oca_group: OCA group ID from IB
            total_premium: Net credit received

        Returns:
            Strategy execution ID (primary key)
        """
        try:
            from v5.utils.delta_writer import StrategyExecutionsWriter, OptionLegsWriter

            # Calculate total premium if not provided
            if total_premium is None:
                total_premium = sum(
                    leg['premium'] * leg['quantity']
                    for leg in legs
                )

            # Create strategy execution record
            now = datetime.now()
            execution_df = pl.DataFrame({
                'id': [None],  # Auto-generated
                'execution_date': [execution_date],
                'symbol': [symbol],
                'ml_probability': [ml_probability],
                'strategy_type': [strategy_type],
                'oca_group': [oca_group or ''],
                'total_premium': [total_premium],
                'status': ['OPEN'],
                'created_at': [now],
            })

            # Cast execution_date to proper type
            execution_df = execution_df.with_columns([
                pl.col("execution_date").str.strptime(pl.Date, "%Y-%m-%d"),
            ])

            # Write to Delta Lake
            exec_writer = StrategyExecutionsWriter()
            exec_writer.write(execution_df, mode="append")

            # Get the new execution ID (max ID + 1)
            dt_executions = dl.DeltaTable(str(self.executions_path))
            all_execs = pl.from_pandas(dt_executions.to_pandas())
            new_id = all_execs['id'].max() + 1

            # Create leg records
            legs_data = []
            for leg in legs:
                legs_data.append({
                    'id': None,  # Auto-generated
                    'strategy_execution_id': new_id,
                    'leg_number': leg['leg_number'],
                    'action': leg['action'],
                    'right': leg['right'],
                    'strike': leg['strike'],
                    'expiration': leg['expiration'],
                    'dte_entry': leg['dte_entry'],
                    'entry_price': leg['entry_price'],
                    'premium': leg['premium'],
                    'quantity': leg['quantity'],
                    'exit_price': None,
                    'exit_date': None,
                    'exit_reason': None,
                    'profit_loss': None,
                    'delta': leg.get('delta', 0.0),
                    'vega': leg.get('vega', 0.0),
                    'theta': leg.get('theta', 0.0),
                    'gamma': leg.get('gamma', 0.0),
                    'current_premium': leg['premium'],  # At entry, current = entry
                    'status': 'OPEN',
                    'created_at': now,
                    'updated_at': now,
                })

            legs_df = pl.DataFrame(legs_data)

            # Cast date columns
            legs_df = legs_df.with_columns([
                pl.col("expiration").str.strptime(pl.Date, "%Y-%m-%d"),
            ])

            # Write legs
            legs_writer = OptionLegsWriter()
            legs_writer.write(legs_df, mode="append")

            logger.info(
                f"Logged strategy execution: {symbol} {strategy_type} "
                f"(ID={new_id}, premium=${total_premium:.2f})"
            )

            return new_id

        except Exception as e:
            logger.error(f"Failed to log strategy execution: {e}", exc_info=True)
            return -1

    def _calculate_profit_loss(
        self,
        action: str,
        entry_price: float,
        exit_price: float,
        quantity: int
    ) -> float:
        """
        Calculate profit/loss for a leg.

        Args:
            action: BUY or SELL
            entry_price: Entry price
            exit_price: Exit price
            quantity: Number of contracts

        Returns:
            Profit/loss in dollars
        """
        if action == 'SELL':
            # Credit strategy: profit = entry - exit
            profit_per_contract = (entry_price - exit_price) * 100
        else:
            # Debit strategy: profit = exit - entry
            profit_per_contract = (exit_price - entry_price) * 100

        return profit_per_contract * quantity


# =============================================================================
# Convenience Functions
# =============================================================================

def get_repository() -> StrategyRepository:
    """Get a StrategyRepository instance (convenience function)."""
    return StrategyRepository()
