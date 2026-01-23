# Phase 6.3: Dashboard Data Integrity Fix

**Issue**: Dashboard missing open strategies 85-88 because strategy_executions table incorrectly shows them as CLOSED, while option_legs and IB portfolio show they are OPEN.

## ✅ COMPLETED

### What Was Fixed

1. **Dashboard Logic** (`v5/scripts/monitor_dashboard.py`):
   - Changed filtering from `strategy_executions.status == "OPEN"` to using `option_legs.status == "OPEN"` as source of truth
   - Applied fix to **Tab 1 (Dashboard)** and **Tab 3 (Trend Analysis)**
   - Dashboard now shows all 5 open strategies including 85-88

2. **Raw Data Viewer** (new section in Dashboard):
   - Added "Raw Delta Lake Data" expander section
   - Shows strategies with OPEN legs and their execution status
   - Highlights mismatches with visual indicators (❌ for mismatches)
   - Shows detailed leg information for each strategy
   - Displays data summary metrics (OPEN/CLOSED counts)

3. **Data Reconciliation** (`v5/scripts/fix_strategy_status_simple.py`):
   - Fixed `strategy_executions.status` for strategies 85, 86, 87, 88
   - Updated all from CLOSED → OPEN to match option_legs status
   - Data is now consistent across both tables

### Root Causes

1. **Data Inconsistency**: `strategy_executions.status = "CLOSED"` but `option_legs.status = "OPEN"` and IB has live positions
2. **Dashboard Filter Logic**: Used only `strategy_executions.status == "OPEN"` instead of checking legs
3. **No Data Validation**: No mechanism to reconcile status across tables

### Evidence (Before Fix)

- Strategy 85 (IWM LONG_CALL C$270): legs.status=OPEN, IB has 4 contracts → execution.status=CLOSED ❌
- Strategy 86 (QQQ SHORT_CALL C$605): legs.status=OPEN, IB has -1 contracts → execution.status=CLOSED ❌
- Strategy 87 (QQQ LONG_CALL C$615): legs.status=OPEN, IB has 4 contracts → execution.status=CLOSED ❌
- Strategy 88 (SPY SHORT_CALL C$693): legs.status=OPEN, IB has -1 contracts → execution.status=CLOSED ❌

### Files Modified

1. `v5/scripts/monitor_dashboard.py`:
   - Lines 468-483: Dashboard tab filtering logic
   - Lines 567-655: Added Raw Delta Lake Data viewer section
   - Lines 897-911: Trend Analysis tab filtering logic

2. `v5/scripts/fix_strategy_status_simple.py`:
   - New script to fix strategy_executions status based on open legs

3. `v5/scripts/fix_strategy_status_from_legs.py`:
   - Advanced version with dry-run and apply modes (created but not used)

### Verification

```
Strategies with OPEN legs: [28, 85, 86, 87, 88]
Strategies with OPEN executions: [28, 85, 86, 87, 88]
✅ STATUS MATCHES! Data is now consistent.
```

## Dashboard Usage

### View Open Strategies
- **Tab 1: Dashboard** - Shows all 5 open strategies with KPIs
- **Tab 2: Strategy Details** - View individual strategy leg details
- **Tab 3: Trend Analysis** - P&L and Delta charts for open strategies
- **Tab 4: Closed Strategies** - Historical performance

### Raw Data Section
At the bottom of Tab 1, expand "View Raw Data (option_legs vs strategy_executions)" to see:
- List of strategies with OPEN legs
- Status mismatches highlighted
- Detailed leg information per strategy
- Data summary metrics

## Recommendations

### For Future Development
1. Add automatic status reconciliation when positions are updated in IB
2. Create a scheduled job to validate data consistency hourly
3. Add alerts when status mismatches are detected
4. Consider using IB portfolio as ultimate source of truth

### For Monitoring
- Run `python3 v5/scripts/fix_strategy_status_simple.py` if dashboard shows missing positions
- Check the "Raw Delta Lake Data" section to verify data consistency
- Compare against IB portfolio audit table for ground truth
