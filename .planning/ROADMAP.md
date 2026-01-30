# Roadmap: V5 Trading Bot

## Overview

Build a next-generation automated options trading system for 70+ ETFs using ML predictions and fault-tolerant Delta Lake storage. V5 extracts expertise from proven V4 strategies, redesigns the architecture for high-performance data collection from Interactive Brokers, and implements a lakehouse architecture with custom collectors and error recovery.

**Journey:** V4 Analysis → Architecture Design → Core Infrastructure → Data Collection → ML Pipeline → Trading System → Monitoring & Testing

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

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [ ] **Phase 1: V4 Codebase Analysis** - Extract expertise, patterns, and proven strategies from V4
- [ ] **Phase 2: V5 Architecture Design** - Design Delta Lake architecture, custom collectors, fault tolerance
- [ ] **Phase 3: Core Infrastructure** - IB connection, Delta Lake setup, base collectors framework
- [ ] **Phase 4: Data Collection System** - Fault-tolerant collectors for 70+ ETFs with error recovery
- [ ] **Phase 5: ML Prediction Pipeline** - Feature engineering, model training, predictions with Delta Lake
- [ ] **Phase 6: Trading System** - Options strategies, transactional execution, position management
- [ ] **Phase 7: Monitoring & Testing** - KPIs, health checks, integration testing, deployment

## Phase Details

### Phase 1: V4 Codebase Analysis
**Goal**: Extract and document expertise, patterns, and proven strategies from V4 codebase
**Depends on**: Nothing (first phase)
**Research**: Unlikely (code analysis, documentation)
**Plans**: 3 plans

Plans:
- [ ] 01-01: Map V4 codebase structure (strategies, ML pipeline, data collection, execution)
- [ ] 01-02: Document proven patterns (IB integration, Delta Lake vs SQLite, error handling)
- [ ] 01-03: Extract strategy logic and ML models for V5 reference

### Phase 2: V5 Architecture Design
**Goal**: Design Delta Lake architecture, custom collectors framework, fault tolerance patterns
**Depends on**: Phase 1
**Research**: Likely (Delta Lake patterns, lakehouse design, fault tolerance strategies)
**Research topics**: Delta Lake best practices, lakehouse architecture patterns, fault-tolerant data collection, custom collector design
**Plans**: 4 plans

Plans:
- [ ] 02-01: Design Delta Lake schema and storage architecture (Parquet files, partitioning, table design)
- [ ] 02-02: Design custom collectors framework (function-based collectors, composable patterns, error boundaries)
- [ ] 02-03: Design fault tolerance and error recovery (retry logic, dead letter queues, health checks)
- [ ] 02-04: Design IB integration architecture (ib_async patterns, connection pooling, rate limiting)

### Phase 3: Core Infrastructure
**Goal**: Implement IB connection layer, Delta Lake setup, base collectors framework
**Depends on**: Phase 2
**Research**: Likely (ib_async library, Delta Lake setup)
**Research topics**: ib_async library patterns, Delta Lake Python API, PySpark/Delta configuration
**Plans**: 3 plans

Plans:
- [ ] 03-01: Setup Delta Lake infrastructure (PySpark/Delta, Parquet tables, lakehouse structure)
- [ ] 03-02: Implement IB connection manager with ib_async (connection pooling, rate limiting, error handling)
- [ ] 03-03: Build base collectors framework (function registry, execution engine, error boundaries)

### Phase 4: Data Collection System
**Goal**: Implement fault-tolerant collectors for 70+ ETFs with automatic error recovery
**Depends on**: Phase 3
**Research**: Likely (collector patterns, fault tolerance, IB rate limits)
**Research topics**: Production collector patterns, IB rate limit handling, data validation strategies
**Plans**: 3 plans

Plans:
- [ ] 04-01: Implement market data collectors (historical data, option chains, Greeks, real-time updates)
- [ ] 04-02: Add fault tolerance and retry logic (exponential backoff, dead letter queues, circuit breakers)
- [ ] 04-03: Implement data validation and quality checks (freshness checks, anomaly detection, alerting)

