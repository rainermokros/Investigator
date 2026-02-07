---
phase: 8-futures-data-collection
plan: 01
type: execute
wave: 1
depends_on: []
files_modified: [v6/src/v6/config/futures_config.py, v6/src/v6/core/futures_fetcher.py, v6/src/v6/utils/ib_connection.py]
autonomous: true

must_haves:
  truths:
    - "ES, NQ, RTY futures contracts can be qualified via IB API"
    - "Change metrics (1h, 4h, overnight, daily) calculated from historical bars"
    - "Maintenance window (5-6pm ET) handled gracefully"
    - "Continuous futures contracts used (no manual rollover needed)"
  artifacts:
    - path: "v6/src/v6/core/futures_fetcher.py"
      provides: "Real-time futures data collection via IB API"
      exports: ["FuturesFetcher", "FuturesSnapshot"]
    - path: "v6/src/v6/config/futures_config.py"
      provides: "Futures contract specifications"
      contains: "FUTURES_CONTRACTS"
    - path: "v6/src/v6/utils/ib_connection.py"
      provides: "Unified IB connection manager"
      exports: ["IBConnectionManager"]
  key_links:
    - from: "v6/src/v6/core/futures_fetcher.py"
      to: "ib_async.Future"
      via: "IB API contract qualification"
      pattern: "ib_conn.ib.qualifyContractsAsync"
---

<objective>
Build the core futures data collection system using IB API to fetch ES/NQ/RTY futures as leading indicators for entry signal prediction.

Purpose: Collect 24/7 futures data (except 5-6pm ET maintenance) to provide pre-market and after-hours insights. Futures trade 23 hours/day vs 6.5 hours for equities, giving us early market signals.

Output: Working FuturesFetcher that retrieves real-time data and calculates change metrics.
</objective>

<execution_context>
@/home/bigballs/.claude/get-shit-done/workflows/execute-plan.md
@/home/bigballs/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@.planning/phases/v6/8-futures-data-collection/8-CONTEXT.md
@.planning/phases/v6/8-futures-data-collection/8-RESEARCH.md
</context>

<tasks>

<task type="auto">
  <name>Task 1: Create futures contract configuration</name>
  <files>v6/src/v6/config/futures_config.py</files>
  <action>
    Create futures configuration module with:
    - FUTURES_CONTRACTS dict mapping ES, NQ, RTY to IB contract specs:
      - ES: exchange="CME", currency="USD", multiplier=50
      - NQ: exchange="CME", currency="USD", multiplier=20
      - RTY: exchange="CME", currency="USD", multiplier=5
    - MAINTENANCE_WINDOW constants (5-6pm ET)
    - ROLLOVER_DAYS_THRESHOLD = 7 (days before expiry)
    - No expiry specification (use continuous futures)
    Per CONTEXT decision: Store raw prices only, no contract metadata needed
  </action>
  <verify>Module imports without errors, FUTURES_CONTRACTS contains ES/NQ/RTY with correct specs</verify>
  <done>Futures contract configuration created with CME specs and continuous futures settings</done>
</task>

<task type="auto">
  <name>Task 2: Implement futures fetcher with IB integration</name>
  <files>v6/src/v6/core/futures_fetcher.py</files>
  <action>
    Create FuturesFetcher class with:
    - __init__(ib_conn: IBConnectionManager, symbols: List[str])
    - subscribe_to_futures() -> Dict[str, FuturesSnapshot]
    - _get_front_month_contract(symbol: str) -> Optional[Future]
    - _calculate_change_metrics(symbol: str, current_price: float) -> Dict[str, Optional[float]]
    - _is_maintenance_window() -> bool (check for 5-6pm ET)

    Key implementation details per RESEARCH:
    - Use ib_async for async operations
    - Request market data in SNAPSHOT mode (not streaming)
    - Cancel subscriptions immediately after reading (free up slots)
    - Calculate change metrics from historical bars:
      - 1h, 4h from hourly bars
      - overnight, daily from daily bars
    - Handle maintenance window gracefully (return empty dict with warning)
    - Use continuous futures (no expiry specified per CONTEXT decision)

    FuturesSnapshot dataclass:
    - symbol, timestamp, bid, ask, last
    - volume, open_interest, implied_vol
    - change_1h, change_4h, change_overnight, change_daily (raw percentages)
    - expiry, is_front_month
  </action>
  <verify>Can instantiate FuturesFetcher, subscribe_to_futures returns ES/NQ/RTY snapshots, change metrics are calculated</verify>
  <done>Futures fetcher implemented with IB subscription and change calculations</done>
</task>

<task type="auto">
  <name>Task 3: Add unified IB connection manager</name>
  <files>v6/src/v6/utils/ib_connection.py</files>
  <action>
    Create or extend IBConnectionManager with:
    - __init__(host, port, client_id, max_retries=3, retry_delay=2.0, connect_timeout=10)
    - async connect() -> None with exponential backoff retry
    - async ensure_connected() -> None (reconnect if needed)
    - async start_heartbeat() -> None (30s interval)
    - async stop_heartbeat() -> None
    - async disconnect() -> None
    - is_connected property
    - connection_health() -> dict method
    - Circuit breaker pattern for failures (3 failures = open)

    Per RESEARCH Pattern 1: This is the unified connection shared across all modules to avoid connection limits.
  </action>
  <verify>IBConnectionManager connects to IB Gateway, circuit breaker trips after 3 failures, heartbeat keeps connection alive</verify>
  <done>Unified IB connection manager created with circuit breaker and heartbeat</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] FuturesFetcher can qualify ES, NQ, RTY contracts
- [ ] subscribe_to_futures() returns snapshots with all fields
- [ ] Change metrics (1h, 4h, overnight, daily) are calculated correctly
- [ ] Maintenance window detection works (5-6pm ET)
- [ ] IBConnectionManager handles reconnection gracefully
- [ ] Circuit breaker prevents repeated connection attempts
</verification>

<success_criteria>
- ES, NQ, RTY futures data fetchable via IB API
- Change metrics computed from historical bars
- Maintenance window handled without errors
- Continuous futures contracts work (no manual rollover)
- Ready for Plan 2 (Delta Lake persistence)
</success_criteria>

<output>
After completion, create `.planning/phases/v6/8-futures-data-collection/8-01-SUMMARY.md`
</output>
