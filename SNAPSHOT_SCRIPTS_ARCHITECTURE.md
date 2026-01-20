# Option Snapshot Scripts - Architecture and Deprecation Plan

## Overview

This document outlines the current state of option snapshot fetching scripts and provides a migration path for unifying and improving the architecture.

---

## Current State (Multiple Redundant Scripts)

### Active Scripts

| Script | Version | Status | Usage | Storage |
|--------|---------|--------|-------|---------|
| `v5/scripts/fetch_daily_option_snapshots.py` | V5 | **ACTIVE** | Crontab: 9:40 AM ET | SQLite (trading.db) |
| `v5/scripts/daily_refresh_and_predict.py` | V5 | **ACTIVE** | Called manually/cron | SQLite (trading.db) |

### Deprecated Scripts

| Script | Version | Status | Reason |
|--------|---------|--------|--------|
| `v4/scripts/fetch_daily_option_snapshots.py` | V4 | **DEPRECATED** | Superseded by V5 version |
| `v4/scripts/fetch_daily_option_snapshots_parallel.py` | V4 | **DEPRECATED** | Superseded by V5 version |
| `v5/scripts/fetch_daily_option_snapshots_async.py` | V5 | **DEPRECATED** | Duplicate logic, use main V5 script |

---

## Active Script Details

### `v5/scripts/fetch_daily_option_snapshots.py` (ACTIVE)

**Purpose:** Primary option chain snapshot fetcher

**Schedule:** 9:40 AM ET, Mon-Fri (via run_at_et.py wrapper)

**Features:**
- Fetches ATM ±3 strikes (focused capture)
- Retrieves Greeks, bid/ask, volume, OI
- Targets DTE ~45 days
- Stores in SQLite `option_snapshots` table
- Marks job complete (coordination with daily_rule_based_entry.py)
- Health check validation (minimum 24 contracts across 2 symbols)

**Integration Points:**
- → `v4/scripts/daily_rule_based_entry.py` (checks completion status)
- → `v5/scripts/run_caretaker.py` (uses data for monitoring)

**Crontab Entry:**
```bash
40 9 * * 1-5 /home/bigballs/miniconda3/envs/ib/bin/python -u /home/bigballs/project/bot/v5/scripts/run_at_et.py 9:40 /home/bigballs/project/bot/v5/scripts/fetch_daily_option_snapshots.py >> /home/bigballs/project/bot/v5/logs/data_refresh.log 2>&1
```

---

## Deprecated Script Details

### V4 Scripts (No longer maintained)

**v4/scripts/fetch_daily_option_snapshots.py**
- Legacy sequential version
- Uses ib_async with delays
- Superseded by V5 focused capture approach

**v4/scripts/fetch_daily_option_snapshots_parallel.py**
- Parallel/async version
- Faster but wider strike range (ATM ±15 to +30)
- Not integrated with V5 job coordination system

### V5 Async Script (Duplicate logic)

**v5/scripts/fetch_daily_option_snapshots_async.py**
- Alternative async implementation
- Redundant with main V5 script
- Not integrated with job coordination

---

## Storage Architecture

### Current: SQLite (v4/data/trading.db)

**Advantages:**
- Simple, embedded database
- Single-writer locking prevents concurrent writes
- ACID transactions ensure data integrity
- Sufficient for sequential ETL pipeline

**Limitations:**
- Single-writer lock blocks concurrent reads during writes
- No built-in time travel / versioning
- Manual cleanup needed for old data
- Not ideal for concurrent ML model training

**Tables:**
- `option_snapshots` - Daily option chain snapshots
- `job_status` - ETL job coordination (NEW: prevents race conditions)
- `strategy_executions` - Trade execution history
- `strategy_legs` - Individual legs of executed strategies

### Future Target: Delta Lake (v5/data/lake/)

**Advantages:**
- ACID transactions with concurrent readers/writers
- Time travel (query historical data versions)
- Automatic file cleanup with VACUUM
- Optimized for ML workloads (Parquet format)
- Schema enforcement and evolution
- Better compression (smaller storage)

**Migration Effort:** HIGH (2-3 days)
- Requires updating all database access code
- Need to migrate historical data
- Update ML training pipelines
- Update strategy builder and execution engines

---

## Job Coordination System

### Current Implementation (v4/utils/db.py)

**Table:** `job_status`

**Functions:**
- `mark_job_complete()` - Marks ETL job complete with timestamp
- `is_job_complete()` - Checks if job completed recently
- `get_job_status()` - Gets detailed job status

