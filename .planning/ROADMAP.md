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

### Phase 10: System Robustness & Competitive Edge ✅ COMPLETE

**Goal**: Build production-ready system with data quality monitoring, ensemble models, futures integration, and execution optimization
**Depends on**: Phase 9 (Trading System Infrastructure)
**Plans**: 7/7 complete (completed 2026-02-08)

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

- [x] **10-04: Ensemble Models** ⭐ (Priority) — completed 2026-02-08
  - Simple voting/averaging of existing models
  - Model performance comparison dashboard
  - Feature importance tracking per regime
  - Regime-specific ensemble weights (bull=[0.6,0.2,0.2], bear=[0.2,0.6,0.2], neutral=uniform)

- [x] **10-05: Execution Optimization** — completed 2026-02-08
  - Randomized entry times (0-60s jitter per strategy)
  - Limit order best practices (default to limit, market fallback)
  - Avoid obvious support/resistance levels (round numbers)
  - Slippage analysis and tracking
  - Execution quality dashboard

- [x] **10-06: Market Correlation & Crowding Detection** — completed 2026-02-08
  - Multi-symbol correlation matrix (70+ ETFs)
  - Crowding detector (open interest skew, put/call ratio)
  - Volume spike detection (>2x average)
  - Correlation divergence alerts
  - Crowding dashboard with heatmap

- [x] **10-07: Technical Debt Cleanup** (20% allocation) — completed 2026-02-08
  - Phase consolidation script (dry-run mode)
  - Naming convention analyzer (AST-based)
  - Code quality metrics dashboard
  - Technical debt prioritization (high/medium/low)

**Details:** `.planning/phases/v6/10-system-robustness-competitive-edge/`

---

### Phase 10.5: Production Readiness ⭐

**Goal**: Production safety and autonomy features for reliable trading
**Depends on**: Phase 10 partial (System Robustness)
**Plans**: 4/4 complete (completed 2026-02-07)

**Enhancements:**

- [x] a) Live IBKR strike verification (10.5-01)
- [x] b) Unified scheduler integration for execute_best_strategies (10.5-02)
- [x] c) Dynamic client ID management verification (10.5-03)
- [x] d) Regime-aware position sizing (10.5-04)

**Details:** `.planning/phases/v6/10.5-production-readiness/`

---

### Phase 11.5: Spread Integrity Rules Streamlining ⭐

**Goal**: Eliminate naked short risk through atomic exit execution
**Depends on**: Phase 11 (Backtesting & Validation)
**Plans**: 1/1 complete (completed 2026-02-08)
**Duration**: 1 hour

**Problem Solved:** 13-rule setup had critical flaw - rules triggered independently on individual legs, potentially leaving the system with naked shorts when one leg closed while another was still evaluating.

**Solution:** Shift from "leg-by-leg" logic to "Spread Integrity" logic - treat every trade as an atomic unit where all legs must close together.

**Changes:**

- [x] **11.5-01: Rules Streamlining** — completed 2026-02-08
  - Reduce exit rules from 13 to 6 (-54%)
  - catastrophe.py: Keep only CatastropheProtection (Priority 1)
    - Remove: SingleLegExit, TrailingStopLoss, VIXExit
  - protection_rules.py: Keep only IVCrushDelta (Priority 4)
    - Remove: TakeProfit, StopLoss, DynamicTakeProfit, IVPercentileExit, DeltaRisk
    - (TP/SL now handled by Bracket Orders at entry time)
  - roll_rules.py: Keep DTERoll (Priority 5), TimeExit (Priority 6)
    - Remove: GammaRisk (handled by DTE roll)
    - Update: TimeExit DTE threshold 1→20 (assignment safety)
  - Bracket Orders handle Priority 2-3 (SL/TP at entry time)

**Core Principle:** All exits are atomic (no partial leg peeling)
- Short-first priority ensures margin stability
- OCA linkage on SL/TP ensures mutual cancellation
- All trades treated as spread units, not individual legs

**Final Rule Hierarchy:**
| Priority | Rule | Trigger | Action | Managed By |
|----------|------|---------|--------|------------|
| 1 | Catastrophe Exit | Market drop >3% or IV spike >50% | CLOSE ALL | Risk Manager |
| 2 | Hard Stop Loss | Total Spread UPL ≤−150% | CLOSE ALL | **Bracket Order** |
| 3 | Hard Take Profit | Total Spread UPL ≥80% | CLOSE ALL | **Bracket Order** |
| 4 | IV Crush / Delta | IV drops 30% + profit >20% | CLOSE ALL | Risk Manager |
| 5 | Time-Based Roll | 21 ≤ DTE ≤ 25 | ROLL SPREAD | Risk Manager |
| 6 | Assignment Safety | DTE ≤ 20 | CLOSE ALL | Risk Manager |

