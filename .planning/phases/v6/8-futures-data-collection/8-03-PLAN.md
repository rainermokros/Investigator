---
phase: 8-futures-data-collection
plan: 03
type: execute
wave: 2
depends_on: ['8-01', '8-02']
files_modified: [v6/src/v6/system_monitor/futures_analyzer/futures_analyzer.py, v6/src/v6/system_monitor/dashboard/data/futures_data.py, v6/src/v6/system_monitor/dashboard/pages/6_futures.py, v6/src/v6/system_monitor/dashboard/app.py]
autonomous: true

must_haves:
  truths:
    - "Dashboard displays ES, NQ, RTY futures with real-time updates"
    - "Correlation analysis calculates ES-SPY, NQ-QQQ, RTY-IWM correlations"
    - "Lead-lag analysis detects if futures movements lead spot ETFs"
    - "7-day data requirement enforced before showing analysis"
    - "Cache refresh button clears Streamlit cache and reruns"
  artifacts:
    - path: "v6/src/v6/system_monitor/futures_analyzer/futures_analyzer.py"
      provides: "Correlation and lead-lag analysis"
      exports: ["FuturesAnalyzer"]
    - path: "v6/src/v6/system_monitor/dashboard/data/futures_data.py"
      provides: "Dashboard data loader with caching"
      exports: ["get_latest_snapshots", "get_historical_snapshots"]
    - path: "v6/src/v6/system_monitor/dashboard/pages/6_futures.py"
      provides: "Streamlit futures monitoring page"
      contains: "show_futures_page"
    - path: "v6/src/v6/system_monitor/dashboard/app.py"
      provides: "Dashboard navigation with futures link"
  key_links:
    - from: "v6/src/v6/system_monitor/dashboard/pages/6_futures.py"
      to: "v6/src/v6/system_monitor/futures_analyzer/futures_analyzer.py"
      via: "FuturesAnalyzer.calculate_correlation"
      pattern: "FuturesAnalyzer.*calculate"
    - from: "v6/src/v6/system_monitor/dashboard/data/futures_data.py"
      to: "data/lake/futures_snapshots"
      via: "DeltaTable.to_pandas"
      pattern: "DeltaTable.*to_pandas"
---

<objective>
Build dashboard integration and analysis tools to visualize futures data and assess predictive value over time.

Purpose: Make futures data visible in real-time dashboard and create correlation analysis tools to determine if futures improve entry signal prediction. After 2-4 weeks of data accumulation, we can assess predictive value.

Output: Working futures dashboard with real-time display, correlation analysis, and lead-lag detection.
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
@.planning/phases/v6/8-futures-data-collection/8-02-PLAN.md
</context>

<tasks>

<task type="auto">
  <name>Task 1: Implement futures correlation analyzer</name>
  <files>v6/src/v6/system_monitor/futures_analyzer/futures_analyzer.py</files>
  <action>
    Create FuturesAnalyzer class with:

    **Core Methods:**
    - calculate_correlation(futures_symbol: str, spot_symbol: str, days: int = 7) -> float
      - Rolling correlation between futures and spot ETFs
      - Uses Polars correlation calculation
      - Returns -1 to 1 correlation coefficient
      - Minimum 7 days data requirement (returns None if insufficient)

    - calculate_lead_lag(futures_symbol: str, spot_symbol: str, max_lead_minutes: int = 60, days: int = 7) -> Dict[int, float]
      - Tests if futures movements lead spot by X minutes
      - Lead times: 5, 15, 30, 60 minutes
      - Returns correlation at each lead time
      - Identifies optimal lead time

    - assess_predictive_value(futures_symbol: str, spot_symbol: str, days: int = 7) -> Dict[str, Any]
      - Directional accuracy: % correct directional predictions
      - Signal-to-noise ratio: corr² / (1 - corr²)
      - Optimal lead time identification
      - Lead improvement vs base correlation

    **Technical Details:**
    - Delta Lake time-travel queries via FuturesDataReader
    - Asof joins for timestamp matching (1-minute tolerance)
    - Null value handling and data validation
    - Futures-ETF mappings: ES→SPY, NQ→QQQ, RTY→IWM
    - Data sources: futures_snapshots and option_snapshots (underlying_price)

    Per RESEARCH Pattern 5: Use asof joins to align futures and spot data on timestamp.
  </action>
  <verify>FuturesAnalyzer calculates ES vs SPY correlation, lead-lag analysis returns dict with 4 lead times, insufficient data returns None with warning</verify>
  <done>Futures correlation analyzer with lead-lag and predictive value assessment</done>
</task>