**Usage:**
1. `fetch_daily_option_snapshots.py` marks job complete after health check
2. `daily_rule_based_entry.py` checks completion before building strategies
3. Prevents race conditions (reading incomplete data)

**Benefits:**
- Eliminates dependency on scheduling time gaps
- Clear error messages when coordination fails
- Extensible to other ETL jobs

---

## Recommendations

### Immediate (Do Now)

1. **Deprecate Redundant Scripts**
   - Add deprecation notices to V4 scripts
   - Add deprecation notice to v5/scripts/fetch_daily_option_snapshots_async.py
   - Update documentation to clarify active vs deprecated

2. **Document Active Script**
   - Ensure V5 script is well-documented
   - Update crontab.txt with active script path

### Short Term (Next Sprint)

3. **Add Sentinel Files**
   - Create `.fetch_complete` file when job finishes
   - Provides filesystem-based coordination (backup to DB)

4. **Improve Error Handling**
   - Add retry logic for IB connection failures
   - Add fallback to cached data if fetch fails

### Medium Term (Next Phase)

5. **Migrate to Delta Lake**
   - Create migration script for historical data
   - Update all database access to use Delta Lake
   - Update ML pipelines
   - Remove SQLite dependency

6. **Unify Scripts**
   - Create single `option_data_manager.py` script
   - Support both snapshot and streaming modes
   - Unified error handling and logging

---

## Migration Plan: SQLite → Delta Lake

### Phase 1: Setup (1 day)

1. Install Delta Lake dependencies:
   ```bash
   pip install deltalake polars pyarrow
   ```

2. Create Delta Lake tables:
   ```python
   import deltalake as dl
   from pathlib import Path

   lake_dir = Path("/home/bigballs/project/bot/v5/data/lake")
   dt = dl.DeltaTable.create(lake_dir / "option_snapshots")
   ```

### Phase 2: Migration Script (0.5 day)

```python
def migrate_sqlite_to_deltalake():
    """Migrate historical data from SQLite to Delta Lake."""
    import sqlite3
    import polars as pl

    # Read from SQLite
    conn = sqlite3.connect("v4/data/trading.db")
    df = pl.read_database("SELECT * FROM option_snapshots", conn)

    # Write to Delta Lake
    df.write_delta("v5/data/lake/option_snapshots", mode="overwrite")
```

### Phase 3: Update Scripts (1-1.5 days)

**Scripts to update:**
- `v5/scripts/fetch_daily_option_snapshots.py` - Use Delta Lake for storage
- `v4/scripts/daily_rule_based_entry.py` - Read from Delta Lake
- `v5/caretaker/data_fetcher.py` - Use Delta Lake for queries
- `v4/utils/db.py` - Add Delta Lake utilities

**Example update:**
```python
# OLD (SQLite)
conn = get_connection(DB_PATH)
cursor = conn.execute("SELECT * FROM option_snapshots WHERE ...")

# NEW (Delta Lake)
import polars as pl
df = pl.read_delta("v5/data/lake/option_snapshots")
filtered = df.filter(pl.col("snapshot_date") == today)
```

### Phase 4: Testing (0.5 day)

- Verify data integrity (row counts match)
- Test concurrent access (multiple readers)
- Test time travel queries
- Performance benchmarks

---

## Blocking Issues

### Why SQLite → Delta Lake is Non-Trivial

1. **Code Impact:** ~20+ files read/write to SQLite
2. **Testing:** Need to verify all data pipelines
3. **Performance:** Delta Lake might be slower for small writes
4. **Dependencies:** Adds new dependencies (deltalake, polars)

### Recommended Approach

1. **Keep SQLite for now** - It's working and stable
2. **Add Delta Lake for ML workloads** - Parallel storage, not replacement
3. **Gradual migration** - Migrate one pipeline at a time
4. **A/B testing** - Run both in parallel during migration

---

## Summary

| Priority | Task | Effort | Status |
|----------|------|--------|--------|
| P0 | Add deprecation notices to redundant scripts | 1 hour | TODO |
| P0 | Document active script usage | 1 hour | TODO |
| P1 | Add sentinel file coordination | 2 hours | TODO |
| P2 | Migrate to Delta Lake | 2-3 days | DEFERRED |
| P2 | Unify snapshot scripts | 1 day | DEFERRED |

**Current Recommendation:**
- Keep existing SQLite architecture (stable, working)
- Focus on deprecating redundant scripts
- Plan Delta Lake migration for next phase

---

**Last Updated:** 2026-01-19
**Related:** #critical-fixes-production-readiness
