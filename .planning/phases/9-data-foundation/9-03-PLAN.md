---
phase: 9-data-foundation
plan: 03
type: execute
depends_on: [9-01, 9-02]
files_modified: [v6/src/v6/data/entry_signals.py, v6/tests/data/test_entry_signals.py]
---

<objective>
Create entry_signals Delta Lake table to audit trade entry decisions with complete context.

Purpose: Provide a complete audit trail of every trading decision - what signals fired, what ML models said, what Greeks targets were set, and what the market conditions were. This enables tracing any trade back to its root cause.

Output: Delta Lake table with signal_id, timestamp, symbol, strategy_type, signal_strength, model_predictions, greeks_targets, and market_context. Includes persistence layer with signal deduplication, unit tests, and audit query support.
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
@.planning/phases/8-futures-data-collection/8-01-SUMMARY.md

# Critical audit trail requirement:
This table is the "why" behind every trade. If a position loses money, I need to be able to trace back to: What signals fired? What was the model confidence? What were the futures indicators? What was the regime?

# Link to other tables:
- strategy_execution_id links to performance_metrics (outcome)
- timestamp correlates with market_regimes (regime_at_entry)
- futures_lead_signal links to futures_snapshots (leading indicators)

# Reuse patterns from Plans 9-01 and 9-02:
- Anti-join deduplication for idempotent writes
- Partitioning by strategy_type (consistent with performance_metrics)
- DeltaLakeTable base class with reader/writer separation
</context>

<tasks>

<task type="auto">
  <name>Task 1: Create EntrySignalsTable with Delta Lake schema</name>
  <files>v6/src/v6/data/entry_signals.py</files>
  <action>
Create EntrySignalsTable class following PerformanceMetricsTable pattern:

Schema fields:
- signal_id: string (unique, composite of timestamp + symbol + strategy_type + hash)
- strategy_execution_id: string (links to performance_metrics, NULL if signal not executed)
- timestamp: datetime64[ms] (when signal was generated)
- symbol: string (underlying, e.g., "SPY", "QQQ")
- strategy_type: string (e.g., "iron_condor", "call_spread", "put_spread")
- signal_strength: float64 (0.0-1.0, combined strength of all signals)
- executed: boolean (did this signal result in a trade?)
- execution_timestamp: datetime64[ms] (NULL if not executed, when trade was placed)

# Model predictions (struct):
- model_probability: float64 (ML model win probability)
- model_regime: string (regime model predicted)
- model_confidence: float64 (how certain model is)

# Futures indicators (struct):
- es_change_1h: float64 (ES futures 1-hour change)
- es_change_24h: float64 (ES futures 24-hour change)
- nq_change_1h: float64 (NQ futures 1-hour change)
- nq_change_24h: float64 (NQ futures 24-hour change)
- futures_lead_signal: string ("bullish", "bearish", "neutral" based on futures)

# Market context (struct):
- current_regime: string (regime at signal time)
- vix_level: float64 (VIX if available)
- put_call_ratio: float64 (PCR if available)
- market_trend: string ("up", "down", "sideways")

# Greeks targets (struct):
- target_delta: float64 (desired delta at entry)
- target_theta: float64 (desired theta at entry)
- target_vega: float64 (desired vega at entry)
- dte_target: int (target days to expiration)

# Entry details (struct):
- entry_price: float64 (credit received or debit paid)
- margin_requirement: float64 (margin used)
- position_size: int (number of spreads)
- risk_amount: float64 (max loss)
- reward_amount: float64 (max gain)

- created_at: datetime64[ms] (row insertion time)

Table configuration:
- Partition by: strategy_type (consistent with performance_metrics)
- Z-order by: timestamp (for time-series audit queries)
- Use Delta Lake format in v6/data/lake/entry_signals/

Follow PerformanceMetricsTable pattern for table initialization.
</action>
  <verify>
Table creates with correct schema, struct fields properly nested, partitioning and Z-ordering configured
  </verify>
  <done>
EntrySignalsTable with complete audit trail schema including model predictions, futures indicators, and market context
</done>
</task>

