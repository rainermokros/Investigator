# Roadmap: V4 Trading Bot

## Overview

Build an automated options trading system for 70+ ETFs using ML-driven signals. The system integrates with Interactive Brokers API, collects comprehensive market data, generates predictions using machine learning, and executes options strategies (Iron Condor, Call Spread, Put Spread) transactionally with robust risk management.

**Journey:** Foundation → IB Integration → Data Collection → ML Predictions → Strategies → Execution → Testing

## Domain Expertise

None (No specialized domain expertise skills available)

## Phases

- [ ] **Phase 1: Foundation & Database** - Central SQLite database, ETF universe, project structure
- [ ] **Phase 2: IB API Connection Manager** - Global connection manager with rate limiting and transactional execution
- [ ] **Phase 3: Market Data Collection** - Pre-market data collection for 70+ ETFs with 24-leg option chains
- [ ] **Phase 4: ML Feature Engineering** - Feature extraction, Greeks calculation, feature storage
- [ ] **Phase 5: ML Prediction Engine** - Entry/exit signals, position sizing, stop loss/take profit
- [ ] **Phase 6: Options Strategies** - Iron Condor, Call Spread, Put Spread implementations
- [ ] **Phase 7: Trade Execution & Risk** - Transactional execution, all-or-nothing trades, real-time monitoring
- [ ] **Phase 8: Integration & Testing** - End-to-end testing with paper trading account

## Phase Details

### Phase 1: Foundation & Database

**Goal**: Establish central SQLite database and define 70+ ETF universe

**Depends on**: Nothing (first phase)

**Research**: Unlikely (standard SQLite setup, known ETF list)

**Plans**: 2 plans

Plans:
- [ ] 01-01: Create central SQLite database schema at `db/sentiment_data.db` with tables for trades, positions, market_data, ml_features, predictions, etf_universe
- [ ] 01-02: Define and populate 70+ ETF universe with conids, symbols, and metadata

### Phase 2: IB API Connection Manager

**Goal**: Build global connection manager with rate limiting and transactional execution framework

**Depends on**: Phase 1

**Research**: Likely (ib_async library patterns, rate limit best practices)

**Research topics**: Current ib_async API documentation, IB rate limit specifications, transactional order patterns

**Plans**: 3 plans

Plans:
- [ ] 02-01: Implement global IB connection manager with connection pooling and auto-reconnect
- [ ] 02-02: Add rate limiter to prevent errors 321, 162, 200 with request queuing and pacing delays
- [ ] 02-03: Build transactional execution framework (all-or-nothing, atomic operations, rollback on failure)

### Phase 3: Market Data Collection

**Goal**: Pre-market data collection system for 70+ ETFs with 24-leg option chains and 10-minute intraday updates

**Depends on**: Phase 1, Phase 2

**Research**: Likely (ib_async market data API, option chain fetching patterns)

**Research topics**: ib_async option chain API, efficient batch data fetching, handling IB data limits

**Plans**: 3 plans

Plans:
- [ ] 03-01: Implement pre-market data collector for 70+ ETFs (price, bid, ask, volume, IV)
- [ ] 03-02: Build 24-leg option chain data collector (all strikes, all expirations)
- [ ] 03-03: Create 10-minute intraday data recollection system with Greeks tracking

### Phase 4: ML Feature Engineering

**Goal**: Extract and store ML features from market data including Greeks and option chain metrics

**Depends on**: Phase 3

**Research**: Likely (options feature engineering best practices, Greeks calculations)

**Research topics**: Options feature engineering patterns, Greeks calculation libraries, feature normalization techniques

**Plans**: 2 plans

Plans:
- [ ] 04-01: Implement feature extraction engine from option chain data (Greeks, IV, spreads, DTE)
- [ ] 04-02: Build feature storage system with historical tracking in central database

### Phase 5: ML Prediction Engine

**Goal**: Generate entry/exit signals, position sizes, stop loss/take profit using ML models

**Depends on**: Phase 4

**Research**: Likely (ML model integration, position sizing algorithms)

**Research topics**: XGBoost model serving, position sizing formulas, options-specific risk metrics

**Plans**: 3 plans

Plans:
- [ ] 05-01: Integrate ML models for entry/exit signal generation
- [ ] 05-02: Implement position size prediction based on ML confidence and account parameters
- [ ] 05-03: Build stop loss, take profit, and trailing stop calculation engine

### Phase 6: Options Strategies

**Goal**: Implement Iron Condor, Call Spread, and Put Spread strategies with ML-driven strike selection

**Depends on**: Phase 5

**Research**: Likely (options strategy implementation details, delta-based strike selection)

**Research topics**: Iron Condor construction, spread strategies, delta-based strike selection algorithms

**Plans**: 3 plans

Plans:
- [ ] 06-01: Implement Iron Condor strategy with ML signal integration
- [ ] 06-02: Implement Call Spread strategy (bearish) with delta-based strike selection
- [ ] 06-03: Implement Put Spread strategy (bullish) with delta-based strike selection

### Phase 7: Trade Execution & Risk

**Goal**: Transactional trade execution with all-or-nothing logic and real-time risk monitoring

**Depends on**: Phase 6

**Research**: Likely (IB order API, transactional execution patterns, options margin requirements)

**Research topics**: IB order placement API, bracket orders, options margin calculation, real-time P&L tracking

**Plans**: 3 plans

Plans:
- [ ] 07-01: Implement transactional trade executor (all-or-nothing, atomic multi-leg orders)
- [ ] 07-02: Build real-time position monitoring with P&L tracking and Greeks updates
- [ ] 07-03: Add risk checks (margin limits, position size limits, exposure limits)

### Phase 8: Integration & Testing

**Goal**: End-to-end system testing with paper trading account and production readiness

**Depends on**: Phase 7

**Research**: Unlikely (testing existing components, integration work)

**Plans**: 2 plans

Plans:
- [ ] 08-01: Build end-to-end orchestration pipeline (data collection → predictions → execution)
- [ ] 08-02: Paper trading testing with validation of all strategies and edge cases

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Foundation & Database | 0/2 | Not started | - |
| 2. IB API Connection Manager | 0/3 | Not started | - |
| 3. Market Data Collection | 0/3 | Not started | - |
| 4. ML Feature Engineering | 0/2 | Not started | - |
| 5. ML Prediction Engine | 0/3 | Not started | - |
| 6. Options Strategies | 0/3 | Not started | - |
| 7. Trade Execution & Risk | 0/3 | Not started | - |
| 8. Integration & Testing | 0/2 | Not started | - |
