"""
V5 Database Utilities

⚠️  TRANSITION STATE - V5 is migrating from SQLite to Delta Lake

Current state:
- V5 scripts use SQLite (via v4/utils/db.py) for backward compatibility
- V5 has Delta Lake infrastructure (delta_writer.py, delta_optimizer.py)
- Job coordination system tracks ETL completion

Migration plan:
- Phase 1: Use SQLite with job coordination (CURRENT)
- Phase 2: Migrate to Delta Lake for option_snapshots table
- Phase 3: Migrate strategy_executions to Delta Lake
- Phase 4: Remove SQLite dependency

See: SNAPSHOT_SCRIPTS_ARCHITECTURE.md for details
"""

import sys
from pathlib import Path

# Import from V4 (SQLite-based utilities for backward compatibility)
# This allows V5 scripts to work while we migrate to Delta Lake
_project_root = Path(__file__).parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from v4.utils.db import (
    get_connection,
    execute_with_retry,
    commit_with_retry,
    initialize_job_status_table,
    mark_job_complete,
    is_job_complete,
    get_job_status,
    DB_PATH as TRADING_DB_PATH
)

# Export V4 utilities for V5 scripts
__all__ = [
    'get_connection',
    'execute_with_retry',
    'commit_with_retry',
    'initialize_job_status_table',
    'mark_job_complete',
    'is_job_complete',
    'get_job_status',
    'TRADING_DB_PATH',
    'DB_PATH',
]

# V5-specific constants
DB_PATH = TRADING_DB_PATH  # Alias for consistency

# =============================================================================
# Delta Lake Migration Utilities (Future)
# =============================================================================

def get_delta_lake_path(table_name: str) -> Path:
    """
    Get Delta Lake table path for V5 data.

    Args:
        table_name: Name of the table (e.g., 'option_snapshots')

    Returns:
        Path to Delta Lake table directory

    Note:
        This is for future migration. Current V5 scripts use SQLite.
    """
    from v5.config.constants import DELTA_TABLES
    return DELTA_TABLES.get(table_name)


def migrate_to_delta_lake(table_name: str) -> bool:
    """
    Migrate SQLite table to Delta Lake.

    Args:
        table_name: Name of table to migrate

    Returns:
        True if migration successful

    TODO: Implement migration script
    """
    raise NotImplementedError(
        f"Delta Lake migration not yet implemented for {table_name}. "
        "See SNAPSHOT_SCRIPTS_ARCHITECTURE.md for migration plan."
    )
