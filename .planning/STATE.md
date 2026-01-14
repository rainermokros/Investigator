# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2025-01-13)

**Core value:** Automated options trading with ML-driven signals and robust risk management
**Current focus:** Phase 3 — Two-Phase Data Collection

## Current Position

Phase: 5 of 9 (ML Prediction Engine)
Plan: Not started (Phase 4 complete!)
Status: Phase 4 complete! Ready for Phase 5 (ML Prediction Engine)
Last activity: 2026-01-13 — Completed Phase 4 (ML Feature Engineering)

Progress: ██████████░░ 56% (Overall)

**Previous Phase:** Phase 4 — ML Feature Engineering ✅ COMPLETE
**Execution order:** 04-01 ✅ → 04-02 ✅ → Ready for 05-01

## Performance Metrics

**Velocity:**
- Total plans completed: 13 (Phase 0: 2, Phase 1: 1, Phase 2: 3, Phase 3: 3, Phase 4: 2)
- Average duration: < 1 hour
- Total execution time: ~5.5 hours

**By Phase:**

| Phase | Plans | Complete | Avg/Plan |
|-------|-------|----------|----------|
| 0 | 2 | 2 | < 1 hour |
| 1 | 1 | 1 | 16 min |
| 2 | 3 | 3 | 30 min |
| 3 | 3 | 3 | 20 min |
| 4 | 2 | 2 | 18 min |

**Recent Trend:**
- Last 13 plans: 00-01, 00-02, 01-01, 02-01, 02-02, 02-03, 03-01, 03-02, 03-03, 04-01, 04-02 (all complete)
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

**Plan 03-03 (2026-01-13):**
- Created validation.py with Validator class for both schedulers
- Validation rules: missing values (NaN/None), invalid values (negative, high<low), stale data
- Anomaly detection: price spikes >10%, volume surges >5x, IV changes >50%
- Market data validation: price fields, volume, timestamp age (< 2 days), bar count
- Option legs validation: Greeks (delta, gamma, theta, vega), IV range (0.1-5.0), Delta range (-1.0 to 1.0), DTE > 0
- Integrated validation into morning_scheduler.py with retry logic (60-second delay, 2 attempts)
- Integrated validation into intraday_scheduler.py via ComprehensiveEntryCollector callback
- Enhanced error handling: connection errors (30s retry), validation errors (60s retry, skip invalid data)
- Morning scheduler: fail-fast on validation failure (exit after 2 failures)
- Intraday scheduler: continue after validation failure (skip snapshot, don't stop scheduler)
- Created test_validation.py with 6 tests (all passing)
- Validation logs to /tmp/validation_*.log
- Statistics tracked: validated, rejected, anomalies
- Database integrity maintained (no bad data inserted)
- Prevents "bad data = bad model" by ensuring data quality before insertion

**Plan 04-01 (2026-01-13):**
- Target generation using z-score normalization with 6-month rolling window (126 trading days)
- Fixed z-score thresholds: -0.5 (bearish, DOWN), +0.5 (bullish, UP)
- Per-asset calculation: SPY, QQQ, IWM each have own volatility profile
- 5-day forward return calculation from daily closing prices
- Middle 1/3 dropped (ambiguous/sideways samples with -0.5 < z < 0.5)
- Created 4 database tables: model_targets, production_models, feature_importance, daily_predictions
- Aggregate intraday market_data to daily closing prices (MAX close per day)
- Filter bad prices (< 1 or > 10000) to prevent data quality issues
- Generated 2,405 targets: SPY (763), QQQ (821), IWM (821)
- Class balance: ~52% DOWN, ~48% UP (expected ~50/50)
- Z-score statistics: mean ~-0.09 (expected ~0.0), std ~1.30 (expected ~1.0)
- Date range: 2020-06-08 to 2026-01-07 (~5.5 years)
- Sample 5-day returns: SPY (-1.2% to +1.7%), QQQ (-1.7% to +2.2%), IWM (-1.2% to +4.8%)
- All data stored in database (no external files)

**Plan 04-02 (2026-01-13):**
- Feature selection using XGBoost with per-view processing to avoid memory issues
- Selected top 100 features per asset (SPY, QQQ, IWM) from 150 total features
- Per-view processing: each view (trades, bid, ask, iv) processed independently
- Process: Load view → Merge with targets (763 rows) → Train XGBoost → Save importance to JSON
- Aggregate importance across all views and select top 100 features per symbol
- Temporary JSON file for storing feature importance (deleted after aggregation)
- Completed in 76 seconds with 300 features selected (100 per symbol)
- Top features: oc_mid, max_open_close, min_open_close, prev_close, high, average, low, close
- IV NaN handling: forward-fill per symbol, then fill remaining with 0
- Feature importance range: SPY [0.018717, 0.088450], QQQ [0.019837, 0.075775], IWM [0.018419, 0.134658]
- Created selected_features table with indexes (symbol, rank, feature_name)
- All features saved to database (no external files except temporary JSON during processing)

### Deferred Issues

None yet.

### Pending Todos

None yet.

### Blockers/Concerns

None yet.

## Session Continuity

Last session: 2026-01-13 20:18
Completed: Phase 4 complete (04-02 Feature Selection with Per-View Processing)
Resume file: None

**Phase 4 Status:** 2/2 plans complete ✅ (04-01 ✅, 04-02 ✅)
**Phase 5 Status:** Not started (ready to begin)
**Next:** Phase 5 Plan 1 (05-01) - Model Training with XGBoost + Bayesian Optimization
