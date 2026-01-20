"""
V4 Position Monitor

Monitors open positions and auto-closes on TP/SL conditions.

Conditions:
    - TP (Take Profit): current_premium <= entry_premium * 0.20 (80% profit)
    - SL (Stop Loss): current_premium >= entry_premium * 2.0 (2x loss)
    - Time Exit: DTE <= 21 days

Note: Delta monitoring is informational only (no auto-close on delta)

Runs: Monday-Friday during market hours (9:30 AM - 4:00 PM ET)

Usage:
    from v4.execution.position_monitor import PositionMonitor
    from v4.config import Config
    from v4.data.strategy_logger import StrategyLogger

    config = Config()
    logger_db = StrategyLogger()
    monitor = PositionMonitor(config, logger_db)

    results = await monitor.check_and_close_positions(dry_run=False)
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import asyncio
import logging
import sqlite3
import time
from functools import wraps

from v4.config import Config
from v4.data.strategy_logger import StrategyLogger
from v4.execution.types import TradeParams

logger = logging.getLogger(__name__)


def retry_db_lock(max_retries: int = 5, initial_delay: float = 0.5, backoff_factor: float = 2.0):
    """
    Retry decorator for database operations that may fail with database is locked.

    Args:
        max_retries: Maximum number of retry attempts (default: 5)
        initial_delay: Initial delay in seconds before first retry (default: 0.5)
        backoff_factor: Multiplier for delay after each retry (default: 2.0)
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            delay = initial_delay
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except sqlite3.OperationalError as e:
                    last_exception = e
                    if 'database is locked' in str(e) and attempt < max_retries:
                        logger.warning(
                            f"Database locked in {func.__name__} (attempt {attempt + 1}/{max_retries + 1}). "
                            f"Retrying in {delay:.1f}s..."
                        )
                        time.sleep(delay)
                        delay *= backoff_factor
                    else:
                        # Either not a lock error or out of retries
                        raise
                except Exception as e:
                    # Non-database errors should be raised immediately
                    raise e

            # If we exhausted all retries, raise the last exception
            raise last_exception

        return wrapper
    return decorator


