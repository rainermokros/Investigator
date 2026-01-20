# SQLite to Delta Lake Migration Plan

**Date:** 2026-01-19
**Status:** Partially Complete - Action Required

## Executive Summary

**Current State:**
- Market/ML data (option_snapshots, market_data_daily, predictions) **already in Delta Lake**
- Trading/Execution data (strategy_executions, option_legs) **still in SQLite**
- V5 Caretaker still reads from V4's SQLite database for position monitoring

**Migration Status:**

| Table | SQLite Rows | Delta Lake Rows | Status |
|-------|-------------|-----------------|---------|
| option_snapshots | 195 | 574 | ✓ Migrated (Delta has newer data) |
| market_data_daily | 537,728 | 1,613,185 | ✓ Migrated |
| daily_predictions | 60 | 61 | ✓ Migrated |
| **strategy_executions** | **0** | **N/A** | ❌ NOT in Delta Lake |
| **option_legs** | **0** | **N/A** | ❌ NOT in Delta Lake |

**Critical Issue:** V5 Caretaker depends on V4's SQLite `strategy_executions` and `option_legs` tables to monitor open positions. These tables are NOT in Delta Lake.

---

## Problem Analysis

### Why V5 Still Uses SQLite

The V5 Caretaker Bot (`v5/caretaker/caretaker_bot.py`) currently:

1. **Reads open positions** from V4's SQLite database:
   ```python
   self.v4_logger = StrategyLogger(v4_db_path)  # V4's StrategyLogger
   open_positions = self.v4_logger.get_open_positions()
   ```

2. **Logs decisions and snapshots** to V4's SQLite database:
   ```python
   self.v4_logger.log_position_snapshot(snapshot)
   self.v4_logger.update_position_status(execution_id, new_status)
   ```

3. **V4's StrategyLogger is tightly coupled to SQLite**:
   - Uses `sqlite3` directly
   - Hardcoded SQL queries
   - No abstraction layer for alternative storage

### Two Categories of Data

#### 1. Market/ML Data (✓ Already Migrated)
- `option_snapshots` - Historical options data
- `market_data_daily` - Daily OHLCV bars
- `predictions` - ML predictions
- **Status:** In Delta Lake at `v5/data/lake/`
- **Usage:** ML pipelines, feature engineering, backtesting

#### 2. Trading/Execution Data (❌ Still in SQLite)
- `strategy_executions` - Parent table for strategies
- `option_legs` - Child table for individual legs
- **Status:** Only in SQLite at `db/sentiment_data.db`
- **Usage:** Caretaker position monitoring, trading operations

---

## Migration Strategy

### Phase 1: Add Delta Lake Tables for Trading Data ⚠️ HIGH PRIORITY

**Goal:** Migrate `strategy_executions` and `option_legs` to Delta Lake.

**Steps:**

1. **Create Delta Lake schemas:**
   ```python
   # v5/utils/delta_writer.py - Add new writers

   class StrategyExecutionsWriter(DeltaLakeWriter):
       def __init__(self):
           schema = pa.schema([
               ('id', pa.int64()),
               ('execution_date', pa.date32()),
               ('symbol', pa.string()),
               ('ml_probability', pa.float64()),
               ('strategy_type', pa.string()),
               ('oca_group', pa.string()),
               ('total_premium', pa.float64()),
               ('status', pa.string()),
               ('created_at', pa.timestamp('ns')),
           ])
           super().__init__(
               table_path=DELTA_TABLES["strategy_executions"],
               schema=schema,
               partition_by=["execution_date"],
               z_order_by=["symbol", "status"],
           )

   class OptionLegsWriter(DeltaLakeWriter):
       def __init__(self):
           schema = pa.schema([
               ('id', pa.int64()),
               ('strategy_execution_id', pa.int64()),
               ('leg_number', pa.int32()),
               ('action', pa.string()),
               ('right', pa.string()),
               ('strike', pa.decimal128(10, 3)),
               ('expiration', pa.date32()),
               ('dte_entry', pa.int32()),
               ('entry_price', pa.float64()),
               ('premium', pa.float64()),
               ('quantity', pa.int32()),
               ('exit_price', pa.float64()),
               ('exit_date', pa.date32()),
               ('exit_reason', pa.string()),
               ('profit_loss', pa.float64()),
               ('delta', pa.float64()),
               ('vega', pa.float64()),
               ('theta', pa.float64()),
               ('gamma', pa.float64()),
               ('current_premium', pa.float64()),  # Added for monitoring
               ('status', pa.string()),
               ('created_at', pa.timestamp('ns')),
               ('updated_at', pa.timestamp('ns')),
           ])
           super().__init__(
               table_path=DELTA_TABLES["option_legs"],
               schema=schema,
               partition_by=["status"],
               z_order_by=["strategy_execution_id"],
           )
   ```

