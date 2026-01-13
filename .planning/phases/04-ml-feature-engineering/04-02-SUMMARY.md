# Phase 4 Plan 2: Feature Selection Summary

**Status: BLOCKED - Data Architecture Issue**

## Accomplishments

✅ Created select_features.py with XGBoost feature importance calculation
✅ Fixed IV NaN issues with forward-fill strategy (11M+ NaN values → 0)
✅ Created selected_features database table with proper indexes
✅ Created verify_features.py for automated testing
✅ Fixed date format normalization (timestamps → YYYY-MM-DD)
✅ Fixed timezone offset parsing issues

## Blocking Issue: Memory Explosion in Feature Merge

**Problem:** Merging 4 core indicator views (trades, bid, ask, IV) causes OOM kill
- **Before filter:** 422K+ rows per view (all symbols)
- **After filter:** 20K rows per view (SPY/QQQ/IWM only)
- **Result:** Process killed with exit code -9 (out of memory)

**Root Cause:** Pandas merge with suffixes creates memory-intensive intermediate structures
- 20K rows × 181 columns with suffixes for duplicate columns
- Even filtered data causes OOM on systems with limited RAM
- Date normalization and merging operations consume excessive memory

**Attempts to Fix:**
1. ✅ Replace unified_spreads with individual views (performance issue)
2. ✅ Handle duplicate column names with suffixes
3. ✅ Normalize date formats (timestamps → YYYY-MM-DD)
4. ✅ Handle timezone offsets in parsing
5. ✅ Switch from outer to inner join
6. ✅ Filter views to SPY/QQQ/IWM (400K rows → 20K rows)
7. ❌ Still causes OOM kill during merge operation

## Files Created/Modified

### Created Files
- `v4/ml/select_features.py` - Feature selection script (XGBoost feature importance)
- `v4/sql/init_selected_features.sql` - Database table definition
- `v4/ml/verify_features.py` - Verification script

### Git Commits
1. `7e1fa2f` - feat(04-02): create feature selection script with XGBoost
2. `4f2494b` - feat(04-02): create selected_features database table
3. `5a0d867` - feat(04-02): create feature verification script
4. `b6626f1` - fix(04-02): replace unified_spreads with individual views for performance
5. `37cdc9f` - fix(04-02): handle duplicate column names in view merges
6. `d757e93` - fix(04-02): simplify to core indicator views only
7. `e7621ae` - fix(04-02): add suffixes to handle duplicate columns
8. `c3dbef1` - fix(04-02): normalize date format to match model_targets
9. `6267730` - fix(04-02): handle timezone offsets in date parsing
10. `c6893e3` - fix(04-02): use inner join to avoid Cartesian product
11. `bf4ee9d` - fix(04-02): filter views to SPY/QQQ/IWM before merge

## Deviations from Plan

### Deviation 1: Replaced unified_spreads view (Rule 2 - Auto-fix blocking issue)
**Reason:** unified_spreads view caused query timeouts (> 5 minutes)
**Solution:** Use individual spread views instead
**Result:** Views had no symbol column, removed entirely

### Deviation 2: Simplified to 4 core indicator views (Rule 1 - Auto-fix bugs)
**Reason:** Individual spread views lacked symbol column for merging
**Solution:** Focus on main indicator views only
**Result:** Still creates memory explosion

### Deviation 3: Add date normalization (Rule 1 - Auto-fix critical bugs)
**Reason:** Feature timestamps (YYYY-MM-DD HH:MM:SS-TZ) don't match target dates (YYYY-MM-DD)
**Solution:** Parse with utc=True and format to YYYY-MM-DD
**Result:** Dates normalized correctly

### Deviation 4: Memory architecture issue (BLOCKING)
**Reason:** Views contain all symbols (100+), not just SPY/QQQ/IWM
**Impact:** 171+ GiB memory allocation during merge
**Status:** ATTEMPTED FIX - Filtered to SPY/QQQ/IWM, still OOM

### Deviation 5: Pandas merge memory inefficiency (BLOCKING)
**Reason:** Even with 20K filtered rows, pandas merge with suffixes causes OOM
**Impact:** Process killed with exit code -9
**Status:** REQUIRES ALTERNATIVE APPROACH

## Recommendations

### Option 1: Use Dask or Modin for Memory-Efficient Merging (Recommended)
Replace pandas with Dask for out-of-core computation:
```python
import dask.dataframe as dd
df = dd.read_sql_query(sql, conn, npartitions=4)
merged = df1.merge(df2, on=['date', 'symbol'])
```
**Pros:** Handles larger-than-memory datasets
**Cons:** Requires new dependency, changes to merge logic

### Option 2: SQL-Based Merge (Recommended for Simplicity)
Let database handle the merge with SQL JOINs:
```python
query = """
SELECT t.*, b.*, a.*, i.*
FROM trades_indicators t
JOIN bid_indicators b USING (date, symbol)
JOIN ask_indicators a USING (date, symbol)
JOIN iv_indicators i USING (date, symbol)
WHERE t.symbol IN ('SPY', 'QQQ', 'IWM')
"""
df = pd.read_sql_query(query, conn)
```
**Pros:** Database optimized for joins, no pandas overhead
**Cons:** Complex SQL query, column naming conflicts

### Option 3: Process Symbols Separately
Load and merge each symbol independently:
```python
for symbol in ['SPY', 'QQQ', 'IWM']:
    for view in views:
        df = pd.read_sql_query(
            f"SELECT * FROM {view} WHERE symbol = '{symbol}'",
            conn
        )
```
**Pros:** Minimal memory footprint per iteration
**Cons:** 12 database queries instead of 4

### Option 4: Pre-Filtered Materialized View
Create a materialized view in database with pre-joined features:
```sql
CREATE MATERIALIZED VIEW feature_pool_top3 AS
SELECT ... FROM trades_indicators
JOIN bid_indicators USING (date, symbol)
...
WHERE symbol IN ('SPY', 'QQQ', 'IWM');
```
**Pros:** One-time join cost, fast reads
**Cons:** Requires periodic refresh, storage overhead

## IV NaN Handling

✅ Successfully implemented forward-fill strategy:
- Before forward-fill: 11,065,843 NaN values
- After forward-fill: 0 NaN values
- Strategy: Group by symbol, forward-fill, then fill remaining with 0

## Next Steps

**BLOCKED:** Requires implementation of one of the recommended options to handle memory constraints.

**Recommended Path Forward:**
1. Implement Option 3 (Process Symbols Separately) - Lowest risk, minimal changes
2. Or implement Option 2 (SQL-Based Merge) - Best performance, leverages database
3. Test with actual data to confirm feature selection works
4. Generate feature statistics and top 10 features per symbol

Once unblocked, the scripts should run successfully and complete the feature selection as planned.

---

**Substantive One-Liner:** Created feature selection infrastructure with XGBoost and IV NaN handling (11M+ → 0 NaN values), but blocked by pandas merge OOM even after filtering to 20K rows; requires SQL-based merge or per-symbol processing to complete.