class PositionMonitor:
    """
    Monitor open positions and auto-close on TP/SL conditions.

    Conditions:
        - TP (Take Profit): current_premium <= entry_premium * 0.20 (80% profit)
        - SL (Stop Loss): current_premium >= entry_premium * 2.0 (2x loss)
        - Time Exit: DTE <= 21 days

    Note: Delta is tracked but does NOT trigger auto-close (informational only)

    Runs: Monday-Friday during market hours (9:30 AM - 4:00 PM ET)
    """

    def __init__(
        self,
        config: Config,
        strategy_logger: StrategyLogger,
        order_executor=None,
        tp_percent: float = 0.20,
        sl_multiplier: float = 2.0,
        min_dte: int = 21
    ):
        """
        Initialize position monitor.

        Args:
            config: V4 configuration object
            strategy_logger: Strategy logger instance
            order_executor: Optional order executor for closing positions
            tp_percent: Take profit threshold (default: 0.20 = 80% profit)
            sl_multiplier: Stop loss multiplier (default: 2.0 = 2x loss)
            min_dte: Minimum days to expiration (default: 21)

        Note: Delta is tracked for information but does NOT trigger auto-close

        Example:
            >>> monitor = PositionMonitor(config, logger_db)
            >>> results = await monitor.check_and_close_positions()
        """
        self.config = config
        self.logger_db = strategy_logger
        self.executor = order_executor

        # TP/SL parameters
        self.tp_percent = tp_percent  # Close at 80% profit
        self.sl_multiplier = sl_multiplier  # Close at 2x loss
        self.min_dte = min_dte  # Close if DTE <= 21 days

        self.logger = logger

    async def check_and_close_positions(
        self,
        dry_run: bool = False
    ) -> Dict[str, Any]:
        """
        Check all open positions and close those meeting TP/SL conditions.

        Args:
            dry_run: If True, check conditions but don't close

        Returns:
            {
                'positions_checked': int,
                'positions_closed': int,
                'close_reasons': {
                    'TP': int,  # Take profit
                    'SL_PREMIUM': int,  # Stop loss (premium)
                    'DTE': int  # Time exit
                },
                'errors': List[str]
            }

        Example:
            >>> results = await monitor.check_and_close_positions(dry_run=True)
            >>> print(f"Checked {results['positions_checked']} positions")
        """
        # Get all open positions
        open_positions = self._get_open_positions()

        results = {
            'positions_checked': len(open_positions),
            'positions_closed': 0,
            'close_reasons': {
                'TP': 0,
                'SL_PREMIUM': 0,
                'DTE': 0
            },
            'errors': []
        }

        for position in open_positions:
            try:
                # Check TP/SL conditions
                close_reason = self._check_exit_conditions(position)

                if close_reason:
                    logger.info(
                        f"Position {position['id']} meets {close_reason} condition. "
                        f"Symbol: {position['symbol']}, Strike: {position['strike']}, "
                        f"Entry: ${position['entry_price']:.2f}, Current: ${position['current_price']:.2f}"
                    )

                    if not dry_run:
                        # Close position
                        await self._close_position(position, close_reason)
                        results['positions_closed'] += 1
                        results['close_reasons'][close_reason] += 1
                    else:
                        logger.info(f"DRY RUN: Would close position {position['id']}")
                else:
                    logger.debug(
                        f"Position {position['id']} holds. "
                        f"Entry: ${position['entry_price']:.2f}, Current: ${position['current_price']:.2f}"
                    )

            except Exception as e:
                error_msg = f"Error checking position {position.get('id')}: {str(e)}"
                logger.error(error_msg)
                results['errors'].append(error_msg)

        # Log summary
        logger.info(
            f"Position check complete: {results['positions_checked']} checked, "
            f"{results['positions_closed']} closed"
        )

        return results

    @retry_db_lock(max_retries=5, initial_delay=0.5, backoff_factor=2.0)
    def _get_open_positions(self) -> List[Dict[str, Any]]:
        """
        Get all open positions from database.

        Returns:
            List of position dicts with keys:
                id, strategy_execution_id, leg_number, symbol, action, right,
                strike, expiration, entry_price, quantity, delta, dte_entry
        """
        # Query database directly to get leg IDs
        db_path = self.config.database.sentiment_db
        conn = sqlite3.connect(db_path, timeout=30.0)  # 30 second timeout
        cursor = conn.cursor()

        query = """
            SELECT
                ol.id,
                ol.strategy_execution_id,
                ol.leg_number,
                se.symbol,
                ol.action,
                ol.right,
                ol.strike,
                ol.expiration,
                ol.entry_price,
                ol.quantity,
                ol.delta,
                ol.dte_entry
            FROM option_legs ol
            JOIN strategy_executions se ON ol.strategy_execution_id = se.id
            WHERE ol.status = 'OPEN'
            ORDER BY se.symbol, ol.expiration
        """

        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()

        # Convert to list of dicts
        positions = []
        for row in rows:
            positions.append({
                'id': row[0],
                'strategy_execution_id': row[1],
                'leg_number': row[2],
                'symbol': row[3],
                'action': row[4],
                'right': row[5],
                'strike': row[6],
                'expiration': row[7],
                'entry_price': row[8],
                'quantity': row[9],
                'delta': row[10],
                'dte_entry': row[11]
            })

        # Add current market data to each position and update database
        # Skip positions with invalid expiration dates
        valid_positions = []
        for pos in positions:
            # Skip if expiration is missing or invalid
            if not pos['expiration'] or pos['expiration'] == '' or pos['expiration'] == 'Price:0.5':
                logger.warning(f"Skipping leg {pos['id']} - invalid expiration: {pos['expiration']}")
                continue

            try:
                current_price = self._get_current_premium(pos)
                pos['current_price'] = current_price
                pos['current_dte'] = self._calculate_dte(pos['expiration'])
                pos['current_delta'] = self._get_current_delta(pos)

                # Update current_premium in database for dashboard
                self._update_current_premium(pos['id'], current_price)

                valid_positions.append(pos)
            except Exception as e:
                logger.warning(f"Skipping leg {pos['id']} - error processing: {e}")
                continue

        return valid_positions

    @retry_db_lock(max_retries=5, initial_delay=0.5, backoff_factor=2.0)
    def _update_current_premium(self, leg_id: int, current_price: float):
        """Update current_premium in database for dashboard."""
        db_path = self.config.database.sentiment_db
        conn = sqlite3.connect(db_path, timeout=30.0)  # 30 second timeout
        cursor = conn.cursor()

        try:
            cursor.execute(
                'UPDATE option_legs SET current_premium = ? WHERE id = ?',
                (current_price, leg_id)
            )
            conn.commit()
        finally:
            conn.close()

    def _check_exit_conditions(self, position: Dict[str, Any]) -> Optional[str]:
        """
        Check if position meets any exit condition.

        Args:
            position: Position dict with entry_price, current_price, current_dte

        Returns:
            Exit reason ('TP', 'SL_PREMIUM', 'DTE') or None

        Note: Delta is tracked but does NOT trigger auto-close
        """
        entry_price = position['entry_price']
        current_price = position['current_price']
        current_dte = position['current_dte']

        # Take Profit: premium down to 20% of entry (80% profit)
        if current_price <= entry_price * self.tp_percent:
            return 'TP'

        # Stop Loss (Premium): premium up to 2x entry
        if current_price >= entry_price * self.sl_multiplier:
            return 'SL_PREMIUM'

        # Time Exit: DTE <= 21 days
        if current_dte <= self.min_dte:
            return 'DTE'

        # No exit condition met
        return None

    async def _close_position(
        self,
        position: Dict[str, Any],
        reason: str
    ) -> bool:
        """
        Close position by placing opposite order.

        Args:
            position: Position dict to close
            reason: Exit reason for logging

        Returns:
            True if closed successfully
        """
        # Determine opposite action
        opposite_action = 'SELL' if position['action'] == 'BUY' else 'BUY'

        logger.info(
            f"Closing position {position['id']} ({reason}). "
            f"Order: {opposite_action} {position['quantity']} {position['symbol']} "
            f"{position['strike']} {position['right']} {position['expiration']}"
        )

        # Create closing order (without 'right' parameter - not in TradeParams)
        closing_order = TradeParams(
            symbol=position['symbol'],
            action=opposite_action,
            strike=position['strike'],
            expiration=position['expiration'],
            dte=position.get('current_dte', 21),
            premium=position['current_price'],
            quantity=position['quantity'],
            order_type='MARKET'  # Use market order for quick exit
        )

        # TODO: Place closing order via executor
        # For now, just log to database as closed
        self._log_exit(position, reason, closing_price=position['current_price'])

        return True

    def _log_exit(
        self,
        position: Dict[str, Any],
        reason: str,
        closing_price: float
    ):
        """Log position exit to database using StrategyLogger."""
        # Calculate P&L for logging
        if position['action'] == 'SELL':
            profit_loss = (position['entry_price'] - closing_price) * position['quantity'] * 100
        else:  # BUY
            profit_loss = (closing_price - position['entry_price']) * position['quantity'] * 100

        # Use StrategyLogger's update_leg_exit method (no profit_loss parameter)
        self.logger_db.update_leg_exit(
            leg_id=position['id'],
            exit_price=closing_price,
            exit_date=datetime.now().strftime('%Y-%m-%d'),
            exit_reason=reason
        )

        logger.info(
            f"Logged exit for position {position['id']}: "
            f"P&L=${profit_loss:.2f}, Reason={reason}"
        )

    def _get_current_premium(self, position: Dict[str, Any]) -> float:
        """Get current option premium (mock for now)."""
        # TODO: Query IB for current market price
        # For now, simulate decay
        days_held = self._calculate_dte(position['expiration']) - position['dte_entry']
        decay_factor = 0.95 ** days_held  # 5% decay per day
        return position['entry_price'] * decay_factor

    def _get_current_delta(self, position: Dict[str, Any]) -> float:
        """Get current option delta (mock for now)."""
        # TODO: Query IB for current delta
        # For now, return original delta
        return position.get('delta', 0.0)

    def _calculate_dte(self, expiration: str) -> int:
        """Calculate days to expiration."""
        expiry_date = datetime.strptime(expiration, '%Y-%m-%d')
        today = datetime.now().date()
        return (expiry_date.date() - today).days