2. **Update constants.py:**
   ```python
   DELTA_TABLES = {
       "option_snapshots": V5_LAKE_DIR / "option_snapshots",
       "market_data_daily": V5_LAKE_DIR / "market_data_daily",
       "features_normalized": V5_LAKE_DIR / "features_normalized",
       "features_technical": V5_LAKE_DIR / "features_technical",
       "predictions": V5_LAKE_DIR / "predictions",
       "strategy_executions": V5_LAKE_DIR / "strategy_executions",  # NEW
       "option_legs": V5_LAKE_DIR / "option_legs",                  # NEW
   }
   ```

3. **Create migration script:**
   ```python
   # v5/pipelines/migrate_trading_data.py
   # Migrate strategy_executions and option_legs from SQLite to Delta Lake
   ```

---

### Phase 2: Create V5 Data Access Layer ⚠️ HIGH PRIORITY

**Goal:** Replace V4's StrategyLogger with a V5 Delta Lake-based reader/writer.

**Steps:**

1. **Create V5 StrategyRepository:**
   ```python
   # v5/data/strategy_repository.py

   import polars as pl
   import deltalake as dl
   from typing import List, Dict, Any, Optional
   from pathlib import Path

   class StrategyRepository:
       """
       V5 Strategy Repository using Delta Lake.

       Replaces V4's StrategyLogger (SQLite-based).
       """

       def __init__(self, lake_dir: Path):
           self.lake_dir = lake_dir

       def get_open_positions(self) -> List[Dict[str, Any]]:
           """Get all open strategy executions with legs."""
           dt_executions = dl.DeltaTable(
               str(self.lake_dir / "strategy_executions")
           )
           dt_legs = dl.DeltaTable(str(self.lake_dir / "option_legs"))

           # Read open executions
           executions_df = pl.from_pandas(
               dt_executions.to_pandas(filters="status = 'OPEN'")
           )

           # Read all legs
           legs_df = pl.from_pandas(dt_legs.to_pandas())

           # Join executions with legs
           result = []
           for exec_row in executions_df.iter_rows(named=True):
               execution_id = exec_row['id']
               legs = legs_df.filter(
                   pl.col("strategy_execution_id") == execution_id
               )

               result.append({
                   "id": execution_id,
                   "symbol": exec_row['symbol'],
                   "strategy_type": exec_row['strategy_type'],
                   "total_premium": exec_row['total_premium'],
                   "execution_date": exec_row['execution_date'],
                   "legs": legs.to_dicts(),
               })

           return result

       def log_position_snapshot(self, snapshot: PositionSnapshot) -> None:
           """Log position snapshot (for tracking UPL, Greeks over time)."""
           # Create snapshots table if needed
           # Write to Delta Lake
           pass

       def update_position_status(
           self,
           execution_id: int,
           new_status: str,
           exit_reason: Optional[str] = None
       ) -> None:
           """Update strategy execution status."""
           dt = dl.DeltaTable(
               str(self.lake_dir / "strategy_executions")
           )

           # Use Delta Lake's merge/update (or delete + insert)
           # For simplicity: delete old record, insert updated record
           pass
   ```

2. **Update CaretakerBot to use V5 repository:**
   ```python
   # v5/caretaker/caretaker_bot.py

   from v5.data.strategy_repository import StrategyRepository

   class CaretakerBot:
       def __init__(self, lake_dir: Path, config: Dict[str, Any], ...):
           # Replace V4's StrategyLogger with V5's StrategyRepository
           self.strategy_repo = StrategyRepository(lake_dir)
           # ...

       def _get_open_positions(self) -> List[Dict[str, Any]]:
           """Get open positions from Delta Lake."""
           return self.strategy_repo.get_open_positions()
   ```

---

### Phase 3: Update V4 Execution to Write to Delta Lake ⚠️ MEDIUM PRIORITY

**Goal:** When V4 executes strategies, write to Delta Lake instead of SQLite.

