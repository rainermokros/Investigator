"""
Database connection utilities for v4 scripts.
Handles connection timeouts and retry logic for concurrent access.
"""

import sqlite3
import time
from pathlib import Path


def get_connection(db_path: str, timeout: float = 30.0) -> sqlite3.Connection:
    """
    Get a database connection with extended timeout for concurrent access.

    Args:
        db_path: Path to SQLite database
        timeout: Timeout in seconds (default 30, increased from default 5)

    Returns:
        sqlite3.Connection object
    """
    conn = sqlite3.connect(db_path, timeout=timeout)
    conn.row_factory = sqlite3.Row  # Enable column access by name
    return conn


def execute_with_retry(
    conn: sqlite3.Connection,
    query: str,
    params: tuple = (),
    max_retries: int = 3,
    retry_delay: float = 1.0
):
    """
    Execute a database query with retry logic for locked database.

    Args:
        conn: Database connection
        query: SQL query to execute
        params: Query parameters
        max_retries: Maximum retry attempts (default 3)
        retry_delay: Delay between retries in seconds (default 1)

    Returns:
        Cursor object

    Raises:
        sqlite3.OperationalError: If database is still locked after retries
    """
    for attempt in range(max_retries):
        try:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return cursor
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e) and attempt < max_retries - 1:
                print(f"⚠️  Database locked, retry {attempt + 1}/{max_retries}...")
                time.sleep(retry_delay * (attempt + 1))  # Exponential backoff
            else:
                raise


def commit_with_retry(conn: sqlite3.Connection, max_retries: int = 3):
    """
    Commit transaction with retry logic for locked database.

    Args:
        conn: Database connection
        max_retries: Maximum retry attempts (default 3)

    Raises:
        sqlite3.OperationalError: If database is still locked after retries
    """
    for attempt in range(max_retries):
        try:
            conn.commit()
            return
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e) and attempt < max_retries - 1:
                print(f"⚠️  Database locked on commit, retry {attempt + 1}/{max_retries}...")
                time.sleep(1.0 * (attempt + 1))
            else:
                raise


# Export constants
DB_PATH = '/home/bigballs/project/bot/db/sentiment_data.db'
TRADING_DB_PATH = '/home/bigballs/project/bot/v4/data/trading.db'
