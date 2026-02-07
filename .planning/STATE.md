# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-01-30)

**Core value:** Reliable, fault-tolerant data collection with leading indicator analysis
**Current milestone:** v1.1 Trading System Enhancements (IN PROGRESS)
**Current focus:** Phase 10 - System Robustness & Competitive Edge

## Current Position

Milestone: v1.1 Trading System Enhancements
Phase: 10.5 of 11+ (Production Readiness)
Plan: 4 of 4 complete
Status: In progress (Phase 10 complete, Phase 10.5 complete, pending Phase 11)
Last activity: 2026-02-07 — Completed 10.5-04 (Regime-Aware Position Sizing)

Progress: ██████████░░ 95% (v1.0 complete, v1.1 in progress)

## Performance Metrics

**Milestone v1.0 Velocity:**
- Total plans completed: 6 (3 in Phase 1, 3 in Phase 8)
- Average duration: ~5 min/plan
- Total execution time: ~30 min
- Milestone duration: 4 days (2026-01-27 → 2026-01-30)

**Milestone v1.1 Velocity:**
- Total plans completed: 8 (5 in Phase 9, 3 in Phase 10)
- Average duration: ~11 min/plan
- Total execution time: ~88 min
- Phase duration: 2 days (2026-01-30 → 2026-01-31)

**By Phase:**

| Phase | Plans | Total | Avg/Plan | Status |
|-------|-------|-------|----------|--------|
| 1. V4 Codebase Analysis | 3/3 | 3 | ~5 min | Complete |
| 8. Futures Data Collection | 3/3 | 3 | ~6 min | Complete |
| 9. Trading System Infrastructure | 5/5 | 5 | ~14 min | Complete |
| 10. System Robustness & Competitive Edge | 3/6 | 6 | ~7 min | In progress |
| 11. Backtesting & Validation | 0/2 | 2 | ~30 min (est) | Not started |

**Recent Trend:**
- Last 11 plans: 8-01, 8-02, 8-03, 09-01, 09-02, 09-03, 09-04, 09-05, 10-01, 10-02, 10-03 (all complete)
- Trend: Production-ready code with comprehensive test coverage
- Next: Phase 10 (3 remaining plans), Phase 11 (2 plans)

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

