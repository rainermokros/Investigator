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

# Import database utility for connection management
import sys
from pathlib import Path as PathLib
project_root = PathLib(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))
from v4.utils.db import get_connection, commit_with_retry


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
        legs: List[Dict[str, Any]],
        margin_used: Optional[float] = None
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
            margin_used: Real margin impact from IB's whatIfOrder API (optional)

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
        conn = get_connection(self.db_path)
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
                (execution_date, symbol, ml_probability, strategy_type, oca_group, total_premium, margin_used, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                execution_date,
                symbol,
                ml_probability,
                strategy_type,
                oca_group,
                total_premium,
                margin_used,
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

            commit_with_retry(conn)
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
        conn = get_connection(self.db_path)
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
        conn = get_connection(self.db_path)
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
        conn = get_connection(self.db_path)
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
        conn = get_connection(self.db_path)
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

        commit_with_retry(conn)
        conn.close()

    def close_strategy_execution(self, strategy_execution_id: int) -> None:
        """
        Close strategy execution (all legs must be closed first).

        Args:
            strategy_execution_id: Primary key of strategy_executions record

        Example:
            >>> logger.close_strategy_execution(123)
        """
        conn = get_connection(self.db_path)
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

        commit_with_retry(conn)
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
        conn = get_connection(self.db_path)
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

            commit_with_retry(conn)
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

    def get_open_strategies(self) -> List[Dict[str, Any]]:
        """
        Get all open strategies for assignment monitoring.

        Returns:
            List of open strategy dicts with id, symbol, legs, etc.

        Example:
            >>> open_strategies = logger.get_open_strategies()
            >>> for s in open_strategies:
            ...     print(f"Strategy {s['id']}: {s['symbol']}")
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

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

        strategies = []
        for row in rows:
            strategy = dict(zip(columns, row))
            # Get legs for this strategy
            strategy['legs'] = self.get_legs_by_execution(strategy['id'])
            strategies.append(strategy)

        return strategies

    def get_strategy_by_id(self, strategy_id: int) -> Optional[Dict[str, Any]]:
        """
        Get strategy by ID with legs.

        Args:
            strategy_id: Strategy execution ID

        Returns:
            Strategy dict with legs, or None if not found

        Example:
            >>> strategy = logger.get_strategy_by_id(123)
            >>> if strategy:
            ...     print(f"Strategy: {strategy['strategy_type']}")
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT
                id, execution_date, symbol, ml_probability, strategy_type,
                oca_group, total_premium, status, created_at
            FROM strategy_executions
            WHERE id = ?
        ''', (strategy_id,))

        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        columns = [
            'id', 'execution_date', 'symbol', 'ml_probability', 'strategy_type',
            'oca_group', 'total_premium', 'status', 'created_at'
        ]

        strategy = dict(zip(columns, row))
        # Get legs for this strategy
        strategy['legs'] = self.get_legs_by_execution(strategy_id)

        return strategy

    def update_strategy_status(
        self,
        strategy_id: int,
        status: str,
        close_reason: Optional[str] = None
    ) -> bool:
        """
        Update strategy status.

        Args:
            strategy_id: Strategy execution ID
            status: New status (CLOSED, CLOSED_ON_ASSIGNMENT, etc.)
            close_reason: Optional reason for closing

        Returns:
            True if updated successfully

        Example:
            >>> logger.update_strategy_status(
            ...     strategy_id=123,
            ...     status='CLOSED_ON_ASSIGNMENT',
            ...     close_reason='Assignment detected'
            ... )
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                UPDATE strategy_executions
                SET status = ?,
                    close_reason = COALESCE(?, close_reason)
                WHERE id = ?
            ''', (status, close_reason, strategy_id))

            commit_with_retry(conn)
            self.logger.info(
                f"Updated strategy {strategy_id} status to {status}: {close_reason}"
            )
            return True

        except Exception as e:
            conn.rollback()
            self.logger.error(f"Failed to update strategy status: {e}")
            return False
        finally:
            conn.close()

    # =============================================================================
    # V5 Caretaker Integration Methods
    # =============================================================================

    def update_current_premium_for_all_legs(
        self,
        strategy_execution_id: int,
        live_data: Dict[str, Any]
    ) -> bool:
        """
        Update current_premium for all legs in a strategy with live IB data.

        Called by caretaker after fetching live Greeks from IB.

        Args:
            strategy_execution_id: Parent strategy ID
            live_data: Dict with live premiums and Greeks per leg_id
                {
                    "leg_id_1": {"premium": 1.20, "delta": 0.25, ...},
                    "leg_id_2": {"premium": 0.80, "delta": -0.15, ...},
                    ...
                }

        Returns:
            True if updated successfully

        Example:
            >>> live_data = {
            ...     456: {"premium": 1.20, "delta": 0.25, "gamma": 0.02},
            ...     457: {"premium": 0.80, "delta": -0.15, "gamma": 0.02},
            ... }
            >>> logger.update_current_premium_for_all_legs(123, live_data)
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            for leg_id, leg_data in live_data.items():
                cursor.execute('''
                    UPDATE option_legs
                    SET current_premium = ?,
                        delta = ?,
                        gamma = ?,
                        theta = ?,
                        vega = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (
                    leg_data.get("premium", 0.0),
                    leg_data.get("delta", 0.0),
                    leg_data.get("gamma", 0.0),
                    leg_data.get("theta", 0.0),
                    leg_data.get("vega", 0.0),
                    leg_id,
                ))

            commit_with_retry(conn)
            self.logger.info(
                f"Updated current_premium for {len(live_data)} legs "
                f"in strategy {strategy_execution_id}"
            )
            return True

        except Exception as e:
            conn.rollback()
            self.logger.error(f"Failed to update current_premium: {e}")
            return False
        finally:
            conn.close()

    def log_snapshot(
        self,
        position: Dict[str, Any],
        live_data: Dict[str, Any],
        decision
    ) -> int:
        """
        Store monitoring snapshot in position_snapshots table.

        Called by caretaker after each monitoring cycle.

        Args:
            position: Position dict from V4 (id, symbol, strategy_type, etc.)
            live_data: Dict with aggregated live data
                {
                    "net_delta": 0.15,
                    "net_gamma": 0.05,
                    "net_theta": 5.0,
                    "net_vega": -0.50,
                    "iv_avg": 0.18,
                    "current_premium_net": 1.80,
                    "upl": 70.0,
                    "upl_percent": 28.0,
                    "dte": 30,
                    "legs_data": "[...]",  # JSON string
                }
            decision: Decision object from caretaker

        Returns:
            Snapshot record ID

        Example:
            >>> logger.log_snapshot(position, live_data, decision)
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            import json

            cursor.execute('''
                INSERT INTO position_snapshots (
                    strategy_execution_id, snapshot_timestamp, snapshot_date,
                    symbol, strategy_type, entry_date, total_premium_entry,
                    dte_current, current_premium_net, upl, upl_percent,
                    net_delta, net_gamma, net_theta, net_vega,
                    implied_volatility_avg, legs_data,
                    decision, decision_reason, triggered_rule
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                position['id'],
                decision.triggered_at.isoformat() if hasattr(decision, 'triggered_at') else datetime.now().isoformat(),
                datetime.now().strftime('%Y-%m-%d'),
                position['symbol'],
                position['strategy_type'],
                position.get('execution_date', ''),
                position.get('total_premium', 0.0),
                live_data.get('dte', 0),
                live_data.get('current_premium_net', 0.0),
                live_data.get('upl', 0.0),
                live_data.get('upl_percent', 0.0),
                live_data.get('net_delta', 0.0),
                live_data.get('net_gamma', 0.0),
                live_data.get('net_theta', 0.0),
                live_data.get('net_vega', 0.0),
                live_data.get('iv_avg', 0.0),
                json.dumps(live_data.get('legs', []), default=str),
                decision.action.value if hasattr(decision, 'action') else 'HOLD',
                decision.reason if hasattr(decision, 'reason') else '',
                decision.rule if hasattr(decision, 'rule') else 'none',
            ))

            snapshot_id = cursor.lastrowid
            commit_with_retry(conn)

            self.logger.debug(f"Logged snapshot {snapshot_id} for position {position['id']}")
            return snapshot_id

        except Exception as e:
            conn.rollback()
            self.logger.error(f"Failed to log snapshot: {e}")
            raise
        finally:
            conn.close()

    def log_decision(
        self,
        position: Dict[str, Any],
        decision,
        result
    ) -> int:
        """
        Store decision in position_decisions table.

        Called by caretaker after executing a non-HOLD decision.

        Args:
            position: Position dict from V4
            decision: Decision object from caretaker
            result: ExecutionResult object from caretaker

        Returns:
            Decision record ID

        Example:
            >>> logger.log_decision(position, decision, result)
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                INSERT INTO position_decisions (
                    decision_timestamp, decision_date, strategy_execution_id,
                    decision, decision_reason, triggered_rule,
                    symbol, strategy_type, dte_current, upl_percent,
                    net_delta, net_gamma, iv_change_percent,
                    action_taken, ib_order_ids, new_strategy_id,
                    success, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                decision.triggered_at.isoformat() if hasattr(decision, 'triggered_at') else datetime.now().isoformat(),
                datetime.now().strftime('%Y-%m-%d'),
                position['id'],
                decision.action.value if hasattr(decision, 'action') else 'HOLD',
                decision.reason if hasattr(decision, 'reason') else '',
                decision.rule if hasattr(decision, 'rule') else 'none',
                position['symbol'],
                position['strategy_type'],
                result.metadata.get('dte_current', 0) if hasattr(result, 'metadata') else 0,
                result.metadata.get('upl_percent', 0) if hasattr(result, 'metadata') else 0,
                result.metadata.get('net_delta', 0) if hasattr(result, 'metadata') else 0,
                result.metadata.get('net_gamma', 0) if hasattr(result, 'metadata') else 0,
                0.0,  # iv_change_percent (TODO: implement)
                result.action_taken if hasattr(result, 'action_taken') else '',
                ','.join(result.order_ids) if hasattr(result, 'order_ids') else '',
                result.new_strategy_id if hasattr(result, 'new_strategy_id') else None,
                result.success if hasattr(result, 'success') else False,
                result.error_message if hasattr(result, 'error_message') else None,
            ))

            decision_id = cursor.lastrowid
            commit_with_retry(conn)

            self.logger.info(f"Logged decision {decision_id} for position {position['id']}")
            return decision_id

        except Exception as e:
            conn.rollback()
            self.logger.error(f"Failed to log decision: {e}")
            raise
        finally:
            conn.close()

    def log_adjustment(
        self,
        strategy_execution_id: int,
        adjustment_type: str,
        reason: str,
        old_legs: List[Dict[str, Any]],
        old_premium: float,
        new_legs: Optional[List[Dict[str, Any]]] = None,
        new_premium: Optional[float] = None,
        ib_order_ids: Optional[str] = None,
        net_credit: Optional[float] = None
    ) -> int:
        """
        Log adjustment in adjustments_log table.

        Called by caretaker after executing a roll or hedge.

        Args:
            strategy_execution_id: Parent strategy ID
            adjustment_type: Type of adjustment (ROLL_UNTESTED, DELTA_HEDGE, etc.)
            reason: Reason for adjustment
            old_legs: List of old leg dicts (will be JSON serialized)
            old_premium: Premium before adjustment
            new_legs: Optional list of new leg dicts (for rolls)
            new_premium: Optional new premium (for rolls)
            ib_order_ids: Comma-separated IB order IDs
            net_credit: Net credit/debit from adjustment

        Returns:
            Adjustment record ID

        Example:
            >>> logger.log_adjustment(
            ...     strategy_execution_id=123,
            ...     adjustment_type="ROLL_UNTESTED",
            ...     reason="DTE roll from 8 to 45 days",
            ...     old_legs=[...],
            ...     old_premium=2.50,
            ...     new_legs=[...],
            ...     new_premium=2.80,
            ...     ib_order_ids="12345,12346,12347,12348",
            ...     net_credit=0.30,
            ... )
        """
        import json

        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                INSERT INTO adjustments_log (
                    strategy_execution_id, adjustment_type, reason,
                    old_legs, old_premium, new_legs, new_premium,
                    ib_order_ids, net_credit, outcome
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                strategy_execution_id,
                adjustment_type,
                reason,
                json.dumps(old_legs, default=str),
                old_premium,
                json.dumps(new_legs, default=str) if new_legs else None,
                new_premium,
                ib_order_ids,
                net_credit,
                'PENDING',  # Outcome - to be updated later
            ))

            adjustment_id = cursor.lastrowid
            commit_with_retry(conn)

            self.logger.info(f"Logged adjustment {adjustment_id} for strategy {strategy_execution_id}")
            return adjustment_id

        except Exception as e:
            conn.rollback()
            self.logger.error(f"Failed to log adjustment: {e}")
            raise
        finally:
            conn.close()

    def get_latest_snapshots(
        self,
        strategy_execution_id: Optional[int] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get latest position snapshots.

        Args:
            strategy_execution_id: Optional strategy ID filter
            limit: Maximum number of snapshots to return

        Returns:
            List of snapshot dicts

        Example:
            >>> snapshots = logger.get_latest_snapshots(strategy_execution_id=123)
            >>> for snap in snapshots:
            ...     print(f"{snap['snapshot_timestamp']}: UPL={snap['upl_percent']:.0f}%")
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        if strategy_execution_id:
            cursor.execute('''
                SELECT * FROM position_snapshots
                WHERE strategy_execution_id = ?
                ORDER BY snapshot_timestamp DESC
                LIMIT ?
            ''', (strategy_execution_id, limit))
        else:
            cursor.execute('''
                SELECT * FROM position_snapshots
                ORDER BY snapshot_timestamp DESC
                LIMIT ?
            ''', (limit,))

        rows = cursor.fetchall()
        conn.close()

        # Get column names from cursor description
        columns = [desc[0] for desc in cursor.description]

        return [dict(zip(columns, row)) for row in rows]

    def get_decisions_by_date(
        self,
        date_str: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get decisions for a specific date.

        Args:
            date_str: Date string (YYYY-MM-DD), defaults to today

        Returns:
            List of decision dicts

        Example:
            >>> decisions = logger.get_decisions_by_date('2024-01-15')
            >>> for d in decisions:
            ...     print(f"{d['decision']}: {d['decision_reason']}")
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        if date_str:
            cursor.execute('''
                SELECT * FROM position_decisions
                WHERE decision_date = ?
                ORDER BY decision_timestamp DESC
            ''', (date_str,))
        else:
            today = datetime.now().strftime('%Y-%m-%d')
            cursor.execute('''
                SELECT * FROM position_decisions
                WHERE decision_date = ?
                ORDER BY decision_timestamp DESC
            ''', (today,))

        rows = cursor.fetchall()
        conn.close()

        columns = [desc[0] for desc in cursor.description]

        return [dict(zip(columns, row)) for row in rows]
