# Roadmap: V4 Trading Bot

## Overview

Build an automated options trading system for 70+ ETFs using ML-driven signals. The system reuses existing v4 infrastructure (data collection, strategies, scripts), consolidates multiple databases into one, and implements two-phase data collection (after-market close + pre-market open) with KPI-based monitoring.

**Journey:** Database Cleanup → Foundation → IB Integration → Data Collection → ML → Strategies → Execution → KPIs

## Domain Expertise

None (No specialized domain expertise skills available)

## Key Architectural Decisions

- **Two-phase data collection**: After market close (4:00 PM ET) + Before market open (8:30 AM ET)
- **KPI-based monitoring**: Reuse collected data, build KPIs on active strategies (NO real-time monitoring)
- **Reuse existing code**: Leverage `v4/scripts/collect_entry_data.py`, existing strategies, databases
- **Single database**: Consolidate `v4/data/entry_data.db`, JSON files, and other DBs into `db/sentiment_data.db`

## Existing Infrastructure (Reuse)

**Scripts:**
- `v4/scripts/collect_entry_data.py` — 24-leg option collection (50+ features, 10-min intervals)
- `v4/scripts/execute_prediction_trades.py` — Trade execution
- `v4/scripts/monitor_positions.py` — Position monitoring
- `v4/scripts/run_hierarchical_predictions.py` — ML predictions

**Databases:**
- `v4/data/entry_data.db` — Main features DB (88 records, option_leg_features table)
- `v4/data/active_strategies.json` — Active strategy tracking
- `v4/data/collection_status.json` — Collection statistics
- `v4/data/predictions/` — Historical predictions

**Strategies:**
- `v4/strategies/iron_condor_strategy.py` — Iron Condor (reuse as base)
- `v4/strategies/binary_prediction_strategy.py` — ML-based entry/exit
- `v4/strategies/wheel_strategy.py` — Put selling (reference)

## Phases

- [x] **Phase 0: Database Cleanup** - Consolidate multiple DBs into single `db/sentiment_data.db` ✅ COMPLETE
- [x] **Phase 1: Foundation & ETF Universe** - Define 70+ ETF list, expand existing infrastructure ✅ COMPLETE
- [x] **Phase 2: IB API Connection Manager** - Global connection with rate limiting (reuse existing `ib_connection.py`) ✅ COMPLETE
- [x] **Phase 3: Two-Phase Data Collection** - After close + Before open collection (reuse `collect_entry_data.py`) ✅ COMPLETE
- [ ] **Phase 4: ML Feature Engineering** - Enhance existing feature collection (reuse schema)
- [ ] **Phase 5: ML Prediction Engine** - Entry/exit signals, position sizing (reuse `run_hierarchical_predictions.py`)
- [ ] **Phase 6: Options Strategies** - Iron Condor, Call/Put Spreads (enhance existing)
- [ ] **Phase 7: Transactional Execution** - All-or-nothing trades (reuse `execute_prediction_trades.py`)
- [ ] **Phase 8: KPI Dashboard** - Build KPIs from collected data (NO real-time monitoring)

## Phase Details

### Phase 0: Database Cleanup ✅ COMPLETE

**Goal**: Consolidate multiple databases and JSON files into single `db/sentiment_data.db`

**Status**: Complete (2025-01-13)

**Depends on**: Nothing (first phase)

**Research**: Unlikely (database migration, standard SQLite)

**Plans**: 2 plans (both complete)

Plans:
- [x] 00-01: Database consolidation ✅ (Completed 2025-01-13)
  - Migrated `v4/data/entry_data.db` to `db/sentiment_data.db` (88 records)
  - Consolidated JSON files into database tables (active_strategies, predictions, collection_status)
  - Updated all scripts to use config-based paths
- [x] 00-02: (Completed as part of 00-01) ✅

**Summary**: All databases and JSON files consolidated into single `db/sentiment_data.db`. Scripts updated to use centralized config system.

### Phase 1: Foundation & ETF Universe ✅ COMPLETE

**Goal**: Define 70+ ETF universe and expand infrastructure for larger scale

**Status**: Complete (2025-01-13)

**Depends on**: Phase 0

**Research**: Unlikely (71 ETFs already configured in trading table)

