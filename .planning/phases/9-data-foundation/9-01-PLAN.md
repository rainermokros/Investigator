---
phase: 9-data-foundation
plan: 01
type: execute
depends_on: []
files_modified: [v6/src/v6/data/market_regimes.py, v6/tests/data/test_market_regimes.py]
---

<objective>
Create market_regimes Delta Lake table to track regime state over time.

Purpose: Establish the foundational regime tracking table that records when regime transitions occur and what state the market is in. This is critical context for understanding strategy performance under different market conditions.

Output: Delta Lake table with regime_id, timestamp, regime_name, confidence_score, and metadata fields. Includes persistence layer with anti-join deduplication, unit tests, and integration with existing data infrastructure.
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
@.planning/phases/8-futures-data-collection/8-01-SUMMARY.md

# Key patterns from Phase 8 to reuse:
- Anti-join deduplication pattern (futures_persistence.py lines 95-110)
- DeltaLakeTable base class pattern
- Partitioned table structure for time-series queries
- Batch write with buffering for efficiency

# Market regime context:
Market regimes represent the prevailing market state (bullish, bearish, sideways, volatile) which affects strategy performance. Tracking regime transitions enables correlation analysis between market conditions and trading outcomes.
</context>

<tasks>

<task type="auto">
  <name>Task 1: Create MarketRegimesTable with Delta Lake schema</name>
  <files>v6/src/v6/data/market_regimes.py</files>
  <action>
Create MarketRegimesTable class following the FuturesSnapshotsTable pattern from Phase 8:

Schema fields:
- regime_id: string (unique identifier, composite of timestamp + regime_name)
- timestamp: datetime64[ms] (when regime was detected)
- regime_name: string (e.g., "bullish_trending", "bearish_volatile", "sideways_low_vol")
- confidence_score: float64 (0.0-1.0, how certain classifier is)
- detection_method: string (e.g., "hmm_classifier", "volatility_regime", "manual_override")
- metadata: struct (additional context: futures_signal, vix_level, put_call_ratio, etc.)
- created_at: datetime64[ms] (row insertion time)

Table configuration:
- Partition by: detection_method (not time - regimes are sparse events)
- Z-order by: timestamp (for range queries)
- Use Delta Lake format in v6/data/lake/market_regimes/

Reuse the DeltaLakeTable base class if it exists, otherwise follow the pattern:
- _create_table() with pyarrow schema
- get_table() returns deltalake.DeltaTable object
- Table path: v6/data/lake/market_regimes/

IMPORTANT: Use the same pattern as futures_persistence.py but adapted for regimes (partition by detection_method, not symbol).
</action>
  <verify>
Table creates successfully, schema validation passes, can instantiate MarketRegimesTable without errors
  </verify>
  <done>
MarketRegimesTable class created with correct schema, partitioning by detection_method, and Z-ordering on timestamp
</done>
</task>

<task type="auto">
  <name>Task 2: Implement regime writer with anti-join deduplication</name>
  <files>v6/src/v6/data/market_regimes.py</files>
  <action>
Create DeltaLakeRegimeWriter class following DeltaLakeFuturesWriter pattern:

Methods:
- __init__(table: MarketRegimesTable, buffer_size: int = 100)
- write_regime(regime: RegimeRecord) -> None (buffer or flush)
- _flush() -> None (batch write with deduplication)
- stop() -> None (flush buffer, close resources)

Anti-join deduplication (reuse pattern from futures_persistence.py:95-110):
1. Read existing regime_ids from table for last 7 days
2. Filter out buffered records with regime_ids in existing set
3. Write only new records using table.merge() or append
4. This makes writes idempotent (safe to retry)

Buffering behavior:
- Buffer up to buffer_size regimes before flushing
- Auto-flush if buffer time > 60 seconds
- Thread-safe for concurrent writes

RegimeRecord dataclass:
- regime_id: str (f"{timestamp.isoformat()}_{regime_name}")
- timestamp: datetime
- regime_name: str
- confidence_score: float
- detection_method: str
- metadata: dict
- created_at: datetime (set automatically)

CRITICAL: Copy the exact deduplication logic from futures_persistence.py but adapt for regime_id instead of (symbol, timestamp).
</action>
  <verify>
Can write regimes, duplicate writes are deduplicated, buffer flushes correctly, existing regimes not duplicated
  </verify>
  <done>
DeltaLakeRegimeWriter with buffering, anti-join deduplication, and regime_id-based conflict detection
</done>
</task>

<task type="auto">
  <name>Task 3: Create regime reader for time-series queries</name>
  <files>v6/src/v6/data/market_regimes.py</files>
  <action>
