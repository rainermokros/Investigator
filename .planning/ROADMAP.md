# Roadmap: V6 Trading Bot

## Overview

Build a next-generation automated options trading system for 70+ ETFs using ML predictions and fault-tolerant Delta Lake storage. V6 includes futures data collection (ES/NQ/RTY) as leading indicators, real-time dashboard monitoring, and performance optimizations for time-series queries.

**Journey:** V4 Analysis → V6 Enhancement → Future Development

## Domain Expertise

- ~/.claude/skills/expertise/ib-async-api/SKILL.md (IB connection library, patterns, error handling)
- ~/.claude/skills/expertise/ib-data/SKILL.md (IB data collection, historical data, market data)
- ~/.claude/skills/expertise/ib-order-manager/SKILL.md (IB order execution, bracket orders, OCA patterns)
- ~/.claude/skills/expertise/position-manager/SKILL.md (Position tracking, Greeks, P&L management)
- ~/.claude/skills/expertise/quant-options/SKILL.md (Options strategies, Greeks, risk management)
- ~/.claude/skills/expertise/delta-lake-lakehouse/SKILL.md (Delta Lake storage, lakehouse architecture, Parquet files)

## Key Architectural Decisions

- **Delta Lake Storage**: Lakehouse architecture with Parquet files (migrating from V4's SQLite)
- **Fault Tolerance**: High-performance data collection with error recovery and retry logic
- **Custom Collectors**: Functions define what to collect (flexible, composable data collection)
- **ib_async Library**: Local IB connection library (specified in project rules)
- **V4 Expertise Extraction**: Document patterns, strategies, and proven approaches before redesign

## Completed Milestones

<details>
<summary>✅ v1.0 V6 Futures Enhancement (Phase 8) — SHIPPED 2026-01-30</summary>

**Futures data collection with real-time streaming, dashboard integration, and performance optimizations**

- [x] Phase 1: V4 Codebase Analysis (3/3 plans) — completed 2026-01-26
- [x] Phase 8: Futures Data Collection (3/3 plans) — completed 2026-01-30

**Details:** See [milestones/v1.0-V6-Futures-Enhancement.md](milestones/v1.0-V6-Futures-Enhancement.md)

</details>

## Current Work

### Phase 9: Trading System Infrastructure Enhancements

**Goal**: Add comprehensive data tables, strategy templates, advanced order types, and performance tracking
**Depends on**: Phase 8 (Futures Data Collection)
**Plans**: 5/5 complete (completed 2026-01-31)

**Enhancements:**

- [x] a) Add market_regimes table for regime state (09-01)
- [x] b) Add performance_metrics table (09-01)
- [x] c) Add signals table for pre-entry signals (09-01)
- [x] d) Implement upsert operations (09-01)
- [x] e) Implement strategy templates library (09-02)
- [x] f) Add strategy performance tracking (09-02)
- [x] g) Add regime-aware strategy selection (09-03)
- [x] h) Implement OCA (One-Cancels-All) orders (09-04)
- [x] i) Add bracket orders (max SL 2 x net premium) (09-04)
- [x] j) Real unrealized P&L of the strategies (09-05)

**Details:** See `.planning/phases/v6/09-trading-system-infrastructure-enhancements/`

---

## Upcoming Work

### Phase 10: System Robustness & Competitive Edge ⭐ IN PROGRESS

**Goal**: Build production-ready system with data quality monitoring, ensemble models, futures integration, and execution optimization
**Depends on**: Phase 9 (Trading System Infrastructure)
**Plans**: 3/7 complete (completed 2026-01-31)

**Focus Areas:**
- Data Quality (40%) - Anomaly detection, validation pipeline, correlation tracking
- Competitive Edge (40%) - Ensemble models, futures signals integration
- Balance (20%) - Execution optimization, technical debt cleanup

**Plans:**

- [x] **10-01: Data Quality Monitoring System** ⭐ (Priority) — completed 2026-01-31
  - Anomaly detection for corrupted/missing data (IsolationForest)
  - Validation pipeline for market data (futures + ETFs)
  - Health score indicator (0-100, green/yellow/red)
  - Quality metrics dashboard (real-time data health)
  - Alert system for data degradation (Slack/email)

- [x] **10-02: Futures Pre-Market Display** ⭐ (Priority) — completed 2026-01-31
  - PreMarketFetcher for ES/NQ/RTY data collection
  - Dashboard component with 3-column display
  - % change from previous close with color-coding
  - 5-day moving average for historical context
  - Sparkline charts for trend visualization
  - Prominent placement at top of dashboard

- [x] **10-03: Correlation Tracking** ⭐ (Priority) — completed 2026-01-31
  - CorrelationTracker with 60-minute rolling correlations
  - Z-score divergence detection (>2 standard deviations)
  - 3x3 correlation heatmap dashboard (futures vs ETFs)
  - Time-series charts with ±2 SD threshold lines
  - Divergence alerts rate-limited to 1/day per pair
  - Delta Lake logging for historical tracking
  - Market hours filtering (8am-5pm ET)

