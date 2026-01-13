# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2025-01-13)

**Core value:** Automated options trading with ML-driven signals and robust risk management
**Current focus:** Phase 3 — Two-Phase Data Collection

## Current Position

Phase: 3 of 9 (Two-Phase Data Collection) ⚙️ IN PROGRESS
Plan: 3 of 3 in current phase (03-01, 03-02 complete)
Status: 03-01, 03-02 complete, ready for 03-03
Last activity: 2026-01-13 — Completed 03-02 (Intraday Scheduler)

Progress: ██████████░░ 67%

**Current Phase:** Phase 3 — Two-Phase Data Collection
**Execution order:** 03-01 ✅ → 03-02 → 03-03 (03-02/03-03 can run in parallel)

## Performance Metrics

**Velocity:**
- Total plans completed: 7 (Phase 0: 2, Phase 1: 1, Phase 2: 3, Phase 3: 1)
- Average duration: < 1 hour
- Total execution time: ~3.5 hours

**By Phase:**

| Phase | Plans | Complete | Avg/Plan |
|-------|-------|----------|----------|
| 0 | 2 | 2 | < 1 hour |
| 1 | 1 | 1 | 16 min |
| 2 | 3 | 3 | 30 min |
| 3 | 3 | 1 | 30 min |

**Recent Trend:**
- Last 7 plans: 00-01, 00-02, 01-01, 02-01, 02-02, 02-03, 03-01 (all complete)
- Trend: → maintaining velocity

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

**Plan 00-01 (2025-01-13):**
- Store JSON data as TEXT columns (not fully normalized) to maintain flexibility
- Keep original `v4/data/entry_data.db` as backup during transition
- Use config system for database path management (single source of truth)
- Central database location: `db/sentiment_data.db` at project root (not in v4/ subdirectory)
- Deprecation strategy: old constants kept for backward compatibility but marked deprecated

**Plan 01-01 (2025-01-13):**
- Keep all 71 ETFs (100% qualification success, exceeds 70+ requirement)
- Store conIds in trading table for performance (eliminates re-qualification)
- Create reusable test scripts for ongoing validation
- Infrastructure working correctly, no code changes needed

**Plan 02-01 (2025-01-13):**
- Token bucket algorithm chosen for rate limiting (allows burst + long-term limit)
- Default rate: 5 req/s for historical data, burst capacity: 10
- Health checks excluded from rate limiting for fast detection
- Auto-adjust reduces rate by 50% on detection of errors 321/162/200
- RateLimiter utility created in v4/utils/ with async token bucket implementation

**Plan 02-02 (2025-01-13):**
- OCA (One-Cancels-All) orders used for atomic multi-leg execution (IB native feature)
- Simultaneous placement required (not sequential) for true atomicity
- 30-second timeout for fill monitoring with configurable parameter
- Rollback cancels all orders on partial fill detection
- Single-leg execute_trade() unchanged for backward compatibility
- Created v4/execution/types.py to resolve circular import between executor and errors

**Plan 02-03 (2025-01-13):**
- ConnectionPool class with semaphore-based management for parallel data collection
- Pool size default: 4 connections (sequential client_ids from config)
- Acquire/release pattern for connection reuse
- execute_parallel() method for concurrent task execution across pool
- Integrated into collect_entry_data.py with --pool-size and --no-pool CLI flags
- Timing metrics: duration, throughput (ETFs/second), theoretical speedup
- Test script created for performance verification (sequential vs pool_size=2 vs pool_size=4)
- Expected 4x speedup with pool_size=4 (28 minutes → 7 minutes for 71 ETFs)

**Phase 3 Planning (2025-01-13):**
- User corrected Phase 3 timing vision: 9:00 AM (once daily) + 9:30-4:00 (every 10 min)
- Original roadmap (4:00 PM + 8:30 AM) was incorrect
- Two schedulers: morning (historical ETF) + intraday (option legs every 10 min)
- Standard cron scheduling (no complex scheduler library needed)
- Connection pool utilized for intraday scheduler (4 connections)
- Validation utilities to prevent "bad data = bad model"
- systemd service for intraday scheduler (auto-start on boot)
- cron for morning scheduler (Monday-Friday at 9:00 AM)

**Plan 03-01 (2026-01-13):**
- Created morning_scheduler.py with 9:00-9:45 AM ET time window
- Implemented IB Gateway connection retry logic (2 attempts, 30s delay)
- Added --force flag for testing outside time window
- Created start_morning_scheduler.sh cron wrapper with log rotation
- Comprehensive README with setup instructions and troubleshooting
- All 5 tests passing (time zone, database, IB connection, data insertion, error handling)
- Verified 1,888,742 records in market_data, 71 ETF contracts
- Logs to /tmp/morning_scheduler.log and logs/morning_scheduler_YYYYMMDD.log
- Cron: 0 9 * * 1-5 /path/to/v4/schedulers/start_morning_scheduler.sh

**Plan 03-02 (2026-01-13):**
- Created intraday_scheduler.py with 9:30 AM - 4:00 PM ET market hours
- Auto-start at 9:30 AM (sleeps if started early)
- Auto-stop at 4:00 PM ET (graceful shutdown)
- Connection pool integration (pool_size=4) from Phase 2
- Collection loop every 10 minutes during market hours
- Retry logic: 2 attempts with 30-second delay on IB errors
- Graceful shutdown handling (SIGTERM/SIGINT)
- Created start_intraday_scheduler.sh with virtual environment support
- Created intraday_scheduler.service systemd unit for auto-start on boot
- Comprehensive README with systemd and cron setup instructions
- Test script with 7 tests (market hours, database, collector, IB connection, single collection, connection pool, flags)
- Basic tests passing (market hours, database, flags)
- Logs to /tmp/intraday_scheduler.log and logs/intraday_scheduler_YYYYMMDD.log
- Expected performance: 72 records/collection, 2,808 records/day, 4x speedup with pool

### Deferred Issues

None yet.

### Pending Todos

None yet.

### Blockers/Concerns

None yet.

## Session Continuity

Last session: 2026-01-13 14:00
Stopped at: Phase 3 Plan 2 complete (03-02 Intraday Scheduler)
Resume file: None

**Phase 2 Status:** 3/3 plans complete ✅
**Phase 3 Status:** 2/3 plans complete (03-01 ✅, 03-02 ✅, 03-03 remaining) ⚙️
**Next:** Execute 03-03 (Error Handling and Validation)
