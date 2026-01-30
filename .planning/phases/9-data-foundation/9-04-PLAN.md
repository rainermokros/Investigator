---
phase: 9-data-foundation
plan: 04
type: execute
depends_on: [9-01, 9-02, 9-03]
files_modified: [v6/src/v6/data/upsert_operations.py, v6/tests/data/test_upsert_operations.py]
---

<objective>
Consolidate upsert patterns into reusable utilities and add integration tests.

Purpose: Extract the common anti-join deduplication pattern used across all three tables into a shared utility. Add integration tests that verify the complete data flow from signals → execution → performance metrics with proper regime correlation.

Output: Upsert utility module with reusable deduplication/update operations, integration test suite covering end-to-end data flow, and documentation of patterns for future table creation.
</objective>

<execution_context>
~/.claude/get-shit-done/workflows/execute-plan.md
./summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@.planning/phases/9-data-foundation/9-CONTEXT.md
@.planning/phases/9-data-foundation/9-01-SUMMARY.md
@.planning/phases/9-data-foundation/9-02-SUMMARY.md
@.planning/phases/9-data-foundation/9-03-SUMMARY.md
@.planning/phases/8-futures-data-collection/8-01-SUMMARY.md

# Code duplication detected:
All three tables (market_regimes, performance_metrics, entry_signals) use nearly identical anti-join deduplication logic. This should be extracted into a shared utility.

# Proven pattern from Phase 8:
The anti-join deduplication in futures_persistence.py (lines 95-110) is battle-tested. Extract this into a generic utility that all tables can use.

# Integration test requirements:
Need tests that verify:
1. Signal generation → entry_signals write
2. Execution → performance_metrics write with strategy_execution_id link
3. Daily snapshots → performance_metrics updates
4. Regime detection → market_regimes write
5. Cross-table queries: signals + metrics + regimes for complete analysis

# Future-proofing:
New tables (Phase 10: Strategy Intelligence, Phase 11: Execution Enhancements) will need the same upsert patterns. Make the utility generic and well-documented.
</context>

<tasks>

<task type="auto">
  <name>Task 1: Extract anti-join deduplication utility</name>
  <files>v6/src/v6/data/upsert_operations.py</files>
  <action>
Create upsert_operations.py module with reusable deduplication logic:

Class: AntiJoinDeduplicator

Methods:
- __init__(table: DeltaTable, id_column: str, lookback_days: int = 7)
- deduplicate(df: pl.DataFrame) -> pl.DataFrame (remove rows with existing ids)
- get_existing_ids(start_date: datetime, end_date: datetime) -> set[str] (read existing ids)
- filter_new_records(df: pl.DataFrame, existing_ids: set[str]) -> pl.DataFrame (anti-join)

Implementation:
```python
class AntiJoinDeduplicator:
    """
    Generic anti-join deduplication for Delta Lake tables.

    Prevents duplicate writes by filtering out records whose IDs already exist
    in the table. This makes writes idempotent (safe to retry).

    Pattern proven in Phase 8 futures data collection.
    """
    def __init__(self, table: DeltaTable, id_column: str, lookback_days: int = 7):
        self.table = table
        self.id_column = id_column
        self.lookback_days = lookback_days

    def deduplicate(self, df: pl.DataFrame) -> pl.DataFrame:
        """Remove records with IDs that already exist in the table."""
        existing_ids = self.get_existing_ids()
        return self.filter_new_records(df, existing_ids)

    def get_existing_ids(self) -> set[str]:
        """Read existing IDs from the last N days."""
        end_date = datetime.now()
        start_date = end_date - timedelta(days=self.lookback_days)

        # Read table, filter by date, extract ID column
        df = self.table.to_pyarrow_table().to_pandas()
        df['created_at'] = pd.to_datetime(df['created_at'])
        df = df[df['created_at'] >= start_date]

        return set(df[self.id_column].tolist())

    def filter_new_records(self, df: pl.DataFrame, existing_ids: set[str]) -> pl.DataFrame:
        """Anti-join: keep only records with IDs not in existing set."""
        return df.filter(~pl.col(self.id_column).is_in(existing_ids))
```

