# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-01-30)

**Core value:** Reliable, fault-tolerant data collection with leading indicator analysis
**Current milestone:** v1.2 Entry Manager Streamlining (PLANNED)
**Current focus:** Phase 12 - Entry Manager - Strategy Builder Streamlining

## Current Position

Milestone: v1.2 Entry Manager Streamlining → v1.3 Bug Fixes & Monitoring
Phase: Post-v1.2 Monitoring & Hotfix
Plan: Operational validation
Status: LIVE PAPER TRADING (IBKR Port 7497)
Last activity: 2026-02-09 — Critical bug found: futures data written to wrong path

Progress: ██████████░░ 99% (v1.0 complete, v1.1 complete, v1.2 complete)

**CRITICAL ISSUES FOUND (2026-02-09):**
- 🔴 `collect_futures_snapshots.py` line 222: Wrong path `/bot/data/lake/` instead of `/bot/v6/data/lake/`
- 🔴 v6 Delta Lake shows data from 7:31 AM (7+ hours stale)
- ⚠️ All 3 Iron Condor executions failed today (SPY, QQQ, IWM)
- ℹ️ 12 positions in IBKR but market_price=NULL (sync issue)

## Performance Metrics

**Milestone v1.0 Velocity:**
- Total plans completed: 6 (3 in Phase 1, 3 in Phase 8)
- Average duration: ~5 min/plan
- Total execution time: ~30 min
- Milestone duration: 4 days (2026-01-27 → 2026-01-30)

**Milestone v1.1 Velocity:**
- Total plans completed: 19 (5 in Phase 9, 7 in Phase 10, 4 in Phase 10.5, 2 in Phase 11)
- Average duration: ~10 min/plan
- Total execution time: ~190 min
- Phase duration: 10 days (2026-01-30 → 2026-02-08)

**By Phase:**

| Phase | Plans | Total | Avg/Plan | Status |
|-------|-------|-------|----------|--------|
| 1. V4 Codebase Analysis | 3/3 | 3 | ~5 min | Complete |
| 8. Futures Data Collection | 3/3 | 3 | ~6 min | Complete |
| 9. Trading System Infrastructure | 5/5 | 5 | ~14 min | Complete |
| 10. System Robustness & Competitive Edge | 7/7 | 7 | ~8 min | Complete |
| 10.5. Production Readiness | 4/4 | 4 | ~6 min | Complete |
| 11. Backtesting & Validation | 2/2 | 2 | ~10 min/plan | Complete |
| 11.5. Spread Integrity Rules | 1/1 | 1 | ~60 min | Complete |
| 12. Entry Manager Streamlining | 4/4 | 4 | ~20 min/plan | Complete |

**Recent Trend:**
- Last 30 plans: 8-01, 8-02, 8-03, 09-01, 09-02, 09-03, 09-04, 09-05, 10-01, 10-02, 10-03, 10-04, 10-05, 10-06, 10-07, 10.5-01, 10.5-02, 10.5-03, 10.5-04, 11-01, 11-02, 11.5-01, 12-01, 12-02, 12-03, 12-04 (all complete)
- Trend: Production-ready code with comprehensive test coverage
- Phase 12 Entry Manager Streamlining complete: Scoring Engine, Budget Pre-Filter, Gatekeeper, Feedback Loop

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