**Phase 1 Decisions:**
- Signal-based strategy pattern is proven (strategies return signals, don't execute)
- XGBoost + WoE transformation works well (62-65% accuracy, 0.68 AUC)
- Probability zone routing is effective (0.33/0.66 thresholds)
- Caretaker decision engine is mature (8-priority system)
- Repository pattern with retry logic essential for fault tolerance

**Phase 8 Decisions:**
- Date partitioning applied to new writes only (no backfill migration for existing data)
- Z-ordering optimization run as separate cron job (not integrated into write path for simplicity)
- Cache refresh buttons pattern established (st.cache_data.clear() + st.rerun())

**Phase 9 Decisions:**
- All tables partitioned by timestamp (consistent with futures_snapshots pattern)
- Anti-join deduplication for idempotent writes (simpler than MERGE, avoids DuckDB dependency)
- Store complex data as JSON (flexible schema for greeks, metadata, context fields)
- Upsert uses read-merge-write pattern (compatible with Delta Lake operations)
- OCA type '1' for conditional execution (cancel all remaining when one fills)
- Max SL ratio = 2.0x net premium (conservative risk management)
- SL/TP linked to entry via OCA (IB handles cancellation automatically)
- Strategy-specific bracket levels (different formulas for IC vs spreads vs wheel)
- Black-Scholes model for real-time option pricing (adequate for estimation, computationally efficient)
- Dashboard auto-refresh at 30s interval (balances freshness vs performance)
- Single source of truth for P&L calculations (calculator reused across pages)

**Phase 10 Decisions (10-01):**
- IsolationForest with contamination='auto' (no manual threshold tuning)
- Health score formula: base 100, -5 per anomaly, -10 for stale, -20 for >5% missing
- Alert rate limiting: 1/hour per source, critical bypasses limit
- Evidently AI NOT used initially (IsolationForest sufficient for basic anomaly detection)
- Streamlit native components for dashboard consistency (external dashboards not needed)

**Phase 10 Decisions (10-02):**
- Pre-market futures display from 7:00 AM ET (2.5 hours before ETFs open)
- % change from previous close as primary metric (not absolute price)
- 5-day moving average for historical context (simple, not overfitting)
- 3-column layout (ES, NQ, RTY side-by-side) for easy comparison
- Color-coded indicators (green up, red down) for instant visual feedback
- Prominent placement at top of dashboard (not buried)
- 30-second cache balances freshness with performance
- Sparkline charts show 5-day trend history

**Phase 10 Decisions (10-03):**
- 60-minute rolling window for futures-ETF correlation (smooths intraday noise)
- Z-score threshold >2 (2 standard deviations) for divergence detection
- Rate limiting: 1 alert per day per pair (24-hour window, divergence is slower-moving)
- Only alert during market hours (8am-5pm ET when both instruments active)
- 9 pairs tracked: ES-SPY, NQ-QQQ, RTY-IWM (direct) + 6 cross-pairs for completeness
- Delta Lake table for historical divergences (correlation_divergences)

**Phase 10.5 Decisions (10.5-01):**
- 0.5% threshold for stale data detection (balances safety vs false positives)
- Fail-closed behavior (reject orders when price cannot be verified)
- Midpoint of bid/ask for live price (more accurate than last/close)
- Integration point before execute_entry (not before evaluate_entry_signal)
- Warning-level logging for stale data rejections (for monitoring)

**Phase 10.5 Decisions (10.5-02):**
- Daily execution at 10:00 AM ET (after data collection at 8:00 AM and strategy analysis at 9:45 AM)
- Market open requirement enforced via require_market_open=True (prevents off-hours execution)
- Priority 25 ensures runs after data collection (priority 30+) but before other execution tasks
- Completion markers written to data/lake/scheduler_config/completions with append mode for history
- Graceful failure handling - completion marker write failures don't affect main execution
- Helper method ensure_execute_best_strategies_exists() for backfilling tasks to existing installations

**Phase 10.5 Decisions (10.5-03):**
- ClientIDRegistry path fixed to correctly resolve to v6/config/client_ids.json (was v6/src/v6/config/client_ids.json)
- Added auto_register_if_missing() convenience method for scripts to auto-register if not already in registry
- All 14 V6 scripts now tracked in registry with no conflicts
- CLIENT_ID_REFERENCE.md documents current state and migration path for remaining hardcoded scripts

**Phase 10.5 Decisions (10.5-04):**
- Created DerivedStatisticsTable stub to fix missing dependency (graceful degradation - returns empty stats)
- Fixed import path in enhanced_market_regime.py (v6.decisions -> v6.strategy_builder.decision_engine)
- RegimeAwarePositionSizer with configurable YAML multipliers (high_volatility: 0.5x, crash: 0.25x)
- Minimum quantity of 1 enforced (never zero unless base is zero)
- Position sizes automatically adjusted in EntryWorkflow based on market regime

### Deferred Issues

None yet.

### Pending Todos

None yet.

### Blockers/Concerns

None.

## Roadmap Evolution

**Phase 9 added:**
- Date: 2026-01-30
- Description: Trading System Infrastructure Enhancements
- Reason: Post-v1.0 enhancements to add data tables, strategy templates, advanced order types, and performance tracking
- Enhancements: 10 items (market_regimes, performance_metrics, signals, upsert, strategy templates, performance tracking, regime-aware selection, OCA orders, bracket orders, unrealized P&L)
- Status: Complete (5/5 plans) - 2026-01-31

**Phase 10-11 added:**
- Date: 2026-01-31
- Description: System Robustness & Competitive Edge + Backtesting & Validation
- Reason: Build production-ready system with data quality monitoring, ensemble models, futures integration, execution optimization, and rigorous validation before live deployment
- Phase 10: 6 plans (data quality, ensembles, futures integration, correlation monitoring, execution optimization, technical debt)
- Phase 11: 2 plans (backtesting engine, live paper trading)
- Success criteria: Data quality issues detected in 5min, ensemble accuracy 66%+, futures signals integrated, execution slippage reduced 20%, backtesting shows positive edge, paper trading achieves 60%+ accuracy

## Session Continuity

Last session: 2026-02-07
Last action: Completed 10.5-04 (Regime-Aware Position Sizing)
Next action: Continue with Phase 11 plans (Backtesting & Validation) or new requirements
Resume file: None
