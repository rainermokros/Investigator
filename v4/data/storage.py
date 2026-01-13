"""
V4 Data Storage and Persistence

Handles database operations for trades, positions, and historical data.
Provides repository pattern for data access.

This module only handles data persistence - no business logic.

Usage:
    from v4.data.storage import TradeRepository, PositionRepository
    from v4.config import load_config

    config = load_config()
    trades = TradeRepository(config)
    positions = PositionRepository(config)
"""

import sqlite3
import logging
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
from pathlib import Path
from contextlib import contextmanager
import json

from v4.utils.logging_setup import get_logger
from v4.utils.errors import DatabaseError, DataError
from v4.config import Config


@contextmanager
def get_db_connection(db_path: str):
    """
    Context manager for database connections.

    Args:
        db_path: Path to database file

    Yields:
        sqlite3 connection with row factory

    Example:
        >>> with get_db_connection('v4/data/trades.db') as conn:
        ...     cursor = conn.cursor()
        ...     cursor.execute("SELECT * FROM trades")
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


class DatabaseInitializer:
    """
    Initializes database schema for V4.

    Creates tables and indexes if they don't exist.
    """

    def __init__(self, config: Config):
        """
        Initialize database manager.

        Args:
            config: V4 configuration object
        """
        self.config = config
        self.logger = get_logger(__name__)

    def ensure_directories(self) -> None:
        """Ensure database directories exist."""
        for db_path in [
            self.config.database.sentiment_db,  # Central database
            self.config.database.features_db,
            self.config.database.trades_db,
            self.config.database.positions_db,
            self.config.database.backtest_db
        ]:
            path = Path(db_path)
            path.parent.mkdir(parents=True, exist_ok=True)

        self.logger.info("Database directories ensured")

    def initialize_trades_database(self) -> None:
        """
        Initialize trades database schema.

        Creates trades table if it doesn't exist.

        Example:
            >>> initializer = DatabaseInitializer(config)
            >>> initializer.initialize_trades_database()
        """
        with get_db_connection(self.config.database.trades_db) as conn:
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS trades (
                    id TEXT PRIMARY KEY,
                    symbol TEXT NOT NULL,
                    action TEXT NOT NULL,
                    strike REAL NOT NULL,
                    expiration TEXT NOT NULL,
                    entry_date TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    quantity INTEGER DEFAULT 1,
                    dte_entry INTEGER NOT NULL,
                    zone TEXT,
                    probability REAL,
                    take_profit REAL,
                    stop_loss REAL,
                    delta_entry REAL,
                    vix_entry REAL,
                    underlying_price_entry REAL,
                    status TEXT NOT NULL,
                    exit_date TEXT,
                    exit_price REAL,
                    exit_reason TEXT,
                    unrealized_pnl REAL DEFAULT 0,
                    realized_pnl REAL DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Create indexes
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_trades_symbol
                ON trades(symbol)
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_trades_status
                ON trades(status)
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_trades_entry_date
                ON trades(entry_date)
            """)

            conn.commit()
            self.logger.info("Trades database initialized")

    def initialize_positions_database(self) -> None:
        """
        Initialize positions database schema.

        Creates positions table if it doesn't exist.

        Example:
            >>> initializer = DatabaseInitializer(config)
            >>> initializer.initialize_positions_database()
        """
        with get_db_connection(self.config.database.positions_db) as conn:
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS positions (
                    id TEXT PRIMARY KEY,
                    trade_id TEXT,
                    symbol TEXT NOT NULL,
                    action TEXT NOT NULL,
                    strike REAL NOT NULL,
                    expiration TEXT NOT NULL,
                    dte INTEGER NOT NULL,
                    current_price REAL,
                    current_delta REAL,
                    current_gamma REAL,
                    current_theta REAL,
                    current_vega REAL,
                    unrealized_pnl REAL DEFAULT 0,
                    unrealized_pnl_percent REAL DEFAULT 0,
                    last_updated TEXT,
                    FOREIGN KEY (trade_id) REFERENCES trades(id)
                )
            """)

            # Create indexes
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_positions_symbol
                ON positions(symbol)
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_positions_trade_id
                ON positions(trade_id)
            """)

            conn.commit()
            self.logger.info("Positions database initialized")

    def initialize_all_databases(self) -> None:
        """Initialize all database schemas."""
        self.ensure_directories()
        self.initialize_trades_database()
        self.initialize_positions_database()
        self.logger.info("All databases initialized")