**Risk Eliminated:**
- Zero naked short risk (atomic execution)
- Margin stability (short-first priority)
- Legging risk eliminated (combo orders)
- Overnight gaps protected (hard SL at entry)
- Assignment safety (exit at DTE ≤20)

**Files Modified:**
- v6/src/v6/strategy_builder/decision_engine/catastrophe.py
- v6/src/v6/strategy_builder/decision_engine/protection_rules.py
- v6/src/v6/strategy_builder/decision_engine/roll_rules.py
- v6/src/v6/strategy_builder/decision_engine/__init__.py
- v6/docs/BRACKET_ORDER_TP_SL.md (new)
- v6/config/risk_manager_rules.yaml (new)

**Details:** `.planning/phases/v6/11.5-spread-integrity/`

---

### Phase 12: Entry Manager - Strategy Builder Streamlining ✅ COMPLETE

**Goal**: Streamline Entry Manager by replacing "First-Wins" logic with Scoring & Ranking Engine, adding Greeks Budget Pre-Filter, Market Stress Gatekeeper, and Backtesting Feedback Loop
**Depends on**: Phase 11.5 (Spread Integrity) + uncommitted entry.py changes
**Plans**: 4/4 complete (completed 2026-02-08)
**Duration**: 1.5 hours

**Problem Solved:** Current system is architecturally sound but operationally fragile due to "Rule Explosion" and "First-Wins" semantics that stop evaluation at first valid rule.

**Solution:** Shift from Priority Queue → Scoring & Ranking with safety-first architecture.

**Plans:**

- [x] **12-01: Scoring & Ranking Engine** — completed 2026-02-08
  - Create `ScoringEngine` that evaluates ALL applicable rules
  - Score by Expected Value (EV) + Portfolio Fit + Regime Alignment
  - Return highest-scoring strategy (not first match)
  - Add `calculate_score()` method to Rule protocol
  - Query Delta Lake `backtest_results` for EV data

- [x] **12-02: Greeks Budget Pre-Filter** — completed 2026-02-08
  - Create `GreeksBudget` model with remaining capacity
  - Extend `PortfolioRiskCalculator.get_remaining_budget()`
  - Check budget BEFORE rule evaluation (fast-fail)
  - Auto-adjust position size based on remaining budget
  - Update `EntryWorkflow` to return budget tuple

- [x] **12-03: Market Stress Gatekeeper** — completed 2026-02-08
  - Create `MarketStressGatekeeper` with stress score (0-100)
  - Monitor VIX, term structure, Put/Call ratio
  - Block unsafe strategies during stress (4 market modes)
  - Capital Preservation mode (SEVERE): only long vol, debit spreads
  - Defensive mode (HIGH): only defined-risk strategies
  - Dashboard component for stress monitoring

- [x] **12-04: Backtesting Feedback Loop** — completed 2026-02-08
  - Create `ParameterTuner` for auto-tuning from historical data
  - Query `executions` table for fill rates and slippage
  - Calculate optimal limit price tolerance per symbol
  - Integrate into EntryWorkflow with dynamic parameters
  - Weekly scheduler job for parameter updates

**Architecture Shift:**

| Current Path | Proposed Streamlined Path |
|---|---|
| Market Data → Rule Engine → Build Strategy → Risk Check → Execute | Market Data → **Budget Check** → **Gatekeeper** → Scoring Engine → Build → Execute |

**Success Criteria:**
- All applicable rules evaluated (not first-wins)
- Budget checked before construction (no wasted computation)
- Gatekeeper blocks unsafe strategies during stress
- Parameters auto-tuned from historical performance

**Details:** `.planning/phases/v6/12-entry-manager-streamlining/`

---

### Phase 11: Backtesting & Validation ⭐

**Goal**: Prove system works with rigorous historical validation and live paper trading
**Depends on**: Phase 10.5 (Production Readiness)
**Plans**: 2/2 complete (completed 2026-02-08)
**Duration**: 1 day

**Why Separate?** Dedicated phase for thorough validation before live deployment

**Plans:**

- [x] **11-01: Backtesting Engine** (Wave 1) — completed 2026-02-07
  - Custom backtesting engine using Polars/NumPy for historical replay
  - Slippage modeling: half-spread with IV and liquidity adjustments
  - Performance metrics: Sharpe, Sortino, max drawdown, win rate, profit factor
  - Walk-forward validation with 5+ folds (21-day test, 252-day train)
  - Monte Carlo simulation: 1000+ bootstrap resamples with 95% CI
  - Regime-specific performance analysis (bull/bear/volatile/neutral)
  - Delta Lake persistence: data/lake/backtest_results
  - CLI script: v6/scripts/run_backtest.py