**Plans**: 1 plan (executed as single plan focused on verification)

Plans:
- [x] 01-01: Test and verify 71-ETF universe data collection ✅ (Completed 2025-01-13)
  - Created 3 test scripts for ongoing validation
  - Added conIds to trading table (353 rows)
  - Verified IB Gateway connection (71/71 ETFs qualified)
  - Tested end-to-end data fetch infrastructure

**Summary**: 71 ETFs verified working with IB Gateway, conIds stored for performance, test infrastructure ready for Phase 2.

### Phase 2: IB API Connection Manager ✅ COMPLETE

**Goal**: Enhance existing IB connection with rate limiting and transactional execution

**Status**: Complete (2025-01-13)

**Depends on**: Phase 1

**Research**: Complete (rate limit patterns, transactional order API)

**Research topics**: IB API rate limits (errors 321, 162, 200), atomic order patterns, bracket orders

**Plans**: 3 plans (all complete)

**REUSE**: `v4/execution/ib_connection.py`, `v4/execution/executor.py`

Plans:
- [x] 02-01: Add rate limiter to existing `IBConnection` (request queuing, pacing delays, error 321/162/200 prevention) ✅ (Completed 2025-01-13)
- [x] 02-02: Implement transactional execution framework (all-or-nothing, atomic multi-leg orders, rollback) ✅ (Completed 2025-01-13)
- [x] 02-03: Add connection pooling for 70+ ETF concurrent data requests ✅ (Completed 2025-01-13)

**Summary**: Rate limiting, transactional execution, and connection pooling implemented. Ready for Phase 3.

### Phase 3: Two-Phase Data Collection ✅ COMPLETE

**Goal**: Implement automated two-phase data collection for 70+ ETFs

**Status**: Complete (3/3 complete)

**Depends on**: Phase 2

**Research**: Complete (existing infrastructure verified)

**Plans**: 3 plans (all complete)

**REUSE**: `v4/scripts/collect_entry_data.py` (24-leg collection, 50+ features), `TWSDataFetcher` (historical data)

**Timing**:
- Morning collection: 9:00 AM ET - Historical ETF data (once daily, establishes baseline)
- Intraday collection: 9:30 AM - 4:00 PM ET - Option legs every 10 minutes (ML training data)

Plans:
- [x] 03-01: Create 9:00 AM morning scheduler - reuse `TWSDataFetcher` for historical ETF collection ✅ (Completed 2026-01-13)
- [x] 03-02: Create 9:30-4:00 intraday scheduler - reuse `collect_entry_data.py` with connection pool for option legs ✅ (Completed 2026-01-13)
- [x] 03-03: Add error handling, retry logic, and collection validation for both schedulers ✅ (Completed 2026-01-13)

**Summary**: Two-phase data collection system complete. Morning scheduler collects historical data at 9:00 AM ET. Intraday scheduler collects option legs every 10 minutes from 9:30 AM - 4:00 PM ET. Both schedulers have validation and error handling to prevent "bad data = bad model".

### Phase 4: ML Feature Engineering

**Goal**: Enhance existing feature collection with additional features for 70+ ETFs

**Depends on**: Phase 3

**Research**: Unlikely (reuse existing schema from `entry_data.db`)

**Plans**: 2 plans

**REUSE**: `v4/data/entry_data.db` schema (option_leg_features table)

Plans:
- [ ] 04-01: Enhance existing feature schema (add sector ETF features, correlation metrics)
- [ ] 04-02: Add feature quality validation and anomaly detection for 70+ ETF scale

### Phase 5: ML Prediction Engine

**Goal**: Generate entry/exit signals, position sizes, stop loss/take profit for all strategies

**Depends on**: Phase 4

**Research**: Likely (ML model integration, position sizing formulas)

**Research topics**: XGBoost model serving, options position sizing, risk-based SL/TP

**Plans**: 3 plans

**REUSE**: `v4/scripts/run_hierarchical_predictions.py`, `v4/strategies/binary_prediction_strategy.py`

Plans:
- [ ] 05-01: Integrate existing hierarchical ML models for 70+ ETFs (expand from 3 ETFs)
- [ ] 05-02: Implement position size prediction (account-based, delta-neutral, margin-aware)
- [ ] 05-03: Add stop loss, take profit, trailing stop calculations (volatility-adjusted, delta-based)

