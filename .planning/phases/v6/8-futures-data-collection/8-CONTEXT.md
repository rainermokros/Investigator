# Phase 8: Futures Data Collection - Context

**Gathered:** 2026-02-07
**Status:** Ready for planning

## Phase Boundary

Collect ES/NQ/RTY futures data as leading indicators for entry signal prediction. This includes IB API integration for real-time futures data subscription, Delta Lake persistence for time-series storage, dashboard integration with correlation analysis, and performance optimizations for queries.

## Implementation Decisions

### Change Metrics
- Calculate all change intervals: 1h, 4h, overnight, daily
- Store exact percentage values (no thresholds or categorization)
- Overnight change references previous day close (4:15pm ET futures, 4:00pm ETF)
- Raw percentages only — downstream logic handles thresholds

### Contract Rollover
- Use continuous futures contracts (no expiry specified, IB returns front-month automatically)
- No validation or tracking of rollover behavior
- No special handling for CME maintenance window (5-6pm ET)
- Store raw prices only — no contract metadata or adjustment needed

### Data Collection Frequency
- Collect futures snapshots every 15 minutes
- Use batch writes to Delta Lake (not immediate writes)
- Collect 24/7 — futures trade 23 hours/day
- No retention limit — keep historical data indefinitely for backtesting

## Specific Ideas

Futures provide early market signals for trading decisions. The key value is pre-market and after-hours insights since futures trade 23h/day vs 6.5h for equities.

## Deferred Ideas

None — discussion stayed within phase scope.

---

*Phase: 08-futures-data-collection*
*Context gathered: 2026-02-07*