<task type="auto">
  <name>Task 2: Implement signal writer with execution tracking</name>
  <files>v6/src/v6/data/entry_signals.py</files>
  <action>
Create DeltaLakeSignalWriter class following DeltaLakeMetricsWriter pattern:

Methods:
- __init__(table: EntrySignalsTable, buffer_size: int = 100)
- write_signal(signal: EntrySignalRecord) -> None (log generated signal)
- write_execution(signal_id: str, strategy_execution_id: str, execution_timestamp: datetime) -> None (update when executed)
- _flush() -> None (batch write with deduplication)
- stop() -> None (flush buffer, close resources)

Anti-join deduplication:
- Read existing signal_ids for last 7 days (signals are frequent events)
- Filter out buffered records with signal_ids in existing set
- Write only new records

EntrySignalRecord dataclass:
- signal_id: str (f"{timestamp.isoformat()}_{symbol}_{strategy_type}_{hash(predictions)}")
- strategy_execution_id: Optional[str]
- timestamp: datetime
- symbol: str
- strategy_type: str
- signal_strength: float
- executed: bool
- execution_timestamp: Optional[datetime]
- model_probability, model_regime, model_confidence: float/str
- es_change_1h, es_change_24h, nq_change_1h, nq_change_24h: float
- futures_lead_signal: str
- current_regime, vix_level, put_call_ratio, market_trend: float/str
- target_delta, target_theta, target_vega, dte_target: float/int
- entry_price, margin_requirement, position_size, risk_amount, reward_amount: float
- created_at: datetime

Special handling for execution updates:
- write_execution() updates existing row (sets executed=True, strategy_execution_id, execution_timestamp)
- Use table.merge() with predicate to match signal_id
- Similar to performance_metrics exit updates

signal_id hash calculation:
- Use hashlib.md5 on concatenated predictions + targets string
- Ensures identical signals generate identical signal_ids
- Prevents duplicate logging of same decision

CRITICAL: Support both append (new signals) and update (execution tracking) operations.
</action>
  <verify>
Can write signals, duplicate signals deduplicated, execution updates correctly mark signals as executed
  </verify>
  <done>
DeltaLakeSignalWriter with signal logging, execution updates, and signal_id-based deduplication
</done>
</task>

<task type="auto">
  <name>Task 3: Create signal reader for audit trail queries</name>
  <files>v6/src/v6/data/entry_signals.py</files>
  <action>
Create EntrySignalReader class following PerformanceDataReader pattern:

Methods:
- read_signal_audit_trail(strategy_execution_id: str) -> pl.DataFrame (complete signal history for execution)
- read_signals_by_date(start: datetime, end: datetime) -> pl.DataFrame (all signals in range)
- read_executed_vs_missed(start: datetime, end: datetime) -> pl.DataFrame (compare executed vs unexecuted)
- analyze_signal_effectiveness(start: datetime, end: datetime) -> pl.DataFrame (correlate signals with outcomes)
- read_futures_correlation(start: datetime, end: datetime) -> pl.DataFrame (futures lead vs signal accuracy)

read_signal_audit_trail should:
- Join with performance_metrics on strategy_execution_id
- Return: signal timestamp, model predictions, futures indicators, executed or not, outcome P&L if executed
- Enable "why did this trade happen?" queries

read_executed_vs_missed should:
- Count signals by executed flag
- Group by strategy_type, signal_strength bucket
- Calculate: total_signals, executed_count, execution_rate

analyze_signal_effectiveness should:
- Join executed signals with performance_metrics.exit_pnl
- Group by model_regime, futures_lead_signal, current_regime
- Calculate: avg_exit_pnl, win_rate, total_trades
- Enable "which signals work best?" analysis

read_futures_correlation should:
- Correlate futures_lead_signal with executed flag
- Calculate: when futures=bullish, how often bearish signals get executed?
- Detect if futures indicators are being used correctly

All methods return polars DataFrames with joined data from multiple tables.
</action>
  <verify>