- [ ] **10-04: Ensemble Models** ⭐ (Priority)
  - Simple voting/averaging of existing models
  - Model performance comparison dashboard
  - Feature importance tracking per regime
  - Measure improvement → decide if complex stacking needed
  - Regime-specific ensemble weights

- [ ] **10-05: Market Correlation & Crowding Detection**
  - Multi-symbol correlation matrix (70+ ETFs)
  - Crowding detector (open interest skew, put/call ratio)
  - Volume spike detection (>2x average)
  - Correlation divergence alerts
  - Crowding dashboard with heatmap

- [ ] **10-06: Execution Optimization**
  - Randomized entry times (0-60s jitter per strategy)
  - Limit order best practices (default to limit, market fallback)
  - Avoid obvious support/resistance levels (round numbers)
  - Slippage analysis and tracking
  - Execution quality dashboard

- [ ] **10-07: Technical Debt Cleanup** (20% allocation)
  - Consolidate 6.* hotfixes into clean architecture
  - Remove duplicate phases (06-options-strategies vs 6-options-strategies)
  - Standardize naming conventions
  - Modular architecture for rapid pivots
  - Code quality metrics dashboard

**Details:** Plans created in `.planning/phases/v6/10-system-robustness-competitive-edge/`

---

### Phase 10.5: Production Readiness ⭐ NEW

**Goal**: Production safety and autonomy features for reliable trading
**Depends on**: Phase 10 partial (System Robustness)
**Plans**: 4/4 (planned 2026-02-07)
**Estimated Duration**: ~1 day

**Why Separate?** Critical production safety features that enable autonomous operation

**Plans:**

- [ ] **10.5-01: Live IBKR Strike Verification** ⭐ (Priority 0)
  - Add get_live_underlying_price() to IBConnectionManager
  - Add verify_strike_freshness() to EntryWorkflow
  - Integrate verification into execute_best_strategies.py
  - Reject orders when Delta Lake data is >0.5% stale
  - Log rejections with price difference details

- [ ] **10.5-02: Unified Scheduler Integration** ⭐ (Priority 0)
  - Add execute_best_strategies task to scheduler_jobs Delta Lake table
  - Job: 10:00 AM weekdays, depends on strategy_analysis_complete
  - Add completion marker writing in execute_best_strategies.py
  - Ensure scheduler reads jobs from Delta Lake (not hardcoded)

- [ ] **10.5-03: Dynamic Client ID Management** 🟡 (Priority 1)
  - Verify ClientIDRegistry implementation is complete
  - Audit all V6 scripts for ClientIDRegistry usage
  - Update client_ids.json with all component assignments
  - Create CLIENT_ID_REFERENCE.md documentation

- [ ] **10.5-04: Regime-Aware Position Sizing** 🟡 (Priority 1)
  - Create RegimeAwarePositionSizer class
  - Create regime_sizing.yaml configuration file
  - Integrate into EntryWorkflow.execute_entry()
  - Apply multipliers: High Vol=0.5x, Crash=0.25x

**Details:** Plans created in `.planning/phases/v6/10.5-production-readiness/`

---

### Phase 11: Backtesting & Validation ⭐ NEW

**Goal**: Prove system works with rigorous historical validation and live paper trading
**Depends on**: Phase 10.5 (Production Readiness)
**Plans**: 0/2 (not started)
**Estimated Duration**: 2-3 days

**Why Separate?** Dedicated phase for thorough validation before live deployment

**Plans:**

- [ ] **11-01: Backtesting Engine**
  - Historical simulation framework (walk-forward validation)
  - Monte Carlo simulations (1000+ scenarios)
  - Edge quantification vs buy-and-hold baseline
  - Performance attribution analysis
  - Slippage modeling (realistic execution costs)
  - Regime-specific performance analysis

- [ ] **11-02: Live Paper Trading**
  - Small capital deployment ($2-5k)
  - Real-world validation of assumptions
  - Psychological factor testing (no manual override!)
  - Fill rate and slippage tracking
  - Comparison to backtesting results
  - Go/no-go decision for Phase 12 (live scaling)

**Details:** Run `/gsd:plan-phase 11` to break down into detailed plans.

## Future Work

Additional enhancements based on validation results and backtesting analysis.

## Progress

**Milestone v1.0 (V6 Futures Enhancement):** COMPLETE — Shipped 2026-01-30
**Milestone v1.1 (Trading System Enhancements):** IN PROGRESS — Phase 9 complete, Phase 10-11 planned

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. V4 Codebase Analysis | v1.0 | 3/3 | Complete | 2026-01-26 |
| 8. Futures Data Collection | v1.0 | 3/3 | Complete | 2026-01-30 |
| 9. Trading System Infrastructure | v1.1 | 5/5 | Complete | 2026-01-31 |
| 10. System Robustness & Competitive Edge | v1.1 | 3/7 | In progress | 2026-01-31 |
| 10.5. Production Readiness | v1.1 | 0/4 | Not started | - |
| 11. Backtesting & Validation | v1.1 | 0/2 | Not started | - |
