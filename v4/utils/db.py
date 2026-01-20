"""
Database connection utilities for v4 scripts.
Handles connection timeouts and retry logic for concurrent access.
"""

import sqlite3
import time
from pathlib import Path
from datetime import datetime, timedelta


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


# =============================================================================
# Job Coordination (Prevents race conditions between scripts)
# =============================================================================

def initialize_job_status_table(conn: sqlite3.Connection) -> None:
    """
    Create job_status table if it doesn't exist.

    This table tracks completion status of ETL jobs to prevent race conditions.

    Args:
        conn: Database connection
    """
    conn.execute("""
        CREATE TABLE IF NOT EXISTS job_status (
            job_name TEXT PRIMARY KEY,
            completion_date TEXT NOT NULL,
            completed_at TEXT NOT NULL,
            record_count INTEGER DEFAULT 0,
            status TEXT DEFAULT 'success'
        )
    """)
    conn.commit()


def mark_job_complete(
    job_name: str,
    completion_date: str,
    record_count: int = 0,
    db_path: str = TRADING_DB_PATH
) -> None:
    """
    Mark a job as complete for a given date.

    Args:
        job_name: Name of the job (e.g., 'fetch_daily_option_snapshots')
        completion_date: Date in ISO format (YYYY-MM-DD)
        record_count: Number of records processed
        db_path: Path to database
    """
    conn = get_connection(db_path)

    # Ensure table exists
    initialize_job_status_table(conn)

    # Insert or replace completion record
    conn.execute("""
        INSERT OR REPLACE INTO job_status (job_name, completion_date, completed_at, record_count, status)
        VALUES (?, ?, ?, ?, 'success')
    """, (job_name, completion_date, datetime.now().isoformat(), record_count))

    commit_with_retry(conn)
    conn.close()


def is_job_complete(
    job_name: str,
    completion_date: str,
    max_age_minutes: int = 30,
    db_path: str = TRADING_DB_PATH
) -> bool:
    """
    Check if a job has completed for a given date.

    Args:
        job_name: Name of the job to check
        completion_date: Date in ISO format (YYYY-MM-DD)
        max_age_minutes: Maximum age of completion in minutes (default 30)
                        - Prevents using stale data from previous days
        db_path: Path to database

    Returns:
        True if job completed recently, False otherwise
    """
    conn = get_connection(db_path)

    # Ensure table exists
    initialize_job_status_table(conn)

    # Query for completion record
    cursor = conn.execute("""
        SELECT completed_at, record_count
        FROM job_status
        WHERE job_name = ? AND completion_date = ?
    """, (job_name, completion_date))

    row = cursor.fetchone()
    conn.close()

    if not row:
        return False

    # Check completion time freshness
    completed_at = datetime.fromisoformat(row['completed_at'])
    age_minutes = (datetime.now() - completed_at).total_seconds() / 60

    if age_minutes > max_age_minutes:
        # Completion is too old, might be from yesterday
        return False

    return True


def get_job_status(
    job_name: str,
    completion_date: str,
    db_path: str = TRADING_DB_PATH
) -> dict:
    """
    Get detailed status for a job.

    Args:
        job_name: Name of the job
        completion_date: Date in ISO format (YYYY-MM-DD)
        db_path: Path to database

    Returns:
        Dict with status information or None if not found
    """
    conn = get_connection(db_path)

    # Ensure table exists
    initialize_job_status_table(conn)

    cursor = conn.execute("""
        SELECT job_name, completion_date, completed_at, record_count, status
        FROM job_status
        WHERE job_name = ? AND completion_date = ?
    """, (job_name, completion_date))

    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    return {
        'job_name': row['job_name'],
        'completion_date': row['completion_date'],
        'completed_at': row['completed_at'],
        'record_count': row['record_count'],
        'status': row['status']
    }
