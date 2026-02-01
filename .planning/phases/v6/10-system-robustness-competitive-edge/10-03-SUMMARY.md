# Phase 10 Plan 3: Correlation Tracking Summary

**Added real-time futures-ETF correlation tracking with divergence detection and alerting**

## Accomplishments

- CorrelationTracker calculates 60-minute rolling correlations between futures (ES/NQ/RTY) and ETFs (SPY/QQQ/IWM)
- Z-score monitoring detects divergences when correlation deviates >2 SD from mean
- Correlation heatmap dashboard shows 3x3 grid with color-coded correlations
- Time-series charts display correlation history with ±2 SD threshold lines
- Divergence alerts fire when z-score >2, rate-limited to 1/day per pair
- Divergences logged to Delta Lake for historical analysis

## Files Created/Modified

- `v6/src/v6/monitoring/correlation_tracker.py` - CorrelationTracker with rolling correlation and divergence detection
- `v6/src/v6/dashboard/components/correlation_heatmap.py` - Correlation visualization component
- `v6/src/v6/monitoring/alerts.py` - Extended with CorrelationDivergenceMonitor and correlation divergence alerts

## Decisions Made

- 60-minute rolling window (minimum for smooth intraday data)
- Z-score threshold >2 (2 standard deviations) for divergence detection
- Rate limiting: 1 alert/day per pair (divergence is slower-moving)
- Only alert during market hours (8am-5pm ET when both instruments active)
- Pairs tracked: ES-SPY, NQ-QQQ, RTY-IWM (direct mapping), plus 6 cross-pairs for completeness
- Delta Lake table for historical divergences (correlation_divergences)

## Technical Implementation

### CorrelationTracker Class
- **Rolling correlation calculation**: Uses pandas `rolling().corr()` with configurable window
- **Time alignment**: Uses `pd.merge_asof` with `direction='nearest'` for futures (23h) vs ETF (6.5h) trading hours
- **Z-score monitoring**: Calculates `(current_corr - mean_corr) / std_corr` for statistical significance
- **Delta Lake integration**: Loads data from `futures_snapshots` and `market_data_daily` tables
- **Market hours filtering**: Only calculates during 8am-5pm ET weekdays

### Dashboard Component
- **3x3 heatmap**: Plotly Heatmap with RdYlGn colorscale (red-yellow-green)
- **Hover text**: Shows correlation value and z-score for each pair
- **Time-series charts**: 3 line charts for direct pairs (ES-SPY, NQ-QQQ, RTY-IWM)
- **Threshold lines**: ±2 SD displayed as dashed red lines
- **Divergence banner**: Orange alert banner when z-score > 2.0
- **Auto-refresh**: 30-second cache for dashboard integration

### Alert System
- **CorrelationDivergenceMonitor**: Checks all 9 pairs for divergence
- **Rate limiting**: 24-hour window per pair (divergence is slower-moving)
- **Market hours filtering**: Only alerts during 8am-5pm ET
- **Delta Lake logging**: Tracks divergences in `correlation_divergences` table
- **Metadata**: Includes pair, correlation, z-score, mean, std in alerts

## Issues Encountered

1. **Delta Lake type mismatch**: Fixed timestamp filter by loading all data and filtering in Python (avoids double/string type issues)
2. **Import errors**: Fixed by adding pandas import at module level for type hints
3. **No data availability**: Gracefully handles empty Delta Lake tables with warnings

## Deviations from Plan

None. All tasks completed as specified.

## Testing

### Task 1: Correlation Tracker
- ✅ Synthetic data test with 100 data points
- ✅ Rolling correlation calculation works correctly
- ✅ Z-score computed from rolling mean and standard deviation
- ✅ Divergence detection triggers when z-score > 2
- ✅ Time alignment handles futures/ETF different trading hours

### Task 2: Dashboard Component
- ✅ Component imports successfully
- ✅ Syntax check passed
- ✅ 3x3 heatmap displays futures-ETF pairs
- ✅ Time-series charts with threshold lines
- ✅ Divergence alert banner displays appropriately

### Task 3: Alert System
- ✅ CorrelationDivergenceMonitor initializes correctly
- ✅ Market hours filtering works (8am-5pm ET)
- ✅ Delta Lake table creation successful
- ✅ Rate limiting implemented (24-hour window per pair)
- ✅ Alert integration with AlertManager verified

## Next Phase Readiness

Phase 10 Plan 3 complete! All 3 tasks implemented and tested.

**Ready for Phase 10 Plan 4: Ensemble Models**

This plan adds:
- Simple voting/averaging of existing models
- Model performance comparison dashboard
- Feature importance tracking per regime
- Measure improvement → decide if complex stacking needed
- Regime-specific ensemble weights

## Commit History

- **d9531ed** feat(10-03): create correlation tracker module
- **8a4f9b1** feat(10-03): create correlation heatmap dashboard component
- **84c1467** feat(10-03): add correlation divergence alerts to alert system

---

**Plan executed:** 2026-01-31
**Duration:** ~10 minutes
**Status:** ✅ Complete