Use polars for DataFrame operations (consistent with Phase 8).
</action>
  <verify>
Can instantiate AntiJoinDeduplicator, deduplicate removes existing IDs, filter_new_records works correctly
  </verify>
  <done>
AntiJoinDeduplicator utility with configurable id_column and lookback_days
</done>
</task>

<task type="auto">
  <name>Task 2: Extract merge update utility</name>
  <files>v6/src/v6/data/upsert_operations.py</files>
  <action>
Add MergeUpdater class to upsert_operations.py:

Class: MergeUpdater

Methods:
- __init__(table: DeltaTable, id_column: str)
- update_records(df: pl.DataFrame, update_columns: list[str]) -> None (merge existing rows)
- _build_merge_condition(id_value: str) -> str (Delta Lake merge predicate)

Implementation:
```python
class MergeUpdater:
    """
    Merge updater for Delta Lake tables.

    Updates existing rows by matching on ID column and merging in new column values.
    Used for exit events (performance_metrics) and execution tracking (entry_signals).
    """
    def __init__(self, table: DeltaTable, id_column: str):
        self.table = table
        self.id_column = id_column

    def update_records(self, df: pl.DataFrame, update_columns: list[str]) -> None:
        """
        Merge new data into existing rows.

        Args:
            df: DataFrame with records to update (must contain id_column)
            update_columns: List of column names to update in existing rows
        """
        for row in df.iter_rows(named=True):
            id_value = row[self.id_column]
            condition = f"{self.id_column} = '{id_value}'"

            # Build update dict: {col: new_value}
            updates = {col: row[col] for col in update_columns}

            # Merge using deltalake API
            self.table.merge(
                source=pl.DataFrame([row]),
                predicate=condition,
                source_alias="source",
                target_alias="target"
            ).when_matched_update(set=updates).execute()

    def _build_merge_condition(self, id_value: str) -> str:
        """Build SQL predicate for merge operation."""
        return f"{self.id_column} = '{id_value}'"
```

Key difference from AntiJoinDeduplicator:
- Anti-join: filters NEW records (prevents duplicates)
- Merge: updates EXISTING records (modifies data)

Both support idempotent operations but for different use cases.
</action>
  <verify>
