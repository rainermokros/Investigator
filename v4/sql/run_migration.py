#!/usr/bin/env python3
"""Run SQL migrations for strategy tables."""

import sqlite3
import sys

def run_migration(db_path: str, sql_file: str):
    """Execute SQL migration file."""
    with open(sql_file, 'r') as f:
        sql = f.read()

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        cursor.executescript(sql)
        conn.commit()
        print(f"✓ Migration executed successfully: {sql_file}")

        # Verify tables created
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('strategy_executions', 'option_legs')")
        tables = [row[0] for row in cursor.fetchall()]
        print(f"✓ Tables created: {tables}")

        # Verify indexes
        cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='option_legs'")
        indexes = [row[0] for row in cursor.fetchall()]
        print(f"✓ Indexes on option_legs: {len(indexes)}")

    except Exception as e:
        conn.rollback()
        print(f"✗ Migration failed: {e}")
        sys.exit(1)
    finally:
        conn.close()

if __name__ == "__main__":
    db_path = "/home/bigballs/project/bot/db/sentiment_data.db"
    sql_file = "/home/bigballs/project/bot/v4/sql/init_strategy_tables.sql"
    run_migration(db_path, sql_file)
