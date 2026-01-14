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
- [x] **Phase 4: ML Feature Engineering** - Build feature pool, generate targets, select top 100 features ✅ COMPLETE
- [x] **Phase 5: ML Prediction Engine** - Train hybrid models (LR + XGBoost), generate predictions, track drift ✅ COMPLETE
- [ ] **Phase 6: Options Strategies** - Iron Condor, Call/Put Spreads (enhance existing)
- [ ] **Phase 7: Transactional Execution** - All-or-nothing trades (reuse `execute_prediction_trades.py`)
- [x] **Phase 8: KPI Dashboard** - Build KPIs from collected data with Streamlit dashboard ✅ COMPLETE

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

### Phase 4: ML Feature Engineering ✅ COMPLETE

**Goal**: Build feature pool from database views (~305 features), generate binary targets (z-score normalization), select top 100 features per asset

**Status**: Complete (2/2 plans complete)

**Completed**: 2026-01-13

**Depends on**: Phase 3

**Research**: Complete (user specifications provided)

**Plans**: 2 plans (both complete)

Plans:
- [x] 04-01: Target Generation with Z-Score Normalization ✅ (Completed 2026-01-13)
  - Created generate_targets.py with 5-day forward return calculation
  - Implemented z-score normalization with 6-month rolling window (126 trading days)
  - Fixed z-score thresholds: -0.5 (bearish, DOWN), +0.5 (bullish, UP)
  - Per-asset calculation: SPY, QQQ, IWM each have own volatility profile
  - Aggregate intraday market_data to daily closing prices
  - Generated 2,405 targets: SPY (763), QQQ (821), IWM (821)
  - Class balance: ~52% DOWN, ~48% UP (expected ~50/50)
  - Created 4 database tables: model_targets, production_models, feature_importance, daily_predictions
- [x] 04-02: Feature Selection - Select top 100 features per asset + IV NaN fixes ✅ (Completed 2026-01-13)
  - Created select_features.py with per-view processing (avoids memory issues)
  - Fixed IV NaN issues with forward-fill strategy
  - Selected top 100 features per asset (SPY, QQQ, IWM) using XGBoost
  - Per-view processing: trades, bid, ask, iv processed independently to avoid OOM
  - Saved feature importance to temporary JSON file for aggregation
  - Completed in 76 seconds with 300 features selected (100 per symbol)
  - Top features: oc_mid, max_open_close, min_open_close, prev_close, high, average, low, close

**Summary**: ML feature engineering complete. Targets generated using z-score normalization (2,405 targets across 3 symbols). Top 100 features per symbol selected using XGBoost with per-view processing to avoid memory issues. All features saved to database ready for model training in Phase 5.

**REVISED Phase 4 (2026-01-14)**: Due to noise issues in features preventing XGBoost from finding patterns, implemented OptBinning + WoE + Hybrid Models:
- **Problem**: XGBoost models could not find patterns due to noise (SPY: F1=0.50, QQQ: F1=0.45, IWM: F1=0.62)
- **Solution**: OptBinning with WoE transformation + Hybrid modeling (LR + XGBoost)
- **Implementation**:
  - Created `v4/ml/optbinning_features.py` - OptBinning WoE transformation (max_n_bins=10)
  - Created `v4/ml/train_hybrid_models.py` - Hybrid model training with Bayesian Optimization
  - Created `v4/ml/compare_models.py` - Model comparison and selection
  - Modified `v4/ml/load_production_features.py` - Added `load_woe_features()` function
  - Created 3 database tables: `woe_bins`, `feature_information_value`, `hybrid_models`
- **Results**:
  - SPY: Logistic Regression wins (F1=0.6716, **+34% improvement** from baseline 0.50)
  - QQQ: Logistic Regression wins (F1=0.5516, **+23% improvement** from baseline 0.45)
  - IWM: XGBoost wins (F1=0.5947, -4% decline from baseline 0.62)
  - Feature selection: SPY (16 features), QQQ (16 features), IWM (14 features)
  - All features weak predictors (IV 0.02-0.1) confirming high noise hypothesis