Can read audit trail by execution_id, query signals by date, analyze execution rates, correlate signals with outcomes
  </verify>
  <done>
EntrySignalReader with audit queries, execution analysis, and signal-effectiveness correlation
</done>
</task>

<task type="auto">
  <name>Task 4: Add unit tests for signal persistence layer</name>
  <files>v6/tests/data/test_entry_signals.py</files>
  <action>
Create comprehensive unit tests following test_performance_metrics.py pattern:

Test cases (20 tests minimum):
- EntrySignalsTable tests (4 tests):
  * test_init_creates_table
  * test_init_reuses_existing_table
  * test_get_table
  * test_table_schema (including struct fields)

- DeltaLakeSignalWriter tests (10 tests):
  * test_write_single_signal
  * test_write_multiple_signals
  * test_idempotent_write (duplicate signal_ids deduplicated)
  * test_signal_id_hash_consistency (same inputs generate same signal_id)
  * test_buffer_and_batch_write
  * test_write_execution_updates_existing (merge operation)
  * test_write_execution_creates_if_missing
  * test_buffer_auto_flush_on_size
  * test_buffer_auto_flush_on_time
  * test_flush_on_stop

- EntrySignalReader tests (6 tests):
  * test_read_signal_audit_trail (joins with performance_metrics)
  * test_read_signals_by_date
  * test_read_executed_vs_missed
  * test_analyze_signal_effectiveness (requires fixtures for both signals and metrics)
  * test_read_futures_correlation
  * test_time_travel_queries

Use pytest fixtures for:
- Temporary table path
- Mock signal data (signal_factory with realistic model predictions and futures indicators)
- Mock performance metrics for join tests
- Date range fixtures

IMPORTANT: Test join queries require both entry_signals and performance_metrics fixtures to be set up.
</action>
  <verify>
pytest tests/data/test_entry_signals.py passes all tests (20+ tests, 0 failures)
  </verify>
  <done>
20 unit tests covering table creation, signal writes, execution updates, and audit trail queries
</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] Table schema matches requirements (signal_id, model predictions, futures indicators, market context, execution tracking)
- [ ] Table is partitioned by strategy_type and Z-ordered by timestamp
- [ ] Anti-join deduplication prevents duplicate signal_ids
- [ ] Execution updates correctly mark signals as executed (merge operation)
- [ ] Reader can query audit trails, analyze execution rates, correlate signals with outcomes
- [ ] All unit tests pass (pytest tests/data/test_entry_signals.py)
- [ ] Supports joins with performance_metrics for complete signal-to-outcome analysis
</verification>

<success_criteria>

- EntrySignalsTable with complete audit trail schema
- DeltaLakeSignalWriter with signal logging and execution tracking
- EntrySignalReader with audit queries and effectiveness analysis
- 20+ unit tests passing
- Complete traceability from signal → execution → outcome
  </success_criteria>

<output>
After completion, create `.planning/phases/9-data-foundation/9-03-SUMMARY.md`:

# Phase 9 Plan 3: Entry Signals Table Summary

**Entry signals Delta Lake table with complete audit trail from signal generation to execution outcome**

## Accomplishments

- EntrySignalsTable with model predictions, futures indicators, and market context
- DeltaLakeSignalWriter with signal logging and execution tracking
- EntrySignalReader with audit trail queries and effectiveness analysis
- Unit tests covering all persistence and audit operations

## Files Created/Modified

- `v6/src/v6/data/entry_signals.py` - Signals table, writer, and reader
- `v6/tests/data/test_entry_signals.py` - Unit tests for signals persistence
- Delta Lake table: `entry_signals` partitioned by strategy_type

## Decisions Made

- signal_id hash for deduplication (same predictions + targets = same signal)
- Partitioned by strategy_type (consistent with performance_metrics)
- Execution updates use merge to link signals to performance_metrics
- Complete context: model predictions, futures indicators, market regime, Greeks targets

## Issues Encountered

None expected if following Plans 9-01 and 9-02 patterns.

## Next Step

Ready for 9-04: Upsert Operations (consolidating deduplication patterns)
</output>
