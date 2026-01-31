# Phase 10: System Robustness & Competitive Edge - Context

**Gathered:** 2026-01-31
**Status:** Ready for planning

<vision>
## How This Should Work

Phase 10 enhances the existing V1 system with three new monitoring capabilities - building on top of what's already working, not replacing it.

**Data Quality Monitoring:**
Add real-time data health monitoring to the existing dashboard. Show a health score (green/yellow/red) that indicates if market data coming in is clean or has issues. Alert immediately when anomalies are detected - corrupted data, missing values, outliers. This protects V1's data integrity so future model training has clean data.

**Futures Integration:**
Display pre-market futures movement (ES/NQ/RTY) in the dashboard before ETFs open at 9:30 AM ET. This gives early signals about market direction - if futures are up/down, we can anticipate ETF movement. The dashboard should show this prominently so traders can see the pre-market edge.

**Correlation Tracking:**
Monitor the correlation between futures and ETFs in real-time. Track when they diverge (futures say one thing, ETFs do another) and alert on significant divergences. This helps avoid bad trades when the relationship breaks down.

**All additions only:**
We're NOT modifying V1's existing strategies, models, or execution logic. We're adding visibility and monitoring layers on top.

</vision>

<essential>
## What Must Be Nailed

- **Data quality first** - This is the most important enhancement. If we only get one thing right, it's catching data issues early. Bad data = bad models = lost money. The monitoring must detect issues within 5 minutes and alert immediately.

- **Pre-market visibility** - Futures signals must be visible in the dashboard before market open. Traders need to see ES/NQ/RTY movement at 8:00 AM ET, not after 9:30 AM.

- **Real-time health scores** - The dashboard should show a simple green/yellow/red indicator for data health. At a glance, know if the system is healthy or has issues.

</essential>

<boundaries>
## What's Out of Scope

- **Modifying V1 strategies** - Not touching existing strategy logic, signals, or execution
- **Changing V1 models** - Not modifying how V1's models work or are trained
- **New dashboards** - Not building separate monitoring dashboards - add to existing V1 dashboard
- **Ensemble models** - Not combining models in this phase (deferred)
- **Execution optimization** - Not modifying order execution (deferred)
- **Technical debt cleanup** - Not doing refactoring (can happen anytime)

</boundaries>

<specifics>
## Specific Ideas

**Dashboard Integration:**
- Add data quality health indicator to existing dashboard (not separate page)
- Show futures pre-market movement prominently (ES/NQ/RTY at top of dashboard)
- Correlation tracking should be visible as real-time charts or heatmaps

**Alerting:**
- Alerts should go to existing notification channels (Slack/email already set up)
- Data quality alerts = critical (immediate notification)
- Correlation divergence alerts = warning (can be batched)

**Futures Display:**
- Show ES, NQ, RTY pre-market movement starting at 7:00 AM ET (before futures open at 8:00 AM ET)
- Display as % change from previous close
- Color-coded: green (up), red (down)
- Historical context: show 5-day moving average for comparison

**Data Quality Dashboard:**
- Real-time health score: 0-100 scale, color-coded (green >80, yellow 50-80, red <50)
- Anomaly count in last hour: "3 anomalies detected in SPY data"
- Show which symbols have issues: "SPY: missing values, QQQ: stale data"
- Drill-down capability: click to see detailed metrics

</specifics>

<notes>
## Additional Context

**V1 is already running** - this phase adds monitoring and futures visibility, doesn't rebuild the system.

**Data integrity is critical** - user emphasized this repeatedly. Bad data corrupts future model training. The system must catch issues early.

**Pre-market edge** - futures move 2.5 hours before ETFs open. This is a leading indicator that V1 should be able to see and act on.

**Correlation monitoring** - futures and ETFs usually move together. When they diverge, something's wrong (market regime change, news event, data issue). System should detect this and alert.

**Enhancement philosophy** - add value without breaking what works. All additions are non-invasive.

</notes>

---

*Phase: 10-system-robustness-competitive-edge*
*Context gathered: 2026-01-31*