<task type="auto">
  <name>Task 2: Create futures data loader for dashboard</name>
  <files>v6/src/v6/system_monitor/dashboard/data/futures_data.py</files>
  <action>
    Create futures data loader module with:
    - get_latest_snapshots() -> Dict[str, dict]
      - Loads latest snapshots from Delta Lake
      - Uses @st.cache_data(ttl=30) for caching
      - Returns {symbol: {last, bid, ask, changes...}}

    - get_historical_snapshots(symbol: str, hours: int = 4) -> pl.DataFrame
      - Time-series data for charts
      - Cached with TTL=30

    - get_change_metrics(symbol: str) -> Dict[str, float]
      - Returns 1h, 4h, overnight, daily changes
      - Cached with TTL=30

    - format_change(value: float) -> str with color
      - Returns formatted string with color indicator

    - Error handling: return empty dict/DataFrame if no data
    - Use existing dashboard data patterns (position_data.py, portfolio.py)
  </action>
  <verify>get_latest_snapshots returns ES, NQ, RTY data from Delta Lake, cache works (30s TTL), empty dict when no data available</verify>
  <done>Futures data loader with Streamlit caching and Delta Lake integration</done>
</task>

<task type="auto">
  <name>Task 3: Create futures dashboard page</name>
  <files>v6/src/v6/system_monitor/dashboard/pages/6_futures.py</files>
  <action>
    Create Streamlit dashboard page with:

    **Real-Time Display:**
    - Page title: "Futures Data"
    - Futures snapshot table (ES, NQ, RTY)
    - Columns: Symbol, Bid, Ask, Last, Volume, Change 1H, Change 4H, Change Overnight, Change Daily
    - Color-coded changes (green for positive, red for negative)
    - Data freshness indicator (timestamp of latest snapshot)
    - Cache refresh button in sidebar (st.cache_data.clear() + st.rerun())
    - Auto-refresh toggle (default: off)

    **Historical Charts:**
    - 4-hour price history for each futures contract
    - Line charts with min/max statistics
    - Expandable sections per symbol

    **Correlation Analysis (after 7 days):**
    - Correlation coefficients display (ES-SPY, NQ-QQQ, RTY-IWM)
    - Color-coded by strength (≥0.8 strong, ≥0.5 moderate, <0.5 weak)
    - Three-column metrics layout

    **Lead-Lag Analysis:**
    - Lead time results: 5, 15, 30, 60 minute correlations
    - Optimal lead time highlighted
    - Expandable sections per pair

    **Predictive Value Assessment:**
    - Directional accuracy percentage
    - Signal-to-noise ratio
    - Overall assessment (strong/moderate/weak)
    - Integration recommendations

    **Data Collection Progress:**
    - 7-day data requirement warning
    - Progress percentage indicator
    - Start/end timestamps display

    Use existing dashboard patterns (pages/1_positions.py, pages/2_portfolio.py)
  </action>
  <verify>Dashboard page loads, futures table displays with color coding, charts render with 4-hour data, 7-day warning appears when insufficient data, refresh button clears cache</verify>
  <done>Futures dashboard page with real-time display and correlation analysis</done>
</task>

<task type="auto">
  <name>Task 4: Update dashboard app navigation</name>
  <files>v6/src/v6/system_monitor/dashboard/app.py</files>
  <action>
    Update main dashboard app:
    - Import futures page: from pages.6_futures import show_futures_page
    - Add to PAGES list: {"name": "Futures", "func": show_futures_page}
    - Position in navigation: After "Paper Trading" page
    - Icon: Use appropriate icon or emoji (📊)
    - Update home page documentation if present
    - Ensure page routing includes new page

    Navigation order:
    1. Overview (Home)
    2. Positions
    3. Portfolio
    4. Alerts (if enabled)
    5. System Health
    6. Paper Trading
    7. Futures (NEW)
  </action>
  <verify>Dashboard app loads without errors, Futures page appears in navigation, clicking navigates to futures page</verify>
  <done>Dashboard navigation updated with futures page link</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] FuturesAnalyzer calculates ES vs SPY correlation with test data
- [ ] Dashboard data loader loads from Delta Lake with 30s cache
- [ ] Dashboard page displays futures table with color coding
- [ ] Charts render with historical data (4-hour view)
- [ ] Navigation includes Futures page
- [ ] Warning message appears with insufficient data (< 7 days)
- [ ] Refresh button clears cache and reloads
</verification>

<success_criteria>
- Futures data visible in dashboard with real-time updates
- Correlation analysis tools functional (ready for 2-4 week assessment)
- Dashboard displays futures vs spot comparison charts
- Lead-lag analysis working (detects if futures lead spot)
- Ready to collect data for 2-4 weeks before assessing predictive value
</success_criteria>

<output>
After completion, create `.planning/phases/v6/8-futures-data-collection/8-03-SUMMARY.md`

**Note:** This completes Phase 8. The system is now ready for 2-4 weeks of data collection before assessing if futures improve entry signal prediction.
</output>