### Phase 6: Options Strategies

**Goal**: Implement Iron Condor, Call Spread, Put Spread with ML-driven signals

**Depends on**: Phase 5

**Research**: Unlikely (reuse existing strategy implementations)

**Plans**: 3 plans

**REUSE**: Existing Iron Condor logic, `v4/strategies/base_strategy.py`

Plans:
- [ ] 06-01: Enhance Iron Condor strategy (reuse existing, add ML signal integration for 70+ ETFs)
- [ ] 06-02: Implement Call Spread strategy (bearish, delta-based strike selection, ML-guided)
- [ ] 06-03: Implement Put Spread strategy (bullish, delta-based strike selection, ML-guided)

### Phase 7: Transactional Execution

**Goal**: Execute all-or-nothing trades with atomic multi-leg orders

**Depends on**: Phase 6

**Research**: Likely (IB multi-leg order API, bracket orders)

**Research topics**: IB OCA (One-Cancels-All) orders, bracket order API, atomic execution patterns

**Plans**: 3 plans

**REUSE**: `v4/scripts/execute_prediction_trades.py`, `v4/execution/executor.py`

Plans:
- [ ] 07-01: Implement all-or-nothing execution (atomic multi-leg orders, reject partial fills)
- [ ] 07-02: Add order confirmation and validation (match strategy, check limits, verify execution)
- [ ] 07-03: Implement order retry logic with exponential backoff (respect rate limits)

### Phase 8: KPI Dashboard

**Goal**: Build KPIs from collected data, monitor active strategies (NO real-time monitoring)

**Depends on**: Phase 7

**Research**: Unlikely (KPI calculation from existing data)

**Plans**: 2 plans

**REUSE**: `v4/data/active_strategies.json`, `v4/data/collection_status.json`, collected market data

**KPIs** (built from collected data):
- Portfolio P&L (per strategy, per ETF, total)
- Win rate / Loss rate
- Average hold time
- Greeks exposure (delta, gamma, theta, vega)
- Margin utilization
- Strategy performance ranking
- Data collection health (coverage, gaps, delays)

Plans:
- [ ] 08-01: Build KPI calculation engine (read from database, calculate metrics, no IB API calls)
- [ ] 08-02: Create KPI dashboard/CLI (display metrics, alert on thresholds, historical trends)

## Progress

**Execution Order:**
Phases execute in numeric order: 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 0. Database Cleanup | 2/2 | Complete ✅ | 00-01 (2025-01-13), 00-02 (included) |
| 1. Foundation & ETF Universe | 1/1 | Complete ✅ | 01-01 (2025-01-13) |
| 2. IB API Connection Manager | 3/3 | Complete ✅ | 02-01 (2025-01-13), 02-02 (2025-01-13), 02-03 (2025-01-13) |
| 3. Two-Phase Data Collection | 3/3 | Complete ✅ | 03-01 (2026-01-13), 03-02 (2026-01-13), 03-03 (2026-01-13) |
| 4. ML Feature Engineering | 0/2 | Not started | - |
| 5. ML Prediction Engine | 0/3 | Not started | - |
| 6. Options Strategies | 0/3 | Not started | - |
| 7. Transactional Execution | 0/3 | Not started | - |
| 8. KPI Dashboard | 0/2 | Not started | - |

## Reuse Summary

**Existing Code to Reuse:**
- ✅ `v4/scripts/collect_entry_data.py` — Data collection (24 legs, 50+ features)
- ✅ `v4/execution/ib_connection.py` — IB connection (add rate limiting)
- ✅ `v4/execution/executor.py` — Trade executor (add transactional logic)
- ✅ `v4/scripts/execute_prediction_trades.py` — Execution script
- ✅ `v4/scripts/run_hierarchical_predictions.py` — ML predictions
- ✅ `v4/strategies/binary_prediction_strategy.py` — ML strategy base
- ✅ `v4/data/entry_data.db` schema — Feature database schema

**New Development Needed:**
- Rate limiting for IB API
- Two-phase scheduler (after close + before open)
- 70+ ETF expansion
- ~~Database consolidation~~ ✅ (Completed 2025-01-13)
- KPI calculation engine
- All-or-nothing transactional execution