**Phase 10 Decisions (10-06):**
- Crowding defined by put/call ratio extremes (5th/95th percentile of 30-day distribution)
- Volume spike threshold: 2x 30-day average (balances sensitivity vs false positives)
- Correlation window: 20 days for current correlation, 60 days for baseline (balances responsiveness and stability)
- Divergence flagged when correlation drops >0.4 from baseline (>0.8 baseline)
- 70+ symbols clustered into 10 groups for heatmap visualization (hierarchical clustering from scipy)
- Crowding score 0-100: weighted combination of put/call extremeness (50%), volume spike (30%), OI skew (20%)
- Correlation matrix cached for 1 hour (expensive computation for 36+ symbols)
- Dashboard auto-refresh every 5 minutes (st.cache_data ttl=300)
- Informational only (crowding signals inform position sizing, don't modify V1 strategies)

**Phase 10 Decisions (10-05):**
- Random range: 0-60 seconds for entry timing jitter (balances unpredictability with timely execution)
- Limit order timeout: 30 seconds before market order fallback
- Round number avoidance: secondary to delta target (don't hurt strategy)
- Color thresholds: green <0.5%, yellow 0.5-1%, red >=1% slippage for dashboard
- Don't modify V1 execution flow (wrap with optimization layer)
- Strategy-seeded randomization for reproducibility (logging/debugging)

**Phase 10 Decisions (10-07):**
- Dry-run mode by default for all cleanup scripts (consolidation, renaming, quality checks)
- AST-based parsing for accurate Python code analysis (not regex)
- Optional quality tools (pylint/flake8) with graceful degradation if missing
- JSON export for all reports (trend analysis, dashboard integration)
- Technical debt prioritization (high/medium/low) for cleanup scheduling
- Git mv for file renaming (preserves history)
- Naming violations: 97 function naming violations (mostly false positives - private functions with underscores)

**Phase 10 Decisions (10-04):**
- Soft voting (probability averaging) instead of hard voting (majority) for ensemble
- Regime-specific weights: bull=[0.6,0.2,0.2], bear=[0.2,0.6,0.2], neutral=uniform
- Start with 2-3 diverse models: bull_market, bear_market, all_features
- Complex stacking deferred until simple voting validated on real data
- Performance logged to Delta Lake (ensemble_performance, ensemble_feature_importance)
- Delta Lake timestamps converted to strings for type compatibility

**Phase 11 Decisions (11-01):**
- Bootstrap Monte Carlo over parametric: Preserves trade dependencies without distribution assumptions
- Half-spread slippage as default: Conservative (pay half bid-ask spread) prevents overoptimistic results
- IV-adjusted slippage: Multiplier = 1 + max(0, iv - 0.20) for high IV periods
- Walk-forward defaults: 252d train, 21d test, 21d step (balance statistical significance with regime relevance)
- NumPy vectorization for metrics: All use np.mean/std instead of Python loops (10-100x faster)
- Delta Lake for backtest results: ACID transactions, time-travel, partitioned by strategy/symbol

**Phase 11 Decisions (11-02):**
- IBKR port 7497 for paper trading (standard paper trading port, not 7496 which is live)
- Go/no-go quantitative criteria: Sharpe >0.5, win rate >55%, max DD <15%, min 30 trades
- Qualitative confidence scoring: 0.0-0.3 (not ready), 0.3-0.6 (caution), 0.6-0.8 (good), 0.8-1.0 (excellent)
- Psychology tracker uses Delta Lake with emotional_state field for override analysis
- 20% deviation threshold for flagging paper vs backtest differences
- Fill rate >95% and slippage within 50% of assumed as quality gates
- Dashboard validation page numbered 7 (not 6) due to existing page numbering convention

**Phase 12 Decisions (12-04):**
- 30-day lookback with 10-sample minimum for parameter tuning statistical significance
- P90 slippage as baseline tolerance with fill quality adjustments (0.8x for poor, 1.2x for excellent)
- Conservative defaults when insufficient data (15% tolerance, 80% fill rate)
- Non-blocking execution tracking - errors logged but don't fail entries
- 20% change threshold for parameter drift alerts
- Weekly parameter tuning on Sundays at 6 AM ET via scheduler
- Delta Lake tables: executions (tracking), parameter_recommendations (history)

**Phase 12 Decisions (12-03):**
- Stress scoring weighted: 40% VIX percentile (60-day lookback), 30% term structure slope, 30% Put/Call ratio percentile (30-day lookback)
- Market mode thresholds: NORMAL (<30), CAUTIOUS (30-60), DEFENSIVE (60-80), CAPITAL_PRESERVATION (>80)
- Strategy blocking rules: Capital Preservation blocks short vol, Defensive blocks naked, Cautious blocks naked, Normal allows all
- Fail-open behavior: Gatekeeper errors don't block entry (safety first - don't prevent trading on data issues)
- Term structure scoring: Positive slope (contango) = low stress, negative slope (backwardation) = high stress
- Dashboard page 8 for Market Stress monitoring with real-time indicators and strategy availability table

**Phase 12 Decisions (12-01):**
- ScoringEngine evaluates ALL rules (not stopped at first match) - replaces first-wins for entry strategy selection
- Composite scoring: EV (40%) + Portfolio Fit (25%) + Regime Alignment (20%) + Risk-Adjusted (15%)
- StrategyPerformanceTable aggregates backtest_results by strategy/regime/DTE/IV rank for EV lookup
- Backward compatible with DecisionEngine - both engines can use same Rule protocol
- Fallback to heuristic scoring when backtest data unavailable
- Min score threshold to reject weak candidates (default: 20.0)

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

**Phase 12 added:**
- Date: 2026-02-08
- Description: Entry Manager - Strategy Builder Streamlining
- Reason: Address architectural limitations (First-Wins logic, Rule Explosion, missing Gatekeeper, no feedback loop)
- Phase 12: 4 plans (Scoring & Ranking Engine, Greeks Budget Pre-Filter, Market Stress Gatekeeper, Backtesting Feedback Loop)
- Success criteria: All rules evaluated and scored, budget checked before construction, gatekeeper blocks unsafe strategies, parameters auto-tuned from historical data

## Session Continuity

Last session: 2026-02-08
Last action: Plan 12-03 Market Stress Gatekeeper complete (dashboard page, tests, SUMMARY.md created)
Next action: Execute Plan 12-04 (Backtesting Feedback Loop)
Uncommitted changes: None
Resume file: `.planning/phases/v6/12-entry-manager-streamlining/`
