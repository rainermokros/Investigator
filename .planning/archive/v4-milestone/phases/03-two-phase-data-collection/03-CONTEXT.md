# Phase 3: Two-Phase Data Collection - Context

**Gathered:** 2025-01-13
**Status:** Ready for planning

<vision>
## How This Should Work

The system needs to run two automated collection schedules daily:

**1. Morning Collection (9:00 AM ET):**
- Historical ETF data for all 70+ ETFs
- Uses existing `TWSDataFetcher` (already works, tested)
- Checks `last_updates` view for incremental updates
- Collects: prices, volume, Greeks, IV, historical volatility
- One-time daily run to establish baseline

**2. Intraday Collection (9:30 AM - 4:00 PM ET):**
- Option legs data every 10 minutes during market hours
- Uses existing `collect_entry_data.py` with connection pool from Phase 2
- Collects 24 option legs per strategy with 50+ features
- This is the ML training database - ALL available data (price, volume, IV, Greeks, etc.)
- Connection pool (4 connections) makes this fast enough for real-time

**Key Point:** The roadmap's original "4:00 PM + 8:30 AM" timing was incorrect. The actual vision is:
- 9:00 AM: Once-daily historical ETF collection
- 9:30-4:00: Every-10-min option legs collection during market hours

Both collections use existing scripts - just need scheduling automation.
</vision>

<essential>
## What Must Be Nailed

- **Automated, reliable scheduling** - Both schedulers must run automatically at the right times without manual intervention
- **Option legs scheduler priority** - The 9:30-4:00 every-10-min collection is the critical path (ML training data)
- **Morning scheduler reliability** - 9:00 AM collection must run successfully to establish daily baseline
- **No data loss** - Schedulers must handle IB connection issues gracefully (retry on failure)
</essential>

<boundaries>
## What's Out of Scope

- **No 4:00 PM post-market collection** - The morning 9:00 AM run covers this (roadmap was incorrect)
- **No 8:30 AM pre-market collection** - Not needed per user's clarification
- **No monitoring UI** - No dashboards, status pages, or live progress tracking in this phase
- **No advanced scheduling features** - No conflict prevention systems, no dynamic scheduling adjustments
- **No real-time monitoring** - KPI dashboard comes later in Phase 8
</boundaries>

<specifics>
## Specific Ideas

- **Standard cron scheduling** - Use cron-like scheduling (run at specific times, no special requirements)
- **Reuse existing infrastructure** - Both collectors already exist and work:
  - `TWSDataFetcher` for 9:00 AM historical collection (330 contracts tested)
  - `collect_entry_data.py` for 9:30-4:00 option legs (with connection pool support)
- **Connection pooling utilized** - Option legs scheduler uses the 4-connection pool from Phase 2 for speed
- **Simple logging** - Basic logs showing when schedulers run and success/failure status
- **No special scheduler requirements** - Standard scheduling approaches are fine
</specifics>

<notes>
## Additional Context

**User's Clarification:**
The user corrected the roadmap's timing:
- Roadmap said: 4:00 PM + 8:30 AM collection
- User clarified: 9:00 AM (once daily) + 9:30-4:00 (every 10 min)

**Reason for Two Schedules:**
- 9:00 AM: Historical data establishes baseline for the day (efficient, once-daily)
- 9:30-4:00: Option legs are slow to fetch, need connection pool, and provide real-time ML training data

**Existing Infrastructure Verified:**
- `TWSDataFetcher` tested: 330 contracts, 1.8M rows in database, working correctly
- `collect_entry_data.py` exists with connection pool support (--pool-size flag)
- Both use `db/sentiment_data.db` (consolidated in Phase 0)
- 71 ETFs with conIds stored (Phase 1)

**Integration Point:**
The strategy module defines which 24 option contracts to collect - Phase 3 just schedules the collection, doesn't change what gets collected.

</notes>

---

*Phase: 03-two-phase-data-collection*
*Context gathered: 2025-01-13*
