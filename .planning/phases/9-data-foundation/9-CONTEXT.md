# Phase 9: Data Foundation - Context

**Gathered:** 2026-01-30
**Status:** Ready for research (research complete)

<vision>
## How This Should Work

I need complete data infrastructure to understand both WHY trades happened and HOW strategies performed.

The audit trail lets me trace any decision back to its source - what signals fired, what ML models said, what market regime we were in. The performance data shows me what's working - P&L per strategy, Greeks over time, how performance correlates with market conditions.

This is the data layer that everything else builds on. It's not about visualization (that comes later) - it's about having a rock-solid, queryable record of every decision and every outcome.

</vision>

<essential>
## What Must Be Nailed

- **Complete audit trail** - I can trace any trade back to the exact signals and market conditions that triggered it
- **Performance tracking** - I can see which strategies make money and correlate that with market regimes
- **Both equally important** - Audit and performance data are two sides of the same coin

</essential>

<boundaries>
## What's Out of Scope

- **Dashboard/visualization** - that's Phase 12 (Analytics & Insights)
- **Advanced analytics** - just infrastructure, not analysis tools yet
- **Strategy intelligence** - that's Phase 10 (using this data to make decisions)
- **Execution changes** - that's Phase 11 (OCA/bracket orders)

This phase is purely about the data foundation: tables, persistence, and queryability.

</boundaries>

<specifics>
## Specific Ideas

No specific requirements - use standard Delta Lake patterns. The research shows we already have proven patterns in the codebase (anti-join deduplication from futures_persistence.py) that we should reuse.

</specifics>

<notes>
## Additional Context

Research is complete (9-RESEARCH.md). Key finding: Python deltalake library doesn't support MERGE operations, but we already have a battle-tested anti-join deduplication pattern that's simpler and faster for our use case.

Phase 9 establishes 3 tables:
1. **market_regimes** - Track regime state over time
2. **performance_metrics** - Track strategy P&L, Greeks, DTE, regime
3. **entry_signals** - Audit trail for trade entry decisions

Plus upsert operations (Plan 9-04) using existing patterns from the codebase.

</notes>

---

*Phase: 9-data-foundation*
*Context gathered: 2026-01-30*
*Research complete: 2026-01-30*
