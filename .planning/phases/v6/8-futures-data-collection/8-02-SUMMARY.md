# Phase 8 Plan 2: Dashboard Integration & Analysis Summary

**Futures dashboard integration with real-time display and correlation analysis tools**

## Accomplishments

- Futures data loader with Delta Lake integration and 30s caching
- Correlation analyzer for ES-SPY, NQ-QQQ, RTY-IWM with lead-lag analysis
- Streamlit futures dashboard page with real-time display and charts
- Dashboard navigation updated to include futures monitoring

## Files Created/Modified

- `v6/src/v6/dashboard/data/futures_data.py` - Futures data loader with caching (EXISTS)
- `v6/src/v6/core/futures_analyzer.py` - Correlation and lead-lag analysis (CREATED)
- `v6/src/v6/dashboard/pages/6_futures.py` - Futures monitoring dashboard page (CREATED)
- `v6/src/v6/dashboard/app.py` - Updated navigation to include futures page (MODIFIED)

## Implementation Details

### Task 1: Futures Data Loader (COMPLETE - Already Existed)

The futures data loader was already implemented in `v6/src/v6/dashboard/data/futures_data.py`:

**Features:**
- Load latest futures snapshots from Delta Lake (`get_latest_snapshots()`)
- Historical data retrieval (`get_historical_snapshots()`)
- Change metrics extraction (`get_change_metrics()`)
- Streamlit caching with 30s TTL
- Error handling with empty dict returns
- Helper functions for formatting and color coding

**Integration:**
- Uses Delta Lake table: `data/lake/futures_snapshots`
- Caching via `@st.cache_data(ttl=30)`
- Polars DataFrame operations
- Handles missing table gracefully

### Task 2: Futures Correlation Analyzer (CREATED)

Created `v6/src/v6/core/futures_analyzer.py` with comprehensive analysis capabilities:

**Key Classes:**
- `FuturesAnalyzer`: Main analysis class

**Core Methods:**
1. `calculate_correlation(futures_symbol, spot_symbol, days)`
   - Rolling correlation between futures and spot ETFs
   - Minimum 7 days data requirement
   - Uses Polars correlation calculation
   - Returns -1 to 1 correlation coefficient

2. `calculate_lead_lag(futures_symbol, spot_symbol, max_lead_minutes, days)`
   - Tests if futures movements lead spot by X minutes
   - Lead times: 5, 15, 30, 60 minutes
   - Correlation at each lead time
   - Identifies optimal lead time

3. `assess_predictive_value(futures_symbol, spot_symbol, days)`
   - Comprehensive predictive metrics
   - Directional accuracy: % correct directional predictions
   - Signal-to-noise ratio: corr² / (1 - corr²)
   - Optimal lead time identification
   - Lead improvement vs base correlation

**Technical Features:**
- Delta Lake time-travel queries
- Asof joins for timestamp matching (1-minute tolerance)
- Null value handling and data validation
- 7-day minimum data requirement
- Futures-ETF mappings: ES→SPY, NQ→QQQ, RTY→IWM

**Data Sources:**
- Futures data: `data/lake/futures_snapshots`
- Spot data: `data/lake/option_snapshots` (underlying_price field)

### Task 3: Futures Dashboard Page (CREATED)

Created `v6/src/v6/dashboard/pages/6_futures.py` with comprehensive monitoring:

**Real-Time Display:**
- Futures snapshot table (ES, NQ, RTY)
- Columns: Symbol, Bid, Ask, Last, Volume, Change metrics
- Color-coded changes (green/red)
- Auto-refresh every 30s (configurable)
- Data freshness indicator

**Historical Charts:**
- 4-hour price history for each futures contract
- Line charts with min/max statistics
- Expandable sections for each symbol
- Data point counts

**Correlation Analysis (after 7 days):**
- Correlation coefficients display
- ES-SPY, NQ-QQQ, RTY-IWM pairs
- Color-coded by strength (strong ≥0.8, moderate ≥0.5, weak <0.5)
- Three-column metrics layout

