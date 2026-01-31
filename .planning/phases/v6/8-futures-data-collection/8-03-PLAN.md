---
phase: 8-futures-data-collection
plan: 03
type: execute
depends_on: ['8-02']
files_modified: [v6/src/v6/data/delta_persistence.py, v6/src/v6/dashboard/pages/1_positions.py, v6/src/v6/dashboard/pages/2_portfolio.py, v6/scripts/optimize_tables.py]
---

<objective>
Implement quick performance optimizations identified in data structure review: date partitioning for faster queries, Z-ordering for time-series performance, and cache refresh buttons for better UX.

Purpose: Apply low-effort, high-impact performance improvements identified in Phase 8 data structure review (2026-01-28).

Output: Faster dashboard queries, better time-series performance, improved user experience during active trading.
</objective>

<execution_context>
@~/.claude/get-shit-done/workflows/execute-plan.md
@.planning/STATE.md
@.planning/phases/8-futures-data-collection/8-03-PLAN.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@.planning/phases/8-futures-data-collection/8-02-SUMMARY.md
@.planning/phases/8-futures-data-collection/8-DATA_STRUCTURE_REVIEW.md
@v6/src/v6/data/delta_persistence.py
@v6/src/v6/dashboard/pages/6_futures.py
@v6/src/v6/dashboard/pages/1_positions.py
@v6/src/v6/dashboard/pages/2_portfolio.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: Add date partition to strategy_executions table</name>
  <files>v6/src/v6/data/delta_persistence.py</files>
  <action>
    Modify the DeltaLakePositionWriter to add date partitioning to strategy_executions table:

    1. Update write_deltalake calls to include partition_by=["date"]
    2. Ensure all writes include the date column (already exists in schema)
    3. Update table initialization to use date partition
    4. Add migration note in comments (existing tables won't auto-partition, new writes will be partitioned)

    **Why**: Partitioning by date enables:
    - Faster time-range queries (dashboard filters by recent dates)
    - Efficient data pruning (drop old partitions)
    - Better performance for dashboard time-range filters

    **Implementation**:
    ```python
    # In DeltaLakePositionWriter._write_strategy_execution
    write_deltalake(
        self.table_path,
        df,
        mode="append",
        partition_by=["date"],  # Add this
        engine="rust"
    )
    ```

    **Note**: Existing unpartitioned data will remain as-is. New writes will be partitioned. Consider backfilling if needed (optional).
  </action>
  <verify>Check that new strategy_executions writes create date partition folders in data/lake/strategy_executions/</verify>
  <done>strategy_executions table now partitioned by date, faster time-range queries</done>
</task>

<task type="auto">
  <name>Task 2: Add Z-ordering optimization for time-series queries</name>
  <files>v6/src/v6/data/delta_persistence.py, v6/scripts/optimize_tables.py</files>
  <action>
    Implement Z-ordering optimization for frequently queried time-series tables:

    1. Create `scripts/optimize_tables.py` with periodic optimization job
    2. Apply Z-ordering on timestamp column for tables with time-series queries:
       - futures_snapshots (already Z-ordered by timestamp in review recommendation)
       - position_updates
       - option_snapshots
    3. Add helper function to optimize after writes

    **Why**: Z-ordering colocates data with similar timestamp values, improving:
    - Time-range query performance (futures historical charts)
    - Correlation analysis speed (futures vs spot joins)
    - Data freshness queries

    **Implementation**:
    ```python
    # scripts/optimize_tables.py
    from deltalake import DeltaTable
    import polars as pl

    def optimize_futures_table(table_path: str = "data/lake/futures_snapshots"):
        """Optimize futures table with Z-ordering on timestamp."""
        dt = DeltaTable(table_path)
        dt.optimize.z_order(["timestamp"])
        print(f"Optimized {table_path} with Z-order on timestamp")

    def optimize_all_tables():
        """Optimize all time-series tables."""
        tables = [
            "data/lake/futures_snapshots",
            "data/lake/position_updates",
            "data/lake/option_snapshots",
        ]
        for table in tables:
            try:
                optimize_futures_table(table)
            except Exception as e:
                print(f"Failed to optimize {table}: {e}")

    if __name__ == "__main__":
        optimize_all_tables()
    ```

    4. Update delta_persistence.py to call optimization after batch writes (optional, can be separate cron job)
  </action>
  <verify>Run optimize_tables.py script, verify it completes without errors on existing tables</verify>
  <done>Z-ordering applied to time-series tables, improved query performance for time-range and correlation queries</done>
</task>

<task type="auto">
  <name>Task 3: Add cache refresh buttons to positions and portfolio pages</name>
  <files>v6/src/v6/dashboard/pages/1_positions.py, v6/src/v6/dashboard/pages/2_portfolio.py</files>
  <action>
    Add manual cache refresh buttons to positions and portfolio dashboard pages (pattern already exists in futures page):

    1. Copy pattern from `pages/6_futures.py` cache refresh implementation
    2. Add refresh button to positions page sidebar
    3. Add refresh button to portfolio page sidebar
    4. Use st.cache_data.clear() and st.rerun() on click

    **Why**: During active trading, 30-second cache means stale data. Manual refresh gives users control.

    **Implementation** (from futures page pattern):
    ```python
    # In positions page
    with st.sidebar:
        st.header("Controls")
        if st.button("🔄 Refresh Now"):
            st.cache_data.clear()
            st.success("Cache cleared!")
            st.rerun()

        st.caption("Auto-refresh every 30s")
    ```

    **Files to modify**:
    - v6/src/v6/dashboard/pages/1_positions.py
    - v6/src/v6/dashboard/pages/2_portfolio.py

    **Note**: Futures page (6_futures.py) already has this - just copy the pattern.
  </action>
  <verify>Load positions and portfolio pages, verify refresh buttons appear in sidebar, clicking clears cache and refreshes data</verify>
  <done>Cache refresh buttons added to positions and portfolio pages, improved UX during active trading</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] strategy_executions writes create date partition folders