- [x] **11-02: Live Paper Trading** (Wave 2) — completed 2026-02-07
  - PaperTradingOrchestrator: IBKR paper trading execution (port 7497)
  - PsychologyTracker: log manual overrides and emotional decisions
  - BacktestComparator: paper vs backtest delta analysis
  - GoNoGoEvaluator: objective decision (Sharpe >0.5, win rate >55%, max DD <15%, 30+ trades)
  - Validation dashboard: page 7 with comparison charts and recommendations
  - Minimum 30 trades before go/no-go evaluation

**Details:** See `.planning/phases/11-backtesting-validation/`

## Future Work

Additional enhancements based on validation results and backtesting analysis.

## Progress

**Milestone v1.0 (V6 Futures Enhancement):** COMPLETE — Shipped 2026-01-30
**Milestone v1.1 (Trading System Enhancements):** COMPLETE — Phase 9, 10, 10.5, 11, 11.5 complete
**Milestone v1.2 (Entry Manager Streamlining):** COMPLETE — Phase 12 complete

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. V4 Codebase Analysis | v1.0 | 3/3 | Complete | 2026-01-26 |
| 8. Futures Data Collection | v1.0 | 3/3 | Complete | 2026-01-30 |
| 9. Trading System Infrastructure | v1.1 | 5/5 | Complete | 2026-01-31 |
| 10. System Robustness & Competitive Edge | v1.1 | 7/7 | Complete | 2026-02-08 |
| 10.5. Production Readiness | v1.1 | 4/4 | Complete | 2026-02-07 |
| 11. Backtesting & Validation | v1.1 | 2/2 | Complete | 2026-02-08 |
| 11.5. Spread Integrity Rules | v1.1 | 1/1 | Complete | 2026-02-08 |
| 12. Entry Manager Streamlining | v1.2 | 4/4 | Complete | 2026-02-08 |

---

## Hotfixes

### 2026-02-09: Futures Data Path Bug (CRITICAL) ✅ RESOLVED

**Problem**: `collect_futures_snapshots.py` using relative path (`v6/data/lake/`) which fails when cron runs from different directory, causing v6 dashboard to show stale data (7+ hours old).

**Root Cause**: Line 222 used relative path instead of absolute path:
```python
# Before (WRONG - relative):
write_deltalake('v6/data/lake/futures_snapshots/', df, mode='append')

# After (CORRECT - absolute):
write_deltalake('/home/bigballs/project/bot/v6/data/lake/futures_snapshots/', df, mode='append')
```

**Impact**:
- v6 Delta Lake had stale data (7+ hours old)
- Dashboard components showed outdated futures prices
- Scheduler couldn't see current market data

**Fix Applied**:
- Changed to absolute path for Delta Lake writes
- Updated default client_id from 9981 to 501 (data_collection range)
- Verified data now writing to correct location

**Verification**:
- Futures data now current (0.3 min ago)
- ES: 6997.5, NQ: 25415.5, RTY: 2700.8
- 7 records in v6 Delta Lake with latest data

**Commit**: f28c792 "fix: futures collection path - use absolute path for Delta Lake"

**Additional Issues Under Investigation**:
- Iron Condor executions failing (timeout during strategy analysis)
- Position sync showing market_price=NULL

---

### 2026-02-09: Option Snapshots Collection Fixed (Client ID Conflict) ✅ RESOLVED

**Problem**: Option snapshot collection stopped working for 6+ days due to IB Gateway Error 326 ("client id already in use"). This prevented collection of critical option data needed for strategy entry decisions.

**Root Cause**: Client IDs in the 9980-9994 range were conflicting. Initial fix to client_id 500 encountered a stuck connection issue at IB Gateway level.

**Solution**: Multi-step client ID migration to resolve conflicts:
1. First attempt: Changed data_collection range from (9980, 9994) → (500, 600)
2. Issue discovered: Client_id 500 was stuck in IB Gateway from previous connection
3. Final fix: Moved to client_id 502 to avoid the stuck connection

**Final Client ID Assignments**:
- collect_option_snapshots: 9980 → 500 → **502** ✅ Working
- backfill_option_snapshots: 9981 → 501 → **503** ✅ Working
- load_historical_data: 9982 → 502 → **504** ✅ Available

**Changes**:
- `v6/config/client_ids.json`: Updated assignments
- `v6/src/v6/config/client_id_registry.py`: Updated DEFAULT_RANGES and FALLBACK_IDS
- `v6/docs/OPERATOR_MONITORING_GUIDE.md`: Enhanced monitoring guide

**Verification**:
- `Using clientId: 502` → ✓ Success (option collection resumed)
- `backfill_option_snapshots -> client_id=503` → ✓ Success
- Risk Manager fully operational with all components running

**Commits**:
- 0524e1e "fix: change data collection client IDs to 500-600 range"
- 5f05ae5 "fix: update client IDs to 502-504 range to avoid stuck connections"