class TradeRepository:
    """
    Repository for trade data access.

    Provides CRUD operations for trades.
    """

    def __init__(self, config: Config):
        """
        Initialize trade repository.

        Args:
            config: V4 configuration object
        """
        self.config = config
        self.logger = get_logger(__name__)

        # Ensure database exists
        initializer = DatabaseInitializer(config)
        initializer.initialize_trades_database()

    def save_trade(self, trade: Dict[str, Any]) -> str:
        """
        Save a new trade to database.

        Args:
            trade: Trade dictionary

        Returns:
            Trade ID

        Raises:
            DatabaseError: If save fails

        Example:
            >>> repo = TradeRepository(config)
            >>> trade_id = repo.save_trade({
            ...     'symbol': 'SPY',
            ...     'action': 'SELL_PUT',
            ...     'strike': 450,
            ...     ...
            ... })
        """
        try:
            with get_db_connection(self.config.database.trades_db) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    INSERT INTO trades (
                        id, symbol, action, strike, expiration, entry_date,
                        entry_price, quantity, dte_entry, zone, probability,
                        take_profit, stop_loss, delta_entry, vix_entry,
                        underlying_price_entry, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    trade.get('id'),
                    trade.get('symbol'),
                    trade.get('action'),
                    trade.get('strike'),
                    trade.get('expiration'),
                    trade.get('entry_date'),
                    trade.get('entry_price'),
                    trade.get('quantity', 1),
                    trade.get('dte_entry'),
                    trade.get('zone'),
                    trade.get('probability'),
                    trade.get('take_profit'),
                    trade.get('stop_loss'),
                    trade.get('delta_entry'),
                    trade.get('vix_entry'),
                    trade.get('underlying_price_entry'),
                    'OPEN'
                ))

                conn.commit()
                trade_id = trade.get('id', cursor.lastrowid)

                self.logger.info(f"Saved trade {trade_id}")
                return trade_id

        except sqlite3.Error as e:
            self.logger.error(f"Error saving trade: {e}")
            raise DatabaseError(f"Failed to save trade: {e}")

    def update_trade(
        self,
        trade_id: str,
        updates: Dict[str, Any]
    ) -> bool:
        """
        Update trade in database.

        Args:
            trade_id: Trade ID
            updates: Dictionary of fields to update

        Returns:
            True if successful

        Example:
            >>> repo.update_trade('TRADE_123', {
            ...     'current_price': 0.75,
            ...     'unrealized_pnl': 75.0
            ... })
        """
        try:
            with get_db_connection(self.config.database.trades_db) as conn:
                cursor = conn.cursor()

                # Build UPDATE statement
                set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
                values = list(updates.values()) + [datetime.now().isoformat(), trade_id]

                cursor.execute(f"""
                    UPDATE trades
                    SET {set_clause}, updated_at = ?
                    WHERE id = ?
                """, values)

                conn.commit()
                self.logger.debug(f"Updated trade {trade_id}")
                return True

        except sqlite3.Error as e:
            self.logger.error(f"Error updating trade {trade_id}: {e}")
            raise DatabaseError(f"Failed to update trade: {e}")

    def close_trade(
        self,
        trade_id: str,
        exit_price: float,
        exit_reason: str
    ) -> bool:
        """
        Close a trade in database.

        Args:
            trade_id: Trade ID
            exit_price: Exit price
            exit_reason: Reason for exit (TP, SL, Delta, DTE_21, etc.)

        Returns:
            True if successful

        Example:
            >>> repo.close_trade('TRADE_123', 0.75, 'TP')
        """
        updates = {
            'exit_price': exit_price,
            'exit_date': datetime.now().strftime('%Y-%m-%d'),
            'exit_reason': exit_reason,
            'status': 'CLOSED'
        }

        return self.update_trade(trade_id, updates)

    def get_trade(self, trade_id: str) -> Optional[Dict[str, Any]]:
        """
        Get trade by ID.

        Args:
            trade_id: Trade ID

        Returns:
            Trade dictionary or None
        """
        try:
            with get_db_connection(self.config.database.trades_db) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    SELECT * FROM trades WHERE id = ?
                """, (trade_id,))

                row = cursor.fetchone()

                if row:
                    return dict(row)
                return None

        except sqlite3.Error as e:
            self.logger.error(f"Error getting trade {trade_id}: {e}")
            return None

    def get_open_trades(self) -> List[Dict[str, Any]]:
        """
        Get all open trades.

        Returns:
            List of trade dictionaries

        Example:
            >>> trades = repo.get_open_trades()
            >>> print(len(trades))
            3
        """
        try:
            with get_db_connection(self.config.database.trades_db) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    SELECT * FROM trades WHERE status = 'OPEN'
                    ORDER BY entry_date DESC
                """)

                rows = cursor.fetchall()
                return [dict(row) for row in rows]

        except sqlite3.Error as e:
            self.logger.error(f"Error getting open trades: {e}")
            return []

    def get_closed_trades(
        self,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get closed trades.

        Args:
            limit: Maximum number of trades to return

        Returns:
            List of trade dictionaries
        """
        try:
            with get_db_connection(self.config.database.trades_db) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    SELECT * FROM trades
                    WHERE status = 'CLOSED'
                    ORDER BY exit_date DESC
                    LIMIT ?
                """, (limit,))

                rows = cursor.fetchall()
                return [dict(row) for row in rows]

        except sqlite3.Error as e:
            self.logger.error(f"Error getting closed trades: {e}")
            return []

    def get_trades_by_symbol(self, symbol: str) -> List[Dict[str, Any]]:
        """
        Get all trades for a symbol.

        Args:
            symbol: Underlying symbol

        Returns:
            List of trade dictionaries
        """
        try:
            with get_db_connection(self.config.database.trades_db) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    SELECT * FROM trades
                    WHERE symbol = ?
                    ORDER BY entry_date DESC
                """, (symbol,))

                rows = cursor.fetchall()
                return [dict(row) for row in rows]

        except sqlite3.Error as e:
            self.logger.error(f"Error getting trades for {symbol}: {e}")
            return []


class PositionRepository:
    """
    Repository for position data access.

    Provides CRUD operations for positions.
    """

    def __init__(self, config: Config):
        """
        Initialize position repository.

        Args:
            config: V4 configuration object
        """
        self.config = config
        self.logger = get_logger(__name__)

        # Ensure database exists
        initializer = DatabaseInitializer(config)
        initializer.initialize_positions_database()

    def save_position(self, position: Dict[str, Any]) -> str:
        """
        Save a position to database.

        Args:
            position: Position dictionary

        Returns:
            Position ID

        Example:
            >>> repo = PositionRepository(config)
            >>> pos_id = repo.save_position({
            ...     'id': 'POS_123',
            ...     'symbol': 'SPY',
            ...     'action': 'SELL_PUT',
            ...     'strike': 450,
            ...     ...
            ... })
        """
        try:
            with get_db_connection(self.config.database.positions_db) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    INSERT INTO positions (
                        id, trade_id, symbol, action, strike, expiration,
                        dte, current_price, current_delta, current_gamma,
                        current_theta, current_vega, unrealized_pnl,
                        unrealized_pnl_percent, last_updated
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    position.get('id'),
                    position.get('trade_id'),
                    position.get('symbol'),
                    position.get('action'),
                    position.get('strike'),
                    position.get('expiration'),
                    position.get('dte'),
                    position.get('current_price'),
                    position.get('current_delta'),
                    position.get('current_gamma'),
                    position.get('current_theta'),
                    position.get('current_vega'),
                    position.get('unrealized_pnl'),
                    position.get('unrealized_pnl_percent'),
                    datetime.now().isoformat()
                ))

                conn.commit()
                position_id = position.get('id')

                self.logger.info(f"Saved position {position_id}")
                return position_id

        except sqlite3.Error as e:
            self.logger.error(f"Error saving position: {e}")
            raise DatabaseError(f"Failed to save position: {e}")

    def update_position(
        self,
        position_id: str,
        updates: Dict[str, Any]
    ) -> bool:
        """
        Update position in database.

        Args:
            position_id: Position ID
            updates: Dictionary of fields to update

        Returns:
            True if successful
        """
        try:
            with get_db_connection(self.config.database.positions_db) as conn:
                cursor = conn.cursor()

                set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
                values = list(updates.values()) + [datetime.now().isoformat(), position_id]

                cursor.execute(f"""
                    UPDATE positions
                    SET {set_clause}, last_updated = ?
                    WHERE id = ?
                """, values)

                conn.commit()
                self.logger.debug(f"Updated position {position_id}")
                return True

        except sqlite3.Error as e:
            self.logger.error(f"Error updating position {position_id}: {e}")
            return False

    def get_open_positions(self) -> List[Dict[str, Any]]:
        """
        Get all open positions.

        Returns:
            List of position dictionaries
        """
        try:
            with get_db_connection(self.config.database.positions_db) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    SELECT p.*, t.entry_date, t.entry_price
                    FROM positions p
                    LEFT JOIN trades t ON p.trade_id = t.id
                    WHERE t.status = 'OPEN'
                    ORDER BY t.entry_date DESC
                """)

                rows = cursor.fetchall()
                return [dict(row) for row in rows]

        except sqlite3.Error as e:
            self.logger.error(f"Error getting open positions: {e}")
            return []
