---
phase: 9-data-foundation
plan: 02
type: execute
depends_on: [9-01]
files_modified: [v6/src/v6/data/performance_metrics.py, v6/tests/data/test_performance_metrics.py]
---

<objective>
Create performance_metrics Delta Lake table to track strategy P&L, Greeks, DTE, and regime correlations.

Purpose: Record the performance outcomes of every strategy over time. This enables analysis of which strategies work best under which market regimes, providing the data foundation for regime-aware strategy optimization.

Output: Delta Lake table with strategy_id, timestamp, pnl_delta, greeks, DTE, regime_at_entry, and exit metadata. Includes persistence layer with daily rollup queries, unit tests, and regime correlation support.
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
@.planning/phases/8-futures-data-collection/8-01-SUMMARY.md

# Reuse patterns from Plan 9-01:
- Anti-join deduplication for idempotent writes
- Partitioning strategy (adapted for metrics: partition by strategy_id)
- DeltaLakeTable base class with reader/writer separation

# Performance data needs:
This table tracks what ACTUALLY happened (realized P&L, actual Greeks at close), not what was predicted. It's the ground truth for strategy evaluation.

# Key design decision:
- Daily snapshots (not intraday) - capture EOD state
- Link to entry_signals table via strategy_execution_id
- Include regime_at_entry for regime-performance correlation
</context>

<tasks>

<task type="auto">
  <name>Task 1: Create PerformanceMetricsTable with Delta Lake schema</name>
  <files>v6/src/v6/data/performance_metrics.py</files>
  <action>
Create PerformanceMetricsTable class following MarketRegimesTable pattern:

Schema fields:
- metric_id: string (unique, composite of strategy_execution_id + snapshot_date)
- strategy_execution_id: string (links to entry_signals table)
- strategy_type: string (e.g., "iron_condor", "call_spread", "put_spread")
- symbol: string (underlying, e.g., "SPY", "QQQ")
- snapshot_date: date32 (daily snapshot date)
- entry_date: date32 (when strategy was entered)
- DTE: int32 (days to expiration at snapshot)
- pnl_delta: float64 (unrealized + realized P&L since entry, in dollars)
- total_pnl: float64 (cumulative P&L for this execution)
- delta: float64 (portfolio delta at snapshot)
- gamma: float64 (portfolio gamma at snapshot)
- theta: float64 (portfolio theta at snapshot)
- vega: float64 (portfolio vega at snapshot)
- regime_at_entry: string (regime when strategy entered, for correlation)
- current_regime: string (regime at snapshot time, if available)
- exit_reason: string (NULL if open, "stop_loss", "take_profit", "dte_exit", "manual_close" if closed)
- exit_pnl: float64 (NULL if open, final realized P&L if closed)
- created_at: datetime64[ms] (row insertion time)

Table configuration:
- Partition by: strategy_type (enables efficient per-strategy queries)
- Z-order by: snapshot_date (for time-series analysis)
- Use Delta Lake format in v6/data/lake/performance_metrics/

Follow MarketRegimesTable pattern for table initialization and schema validation.
</action>
  <verify>
Table creates with correct schema, partitioning by strategy_type, Z-ordering by snapshot_date works
  </verify>
  <done>
PerformanceMetricsTable with daily performance tracking schema and time-series optimizations
</done>
</task>

<task type="auto">
  <name>Task 2: Implement metrics writer with daily snapshots</name>
  <files>v6/src/v6/data/performance_metrics.py</files>
  <action>
Create DeltaLakeMetricsWriter class following DeltaLakeRegimeWriter pattern:

Methods:
- __init__(table: PerformanceMetricsTable, buffer_size: int = 100)
- write_snapshot(metric: PerformanceMetricRecord) -> None
- write_exit(metric_id: str, exit_reason: str, exit_pnl: float) -> None (update closed position)
- _flush() -> None (batch write with deduplication)
- stop() -> None (flush buffer, close resources)

Anti-join deduplication:
- Read existing metric_ids for last 30 days (performance data queried less frequently)
- Filter out buffered records with metric_ids in existing set
- Write only new records

PerformanceMetricRecord dataclass:
- metric_id: str (f"{strategy_execution_id}_{snapshot_date.isoformat()}")
- strategy_execution_id: str
- strategy_type: str
- symbol: str
- snapshot_date: date
- entry_date: date
- DTE: int
- pnl_delta: float
- total_pnl: float
- delta, gamma, theta, vega: float
- regime_at_entry: str
- current_regime: Optional[str]
- exit_reason: Optional[str]
- exit_pnl: Optional[float]
- created_at: datetime

Special handling for exit updates:
- write_exit() should update existing row (not append)
- Use table.merge() with predicate to match metric_id and update exit_reason/exit_pnl
- This is different from deduplication (update existing, not filter new)

CRITICAL: Support both append (new snapshots) and update (exit events) operations.
</action>
  <verify>
Can write daily snapshots, duplicate snapshots deduplicated, exit updates correctly modify existing rows
  </verify>
  <done>
DeltaLakeMetricsWriter with snapshot writes, exit updates, and metric_id-based conflict detection
</done>
</task>

<task type="auto">
  <name>Task 3: Create metrics reader for strategy performance analysis</name>
  <files>v6/src/v6/data/performance_metrics.py</files>
  <action>
Create PerformanceDataReader class following RegimeDataReader pattern:

Methods:
- read_latest_metrics(strategy_execution_id: str) -> pl.DataFrame (all snapshots for execution)
- read_strategy_performance(strategy_type: str, start: date, end: date) -> pl.DataFrame (aggregate performance)
- read_regime_correlation(regime: str, strategy_type: Optional[str] = None) -> pl.DataFrame (performance by regime)
- calculate_daily_pnl(start: date, end: date) -> pl.DataFrame (daily P&L across all strategies)
- get_exit_statistics(start: date, end: date) -> pl.DataFrame (exit reasons distribution)

read_strategy_performance should:
- Group by strategy_execution_id
- Calculate: avg_pnl, max_pnl, min_pnl, total_trades, win_rate (exit_pnl > 0)
- Return summary statistics

read_regime_correlation should:
- Filter by regime_at_entry
- Group by strategy_type
- Calculate: avg_exit_pnl, win_rate, avg_duration_days
- Enable "which strategies work in which regimes" analysis

calculate_daily_pnl should:
- Coalesce by snapshot_date
- Sum pnl_delta across all open positions
- Return daily cumulative P&L curve

get_exit_statistics should:
- Count rows by exit_reason (excluding NULL)
- Calculate percentage distribution
- Filter by date range

All methods return polars DataFrames with appropriate column types.
</action>
  <verify>
Can read execution metrics, aggregate by strategy, correlate with regime, calculate daily P&L, analyze exit reasons
  </verify>
  <done>
PerformanceDataReader with strategy aggregation, regime correlation, daily P&L, and exit analysis
</done>
</task>

<task type="auto">
  <name>Task 4: Add unit tests for metrics persistence layer</name>
  <files>v6/tests/data/test_performance_metrics.py</files>
  <action>
Create comprehensive unit tests following test_market_regimes.py pattern:

Test cases (20 tests minimum):
- PerformanceMetricsTable tests (4 tests):
  * test_init_creates_table
  * test_init_reuses_existing_table
  * test_get_table
  * test_table_schema

- DeltaLakeMetricsWriter tests (10 tests):
  * test_write_single_snapshot
  * test_write_multiple_snapshots
  * test_idempotent_write (duplicate metric_ids deduplicated)
  * test_buffer_and_batch_write
  * test_write_exit_updates_existing (merge operation, not append)
  * test_write_exit_creates_if_missing (edge case handling)
  * test_buffer_auto_flush_on_size
  * test_buffer_auto_flush_on_time
  * test_empty_write
  * test_flush_on_stop

- PerformanceDataReader tests (6 tests):
  * test_read_latest_metrics
  * test_read_strategy_performance
  * test_read_regime_correlation
  * test_calculate_daily_pnl
  * test_get_exit_statistics
  * test_time_travel_queries

Use pytest fixtures for:
- Temporary table path
- Mock metric data (metric_factory with realistic Greeks/P&L)
- Date range fixtures

Follow test structure from test_market_regimes.py but add exit update test cases.
</action>
  <verify>
pytest tests/data/test_performance_metrics.py passes all tests (20+ tests, 0 failures)
  </verify>
  <done>
20 unit tests covering table creation, snapshot writes, exit updates, and performance queries
</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] Table schema matches requirements (metric_id, strategy_execution_id, Greeks, regime_at_entry, exit fields)
- [ ] Table is partitioned by strategy_type and Z-ordered by snapshot_date
- [ ] Anti-join deduplication prevents duplicate metric_ids
- [ ] Exit updates correctly modify existing rows (merge operation)
- [ ] Reader can aggregate by strategy, correlate with regime, calculate daily P&L
- [ ] All unit tests pass (pytest tests/data/test_performance_metrics.py)
- [ ] Supports both snapshot appends and exit updates (critical difference from regimes table)
</verification>

<success_criteria>

- PerformanceMetricsTable with daily performance tracking schema
- DeltaLakeMetricsWriter with snapshot writes and exit updates
- PerformanceDataReader with aggregation, regime correlation, and exit analysis
- 20+ unit tests passing
- Ready for regime-performance analysis in Phase 12 (Analytics & Insights)
  </success_criteria>

<output>
After completion, create `.planning/phases/9-data-foundation/9-02-SUMMARY.md`:

# Phase 9 Plan 2: Performance Metrics Table Summary

**Performance metrics Delta Lake table with daily P&L tracking, regime correlation, and exit analysis**

## Accomplishments

- PerformanceMetricsTable with strategy execution metrics, Greeks, and regime linkage
- DeltaLakeMetricsWriter with snapshot writes and exit updates (merge operations)
- PerformanceDataReader with aggregation, regime correlation, and exit statistics
- Unit tests covering all persistence and query operations

## Files Created/Modified

- `v6/src/v6/data/performance_metrics.py` - Metrics table, writer, and reader
- `v6/tests/data/test_performance_metrics.py` - Unit tests for metrics persistence
- Delta Lake table: `performance_metrics` partitioned by strategy_type

## Decisions Made

- Daily snapshots (not intraday) to balance storage and granularity
- Partitioned by strategy_type for efficient per-strategy queries
- Exit updates use merge (not deduplication) to update existing rows
- regime_at_entry stored for regime-performance correlation

## Issues Encountered

None expected if following Plan 9-01 patterns.

## Next Step

Ready for 9-03: Entry Signals Table
</output>