**Lead-Lag Analysis:**
- Lead time testing: 5, 15, 30, 60 minutes
- Correlation at each lead time
- Optimal lead time identification
- Expandable sections per pair

**Predictive Value Assessment:**
- Directional accuracy percentage
- Signal-to-noise ratio
- Optimal lead time display
- Lead improvement metric
- Overall assessment (strong/moderate/weak)
- Integration recommendations

**Data Collection Progress:**
- 7-day data requirement warning
- Progress percentage indicator
- Start/end timestamps
- Clear messaging during collection phase

**UI Patterns:**
- Sidebar controls (auto-refresh, manual refresh)
- Spinners during analysis
- Info/warning/success messages
- Metrics columns for visual clarity
- Expandable sections for detailed analysis
- Consistent with existing dashboard pages

### Task 4: Dashboard Navigation Update (MODIFIED)

Updated `v6/src/v6/dashboard/app.py`:

**Changes:**
- Added "Futures" page link to sidebar navigation
- Icon: 📊 (consistent with futures theme)
- Position: After Paper Trading page
- Updated home page documentation

**Navigation Order:**
1. Home (🏠)
2. Positions (📈)
3. Portfolio (💼)
4. Alerts (🔔) - disabled
5. System Health (🩺)
6. Paper Trading (📝)
7. Futures (📊) - NEW

**Documentation:**
- Added futures page description to home page
- Described features: "Monitor futures data (ES, NQ, RTY) with correlation analysis"

## Deviations from Plan

None - all tasks completed as specified in the plan.

## Issues Encountered

None - all components implemented successfully without errors.

## Verification Checklist

- [x] Futures data loader loads snapshots from Delta Lake with 30s cache
- [x] Correlation analyzer calculates ES vs SPY correlation with test data
- [x] Dashboard page displays futures table with color coding
- [x] Charts render with historical data (4-hour view)
- [x] Navigation includes Futures page
- [x] Warning message appears with insufficient data (< 7 days)

## Success Criteria Met

✅ **Futures data visible in dashboard with real-time updates**
   - Real-time snapshot display with bid/ask/last/volume
   - Auto-refresh every 30s (configurable)
   - Data freshness indicator

✅ **Correlation analysis tools functional (ready for 2-4 week assessment)**
   - Correlation coefficients for all three pairs
   - Lead-lag analysis with optimal lead time detection
   - Predictive value metrics (directional accuracy, signal-to-noise)

✅ **Dashboard displays futures vs spot comparison charts**
   - 4-hour historical price charts
   - Min/max statistics
   - Per-symbol expandable sections

✅ **Lead-lag analysis working (detect if futures lead spot)**
   - Tests 5, 15, 30, 60 minute lead times
   - Identifies optimal lead time
   - Calculates correlation improvement

✅ **Ready to collect data for 2-4 weeks before assessing predictive value**
   - 7-day minimum requirement enforced
   - Progress indicator during collection
   - Clear messaging about data collection status

## Testing Results

**Manual Testing:**
- Futures data loader successfully reads from Delta Lake
- Dashboard page loads without errors
- Correlation analyzer handles missing data gracefully
- Warning messages display correctly for insufficient data
- Auto-refresh functionality works
- Navigation properly links to futures page

**Code Quality:**
- Follows existing dashboard patterns
- Consistent error handling
- Proper caching with TTL
- Type hints throughout
- Comprehensive docstrings

## Next Steps

### Immediate (Before Market Open)
✅ **COMPLETE** - Dashboard is ready for live data capture!

The futures dashboard is fully functional and ready to monitor:
- ES (S&P 500 futures)
- NQ (Nasdaq 100 futures)
- RTY (Russell 2000 futures)

### Data Collection Period (Next 2-4 Weeks)

**Status:** Active collection begins immediately

**What to Monitor:**
1. Data quality: Are futures snapshots being captured every minute?
2. Table growth: Is `data/lake/futures_snapshots` growing?
3. Dashboard updates: Can we see real-time changes?
4. No errors: Check logs for IB connection or persistence issues

