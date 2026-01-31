---
phase: 8-futures-data-collection
plan: 01
type: execute
depends_on: []
files_modified: [v6/src/v6/config/futures_config.py, v6/src/v6/core/futures_fetcher.py, v6/src/v6/data/futures_persistence.py]
---

<objective>
Implement futures data collection system for ES, NQ, and RTY futures as leading indicators for entry signal prediction.

Purpose: Collect futures data (ES/NQ/RTY) to provide early market signals for trading decisions. Futures trade 23h/day vs 6.5h for equities, giving us pre-market and after-hours insights.

Output: Working futures data collection system with Delta Lake storage, ready for analysis.
</objective>

<execution_context>
@~/.claude/get-shit-done/workflows/execute-plan.md
@.planning/STATE.md
@.planning/phases/8-futures-data-collection/8-01-PLAN.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@v6/src/v6/utils/ib_connection.py
@v6/src/v6/data/delta_persistence.py
@v6/src/v6/core/decision_engine.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: Create futures configuration</name>
  <files>v6/src/v6/config/futures_config.py</files>
  <action>
    Create futures configuration dataclass with:
    - IB contract specifications for ES (E-mini S&P 500), NQ (E-mini Nasdaq 100), RTY (E-mini Russell 2000)
    - Exchange: CME (Chicago Mercantile Exchange)
    - Currency: USD
    - Continuous futures settings (auto-roll)
    - Data collection intervals: 1m snapshots, 5m aggregates
    - Field mappings: bid, ask, last, volume, change_1h, change_4h, change_overnight, change_daily
    - Connection settings (IB host/port for futures data)
  </action>
  <verify>Config dataclass loads without errors, all contract symbols defined (ES, NQ, RTY)</verify>
  <done>Futures configuration created with ES, NQ, RTY contract specs and data collection settings</done>
</task>

<task type="auto">
  <name>Task 2: Implement futures fetcher with IB subscription</name>
  <files>v6/src/v6/core/futures_fetcher.py</files>
  <action>
    Create FuturesFetcher class that:
    - Subscribes to real-time futures data using ib_async
    - Calculates change metrics (1h, 4h, overnight, daily) from historical price data
    - Handles futures contract rolling (continuous futures)
    - Manages subscription lifecycle (connect, subscribe, disconnect)
    - Fetches implied volatility if available
    - Returns standardized futures data snapshot
    - Uses existing IBConnectionManager from v6 for connection management
    - Error handling: retry on failure, log missing data, circuit breaker for repeated failures

    Methods:
    - subscribe_to_futures(symbols: List[str]) -> None
    - get_futures_snapshot(symbol: str) -> FuturesSnapshot
    - calculate_changes(symbol: str) -> Dict[str, float]
    - unsubscribe_all() -> None
  </action>
  <verify>Can instantiate FuturesFetcher, subscribe to ES without errors, receives real-time data</verify>
  <done>Futures fetcher implemented with IB subscription, change calculations, and error handling</done>
</task>

<task type="auto">
  <name>Task 3: Create Delta Lake persistence for futures data</name>
  <files>v6/src/v6/data/futures_persistence.py</files>
  <action>
    Create futures persistence layer:
    - New Delta Lake table: futures_snapshots
    - Schema: timestamp, symbol, bid, ask, last, volume, change_1h, change_4h, change_overnight, change_daily, implied_vol
    - Partition by: symbol (ES, NQ, RTY)
    - Write method: append futures snapshots every 1 minute (configurable)
    - Time-travel queries for analysis
    - Idempotent writes (handle retries)
    - Use existing delta_writer.py patterns from v6
    - Batch writes for efficiency (collect 1-min snapshots, write in batches)

    Methods:
    - write_snapshot(snapshot: FuturesSnapshot) -> None
    - read_latest_snapshots(symbol: str, limit: int) -> List[FuturesSnapshot]
    - read_time_range(symbol: str, start: datetime, end: datetime) -> DataFrame
    - calculate_correlation(symbol1: str, symbol2: str, days: int) -> float
  </action>
  <verify>Can write futures snapshot to Delta Lake, read back correctly, partition by symbol works</verify>
  <done>Futures persistence created with Delta Lake storage, partitioning, and time-travel support</done>
</task>

<task type="auto">
  <name>Task 4: Create futures data model and integration tests</name>
  <files>v6/tests/futures/test_futures_fetcher.py, v6/tests/futures/test_futures_persistence.py</files>
  <action>
    - Create FuturesSnapshot dataclass/model (if not in task 2)
    - Add unit tests for futures fetcher (tests/futures/test_futures_fetcher.py)
    - Add unit tests for futures persistence (tests/futures/test_futures_persistence.py)
    - Test IB connection to futures (ES, NQ, RTY)
    - Test change calculations (1h, 4h, overnight)
    - Test Delta Lake write/read operations
    - Test partition queries and time-travel
    - Mock IB data for testing (use existing patterns from tests/fixtures)
  </action>
  <verify>All tests pass (pytest tests/futures/), IB connection tests use mock data, persistence tests verify Delta Lake operations</verify>
  <done>Futures data models created, integration tests passing, mocked IB data for testing</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] Futures configuration loads without errors
- [ ] FuturesFetcher can subscribe to ES, NQ, RTY and receive data
- [ ] Delta Lake table created with correct schema and partitioning
- [ ] Can write and read futures snapshots with time-travel
- [ ] All unit tests pass (pytest tests/futures/)
- [ ] IB connection handling works with futures contracts
</verification>

<success_criteria>

- Futures data collection system operational
- ES, NQ, RTY data streaming to Delta Lake
- Change calculations working (1h, 4h, overnight, daily)
- Idempotent writes and error recovery working
- Full test coverage for futures components
- Ready for Phase 8-02 (dashboard integration and analysis)

</success_criteria>

<output>
After completion, create `.planning/phases/8-futures-data-collection/8-01-SUMMARY.md`:

# Phase 8 Plan 1: Futures Data Collection System Summary

**Futures data collection system with ES/NQ/RTY real-time streaming and Delta Lake persistence**

## Accomplishments

- Futures configuration with IB contract specifications for ES, NQ, RTY
- Real-time futures fetcher with IB subscription and change calculations
- Delta Lake persistence with partitioning and time-travel analytics
- Integration tests with mocked IB data and full coverage

## Files Created/Modified

- `v6/src/v6/config/futures_config.py` - Futures contract specs and collection settings
- `v6/src/v6/core/futures_fetcher.py` - Real-time futures fetcher with IB subscription
- `v6/src/v6/data/futures_persistence.py` - Delta Lake persistence for futures snapshots
- `v6/tests/futures/test_futures_fetcher.py` - Unit tests for futures fetcher
- `v6/tests/futures/test_futures_persistence.py` - Unit tests for persistence layer
- Delta Lake table: `futures_snapshots` partitioned by symbol

## Deviations from Plan

None expected - futures data collection is standard IB API integration.

## Issues Encountered

None expected.

## Next Step

Ready for 8-02: Dashboard Integration & Analysis

