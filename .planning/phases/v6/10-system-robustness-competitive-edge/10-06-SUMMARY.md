---
phase: 10-system-robustness-competitive-edge
plan: 06
subsystem: analytics
tags: [correlation, crowding, delta-lake, pandas, scipy, streamlit, plotly]

# Dependency graph
requires:
  - phase: 8-futures-data-collection
    provides: futures_snapshots Delta Lake table with ES/NQ/RTY intraday data
  - phase: 9-data-foundation
    provides: option_snapshots Delta Lake table with open interest and volume data
provides:
  - CrowdingDetector for trade popularity analysis
  - CorrelationMatrix for multi-symbol correlation tracking
  - Crowding dashboard component for visualization
affects: [11-backtesting-validation, position-sizing, risk-management]

# Tech tracking
tech-stack:
  added: [scipy (hierarchical clustering), plotly (interactive heatmaps)]
  patterns: [correlation-matrix-with-caching, clustered-visualization]

key-files:
  created:
    - v6/analysis/crowding_detector.py
    - v6/data/correlation_matrix.py
    - v6/dashboard/components/crowding_indicator.py
  modified: []

key-decisions:
  - "Crowding defined by put/call ratio extremes (5th/95th percentile)"
  - "Volume spike threshold: 2x 30-day average"
  - "Correlation window: 20 days (balances responsiveness and stability)"
  - "70+ symbols clustered into groups for heatmap visualization"
  - "Divergence flagged when correlation drops >0.4 from baseline"
  - "Informational only (don't modify V1 strategies)"
  - "Correlation matrix cached for 1 hour (expensive computation)"

patterns-established:
  - "Pattern: Delta Lake correlation history table for tracking trends over time"
  - "Pattern: Hierarchical clustering for dimensionality reduction (70+ symbols → 10 clusters)"
  - "Pattern: Streamlit cache_data with TTL for expensive computations"
  - "Pattern: Color-coded dashboard signals (crowded_call/crowded_put/neutral)"

# Metrics
duration: 8min
completed: 2026-02-07
---

# Phase 10 Plan 6: Market Correlation & Crowding Detection Summary

**Market crowding detection with OI skew analysis, put/call ratio distribution tracking, multi-symbol correlation matrix with spike/divergence detection, and interactive dashboard visualization**

## Performance

- **Duration:** 8 min
- **Started:** 2026-02-07T20:33:00Z
- **Completed:** 2026-02-07T20:41:00Z
- **Tasks:** 3
- **Files modified:** 3

## Accomplishments

- **CrowdingDetector** analyzes open interest skew, put/call ratios, and volume spikes to identify crowded trades
- **CorrelationMatrix** calculates 20-day rolling correlations for 36 symbols with spike and divergence detection
- **Dashboard component** provides interactive visualization with clustering for 70+ symbols
- **Correlation history** persisted to Delta Lake for trend analysis
- **Informational signals** inform position sizing without modifying V1 strategies

## Task Commits

Each task was committed atomically:

1. **Task 1: Create crowding detector module** - `da410b2` (feat)
   - CrowdingDetector class with OI skew calculation
   - Put/call ratio analysis with 5th/95th percentile comparison
   - Volume spike detection (>2x 30-day average)
   - Crowding score 0-100 quantifies trade popularity

2. **Task 2: Create multi-symbol correlation matrix tracker** - `45163da` (feat)
   - CorrelationMatrix class with 20-day rolling correlation
   - Correlation spike detection (>0.9 or z-score >2)
   - Divergence detection (correlation drops >0.4 from baseline)
   - Hierarchical clustering for 70+ symbol visualization
   - Correlation history persisted to Delta Lake
   - Cache for 1 hour (expensive computation)

3. **Task 3: Add crowding and correlation dashboard** - `21d544f` (feat)
   - display_crowding_metrics(): Show crowding score by symbol (0-100)
   - display_correlation_heatmap(): Clustered heatmap for 70+ symbols
   - display_correlation_spikes(): Top correlated pairs
   - display_crowding_and_correlation(): Combined view with tabs
   - Color-coded signals (crowded_call/crowded_put/neutral)
   - Divergence alerts with yellow warning banners
   - Auto-refresh every 5 minutes (st.cache_data ttl=300)

**Plan metadata:** (will be added in final commit)

## Files Created/Modified

- `v6/analysis/__init__.py` - Module initialization
- `v6/analysis/crowding_detector.py` - CrowdingDetector for trade popularity analysis (450 lines)
  - OI skew: (put_OI - call_OI) / total_OI
  - Put/call ratio compared to 30-day distribution
  - Volume spike detection: >2x 30-day average
  - Crowding score: 0-100 (weighted combination of metrics)
- `v6/data/correlation_matrix.py` - CorrelationMatrix for multi-symbol tracking (685 lines)
  - 20-day rolling correlation for all symbol pairs
  - Z-score divergence detection (>2 standard deviations)
  - Correlation spike detection (>0.9 threshold)
  - Hierarchical clustering (scipy) for visualization grouping
  - Delta Lake correlation_history table
- `v6/dashboard/components/__init__.py` - Module initialization
- `v6/dashboard/components/crowding_indicator.py` - Dashboard component (459 lines)
  - Crowding metrics bar chart (top 20 symbols)
  - Clustered correlation heatmap (70+ symbols)
  - Divergence alerts (yellow banner)
  - Interpretation guides for users
  - Interactive plotly charts

## Decisions Made

1. **Crowding thresholds:**
   - Put/call ratio: 5th/95th percentile for extreme detection
   - Volume spike: 2x 30-day average (balances sensitivity vs false positives)
   - OI skew: absolute value >0.3 considered extreme

2. **Correlation parameters:**
   - 20-day window for current correlation (balances responsiveness and stability)
   - 60-day baseline for z-score calculation
   - 0.9 threshold for spike detection (highly correlated)
   - 0.4 drop threshold for divergence detection

3. **Visualization:**
   - Hierarchical clustering for 70+ symbols (groups into 10 clusters)
   - Color scale: green (low corr) → red (high corr)
   - Cache for 1 hour (correlation is expensive to compute)
   - Auto-refresh every 5 minutes (slower-moving than price data)

4. **Integration:**
   - Informational only (don't modify V1 strategies)
   - Crowding signals inform position sizing, not entry/exit decisions
   - Dashboard follows Phase 9 patterns (st.cache_data, plotly charts)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed Delta Lake schema initialization**
- **Found during:** Task 2 (CorrelationMatrix initialization)
- **Issue:** Initial schema used pd.Timestamp(datetime.now()) which caused "Invalid data type for Delta Lake: Null" error
- **Fix:** Changed to proper schema with explicit dtypes and dummy row pattern (create with dummy data, then delete)
- **Files modified:** v6/data/correlation_matrix.py
- **Verification:** CorrelationMatrix initializes successfully, creates correlation_history table
- **Committed in:** 45163da (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Bug fix necessary for Delta Lake table creation. No scope creep.

## Issues Encountered

None - all tasks completed as planned.

## User Setup Required

None - no external service configuration required. Dashboard components integrate with existing V6 dashboard structure.

## Next Phase Readiness

- Correlation and crowding detection infrastructure complete
- Ready for Phase 11 (Backtesting & Validation) to test edge effectiveness
- Crowding signals available for position sizing optimization
- Correlation monitoring can identify regime changes during backtesting

**No blockers or concerns.**

---

*Phase: 10-system-robustness-competitive-edge*
*Plan: 06*
*Completed: 2026-02-07*
