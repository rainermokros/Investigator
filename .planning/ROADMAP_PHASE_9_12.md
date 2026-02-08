# Phases 9-12: Enhancement Roadmap

## Overview

Structured enhancement plan for V6 Options Trading Bot using model-by-model approach.

**Organization Principle:** Foundation → Strategy → Execution → Analytics

---

## Phase 9: Data Foundation ⚙️

**Goal:** Establish data infrastructure for enhanced tracking and analytics

### Plans (4):

#### Plan 9-01: Market Regimes Table
**Enhancement:** Add market_regimes table for regime state

**What:**
- Create Delta Lake table: `market_regimes`
- Schema: timestamp, regime (bullish/bearish/neutral), vix, vix_change, put_call_ratio, futures_trend
- Partition by: date
- Upsert capability (handle regime updates)
- Time-travel for historical analysis

**Why:**
- Track market regime state over time
- Enable regime-aware strategy selection (Phase 10)
- Audit trail of regime transitions
- Correlate regime with strategy performance

**Files:**
- `v6/src/v6/data/create_tables.py` - Add market_regimes schema
- `v6/src/v6/data/regime_persistence.py` - NEW (CRUD operations)
- `v6/src/v6/decisions/market_regime.py` - Update to write to table

**Success:** Regime state persisted, queryable by timestamp

---

#### Plan 9-02: Performance Metrics Table
**Enhancement:** Add performance_metrics table

**What:**
- Create Delta Lake table: `performance_metrics`
- Schema: timestamp, strategy_id, symbol, status, entry_price, current_price, unrealized_pnl, realized_pnl, delta, gamma, theta, vega, dte, regime
- Partition by: strategy_id, date
- Upsert capability (track changes over time)
- Time-travel for historical analysis

**Why:**
- Track strategy performance over time
- Enable P&L attribution (Phase 12)
- Correlate performance with regime
- Strategy comparison and analytics

**Files:**
- `v6/src/v6/data/create_tables.py` - Add performance_metrics schema
- `v6/src/v6/data/metrics_persistence.py` - NEW
- `v6/src/v6/strategies/repository.py` - Update to write metrics
- `v6/src/v6/dashboard/data/metrics_data.py` - NEW (for dashboard)

**Success:** Strategy metrics tracked, time-series analysis possible

---

#### Plan 9-03: Signals Table for Pre-Entry
**Enhancement:** Add signals table for pre-entry signals audit

**What:**
- Create Delta Lake table: `entry_signals`
- Schema: signal_id, timestamp, symbol, strategy_type, signal_source (ml/rule/futures), signal_value, confidence, metadata, acted_upon (bool), action_timestamp
- Partition by: date, signal_source
- Upsert capability (handle signal updates)
- Time-travel for audit trail

**Why:**
- Audit trail: WHY did we enter this trade?
- Enable signal analysis (which signals work best?)
- ML model performance tracking
- Rule performance analytics

**Files:**
- `v6/src/v6/data/create_tables.py` - Add entry_signals schema
- `v6/src/v6/data/signals_persistence.py` - NEW
- `v6/src/v6/decisions/engine.py` - Update to log signals
- `v6/src/v6/dashboard/data/signals_data.py` - NEW (for dashboard)

**Success:** Every entry decision logged, full audit trail

---

#### Plan 9-04: Upsert Operations
**Enhancement:** Implement upsert operations for Delta Lake tables

**What:**
- Create upsert utility functions
- Handle late-arriving data (update existing records)
- Idempotent writes (safe to retry)
- Apply to: market_regimes, performance_metrics, entry_signals

**Why:**
- Handle data updates (regime changes, P&L updates)
- Safe retry logic (no duplicates)
- Real-world data collection needs

**Files:**
- `v6/src/v6/data/upsert.py` - NEW (upsert utility)
- `v6/src/v6/data/delta_persistence.py` - Add upsert methods
- Update all persistence modules to use upsert

**Success:** Upsert operations working, idempotent writes

**Phase 9 Success Criteria:**
- ✅ All 3 tables created with upsert capability
- ✅ Data flowing to tables correctly
- ✅ Time-travel queries working
- ✅ Ready for Phase 10 (Strategy Intelligence)

---

## Phase 10: Strategy Intelligence 🧠

**Goal:** Enhance strategy selection and tracking with templates and performance analytics

### Plans (3):

#### Plan 10-01: Strategy Templates Library
**Enhancement:** Implement strategy templates library

**What:**
- Create templates for common strategy configurations
- Templates include: Iron Condor (conservative), Iron Condor (aggressive), Call Spread, Put Spread, Calendar Spread
- Parameters: DTE ranges, delta targets, width, profit targets, stop loss levels
- Load from config, instantiate with custom parameters
- Validate before execution

**Why:**
- Quick strategy deployment
- Proven configurations
- Consistency across runs
- Easier backtesting

**Files:**
- `v6/strategy_templates/` - NEW directory
- `v6/strategy_templates/iron_condor_conservative.yaml` - Template
- `v6/strategy_templates/iron_condor_aggressive.yaml` - Template
- `v6/strategies/template_loader.py` - NEW
- `v6/strategies/builders.py` - Update to use templates

**Success:** Templates loadable, strategies instantiate from config

---

#### Plan 10-02: Strategy Performance Tracking
**Enhancement:** Add strategy performance tracking

**What:**
- Track metrics per strategy: win rate, avg P&L, max drawdown, avg hold time
- Calculate from performance_metrics table
- Store in strategy_profiles table
- Update in real-time or batch
- Dashboard visualization

**Why:**
- Which strategies work best?
- Optimize strategy selection
- Risk-adjusted returns analysis
- Backtesting comparison