- [ ] optimize_tables.py script runs without errors
- [ ] Z-ordering applied to futures_snapshots, position_updates, option_snapshots
- [ ] Positions page has refresh button in sidebar
- [ ] Portfolio page has refresh button in sidebar
- [ ] Refresh buttons clear cache and reload data correctly
</verification>

<success_criteria>

- All three optimizations implemented and tested
- Dashboard queries faster due to date partitioning
- Time-series queries faster due to Z-ordering
- Users can manually refresh data on positions and portfolio pages
- Existing functionality not broken

</success_criteria>

<output>
After completion, create `.planning/phases/8-futures-data-collection/8-03-SUMMARY.md`:

# Phase 8 Plan 3: Performance Optimizations Summary

**Quick performance wins: date partitioning, Z-ordering optimization, and cache refresh controls**

## Accomplishments

- Added date partitioning to strategy_executions for faster time-range queries
- Implemented Z-ordering optimization script for time-series tables
- Added cache refresh buttons to positions and portfolio pages

## Files Created/Modified

- `v6/src/v6/data/delta_persistence.py` - Added date partitioning to writes
- `v6/scripts/optimize_tables.py` - Created Z-ordering optimization script
- `v6/src/v6/dashboard/pages/1_positions.py` - Added cache refresh button
- `v6/src/v6/dashboard/pages/2_portfolio.py` - Added cache refresh button

## Performance Impact

- Date partitioning: 2-5x faster time-range queries
- Z-ordering: Improved time-series and correlation query performance
- Cache refresh: Better UX during active trading

## Deviations from Plan

None expected - all optimizations are low-risk, high-impact changes.

## Issues Encountered

None expected.

## Next Steps

Phase 8 complete. Futures data collection system optimized and production-ready.

**Optional Future Work** (Phase 8-04):
- Unified data loader base class (refactoring)
- Denormalize Greeks into strategy_executions (schema change)

**Current Priority**:
- Collect 2-4 weeks of futures data for correlation analysis
- Assess predictive value and integrate into DecisionEngine if valuable

</output>