Can update existing rows, merge modifies only specified columns, idempotent (re-running with same data doesn't change result)
  </verify>
  <done>
MergeUpdater utility with column-specific merge operations
</done>
</task>

<task type="auto">
  <name>Task 3: Refactor existing tables to use upsert utilities</name>
  <files>v6/src/v6/data/market_regimes.py, v6/src/v6/data/performance_metrics.py, v6/src/v6/data/entry_signals.py</files>
  <action>
Refactor DeltaLakeRegimeWriter, DeltaLakeMetricsWriter, and DeltaLakeSignalWriter to use the new utilities:

For each writer class:
1. Import AntiJoinDeduplicator and MergeUpdater from upsert_operations
2. Replace inline deduplication logic with AntiJoinDeduplicator instance
3. Replace inline merge logic with MergeUpdater instance
4. Remove code duplication (deduplicate/update methods now in utilities)
5. Keep buffer management logic (specific to each writer)
6. Update tests to ensure behavior unchanged (refactoring should be transparent)

Example refactoring for DeltaLakeRegimeWriter:
```python
# Before (inline deduplication):
existing_ids = set(table.to_pyarrow_table()[table.schema['regime_id'].name].to_pylist())
new_data = data.filter(~pl.col('regime_id').is_in(existing_ids))

# After (using utility):
deduplicator = AntiJoinDeduplicator(self.table, id_column='regime_id', lookback_days=7)
new_data = deduplicator.deduplicate(data)
```

Refactoring checklist:
- [ ] market_regimes.py uses AntiJoinDeduplicator (no merge updates)
- [ ] performance_metrics.py uses AntiJoinDeduplicator + MergeUpdater
- [ ] entry_signals.py uses AntiJoinDeduplicator + MergeUpdater
- [ ] All existing tests still pass (refactoring doesn't change behavior)
- [ ] Code reduced by ~40 lines per writer (deduplication extracted)

CRITICAL: Do not change the external API of writers. Only refactor internal implementation to use utilities.
</action>
  <verify>
All writers use upsert utilities, existing tests pass (no behavior changes), code duplication removed
  </verify>
  <done>
Market regimes, performance metrics, and entry signals writers all use shared upsert utilities
</done>
</task>

<task type="auto">
  <name>Task 4: Create integration tests for complete data flow</name>
  <files>v6/tests/data/test_upsert_operations.py</files>
  <action>
Create integration test suite that verifies end-to-end data flow:

Test cases (12 integration tests):

AntiJoinDeduplicator tests (4 tests):
- test_deduplicate_removes_existing_ids (basic functionality)
- test_deduplicate_keeps_new_ids (anti-join behavior)
- test_deduplicate_empty_input (edge case)
- test_deduplicate_lookback_days_respected (time window)

MergeUpdater tests (4 tests):
- test_update_records_modifies_existing (merge behavior)
- test_update_records_partial_columns (only specified columns updated)
- test_update_records_idempotent (re-running doesn't change result)
- test_update_records_nonexistent_id (graceful handling)

End-to-end integration tests (4 tests):
- test_signal_to_execution_flow (signal generation → execution tracking)
- test_execution_to_performance_flow (execution → daily snapshots → exit)
- test_regime_correlation_query (regimes + performance_metrics join)
- test_complete_audit_trail (signals + metrics + regimes full query)

Integration test setup:
```python
@pytest.fixture
def data_foundation(tmp_path):
    """Create all three tables for integration testing."""
    regimes_table = MarketRegimesTable(path=tmp_path / "regimes")
    metrics_table = PerformanceMetricsTable(path=tmp_path / "metrics")
    signals_table = EntrySignalsTable(path=tmp_path / "signals")

    return {
        "regimes": regimes_table,
        "metrics": metrics_table,
        "signals": signals_table,
        "regimes_writer": DeltaLakeRegimeWriter(regimes_table),
        "metrics_writer": DeltaLakeMetricsWriter(metrics_table),
        "signals_writer": DeltaLakeSignalWriter(signals_table),
    }
```

Integration tests should verify:
1. Data flows correctly between tables via foreign keys (strategy_execution_id)
2. Cross-table queries return correct joined data
3. Regime correlation analysis works (regime_at_entry → performance)
4. Audit trails are complete (signal → execution → outcome)

All integration tests use temporary tables (tmp_path fixture) for isolation.
</action>
  <verify>
pytest tests/data/test_upsert_operations.py passes all integration tests (12 tests, 0 failures)
  </verify>
  <done>
12 integration tests covering upsert utilities and end-to-end data flow
</done>
</task>

<task type="auto">
  <name>Task 5: Create documentation for upsert patterns</name>
  <files>v6/src/v6/data/upsert_operations.py</files>
  <action>
Add comprehensive docstrings and usage examples to upsert_operations.py:

Module docstring:
```python
"""
Upsert Operations for Delta Lake Tables

This module provides reusable utilities for idempotent write operations on Delta Lake tables:
- AntiJoinDeduplicator: Filter out duplicate records (prevents duplicate inserts)
- MergeUpdater: Update existing records (modifies specific columns)

Both operations support retry-safe writes - running the same data twice produces the same result.

Usage:
    # Deduplicate before inserting (prevents duplicate IDs)
    deduplicator = AntiJoinDeduplicator(table, id_column='regime_id', lookback_days=7)
    new_data = deduplicator.deduplicate(buffered_data)
    table.merge(source=new_data, ...).execute()

    # Update existing records (merge specific columns)
    updater = MergeUpdater(table, id_column='metric_id')
    updater.update_records(exit_data, update_columns=['exit_reason', 'exit_pnl'])

Pattern Provenance:
    - Anti-join deduplication: Phase 8 futures data collection (futures_persistence.py:95-110)
    - Merge updates: Phase 9 performance metrics and entry signals tables

When to use:
    - Use AntiJoinDeduplicator for append-only writes (regimes, signals, snapshots)
    - Use MergeUpdater for updates to existing rows (exit events, execution tracking)

Future tables:
    - New Delta Lake tables should reuse these utilities
    - Follow the same patterns: partition by categorical, Z-order by time
    - Use composite IDs for uniqueness: {timestamp}_{entity}_{hash}
"""
```

Class and method docstrings should include:
- Purpose (what problem does this solve?)
- Usage example (how to call it)
- Parameters (what inputs does it expect?)
- Returns (what does it output?)
- When to use (what scenarios is this for?)

Add examples section at module level showing:
1. Creating a new table with upsert utilities
2. Writing with deduplication (anti-join pattern)
3. Updating existing rows (merge pattern)
4. Cross-table queries (joining via foreign keys)

Documentation should enable future developers (or Claude in future phases) to create new tables following the same patterns without reading Phase 8/9 code.
</action>
  <verify>
Module docstring is comprehensive, class/method docstrings include usage examples, new table creation is documented
  </verify>
  <done>
Complete documentation of upsert patterns with examples for future table creation
</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] AntiJoinDeduplicator utility extracts deduplication logic from all three tables
- [ ] MergeUpdater utility extracts merge logic from performance_metrics and entry_signals
- [ ] All three table writers refactored to use utilities (no code duplication)
- [ ] Existing unit tests still pass (refactoring transparent to behavior)
- [ ] Integration tests verify end-to-end data flow
- [ ] Documentation includes usage examples and new table creation guide
- [ ] pytest tests/data/test_upsert_operations.py passes all 12 integration tests
</verification>

<success_criteria>

- Upsert utilities module with reusable deduplication and merge operations
- Code duplication removed from market_regimes, performance_metrics, entry_signals
- Integration test suite covering complete data flow (signals → execution → performance → regimes)
- Comprehensive documentation enabling future table creation
- All tests passing (unit tests for 3 tables + 12 integration tests)
- Phase 9 data foundation complete and production-ready
  </success_criteria>

<output>
After completion, create `.planning/phases/9-data-foundation/9-04-SUMMARY.md`:

# Phase 9 Plan 4: Upsert Operations Summary

**Reusable upsert utilities and integration tests for complete data flow**

## Accomplishments

- AntiJoinDeduplicator utility (extracted from Phase 8/9 tables)
- MergeUpdater utility (extracted from performance_metrics/entry_signals)
- Refactored all three table writers to use shared utilities
- Integration test suite covering end-to-end data flow
- Comprehensive documentation for future table creation

## Files Created/Modified

- `v6/src/v6/data/upsert_operations.py` - Upsert utilities with documentation
- `v6/src/v6/data/market_regimes.py` - Refactored to use AntiJoinDeduplicator
- `v6/src/v6/data/performance_metrics.py` - Refactored to use both utilities
- `v6/src/v6/data/entry_signals.py` - Refactored to use both utilities
- `v6/tests/data/test_upsert_operations.py` - Integration tests for utilities and data flow

## Decisions Made

- Extract deduplication/merge into shared utilities (DRY principle)
- Integration tests verify cross-table queries and foreign key relationships
- Documentation enables future phases to create tables without reading this code
- All upsert operations are idempotent (safe to retry)

## Code Quality

- Reduced code duplication by ~120 lines (40 lines × 3 tables)
- External APIs unchanged (refactoring transparent to existing code)
- All existing tests still pass (backward compatible)
- Integration tests add coverage for end-to-end scenarios

## Issues Encountered

None expected - utilities are proven patterns extracted from working code.

## Next Phase Readiness

Phase 9 complete. Data foundation established with:
- market_regimes table (regime tracking and transitions)
- performance_metrics table (daily P&L, Greeks, regime correlation)
- entry_signals table (complete audit trail from signal to outcome)
- Upsert utilities (reusable for future tables)

Ready for Phase 10: Strategy Intelligence (using this data to make decisions)
</output>
