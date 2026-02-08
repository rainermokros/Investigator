# Roadmap: Predict Market Regime

## Overview

Build a 6-class market regime classification system that predicts directional (Bullish/Bearish/Neutral) and volatility (High/Low) states for SPY, QQQ, and IWM. The system uses ticker-agnostic features to generate predictions and regime transition probabilities that feed into v6 trading strategies for optimized options positioning (21-45 DTE).

**Journey:** Data Collection → Feature Engineering → Target Labeling → Training Data → Model Development → Transition Modeling → Inference System → Integration → Validation → Deployment

## Domain Expertise

- ~/.claude/skills/expertise/ib-data/SKILL.md (IBKR data collection, historical data, market data)
- ~/.claude/skills/expertise/quant-options/SKILL.md (market regimes, options strategies, Greeks)

## Key Architectural Decisions

- **Ticker-Agnostic Features**: Normalized features enable pooling SPY/QQQ/IWM into single training dataset
- **6-Class Classification**: Captures both direction (Bullish/Bearish/Neutral) and volatility (High/Low) dimensions
- **21-Day Forward Look**: Matches 21-45 DTE options window with ~1 month prediction horizon
- **Regime Transition Modeling**: Provides v6 strategies with probabilistic view of market state changes
- **Zero Look-Ahead**: Rolling statistics prevent future data leakage during training/inference

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [ ] **Phase 1: IBKR Data Ingestion** - Collect 10-year daily bars for SPY/QQQ/IWM + VIX/GLD
- [ ] **Phase 2: Feature Engineering Pipeline** - Build ticker-agnostic rolling feature system
- [ ] **Phase 3: Target Labeling System** - Implement 6-class regime labeling logic
- [ ] **Phase 4: Training Data Preparation** - Pool data, normalize, create train/val/test splits
- [ ] **Phase 5: Model Development** - Train and tune multiclass classifier
- [ ] **Phase 6: Regime Transition Modeling** - Build transition probability system
- [ ] **Phase 7: Inference & Prediction System** - Daily prediction generation
- [ ] **Phase 8: Integration Interface** - Build v6 consumption API
- [ ] **Phase 9: Validation & Backtesting** - Test regime prediction accuracy
- [ ] **Phase 10: Deployment & Monitoring** - Production deployment and drift detection

## Phase Details

### Phase 1: IBKR Data Ingestion
**Goal**: Collect 10 years of daily bars for SPY, QQQ, IWM (STK) + VIX (IND) and GLD (STK)
**Depends on**: Nothing (first phase)
**Research**: Likely (IBKR historical data API patterns)
**Research topics**: ib_async historical data retrieval, 10-year data collection, STK vs IND handling, RTH filtering
**Plans**: 3 plans

Plans:
- [x] 01-01: Setup ib_async connection and historical data fetcher for STK contracts (SPY, QQQ, IWM, GLD)
- [x] 01-02: Implement pacing-compliant historical data fetcher with chunking for 10-year backfill
- [x] 01-03: Store daily bars with RTH-only filtering and data validation (completeness, quality checks)

### Phase 2: Feature Engineering Pipeline
**Goal**: Build ticker-agnostic rolling feature system with no look-ahead bias
**Depends on**: Phase 1
**Research**: Unlikely (rolling statistics, established patterns)
**Plans**: 4 plans

Plans:
- [x] 02-01: Implement rolling statistics module (returns, volatility, momentum, volume indicators)
- [x] 02-02: Build ticker-agnostic normalization (z-score using rolling μ/σ stored per ticker)
- [x] 02-03: Create exogenous feature engineering (VIX features, GLD features, cross-asset signals)
- [x] 02-04: Implement feature storage and versioning (save rolling params, feature definitions)

### Phase 3: Target Labeling System
**Goal**: Implement 6-class regime labeling based on 21-day forward returns and historical volatility
**Depends on**: Phase 1
**Research**: Unlikely (rule-based on forward returns/volatility)
**Plans**: 3 plans

Plans:
- [ ] 03-01: Compute 21-day forward returns and historical volatility percentiles for each ticker
- [ ] 03-02: Implement 6-class labeling logic (Bullish/Bearish/Neutral × High/Low volatility)
- [ ] 03-03: Validate label distribution and class balance across SPY/QQQ/IWM

### Phase 4: Training Data Preparation
**Goal**: Pool data from three tickers, normalize features, create train/val/test splits
**Depends on**: Phase 2, Phase 3
**Research**: Unlikely (data prep, normalization, pooling)
**Plans**: 3 plans

Plans:
- [ ] 04-01: Pool SPY/QQQ/IWM data into single training dataset with ticker-agnostic features
- [ ] 04-02: Implement temporal train/val/test split (avoid lookahead, preserve time order)
- [ ] 04-03: Handle class imbalance (weighting, oversampling, or stratification by regime)