- **Production Pipeline**:
  - Created `v4/ml/production_inference.py` - Load active models, apply WoE, generate predictions
  - Created `v4/ml/run_production_pipeline.py` - Orchestrate validation → WoE → inference → storage
  - Tested successfully: SPY prediction = UP (50.99% probability)
  - Models deployed to production with `is_active=1` flag in database

### Phase 5: ML Prediction Engine ✅ COMPLETE

**Goal**: Train production XGBoost models with Bayesian Optimization, generate daily predictions, track model drift

**Status**: Complete (3/3 plans complete)

**Completed**: 2026-01-14

**Depends on**: Phase 4

**Research**: Complete (user specifications provided)

**Plans**: 3 plans (all complete)

Plans:
- [x] 05-01: Model Training - Hybrid Models (LR + XGBoost) with Bayesian Optimization ✅ (Completed 2026-01-14)
  - Created `v4/ml/train_hybrid_models.py` with hybrid training pipeline
  - Logistic Regression with GridSearchCV (C parameter optimization)
  - XGBoost with Bayesian Optimization (50 evaluations using Hyperopt)
  - Time-series cross-validation (5-fold TimeSeriesSplit)
  - Automatic model selection per symbol based on F1-score
  - Models saved to database with `is_active` flag for production use
  - Results: SPY (LR F1=0.6716), QQQ (LR F1=0.5516), IWM (XGBoost F1=0.5947)

- [x] 05-02: Production Features - Production pipeline with WoE transformation ✅ (Completed 2026-01-14)
  - Created `v4/ml/production_inference.py` - Load models, apply WoE, generate predictions
  - Created `v4/ml/run_production_pipeline.py` - Orchestrate validation → WoE → inference → storage
  - Automated model loading (uses `is_active=1` flag from database)
  - WoE transformation using pre-fitted OptBinning transformers
  - Prediction storage to `daily_predictions` table with model tracking
  - Comprehensive validation (data freshness, model availability, WoE transformers)
  - Tested successfully: SPY prediction = UP (50.99% probability)

- [x] 05-03: Prediction & Drift Tracking - Daily predictions + weekly drift analysis ✅ (Completed 2026-01-14)
  - Created `v4/ml/setup_daily_predictions.sh` - Cron job setup for daily predictions
  - Schedule: Monday-Friday at 4:30 PM ET (after market close)
  - Created `v4/ml/track_model_drift.py` - Weekly model drift analysis
  - Drift detection: F1 decline > 0.05, precision/recall decline > 0.10, AUC decline > 0.08
  - Automatic alerts when drift detected
  - Drift reports saved to `model_drift_tracking` table
  - Created `v4/ml/monitoring_dashboard.py` - Real-time system health monitoring
  - **CRITICAL: Data freshness validation** - Checks max(date) - min(date) across all 20 views
  - Freshness thresholds: Critical (>48h), Warning (>24h), Good (≤8h)
  - Monitors: model status, WoE transformers, target coverage, recent predictions
  - Alerts if data is stale (predictions unreliable without fresh data)

**Summary**: ML prediction engine complete with production pipeline, automated daily predictions (cron), weekly drift tracking, and real-time monitoring dashboard with data freshness validation. System is ready for paper trading deployment.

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

**Status**: In progress (1/3 plans complete)

**Completed**: 2026-01-14 (Plan 07-03)

**Depends on**: Phase 6

**Research**: Likely (IB multi-leg order API, bracket orders)

**Research topics**: IB OCA (One-Cancels-All) orders, bracket order API, atomic execution patterns

**Plans**: 3 plans

**REUSE**: `v4/scripts/execute_prediction_trades.py`, `v4/execution/executor.py`

Plans:
- [ ] 07-01: Implement all-or-nothing execution (atomic multi-leg orders, reject partial fills)
- [ ] 07-02: Add order confirmation and validation (match strategy, check limits, verify execution)
- [x] 07-03: Implement order retry logic with exponential backoff (respect rate limits) ✅ (Completed 2026-01-14)

