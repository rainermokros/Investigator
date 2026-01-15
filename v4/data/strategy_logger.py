"""
V4 Strategy Logger

Logs strategy executions and option legs to database with lineage tracking.

Lineage:
    strategy_executions.ml_probability → daily_predictions table
    option_legs.strategy_execution_id → parent strategy

Usage:
    from v4.data.strategy_logger import StrategyLogger

    logger = StrategyLogger()
    execution_id = logger.log_strategy_execution(
        execution_date='2024-01-15',
        symbol='SPY',
        ml_probability=0.75,
        strategy_type='CALL_SPREAD',
        oca_group='OCA_12345',
        legs=[...]
    )
"""

import sqlite3
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path


class StrategyLogger:
    """
    Log strategy executions and option legs to database with lineage tracking.

    Provides methods for:
    - Logging strategy executions with parent-child relationship
    - Retrieving legs by execution ID
    - Retrieving executions by date
    - Querying open positions

    Attributes:
        db_path: Path to SQLite database
    """

    def __init__(self, db_path: str = 'db/sentiment_data.db'):
        """
        Initialize strategy logger.

        Args:
            db_path: Path to SQLite database file

        Example:
            >>> logger = StrategyLogger()
            >>> execution_id = logger.log_strategy_execution(...)
        """
        self.db_path = db_path
        import logging
        self.logger = logging.getLogger(__name__)

    def log_strategy_execution(
        self,
        execution_date: str,
        symbol: str,
        ml_probability: float,
        strategy_type: str,
        oca_group: str,
        legs: List[Dict[str, Any]]
    ) -> int:
        """
        Log strategy execution and its legs to database.

        Creates parent record in strategy_executions and child records
        in option_legs within a transaction. Rolls back on error.

        Args:
            execution_date: YYYY-MM-DD format
            symbol: SPY, QQQ, IWM
            ml_probability: 0.0-1.0 (from Phase 5 daily_predictions)
            strategy_type: IRON_CONDOR, CALL_SPREAD, PUT_SPREAD
            oca_group: OCA group ID from Phase 2 execution
            legs: List of leg dictionaries with:
                - leg_number (int)
                - action (str): BUY, SELL
                - right (str): PUT, CALL
                - strike (float)
                - expiration (str): YYYY-MM-DD
                - dte (int): days to expiration
                - premium (float): premium received/paid
                - quantity (int): number of contracts
                - delta (float): optional
                - gamma (float): optional
                - theta (float): optional
                - vega (float): optional

        Returns:
            strategy_execution_id (primary key of parent record)

        Raises:
            Exception: If database operation fails (transaction rolled back)

        Example:
            >>> legs = [
            ...     {
            ...         'leg_number': 1,
            ...         'action': 'SELL',
            ...         'right': 'CALL',
            ...         'strike': 455.0,
            ...         'expiration': '2024-02-15',
            ...         'dte': 35,
            ...         'premium': 1.50,
            ...         'quantity': 1,
            ...         'delta': 0.25,
            ...         'gamma': 0.02,
            ...         'theta': -0.05,
            ...         'vega': 0.15
            ...     },
            ...     {...}
            ... ]
            >>> execution_id = logger.log_strategy_execution(
            ...     execution_date='2024-01-15',
            ...     symbol='SPY',
            ...     ml_probability=0.75,
            ...     strategy_type='CALL_SPREAD',
            ...     oca_group='OCA_12345',
            ...     legs=legs
            ... )
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Calculate total premium (net credit)
            # SELL legs add premium, BUY legs subtract premium
            total_premium = sum(
                leg['premium'] * leg['quantity'] if leg['action'] == 'SELL'
                else -leg['premium'] * leg['quantity']
                for leg in legs
            )

            # Insert strategy execution (parent)
            cursor.execute('''
                INSERT INTO strategy_executions
                (execution_date, symbol, ml_probability, strategy_type, oca_group, total_premium, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                execution_date,
                symbol,
                ml_probability,
                strategy_type,
                oca_group,
                total_premium,
                'OPEN'
            ))

            strategy_execution_id = cursor.lastrowid

            # Insert option legs (children)
            for leg in legs:
                cursor.execute('''
                    INSERT INTO option_legs
                    (strategy_execution_id, leg_number, action, right, strike, expiration,
                     dte_entry, entry_price, premium, current_premium, quantity, delta, vega, theta, gamma, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    strategy_execution_id,
                    leg['leg_number'],
                    leg['action'],
                    leg['right'],
                    leg['strike'],
                    leg.get('expiration', ''),
                    leg['dte'],
                    leg['premium'],  # entry_price = premium for new legs
                    leg['premium'],
                    leg['premium'],  # current_premium = premium for new legs
                    leg.get('quantity', 1),
                    leg.get('delta', 0.0),
                    leg.get('vega', 0.0),
                    leg.get('theta', 0.0),
                    leg.get('gamma', 0.0),
                    'OPEN'
                ))

            conn.commit()
            return strategy_execution_id

        except Exception as e:
            conn.rollback()
            raise Exception(f"Failed to log strategy execution: {e}")
        finally:
            conn.close()

    def get_legs_by_execution(self, strategy_execution_id: int) -> List[Dict[str, Any]]:
        """
        Retrieve all legs for a strategy execution.

        Args:
            strategy_execution_id: Primary key of strategy_executions record

        Returns:
            List of leg dictionaries ordered by leg_number

        Example:
            >>> legs = logger.get_legs_by_execution(123)
            >>> for leg in legs:
            ...     print(f"Leg {leg['leg_number']}: {leg['action']} {leg['right']} @ {leg['strike']}")
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT
                leg_number, action, right, strike, expiration, dte_entry,
                entry_price, premium, quantity, exit_price, exit_date,
                exit_reason, profit_loss, delta, vega, theta, gamma, status, order_id
            FROM option_legs
            WHERE strategy_execution_id = ?
            ORDER BY leg_number
        ''', (strategy_execution_id,))

        rows = cursor.fetchall()
        conn.close()

        columns = [
            'leg_number', 'action', 'right', 'strike', 'expiration', 'dte_entry',
            'entry_price', 'premium', 'quantity', 'exit_price', 'exit_date',
            'exit_reason', 'profit_loss', 'delta', 'vega', 'theta', 'gamma', 'status', 'order_id'
        ]

        return [dict(zip(columns, row)) for row in rows]

    def get_executions_by_date(self, execution_date: str) -> List[Dict[str, Any]]:
        """
        Retrieve all strategy executions for a date.

        Args:
            execution_date: YYYY-MM-DD format

        Returns:
            List of execution dictionaries ordered by id

        Example:
            >>> executions = logger.get_executions_by_date('2024-01-15')
            >>> for ex in executions:
            ...     print(f"{ex['strategy_type']} on {ex['symbol']}: {ex['ml_probability']}")
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT
                id, execution_date, symbol, ml_probability, strategy_type,
                oca_group, total_premium, status, created_at
            FROM strategy_executions
            WHERE execution_date = ?
            ORDER BY id
        ''', (execution_date,))

        rows = cursor.fetchall()
        conn.close()

        columns = [
            'id', 'execution_date', 'symbol', 'ml_probability', 'strategy_type',
            'oca_group', 'total_premium', 'status', 'created_at'
        ]

        return [dict(zip(columns, row)) for row in rows]

    def get_open_positions(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Retrieve all open strategy executions.

        Args:
            symbol: Optional symbol filter (SPY, QQQ, IWM)

        Returns:
            List of open execution dictionaries

        Example:
            >>> open_positions = logger.get_open_positions(symbol='SPY')
            >>> print(f"Open SPY positions: {len(open_positions)}")
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        if symbol:
            cursor.execute('''
                SELECT
                    id, execution_date, symbol, ml_probability, strategy_type,
                    oca_group, total_premium, status, created_at
                FROM strategy_executions
                WHERE status = 'OPEN' AND symbol = ?
                ORDER BY execution_date DESC
            ''', (symbol,))
        else:
            cursor.execute('''
                SELECT
                    id, execution_date, symbol, ml_probability, strategy_type,
                    oca_group, total_premium, status, created_at
                FROM strategy_executions
                WHERE status = 'OPEN'
                ORDER BY execution_date DESC
            ''')

        rows = cursor.fetchall()
        conn.close()

        columns = [
            'id', 'execution_date', 'symbol', 'ml_probability', 'strategy_type',
            'oca_group', 'total_premium', 'status', 'created_at'
        ]

        return [dict(zip(columns, row)) for row in rows]

    def update_leg_exit(
        self,
        leg_id: int,
        exit_price: float,
        exit_date: str,
        exit_reason: str
    ) -> None:
        """
        Update leg with exit information.

        Args:
            leg_id: Primary key of option_legs record
            exit_price: Price at exit
            exit_date: YYYY-MM-DD format
            exit_reason: TP, SL, DTE, DELTA, MANUAL

        Example:
            >>> logger.update_leg_exit(
            ...     leg_id=456,
            ...     exit_price=0.20,
            ...     exit_date='2024-01-20',
            ...     exit_reason='TP'
            ... )
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Get entry details for P&L calculation
        cursor.execute('''
            SELECT entry_price, premium, action, quantity
            FROM option_legs
            WHERE id = ?
        ''', (leg_id,))

        row = cursor.fetchone()
        if not row:
            conn.close()
            raise ValueError(f"Leg ID {leg_id} not found")

        entry_price, premium, action, quantity = row

        # Calculate P&L
        # SELL: profit = entry_price - exit_price
        # BUY: profit = exit_price - entry_price
        if action == 'SELL':
            profit_loss = (entry_price - exit_price) * quantity * 100
        else:  # BUY
            profit_loss = (exit_price - entry_price) * quantity * 100

        # Update leg
        cursor.execute('''
            UPDATE option_legs
            SET exit_price = ?,
                exit_date = ?,
                exit_reason = ?,
                profit_loss = ?,
                status = 'CLOSED',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (exit_price, exit_date, exit_reason, profit_loss, leg_id))

        conn.commit()
        conn.close()

    def close_strategy_execution(self, strategy_execution_id: int) -> None:
        """
        Close strategy execution (all legs must be closed first).

        Args:
            strategy_execution_id: Primary key of strategy_executions record

        Example:
            >>> logger.close_strategy_execution(123)
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Check if all legs are closed
        cursor.execute('''
            SELECT COUNT(*)
            FROM option_legs
            WHERE strategy_execution_id = ? AND status = 'OPEN'
        ''', (strategy_execution_id,))

        open_legs = cursor.fetchone()[0]
        if open_legs > 0:
            conn.close()
            raise ValueError(
                f"Cannot close execution: {open_legs} legs still open"
            )

        # Close execution
        cursor.execute('''
            UPDATE strategy_executions
            SET status = 'CLOSED'
            WHERE id = ?
        ''', (strategy_execution_id,))

        conn.commit()
        conn.close()

    def update_option_leg_order_ids(
        self,
        strategy_execution_id: int,
        order_ids: List[str]
    ) -> bool:
        """
        Update option_legs with IB order IDs after execution.

        Links each leg with its corresponding IB order ID to enable
        order tracking and audit trail.

        Args:
            strategy_execution_id: Parent execution ID
            order_ids: List of IB order IDs (one per leg, in order)

        Returns:
            True if updated successfully

        Example:
            >>> success = logger.update_option_leg_order_ids(
            ...     strategy_execution_id=123,
            ...     order_ids=['12345', '12346', '12347', '12348']
            ... )
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Update each leg with corresponding order_id
            for leg_number, order_id in enumerate(order_ids, start=1):
                cursor.execute('''
                    UPDATE option_legs
                    SET order_id = ?
                    WHERE strategy_execution_id = ?
                    AND leg_number = ?
                ''', (order_id, strategy_execution_id, leg_number))

            conn.commit()
            self.logger.info(
                f"Updated {len(order_ids)} option_legs with order IDs "
                f"for strategy_execution_id={strategy_execution_id}"
            )
            return True

        except Exception as e:
            conn.rollback()
            self.logger.error(f"Failed to update order IDs: {e}")
            return False
        finally:
            conn.close()