### Phase 5: Model Development
**Goal**: Train and tune multiclass classifier (XGBoost or Random Forest) for regime prediction
**Depends on**: Phase 4
**Research**: Likely (multiclass classification, hyperparameter tuning)
**Research topics**: XGBoost vs RF for multiclass, class imbalance handling, regime prediction best practices
**Plans**: 4 plans

Plans:
- [ ] 05-01: Implement baseline multiclass classifier (XGBoost with default params)
- [ ] 05-02: Hyperparameter tuning (cross-validation, regime-specific metrics, class weights)
- [ ] 05-03: Model evaluation and selection (per-class precision/recall, confusion matrix, feature importance)
- [ ] 05-04: Save trained model with metadata (feature schema, normalization params, performance metrics)

### Phase 6: Regime Transition Modeling
**Goal**: Build transition probability system to predict regime changes
**Depends on**: Phase 3, Phase 5
**Research**: Likely (Markov chains, sequence modeling)
**Research topics**: Transition matrix estimation, sequence prediction techniques, regime persistence modeling
**Plans**: 3 plans

Plans:
- [ ] 06-01: Compute historical regime transition matrices (P(regime_t+1 | regime_t))
- [ ] 06-02: Model transition probabilities as function of features (conditional transition probabilities)
- [ ] 06-03: Validate transition model accuracy (backtest predicted vs actual transitions)

### Phase 7: Inference & Prediction System
**Goal**: Generate daily regime predictions with current market data
**Depends on**: Phase 2, Phase 5, Phase 6
**Research**: Unlikely (applying trained model, established patterns)
**Plans**: 3 plans

Plans:
- [ ] 07-01: Build inference pipeline (load model, fetch latest data, compute features, normalize)
- [ ] 07-02: Generate daily predictions for SPY/QQQ/IWM with probabilities per regime
- [ ] 07-03: Compute regime transition probabilities from current state

### Phase 8: Integration Interface
**Goal**: Build API for v6 trading strategies to consume regime predictions
**Depends on**: Phase 7
**Research**: Unlikely (API design, following v6 patterns)
**Plans**: 2 plans

Plans:
- [ ] 08-01: Design integration interface (data structure, function signatures, update frequency)
- [ ] 08-02: Implement v6-compatible module (regime queries, transition probabilities, historical context)

### Phase 9: Validation & Backtesting
**Goal**: Test regime prediction accuracy and validate integration with v6 strategies
**Depends on**: Phase 8
**Research**: Likely (regime-specific metrics)
**Research topics**: Regime prediction accuracy metrics, backtesting methodology for classification, regime persistence analysis
**Plans**: 3 plans

Plans:
- [ ] 09-01: Backtest regime predictions (historical accuracy, per-class metrics, confusion analysis)
- [ ] 09-02: Analyze regime persistence (how long regimes last, transition accuracy)
- [ ] 09-03: Validate integration with v6 strategies (regime signals consumed correctly, positioning aligned)

### Phase 10: Deployment & Monitoring
**Goal**: Deploy to production, setup monitoring, implement model drift detection
**Depends on**: Phase 9
**Research**: Likely (ML monitoring patterns)
**Research topics**: Model drift detection for regime classifiers, production monitoring, retraining triggers
**Plans**: 2 plans

Plans:
- [ ] 10-01: Deploy prediction system (daily inference, v6 integration, automated pipeline)
- [ ] 10-02: Implement monitoring and alerting (prediction quality, drift detection, regime distribution shifts)

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. IBKR Data Ingestion | 3/3 | Complete | 2026-01-29 |
| 2. Feature Engineering Pipeline | 4/4 | Complete | 2026-01-29 |
| 3. Target Labeling System | 0/3 | Not started | - |
| 4. Training Data Preparation | 0/3 | Not started | - |
| 5. Model Development | 0/4 | Not started | - |
| 6. Regime Transition Modeling | 0/3 | Not started | - |
| 7. Inference & Prediction System | 0/3 | Not started | - |
| 8. Integration Interface | 0/2 | Not started | - |
| 9. Validation & Backtesting | 0/3 | Not started | - |
| 10. Deployment & Monitoring | 0/2 | Not started | - |

## Regime Class Definitions

| Class | Direction | Volatility | Description | Options Strategy Implication |
|-------|-----------|------------|-------------|------------------------------|
| 1 | Bullish | Low | Grind Higher | Sell puts, call spreads |
| 2 | Bullish | High | Volatile Recovery | Call spreads, risky entry |
| 3 | Neutral | Low | Mean Reversion | Iron condors, wheels |
| 4 | Neutral | High | Whiplash | Avoid or range-bound strategies |
| 5 | Bearish | Low | Slow Bleed | Put spreads, defensive |
| 6 | Bearish | High | Panic | Avoid, or bearish call spreads |