### Phase 8: KPI Dashboard ✅ COMPLETE

**Goal**: Build KPIs from collected data, monitor active strategies with Streamlit dashboard

**Status**: Complete (3/3 plans complete)

**Completed**: 2026-01-14

**Depends on**: Phase 7

**Research**: Unlikely (KPI calculation from existing data)

**Plans**: 3 plans (all complete)

**REUSE**: `v4/data/active_strategies.json`, `v4/data/collection_status.json`, collected market data, database tables

**KPIs** (built from collected data):
- Portfolio P&L (per strategy, per ETF, total)
- Greeks exposure (delta, gamma, theta, vega)
- Margin utilization
- Strategy performance ranking
- Data collection health (coverage, gaps, delays)
- ML predictions for SPY, QQQ, IWM
- TP/SL status monitoring

Plans:
- [x] 08-01: Streamlit Setup & Data Loading Foundation ✅ (Completed 2026-01-14)
  - Installed Streamlit 1.52.2 and Plotly dependencies
  - Created multi-page dashboard app with 3 pages (Overview, Planned Orders, Open Strategies)
  - Implemented `DashboardDataLoader` class with 6 query methods for database access
  - Implemented `KPICalculator` class with 6 calculation methods (Greeks, P&L, margin)
  - Created placeholder pages and test infrastructure
  - 8 tests passing

- [x] 08-02: Overview Page - Data Collection Health & ML Predictions ✅ (Completed 2026-01-14)
  - Data Health Section: 359 data views monitored with freshness color-coding (🟢<24h, 🟡24-48h, 🔴>48h)
  - ML Predictions Section: Latest predictions for SPY, QQQ, IWM with probability bar charts
  - Interactive features: 60-second auto-refresh, symbol filters, date range slider, CSV export
  - Chart utilities: Probability bars, trend lines, freshness gauges
  - 13 tests passing

- [x] 08-03: Planned Orders & Open Strategies Pages ✅ (Completed 2026-01-14)
  - StrategyPlanner module: ML-based strategy selection (CALL_SPREAD, PUT_SPREAD, IRON_CONDOR, NONE)
  - Planned Orders Page: Margin estimation, strategy details, risk indicators
  - Open Strategies Page: Real-time monitoring (60s cache), Greeks heatmap, P&L charts, TP/SL status
  - Greeks visualizations: Heatmap, P&L bars, delta exposure charts
  - 16 tests passing

**Summary**: Full KPI dashboard operational with Streamlit. 3 pages implemented: Overview (data health + ML predictions), Planned Orders (strategy planning + margin), Open Strategies (Greeks + P&L monitoring). 37 total tests passing. Dashboard features real-time data monitoring, interactive filters, auto-refresh, and CSV export. Run with: `streamlit run v4/dashboard/app.py`

## Progress

**Execution Order:**
Phases execute in numeric order: 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 0. Database Cleanup | 2/2 | Complete ✅ | 00-01 (2025-01-13), 00-02 (included) |
| 1. Foundation & ETF Universe | 1/1 | Complete ✅ | 01-01 (2025-01-13) |
| 2. IB API Connection Manager | 3/3 | Complete ✅ | 02-01 (2025-01-13), 02-02 (2025-01-13), 02-03 (2025-01-13) |
| 3. Two-Phase Data Collection | 3/3 | Complete ✅ | 03-01 (2026-01-13), 03-02 (2026-01-13), 03-03 (2026-01-13) |
| 4. ML Feature Engineering | 2/2 | Complete ✅ | 04-01 (2026-01-13), 04-02 (2026-01-13), REVISED (2026-01-14) |
| 5. ML Prediction Engine | 3/3 | Complete ✅ | 05-01, 05-02, 05-03 (2026-01-14) |
| 6. Options Strategies | 0/3 | Deferred | - |
| 7. Transactional Execution | 1/3 | Partial 🔄 | 07-03 (2026-01-14) |
| 8. KPI Dashboard | 3/3 | Complete ✅ | 08-01, 08-02, 08-03 (2026-01-14) |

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