### Phase 5: ML Prediction Pipeline
**Goal**: Feature engineering, model training, and prediction generation with Delta Lake
**Depends on**: Phase 4
**Research**: Likely (ML on Delta Lake, feature engineering patterns, model deployment)
**Research topics**: ML with PySpark/Delta Lake, feature engineering on lakehouse, model deployment patterns
**Plans**: 3 plans

Plans:
- [ ] 05-01: Feature engineering pipeline (Delta Lake reads, feature computation, WoE transformation)
- [ ] 05-02: Model training and validation (XGBoost/LR on Delta Lake data, hyperparameter optimization)
- [ ] 05-03: Prediction generation and storage (daily predictions, model tracking, drift detection)

### Phase 6: Trading System
**Goal**: Options strategies, transactional execution, position management
**Depends on**: Phase 5
**Research**: Likely (IB order execution, transactional patterns, risk management)
**Research topics**: IB OCA/bracket orders, transactional execution patterns, options risk management
**Plans**: 3 plans

Plans:
- [ ] 06-01: Implement options strategies (Iron Condor, Call/Put Spreads, ML-driven signals)
- [ ] 06-02: Transactional execution system (all-or-nothing orders, atomic multi-leg, rollback)
- [ ] 06-03: Position manager (Greeks tracking, P&L monitoring, TP/SL management)

### Phase 7: Monitoring & Testing
**Goal**: KPI dashboard, health checks, integration testing, production deployment
**Depends on**: Phase 6
**Research**: Likely (monitoring patterns, testing strategies, deployment)
**Research topics**: Production monitoring patterns, integration testing for trading systems, deployment strategies
**Plans**: 2 plans

Plans:
- [ ] 07-01: Monitoring and KPI dashboard (data health, model performance, trading metrics, alerts)
- [ ] 07-02: Integration testing and deployment (end-to-end testing, deployment automation, runbooks)

### Phase 8: Futures Data Collection (V6 Enhancement)
**Goal**: Collect ES/NQ/RTY futures data as leading indicators for entry signal prediction
**Depends on**: Phase 7 (V6 system operational)
**Research**: Unlikely (standard IB API integration, established patterns)
**Plans**: 3 plans

Plans:
- [x] 8-01: Futures data collection system (IB subscription, Delta Lake persistence, test coverage) - **Complete 2026-01-27**
- [x] 8-02: Dashboard integration & analysis (real-time display, correlation analysis, lead-lag detection) - **Complete 2026-01-27**
- [x] 8-03: Performance optimizations (partitioning, Z-ordering, cache refresh) - **Complete 2026-01-30**

**Phase 8 Status**: ✅ **COMPLETE** - Production-ready futures data collection with performance optimizations. Collecting 2-4 weeks of data for predictive value assessment.

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. V4 Codebase Analysis | 3/3 | Complete | 2026-01-26 |
| 2. V5 Architecture Design | 0/4 | Not started | - |
| 3. Core Infrastructure | 0/3 | Not started | - |
| 4. Data Collection System | 0/3 | Not started | - |
| 5. ML Prediction Pipeline | 0/3 | Not started | - |
| 6. Trading System | 0/3 | Not started | - |
| 7. Monitoring & Testing | 0/2 | Not started | - |
| 8. Futures Data Collection | 3/3 | Complete | 2026-01-30 |

## V4 vs V5 Key Differences

| Aspect | V4 | V5 |
|--------|----|----|
| Storage | SQLite | Delta Lake (lakehouse) |
| Data format | Tables | Parquet files |
| Queries | SQL | DataFrame operations |
| Collectors | Monolithic scripts | Custom functions (composable) |
| Fault tolerance | Basic retry | Advanced error recovery |
| Architecture | Proven but monolithic | Designed for scale |