**Files to Update:**
- `v4/execution/transactional_executor.py` - Write executions to Delta Lake
- `v4/data/strategy_logger.py` - Update to write to Delta Lake (or replace with V5 version)

**Approach:**
- Keep V4's SQLite as backup/fallback
- Write to both SQLite AND Delta Lake during transition
- Once stable, remove SQLite writes

---

### Phase 4: Deprecate SQLite ⚠️ LOW PRIORITY

**Goal:** Remove all SQLite dependencies from V5.

**Steps:**

1. **Archive V4's SQLite database:**
   ```bash
   mv db/sentiment_data.db archive/sentiment_data_backup_$(date +%Y%m%d).db
   ```

2. **Update all imports:**
   - Remove `from v4.data.strategy_logger import StrategyLogger`
   - Use `from v5.data.strategy_repository import StrategyRepository`

3. **Update crontab:**
   - All scripts should use Delta Lake
   - No SQLite dependencies

---

## Implementation Order

### Week 1: Foundation
1. ✓ **Add Delta Lake schemas** for `strategy_executions` and `option_legs`
2. ✓ **Create migration script** to migrate existing data
3. ✓ **Run migration** to bootstrap Delta Lake tables

### Week 2: V5 Data Layer
4. ✓ **Create V5 StrategyRepository** with Delta Lake backend
5. ✓ **Update CaretakerBot** to use StrategyRepository
6. ✓ **Test Caretaker** with Delta Lake (dry-run mode)

### Week 3: V4 Integration
7. ✓ **Update V4 execution** to write to Delta Lake
8. ✓ **Test V4 → V5 integration** with live trading
9. ✓ **Monitor for issues** during trading week

### Week 4: Cleanup
10. ✓ **Archive SQLite database**
11. ✓ **Remove SQLite dependencies** from V5
12. ✓ **Update documentation**

---

## Risks and Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Data loss during migration | CRITICAL | Backup SQLite before migration; test migration on copy |
| Caretaker can't read positions | HIGH | Thorough testing before market open |
| V4 execution breaks | HIGH | Keep SQLite as fallback during transition |
| Performance degradation | MEDIUM | Benchmark Delta Lake vs SQLite; optimize partitions |
| Schema mismatch | MEDIUM | Use schema enforcement in Delta Lake |

---

## Testing Plan

### 1. Migration Testing
```bash
# Test migration on copy of SQLite
cp db/sentiment_data.db /tmp/test_db.db
python v5/pipelines/migrate_trading_data.py --sqlite-path /tmp/test_db.db

# Verify row counts match
python -c "
import sqlite3, deltalake, polars as pl

# SQLite counts
conn = sqlite3.connect('/tmp/test_db.db')
sqlite_counts = conn.execute('SELECT COUNT(*) FROM strategy_executions').fetchone()[0]

# Delta Lake counts
dt = deltalake.DeltaTable('v5/data/lake/strategy_executions')
delta_counts = len(pl.from_pandas(dt.to_pandas()))

assert sqlite_counts == delta_counts, f'Count mismatch: {sqlite_counts} vs {delta_counts}'
print('✓ Migration test passed')
"
```

### 2. Caretaker Testing
```bash
# Run caretaker in dry-run mode
python v5/scripts/run_caretaker.py --dry-run

# Verify it reads from Delta Lake
# Verify it doesn't write to SQLite
```

### 3. Integration Testing
```bash
# Execute a test trade in V4 (paper trading)
# Verify it writes to both SQLite AND Delta Lake
# Verify Caretaker can read the new position from Delta Lake
```

---

## Success Criteria

- [ ] All V5 code reads from Delta Lake (no SQLite dependencies)
- [ ] All V5 code writes to Delta Lake (no SQLite writes)
- [ ] Caretaker successfully monitors positions from Delta Lake
- [ ] V4 execution writes to Delta Lake
- [ ] No data loss during migration
- [ ] Performance acceptable (<1s for position reads)
- [ ] SQLite archived (not deleted)

---

## Next Steps

1. **Review this plan** with team/stakeholders
2. **Create Delta Lake schemas** for `strategy_executions` and `option_legs`
3. **Create migration script** for trading data
4. **Create V5 StrategyRepository** to replace V4's StrategyLogger
5. **Update CaretakerBot** to use Delta Lake

---

*Migration Plan: 2026-01-19*
*Status: Ready for Implementation*
*Priority: HIGH - V5 Caretaker depends on this*