**Files:**
- `v6/src/v6/data/create_tables.py` - Add strategy_profiles table
- `v6/src/v6/analytics/performance_tracker.py` - NEW
- `v6/src/v6/dashboard/pages/strategy_performance.py` - NEW dashboard page
- `v6/src/v6/strategies/repository.py` - Update to track profiles

**Success:** Strategy performance calculated, visible in dashboard

---

#### Plan 10-03: Regime-Aware Strategy Selection
**Enhancement:** Add regime-aware strategy selection

**What:**
- Map regimes → optimal strategies
- Example: Bullish → Call Spreads, Bearish → Put Spreads, Neutral → Iron Condors
- DecisionEngine uses regime + ML signals
- Fallback strategies if primary not available
- Configurable mappings

**Why:**
- Adapt to market conditions
- Improve win rate
- Reduce risk in adverse regimes
- Leverage futures data (Phase 8)

**Files:**
- `v6/config/regime_strategy_mapping.yaml` - NEW (regime → strategy map)
- `v6/src/v6/decisions/regime_strategy_selector.py` - NEW
- `v6/src/v6/decisions/engine.py` - Update to use regime-aware selection
- `v6/src/v6/dashboard/data/regime_data.py` - NEW (show current regime)

**Success:** Strategies selected based on regime, dashboard shows mapping

**Phase 10 Success Criteria:**
- ✅ Strategy templates load and execute
- ✅ Performance tracking working
- ✅ Regime-aware selection implemented
- ✅ Dashboard shows strategy performance

---

## Phase 11: Execution Excellence ⚡

**Goal:** Enhance order execution with advanced order types

### Plans (2):

#### Plan 11-01: OCA (One-Cancels-All) Orders
**Enhancement:** Implement OCA orders for multi-leg strategies

**What:**
- Implement IB OCA order group
- When one leg filled, cancel others
- For Iron Condors: Cancel opposite side when entry filled
- Risk management: Stop taking if market moves against you
- Handle partial fills

**Why:**
- Better multi-leg execution
- Reduce slippage on failed legs
- Faster entry/exit
- Standard practice in options trading

**Files:**
- `v6/src/v6/execution/oca_manager.py` - NEW
- `v6/src/v6/execution/engine.py` - Update to use OCA
- `v6/src/v6/strategies/builders.py` - Add OCA groups
- `v6/tests/execution/test_oca_orders.py` - NEW (tests)

**Success:** OCA orders working, multi-leg execution improved

---

#### Plan 11-02: Bracket Orders (Max SL = 2x Net Premium)
**Enhancement:** Add bracket orders (TP + SL) with risk-based stops

**What:**
- Automatic take profit and stop loss on entry
- Max stop loss = 2x net premium collected
- Take profit targets: 50% of max profit
- Trailing stop option (lock in gains)
- One-cancels-other (TP or SL)

**Why:**
- Automated risk management
- No manual monitoring needed
- Consistent risk/reward
- Reduce emotional decisions

**Files:**
- `v6/src/v6/execution/bracket_manager.py` - NEW
- `v6/src/v6/execution/engine.py` - Update to use brackets
- `v6/src/v6/strategies/builders.py` - Add bracket calculation
- `v6/tests/execution/test_bracket_orders.py` - NEW (tests)

**Success:** Bracket orders auto-activated, SL limited to 2x premium

**Phase 11 Success Criteria:**
- ✅ OCA orders working
- ✅ Bracket orders with 2x SL max
- ✅ Both orders integrated with strategies
- ✅ Tests passing

---

## Phase 12: Analytics & Insights 📊

**Goal:** Enhanced dashboard with real-time P&L analytics

### Plans (1):

#### Plan 12-01: Real Unrealized P&L of Strategies
**Enhancement:** Real-time unrealized P&L tracking in dashboard

**What:**
- Calculate unrealized P&L per strategy
- Calculate realized P&L (closed trades)
- Show both in dashboard
- Time series charts (P&L over time)
- P&L breakdown by strategy, symbol, DTE
- Color code: green (profit), red (loss)

**Why:**
- Real-time performance visibility
- Which strategies are profitable?
- P&L attribution
- Make informed decisions

**Files:**
- `v6/src/v6/dashboard/pages/pnl_analytics.py` - NEW dashboard page
- `v6/src/v6/dashboard/data/pnl_data.py` - NEW (P&L calculator)
- `v6/src/v6/analytics/pnl_calculator.py` - NEW (calculation logic)
- `v6/src/v6/data/performance_persistence.py` - Add P&L queries

**Success:** Dashboard shows real-time P&L by strategy

**Phase 12 Success Criteria:**
- ✅ P&L analytics page created
- ✅ Real-time unrealized P&L showing
- ✅ Historical P&L charts
- ✅ Breakdown by strategy/symbol/DTE

---

## Summary

**Total Phases:** 4 (9, 10, 11, 12)
**Total Plans:** 10
**Estimated Timeline:** 8-12 weeks (depending on complexity)

**Dependencies:**
```
Phase 9 (Foundation)
    ↓
Phase 10 (Strategy Intelligence)
    ↓
Phase 11 (Execution)
    ↓
Phase 12 (Analytics)
```

**Cross-Cutting Concerns:**
- Testing for each enhancement
- Dashboard integration for visibility
- Documentation updates
- Performance monitoring

**Risk Level:** Medium (all enhancements build on existing solid foundation)

---

## Next Steps

Would you like me to:

1. **Plan Phase 9 first** (Data Foundation - 4 plans)?
2. **Plan all 4 phases now** (complete roadmap)?
3. **Deep dive into a specific plan** first?
4. **Adjust the phase organization**?

Let me know your preference!
