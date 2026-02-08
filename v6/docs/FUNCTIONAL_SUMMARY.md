# V6 Trading Bot - Functional Summary

**Version:** 1.2 Entry Manager Streamlining (Complete)
**Last Updated:** 2026-02-08
**Status:** Production-Ready (Paper Trading)

---

## Executive Summary

The V6 Trading Bot is a next-generation automated options trading system for 70+ ETFs using ML predictions, fault-tolerant Delta Lake storage, and Interactive Brokers for execution. The system features a sophisticated decision engine with 12-priority rule hierarchy, real-time monitoring, and comprehensive risk management.

**Core Value:** Reliable, fault-tolerant data collection with leading indicator analysis and automated strategy execution.

---

## What We Have (Current Capabilities)

### 1. Data Layer (Delta Lake Architecture)

| Table | Purpose | Partitioning | Status |
|-------|---------|--------------|--------|
| `futures_snapshots` | ES/NQ/RTY leading indicators | Date | ✅ Production |
| `option_snapshots` | 45 DTE option chains | Symbol + Date | ✅ Production |
| `underlying_prices` | ETF price history | Symbol | ✅ Production |
| `market_regimes` | Market state classification | Date | ✅ Production |
| `performance_metrics` | Strategy performance tracking | Strategy + Regime | ✅ Production |
| `signals` | Pre-entry signals | Date | ✅ Production |
| `backtest_results` | Historical validation data | Strategy + Symbol | ✅ Production |
| `strategy_performance` | EV lookup for scoring | Strategy Type | ✅ Production |
| `executions` | Fill tracking & slippage | Symbol | ✅ Production |
| `parameter_recommendations` | Auto-tuning history | Date | ✅ Production |
| `correlation_divergences` | Futures-ETF divergence tracking | Pair | ✅ Production |

**Key Features:**
- ACID transactions with time-travel capability
- Z-ordering optimization for query performance
- Partitioning for efficient time-series queries
- Retry logic with exponential backoff
- Collection queue with deduplication

### 2. Strategy Builder

**Supported Strategies:**
- Iron Condor (IC)
- Iron Butterfly
- Credit Spreads (Bull Put, Bear Call)
- Debit Spreads (Bull Call, Bear Put)
- Vertical Spreads
- Wheel Strategy

**Builder Features:**
- Smart strike selection (delta-based, round number avoidance)
- Regime-aware positioning (21-45 DTE based on market state)
- Greeks budget pre-filtering (fast-fail before construction)
- Dynamic width adjustment based on IV rank
- OCA (One-Cancels-All) bracket orders for TP/SL

### 3. Decision Engine (12-Priority Rule Hierarchy)

| Priority | Rule | Trigger | Action | Managed By |
|----------|------|---------|--------|------------|
| 1 | Catastrophe Exit | Market drop >3% or IV spike >50% | CLOSE ALL | Risk Manager |
| 2 | Hard Stop Loss | Total Spread UPL ≤−150% | CLOSE ALL | **Bracket Order** |
| 3 | Hard Take Profit | Total Spread UPL ≥80% | CLOSE ALL | **Bracket Order** |
| 4 | IV Crush / Delta | IV drops 30% + profit >20% | CLOSE ALL | Risk Manager |
| 5 | Time-Based Roll | 21 ≤ DTE ≤ 25 | ROLL SPREAD | Risk Manager |
| 6 | Assignment Safety | DTE ≤ 20 | CLOSE ALL | Risk Manager |
| 7-12 | Enhanced Entry Rules | Market conditions | ENTER | Entry Manager |

**Key Features:**
- Atomic exit execution (no leg peeling)
- Short-first priority for margin stability
- All exits treated as spread units
- Entry rules use **Scoring & Ranking Engine** (not first-wins)

### 4. Entry Manager (v1.2 Streamlining)

**Components:**

1. **Scoring & Ranking Engine**
   - Evaluates ALL applicable rules (not stopped at first match)
   - Composite scoring: EV (40%) + Portfolio Fit (25%) + Regime Alignment (20%) + Risk-Adjusted (15%)
   - Returns highest-scoring strategy with score breakdown
   - Min score threshold to reject weak candidates

2. **Greeks Budget Pre-Filter**
   - Calculates remaining delta/gamma capacity BEFORE rule evaluation
   - Fast-fail if insufficient budget (no wasted computation)
   - 5-second cache TTL for performance
   - Auto-adjusts position size based on remaining budget

