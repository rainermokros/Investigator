---
phase: 8-futures-data-collection
plan: 02
type: execute
wave: 1
depends_on: ['8-01']
files_modified: [v6/src/v6/data/futures_persistence.py, v6/scripts/collect_futures_snapshots.py]
autonomous: true

must_haves:
  truths:
    - "Futures snapshots written to Delta Lake with idempotent deduplication"
    - "Table partitioned by symbol and date for efficient time-series queries"
    - "Batch writer buffers writes (60s interval) to avoid small files problem"
    - "Collection script runs every 15 minutes via cron"
  artifacts:
    - path: "v6/src/v6/data/futures_persistence.py"
      provides: "Delta Lake persistence for futures data"
      exports: ["FuturesSnapshotsTable", "DeltaLakeFuturesWriter", "FuturesDataReader"]
    - path: "v6/scripts/collect_futures_snapshots.py"
      provides: "Cron-friendly futures collection script"
      contains: "async main"
    - path: "data/lake/futures_snapshots"
      provides: "Delta Lake table with futures time-series data"
  key_links:
    - from: "v6/scripts/collect_futures_snapshots.py"
      to: "v6/src/v6/data/futures_persistence.py"
      via: "FuturesSnapshotsTable.write_snapshots"
      pattern: "write_snapshots.*snapshots"
    - from: "v6/src/v6/data/futures_persistence.py"
      to: "data/lake/futures_snapshots"
      via: "write_deltalake with partitioning"
      pattern: "write_deltalake.*partition_by"
---

<objective>
Create Delta Lake persistence layer for futures data with partitioning, batch writing, and idempotent deduplication.

Purpose: Store futures snapshots efficiently for time-series queries and correlation analysis. Partition by symbol and date for fast historical queries. Batch writes to avoid Delta Lake small files problem.

Output: Working futures persistence layer and collection script ready for cron deployment.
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
@.planning/phases/v6/8-futures-data-collection/8-01-PLAN.md
</context>

<tasks>

<task type="auto">
  <name>Task 1: Create Delta Lake futures persistence layer</name>
  <files>v6/src/v6/data/futures_persistence.py</files>
  <action>
    Create futures persistence module with three classes:

    **FuturesSnapshotsTable:**
    - __init__(table_path: str = "data/lake/futures_snapshots")
    - _ensure_table_exists() - creates table with schema if not exists
    - get_table() -> DeltaTable
    - write_snapshots(snapshots: List[dict]) -> int with idempotent deduplication
    - read_latest_snapshots(symbol: Optional[str], limit: int) -> pl.DataFrame
    - read_time_range(symbol, start, end, fields) -> pl.DataFrame
    - get_stats() -> dict

    Schema (Polars):
    - timestamp: Datetime("us"), symbol: String
    - bid, ask, last: Float64
    - volume, open_interest: Int64
    - implied_vol: Float64
    - change_1h, change_4h, change_overnight, change_daily: Float64
    - expiry: String, is_front_month: Boolean
    - date: Date (for partitioning)

    **DeltaLakeFuturesWriter:**
    - __init__(table, batch_interval=60, batch_size=100)
    - async on_snapshot(snapshot: dict) -> None (buffers writes)
    - async start_batch_writing() -> None
    - async stop_batch_writing() -> None (flushes buffer)
    - _batch_writing_loop() background task

    **FuturesDataReader:**
    - __init__(table)
    - read_latest_snapshots(symbol, limit)
    - read_time_range(symbol, start, end, fields)
    - calculate_correlation(symbol1, symbol2, days, field)
    - read_time_travel(symbol, version)

    Per RESEARCH Pattern 3: Partition by symbol AND date for efficient queries.
    Per RESEARCH Pattern 4: Batch writes with 60s flush interval.
    Per CONTEXT: No retention limit - keep historical data indefinitely.
  </action>
  <verify>FuturesSnapshotsTable creates Delta Lake table, write_snapshots persists data, partitions created (symbol=ES/, date=2026-01-27/)</verify>
  <done>Delta Lake persistence layer with partitioning, batch writing, and idempotent deduplication</done>
</task>

<task type="auto">
  <name>Task 2: Create cron-friendly collection script</name>
  <files>v6/scripts/collect_futures_snapshots.py</files>
  <action>
    Create collection script with:
    - CLI args: --symbols (ES,NQ,RTY), --timeout (60s), --ib-host, --ib-port, --client-id, --dry-run
    - parse_args() function
    - async collect_futures() main function:
      - Initialize IBConnectionManager
      - Create FuturesFetcher and FuturesSnapshotsTable
      - Call subscribe_to_futures()
      - Convert snapshots to dict format
      - Write to Delta Lake (unless dry-run)
      - Return count of snapshots collected
    - Proper exit codes: 0 (success), 1 (recoverable), 2 (fatal)
    - Logging with loguru (INFO level, formatted output)

    Per CONTEXT decision: Collect futures snapshots every 15 minutes.
    Per CONTEXT: Collect 24/7 - futures trade 23 hours/day.

    Usage examples in docstring:
    ```bash
    python scripts/collect_futures_snapshots.py
    python scripts/collect_futures_snapshots.py --symbols ES,NQ --dry-run
    ```

    Cron recommendation in comments:
    */15 6-22 * * 1-5 (every 15 min, 6am-10pm ET, weekdays)
  </action>
  <verify>Script runs with --help, collects ES,NQ,RTY with --dry-run, writes to Delta Lake without --dry-run, exit codes correct</verify>
  <done>Cron-friendly collection script with CLI args and proper error handling</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] Delta Lake table created at data/lake/futures_snapshots
- [ ] Partitions exist: symbol=ES/, symbol=NQ/, symbol=RTY/
- [ ] Date partition folders within symbol partitions
- [ ] write_snapshots is idempotent (re-running doesn't duplicate)
- [ ] Batch writer buffers and flushes correctly
- [ ] Collection script runs successfully with --dry-run
- [ ] Collection script writes data without --dry-run
</verification>

<success_criteria>
- Futures snapshots persisting to Delta Lake with correct schema
- Partition by symbol and date working (queryable by time range)
- Idempotent writes (no duplicates on retry)
- Batch writer avoiding small files problem
- Collection script ready for cron deployment
- Ready for Plan 3 (Dashboard & analysis tools)
</success_criteria>

<output>
After completion, create `.planning/phases/v6/8-futures-data-collection/8-02-SUMMARY.md`
</output>
