# Phase 1: IBKR Data Ingestion - Context

**Gathered:** 2026-01-29
**Status:** Ready for planning

<vision>
## How This Should Work

An ongoing data sync system that fetches 10 years of historical daily bars for SPY, QQQ, IWM, VIX, and GLD from Interactive Brokers, then keeps the data current with daily appends.

The pattern is: one-time backfill of full history, then simple daily appends to stay current. Not a complex real-time streaming system, but a reliable batch collector that runs periodically to ensure we always have complete, up-to-date historical data for regime modeling.

</vision>

<essential>
## What Must Be Nailed

**Data quality & completeness is the non-negotiable.**

Zero gaps, zero duplicates, perfect continuity in the time series. The ML models will fail silently if the data has issues - missing trading days, duplicated bars, or inconsistencies will corrupt the regime labels. Data integrity trumps speed, simplicity, or clever architecture.

If we only get one thing right, it's that the collected data is pristine and complete.

</essential>

<boundaries>
## What's Out of Scope

- **Real-time streaming** - No live data feeds, no intraday updates, no WebSocket connections. This is historical daily bars only.
- **Complex storage** - Don't build a database system. Simple file-based storage (Parquet/CSV) is sufficient.
- **Generic framework** - We're fetching SPY/QQQ/IWM/VIX/GLD specifically, not building a universal ticker-fetching platform.
- **Analysis features** - Just collect and validate. No visualization, no statistics, no anomaly detection dashboards in this phase.

</boundaries>

<specifics>
## Specific Ideas

Standard approach is fine. Use typical Python patterns for IBKR data collection:

- CLI scripts or simple Python modules - whichever is more practical
- Standard file storage (Parquet preferred for time series efficiency)
- Clear progress indication during backfill (know where it's at)
- Validation that confirms completeness after each fetch

No particular look/feel requirements - this is foundational infrastructure, not a user-facing feature.

</specifics>

<notes>
## Additional Context

The user emphasized that this is **historical daily bars only** - no real-time complexity needed. The key insight is that once we have the 10-year backfill, ongoing maintenance is trivial (just append daily bars).

Priority is data quality over cleverness. Better to have simple, correct data than complex infrastructure with edge cases. The regime models depend entirely on this data being pristine.

</notes>

---

*Phase: 01-ibkr-data-ingestion*
*Context gathered: 2026-01-29*