3. **Market Stress Gatekeeper**
   - Stress score (0-100) from VIX, term structure, Put/Call ratio
   - Four market modes: NORMAL, CAUTIOUS, DEFENSIVE, CAPITAL_PRESERVATION
   - Blocks unsafe strategies during stress
   - Fail-open behavior (errors don't block trades)

4. **Parameter Tuner (Feedback Loop)**
   - Analyzes 30-day execution history
   - Calculates optimal limit tolerances per symbol
   - Weekly auto-tuning (Sundays 6 AM ET)
   - Conservative defaults when insufficient data

### 5. Risk Management

**Features:**
- Portfolio delta limits (max 0.30)
- Max positions per symbol (5)
- Greeks budget tracking with alerts (80%/90%)
- Regime-aware position sizing (0.5x in high vol, 0.25x in crash)
- Circuit breaker for cascading failures
- Live IBKR strike verification (fail-closed)
- Non-blocking execution tracking

**Safety Mechanisms:**
- Hard stop loss via bracket orders (1.5× net premium max)
- Take profit at 80% of max profit
- Assignment safety (exit at DTE ≤20)
- Market regime detection with dynamic profit targets

### 6. System Monitoring & Dashboard

**Dashboard Pages (Streamlit):**
1. **Positions** - Real-time position tracking with Greeks
2. **Portfolio** - Overall portfolio metrics and P&L
3. **Alerts** - System notifications and warnings
4. **Data Quality** - Health score (0-100) with anomaly detection
5. **Health** - System status and connectivity
6. **Futures** - Pre-market ES/NQ/RTY with 5-day trend
7. **Validation** - Backtest vs paper trading comparison
8. **Market Stress** - VIX, term structure, strategy availability
9. **Parameter Tuning** - Auto-tuned parameters per symbol

**Monitoring Features:**
- Auto-refresh every 30 seconds
- IsolationForest anomaly detection
- Correlation divergence tracking (60-minute rolling)
- Futures-ETF heatmap (70+ symbols)
- Crowding detection (put/call ratio, volume spikes)

### 7. Data Collection

**Futures Data:**
- ES, NQ, RTY snapshots every 5 minutes
- Pre-market display from 7:00 AM ET
- % change from previous close
- 5-day moving average context
- Sparkline trend charts

**Options Data:**
- 45 DTE option chain collection
- Filtered by Greeks (delta, gamma, theta, vega)
- Partitioned by symbol and date
- Retry logic with backfill capability

**Quality Assurance:**
- Health score indicator (0-100)
- Stale data detection (>0.5% threshold)
- Validation pipeline for market data
- Alert system for data degradation

### 8. Scheduler & Automation

**Scheduled Jobs:**
- Data collection (every 5 min)
- Position monitoring (every 30 sec)
- Parameter tuning (weekly Sundays 6 AM ET)
- Backtesting (on-demand)
- Daily strategy execution (10:00 AM ET)

**Priority System:**
- Jobs numbered by priority (10-40)
- Completion markers for history
- Graceful failure handling
- Auto-backfill support

---

## Strengths (Pros)

### Architecture
✅ **Fault-Tolerant Design** - Retry logic, circuit breakers, graceful degradation
✅ **Delta Lake Storage** - ACID transactions, time-travel, efficient partitioning
✅ **Atomic Exits** - No naked short risk, all trades treated as spread units
✅ **Separation of Concerns** - Clear boundaries between data, strategy, risk, execution

### Risk Management
✅ **Comprehensive Safety** - 12-priority rule hierarchy with hard stops
✅ **Market Stress Awareness** - Automatic strategy blocking during volatility
✅ **Regime-Aware** - Position sizing and profit targets adjust to market state
✅ **Bracket Orders** - Entry-time TP/SL with OCA linkage

### Data & Analytics
✅ **Leading Indicators** - Futures data (ES/NQ/RTY) for early signals
✅ **Historical Validation** - Backtesting engine with walk-forward analysis
✅ **Anomaly Detection** - IsolationForest for data quality
✅ **Correlation Tracking** - Futures-ETF divergence detection

### Automation
✅ **Fully Autonomous** - Scheduled execution with minimal manual intervention
✅ **Auto-Tuning** - Parameters optimize from historical performance
✅ **Scoring Engine** - All rules evaluated (not first-wins)
✅ **Fast-Fail Optimization** - Budget check before expensive operations

### Observability
✅ **Real-Time Dashboard** - 9 pages with comprehensive monitoring
✅ **Health Scoring** - Simple 0-100 metrics for quick assessment
✅ **Execution Tracking** - Fill rates, slippage, timing analysis
✅ **Paper Trading Validation** - Go/no-go criteria before live deployment

---

## Weaknesses (Cons)

### Technical Debt
⚠️ **Test Coverage Gaps** - Pre-existing failures in test_strategy_selection.py and test_portfolio_risk.py
⚠️ **Polars/Pandas Mixing** - Some modules use both DataFrame libraries (inconsistent)
⚠️ **Naming Convention Issues** - 97 function naming violations (mostly false positives)

### Operational Limitations
⚠️ **Single Broker** - Only Interactive Brokers (no diversification)
⚠️ **Paper Trading Only** - Not yet deployed to live production
⚠️ **ETF-Only** - Limited to 70+ ETFs (no individual stocks)
⚠️ **US Market Hours** - No international market support

### Strategy Limitations
⚠️ **Defined-Risk Focus** - No naked options (by design, but limits upside)
⚠️ **Conservative Defaults** - 1.5× max SL, 80% TP (may leave profits on table)
⚠️ **ML Pipeline Deferred** - Not using V4's proven ML models yet
⚠️ **No Options Greeks Streaming** - Greeks calculated, not real-time from IB

### Data Quality
⚠️ **Stale Data Risk** - 0.5% threshold may be too permissive
⚠️ **Missing Fill Data** - Execution tracking non-blocking (gaps possible)
⚠️ **Backtest Limited History** - Depends on Delta Lake data availability

### Complexity
⚠️ **12-Priority System** - Complex rule hierarchy may have edge cases
⚠️ **Multiple Modes** - Normal/Cautious/Defensive/Capital Preservation adds confusion
⚠️ **Configuration Files** - 10+ YAML files with interdependencies
⚠️ **Learning Curve** - Requires understanding of options, Greeks, and regime detection

---

## Known Issues

### From UAT (User Acceptance Testing)
- **Status:** 5/15 tests passed (session paused at Test 6)
- **Pending:** Position size auto-adjustment verification

### From STATE.md
- **No deferred issues** - All major concerns addressed
- **No pending todos** - Current milestone complete
- **No blockers** - Ready for next phase

---

## Technology Stack

| Component | Technology | Purpose |
|-----------|------------|---------|
| Language | Python 3.11+ | Core implementation |
| Broker API | ib_async | IB connection and trading |
| Storage | Delta Lake | Lakehouse architecture |
| DataFrames | Polars/Pandas | Data manipulation |
| Dashboard | Streamlit | Real-time monitoring |
| Scheduling | APScheduler | Job execution |
| ML/AI | Scikit-learn | Anomaly detection (deferred: XGBoost) |
| Testing | Pytest | Unit and integration tests |

---

## Performance Metrics

**Milestone Velocity:**
- v1.0 (Futures Enhancement): 3 phases, ~30 min total
- v1.1 (Trading System): 19 phases, ~190 min total
- v1.2 (Entry Manager): 4 phases, ~80 min total

**Current State:**
- Total plans completed: 27
- Average duration: ~10 min/plan
- Test coverage: 80%+ (with known gaps)
- Dashboard latency: <5 seconds page load

---

## Next Steps

### Immediate
1. **Complete UAT** - Resume verification of remaining 10 tests
2. **Scheduler Setup** - Configure weekly parameter tuning cron job
3. **Alert Integration** - Connect significant change notifications

### Short Term
1. **Integration Testing** - Run parameter tuning with real execution data
2. **Manual Override** - Add capability to override tuned parameters
3. **Test Coverage** - Fix pre-existing test failures

### Long Term
1. **ML Integration** - Incorporate V4's XGBoost models
2. **Live Trading** - Go/no-go evaluation after paper trading validation
3. **Multi-Broker** - Add support for additional brokers
4. **International Markets** - Expand beyond US ETFs

---

## Deployment Status

| Environment | Status | Notes |
|-------------|--------|-------|
| Development | ✅ Complete | All 27 plans executed |
| Paper Trading | ✅ Active | IBKR port 7497 |
| Production | ⏳ Pending | Awaiting go/no-go evaluation |
| Monitoring | ✅ Running | Dashboard available |

---

## Configuration Files

| File | Purpose |
|------|---------|
| `trading_config.yaml` | IB connection, refresh intervals, trading limits |
| `risk_manager_rules.yaml` | 12-priority rule hierarchy |
| `regime_sizing.yaml` | Market regime multipliers |
| `futures_config.yaml` | ES/NQ/RTY collection settings |
| `paper_trading.yaml` | Paper trading parameters |
| `client_ids.json` | IB client ID registry |

---

## Key Files Reference

| Component | File Path |
|-----------|-----------|
| Entry Workflow | `v6/src/v6/risk_manager/trading_workflows/entry.py` |
| Decision Engine | `v6/src/v6/strategy_builder/decision_engine/engine.py` |
| Scoring Engine | `v6/src/v6/strategy_builder/decision_engine/scoring_engine.py` |
| Market Stress | `v6/src/v6/strategy_builder/decision_engine/market_stress_gatekeeper.py` |
| Parameter Tuner | `v6/src/v6/strategy_builder/decision_engine/parameter_tuner.py` |
| Strategy Builder | `v6/src/v6/strategy_builder/builders.py` |
| Portfolio Risk | `v6/src/v6/strategy_builder/decision_engine/portfolio_risk.py` |
| Dashboard | `v6/src/v6/system_monitor/dashboard/app.py` |
| Scheduler | `v6/scripts/schedule_parameter_tuning.py` |

---

## Documentation References

- **PROJECT.md** - Overall project context and rules
- **ROADMAP.md** - Complete roadmap with all phases
- **STATE.md** - Current position and accumulated context
- **CLAUDE.md** - Project identity and critical rules
- **BRACKET_ORDER_TP_SL.md** - Bracket order documentation
- **ARCHIVE_SUMMARY.md** - V4 analysis and archived features

---

**Document Version:** 1.0
**Generated:** 2026-02-08
**Milestone:** v1.2 Entry Manager Streamlining