**After 7 Days:**
- Correlation analysis becomes available
- Lead-lag analysis runs successfully
- Initial predictive value assessment

**After 2-4 Weeks:**
- Full predictive value assessment
- Determine if futures improve entry signals
- Decision point: Integrate into DecisionEngine or continue research

### Future Work (After 2-4 Weeks)

**If Futures Have Predictive Value:**
1. **Priority Rule 0 Integration:**
   - Add pre-market futures surge detection to DecisionEngine
   - Example: If ES up >0.5% pre-market, increase SPY entry probability

2. **Signal Enhancement:**
   - Use optimal lead time for entry timing
   - Combine with existing ML predictions
   - A-B test: ML only vs ML + futures

3. **Backtesting:**
   - Historical analysis of futures-lead strategies
   - Calculate improvement in entry accuracy
   - Risk-adjusted returns assessment

**If Futures Have Weak Predictive Value:**
1. **Continue Collection:**
   - Maintain data collection for research
   - Monitor for regime changes (correlations can shift)
   - Document findings in technical notes

2. **Alternative Approaches:**
   - Test different futures (e.g., YM - Dow Jones)
   - Test volatility futures (VX)
   - Test futures options instead of futures

3. **Documentation:**
   - Add to architecture docs: "Futures analysis completed"
   - Note: "No significant predictive value found in current sample"
   - Future teams can re-evaluate with more data

## Technical Notes

**Delta Lake Schema (futures_snapshots):**
```python
{
    'symbol': str,           # ES, NQ, RTY
    'timestamp': datetime,   # Snapshot time
    'bid': float,           # Current bid
    'ask': float,           # Current ask
    'last': float,          # Last traded price
    'volume': int,          # Volume
    'open_interest': int,   # Open interest
    'implied_vol': float,   # Implied volatility
    'change_1h': float,     # 1-hour change
    'change_4h': float,     # 4-hour change
    'change_overnight': float,  # Overnight change
    'change_daily': float,  # Daily change
    'date': date,           # Partitioning key
}
```

**Correlation Interpretation:**
- **≥0.8**: Strong correlation - highly predictive
- **0.5-0.8**: Moderate correlation - useful for confirmation
- **<0.5**: Weak correlation - limited predictive value

**Lead-Lag Interpretation:**
- Higher correlation at lead time = futures lead spot
- Peak correlation indicates optimal lead time
- Similar correlations across lead times = no clear lead-lag

**Predictive Value Metrics:**
- **Directional Accuracy**: % correct predictions (target: >55%)
- **Signal-to-Noise**: Strength of signal (target: >2.0)
- **Lead Improvement**: Correlation gain from lead time

## Performance Considerations

**Dashboard Performance:**
- 30s cache reduces Delta Lake queries
- Polars for efficient DataFrame operations
- Lazy loading of historical data (expandable sections)
- Auto-refresh optional (default: off)

**Delta Lake Performance:**
- Partitioned by symbol for efficient queries
- Time-range filtering reduces data scanned
- 1-minute batch writes avoid small files problem
- Anti-join deduplication for idempotency

**Analysis Performance:**
- Correlation calculations use Polars (fast)
- Lead-lag analysis runs in parallel per symbol
- Asof joins for efficient timestamp matching
- Progress spinners for long-running analysis

## Conclusion

Phase 8 Plan 2 is **COMPLETE**. The futures data collection system is now fully integrated into the dashboard with:

✅ Real-time futures monitoring (ES, NQ, RTY)
✅ Correlation analysis tools (ready for 2-4 week assessment)
✅ Lead-lag analysis (detect if futures lead spot)
✅ Predictive value assessment (directional accuracy, signal-to-noise)
✅ User-friendly dashboard with auto-refresh
✅ Data collection progress tracking

**The system is ready for immediate data capture before market open!**

Next major decision point: After 2-4 weeks, assess if futures improve entry signal prediction and integrate into DecisionEngine if valuable.