Create RegimeDataReader class following FuturesDataReader pattern:

Methods:
- read_latest_regime() -> Optional[RegimeRecord] (most recent regime)
- read_regimes_at_time(timestamp: datetime) -> List[RegimeRecord] (all regimes active at time)
- read_regime_history(start: datetime, end: datetime) -> pl.DataFrame (time range)
- detect_regime_transitions(start: datetime, end: datetime) -> pl.DataFrame (find regime changes)

Query optimizations:
- Use partition pruning (detection_method filter)
- Time-travel queries via version_as_of parameter
- Coalesce reads for performance

detect_regime_transitions should:
- Find rows where regime_name changes from previous row
- Return DataFrame with transition_time, from_regime, to_regime, confidence_delta
- Sort by timestamp ascending

Return format: polars DataFrame with columns matching schema (plus computed columns for transitions)

Reuse time-travel pattern from FuturesDataReader if applicable.
</action>
  <verify>
Can read latest regime, query historical regimes, detect transitions, time-travel works for version queries
  </verify>
  <done>
RegimeDataReader with latest/current queries, time-range filtering, and transition detection
</done>
</task>

<task type="auto">
  <name>Task 4: Add unit tests for regime persistence layer</name>
  <files>v6/tests/data/test_market_regimes.py</files>
  <action>
Create comprehensive unit tests following test_futures_persistence.py pattern:

Test cases (16 tests minimum):
- MarketRegimesTable tests (4 tests):
  * test_init_creates_table
  * test_init_reuses_existing_table
  * test_get_table
  * test_table_schema

- DeltaLakeRegimeWriter tests (8 tests):
  * test_write_single_regime
  * test_write_multiple_regimes
  * test_idempotent_write (duplicate regime_ids deduplicated)
  * test_buffer_and_batch_write
  * test_buffer_auto_flush_on_size
  * test_buffer_auto_flush_on_time
  * test_empty_write
  * test_flush_on_stop

- RegimeDataReader tests (4 tests):
  * test_read_latest_regime
  * test_read_regimes_at_time
  * test_read_regime_history
  * test_detect_regime_transitions

Use pytest fixtures for:
- Temporary table path (tmp_path fixture)
- Mock regime data (regime_factory fixture)
- Time-freezing (freezegun if needed)

Follow the exact test structure from test_futures_persistence.py but adapt for regimes.
</action>
  <verify>
pytest tests/data/test_market_regimes.py passes all tests (16+ tests, 0 failures)
  </verify>
  <done>
16 unit tests covering table creation, writer deduplication/buffering, and reader queries
</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] Table schema matches requirements (regime_id, timestamp, regime_name, confidence_score, detection_method, metadata, created_at)
- [ ] Table is partitioned by detection_method and Z-ordered by timestamp
- [ ] Anti-join deduplication prevents duplicate regime_ids
- [ ] Buffering works correctly (size and time-based flushing)
- [ ] Reader can query latest, historical, and detect transitions
- [ ] All unit tests pass (pytest tests/data/test_market_regimes.py)
- [ ] Code follows established patterns from Phase 8 (futures_persistence.py)
</verification>

<success_criteria>

- MarketRegimesTable with proper schema and partitioning
- DeltaLakeRegimeWriter with anti-join deduplication and buffering
- RegimeDataReader with query methods and transition detection
- 16+ unit tests passing
- No code duplication with futures_persistence.py (reuse patterns, don't copy-paste)
  </success_criteria>

<output>
After completion, create `.planning/phases/9-data-foundation/9-01-SUMMARY.md`:

# Phase 9 Plan 1: Market Regimes Table Summary

**Market regimes Delta Lake table with regime tracking, deduplication, and transition detection**

## Accomplishments

- MarketRegimesTable with regime_id, timestamp, regime_name, confidence_score schema
- DeltaLakeRegimeWriter with anti-join deduplication and buffering
- RegimeDataReader for queries and transition detection
- Unit tests covering all persistence operations

## Files Created/Modified

- `v6/src/v6/data/market_regimes.py` - Regime table, writer, and reader
- `v6/tests/data/test_market_regimes.py` - Unit tests for regime persistence
- Delta Lake table: `market_regimes` partitioned by detection_method

## Decisions Made

- Partitioned by detection_method (not time) because regime events are sparse
- Reused anti-join deduplication pattern from Phase 8 (proven, tested)
- Regime_id composite key (timestamp + regime_name) for uniqueness

## Issues Encountered

None expected if following Phase 8 patterns.

## Next Step

Ready for 9-02: Performance Metrics Table
</output>
