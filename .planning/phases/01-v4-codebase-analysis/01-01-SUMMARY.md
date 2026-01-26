# V4 Codebase Analysis Summary

**Phase:** 01-V4-Codebase-Analysis
**Plan ID:** 01-01
**Date:** 2026-01-26
**Status:** Complete

## Overview

Comprehensive analysis of the V4 trading system across three critical dimensions:
1. **Strategy Layer** - Signal generation and trade decision logic
2. **ML Pipeline** - Feature engineering, model training, and inference
3. **Execution Layer** - IB integration, order management, and position monitoring

## Key Findings

### 1. Strategy Architecture

**Core Pattern:** Signal-based separation of concerns
- Strategies analyze market data and return `Signal` objects (don't execute directly)
- `StrategyExecutor` converts signals to executable orders
- Clean abstraction enables testing without IB connection

**Strategy Hierarchy:**
```
AbstractStrategy
├── WheelStrategy - Cash-secured puts on quality stocks
├── BinaryPredictionStrategy - XGBoost classifier with probability zones
├── ClusterStrategy - HDBSCAN regime detection
├── IronCondorStrategy - Neutral market strategy
├── CallSpreadStrategy - Bullish call spreads
└── PutSpreadStrategy - Bearish put spreads
```

**Key Components:**
- **StrategyFactory:** Registration pattern with aliases
- **StrategyRouter:** ML probability-based routing (0-0.33→Put Spread, 0.33-0.66→Iron Condor, 0.66-1.0→Call Spread)
- **StrategyBuilder:** IB-based delta-calculated strike selection

**Critical Insight:** BinaryPredictionStrategy's SIDEWAYS zone (0.4-0.6 probability) has 72% win rate with Iron Condors

### 2. ML Pipeline Architecture

**Complete Workflow:**
```
Raw Data (20 views) → Feature Engineering → WoE Transformation → Model Training → Predictions → SQLite
```

**Key Components:**
- **Production Orchestrator:** Validates data freshness (≤1 day), model availability, WoE transformers
- **Model Training:** XGBoost with Bayesian optimization (50 evaluations, TimeSeriesSplit CV)
- **WoE Transformation:** OptBinning with IV-based feature selection (top 100 features)
- **Inference Pipeline:** Load model → collect features → apply WoE → predict → store

**Feature Sources (20 views):**
- Core: ask_indicators, bid_indicators, iv_indicators, trades_indicators
- Spreads: SPY-VIX, SPY-GLD, SPY-TLT spreads for multiple metrics

**Model Configuration:**
- Algorithm: XGBoost Classifier
- Hyperparameters: max_depth (3-8), learning_rate (0.01-0.2), n_estimators (50-300)
- Optimization: TPE (Tree-structured Parzen Estimator)
- CV: TimeSeriesSplit (5-fold)
- Success criteria: F1 macro > 0.55

### 3. Execution Layer Architecture

**IB Integration Patterns:**
- **Connection Management:** Async connection with auto-reconnect (exponential backoff 5s→300s)
- **Connection Pooling:** 4 connections for parallel data fetching (4x throughput)
- **Rate Limiting:** Configurable req/s with auto-adjust on error codes 321, 162, 200
- **Health Monitoring:** Periodic position queries to detect connection issues

**Execution Methods:**
1. **OCA Groups:** Place all legs simultaneously, cancel others when one fills
2. **ComboLegs (Preferred):** Single multi-leg order (atomic by design)
3. **Bracket Orders:** Built-in SL/TP (SL at 2x premium, TP at 80% profit)
4. **Trailing Stop:** Dynamic SL that adjusts favorably

**Position Monitoring:**
- Exit conditions: TP (80% profit), SL (2x loss), DTE ≤ 21 days
- Database retry logic: @retry_db_lock decorator (5 retries, exponential backoff)
- Runs: Monday-Friday during market hours (9:30 AM - 4:00 PM ET)

**Order Management:**
- Order types: MARKET, LIMIT, STOP, STOP_LIMIT
- Order status lifecycle: PENDING → SUBMITTED → FILLED/CANCELLED/REJECTED
- Event-driven callbacks: orderStatusEvent, execDetailsEvent, errorEvent, disconnectedEvent
- Retry logic: AsyncRetryExecutor (3 retries, exponential backoff)

## Proven Patterns to Preserve in V5

1. **Signal-Based Strategy Pattern** - Clean separation of analysis and execution
2. **Repository Pattern** - Data access abstracted behind clean interface
3. **Observer Pattern** - IB callbacks drive state updates in real-time
4. **Retry Logic at Boundaries** - Comprehensive error recovery (database, IB, connection)
5. **Rate Limiting for IB API** - Protects from pacing violations with auto-adjust

## Technical Debt to Address in V5

1. **SQLite → Delta Lake Migration** - Better concurrent access, time travel
2. **Monolithic Collectors** → Composable function-based collectors
3. **Hardcoded Retry Logic** → Advanced error recovery with circuit breakers
4. **V4/V5 Code Duplication** → Shared module for common code
5. **Root Directory Clutter** (80+ scripts) → Archive or remove
6. **Synchronous Operations** → Fully async pipeline
7. **Mock/Production Code Mixed** → Separate test doubles, dependency injection
8. **Order Modification Complexity** → Native IB modification support

## Data Flow Diagrams

### Trading Execution Flow
```
Strategies (signals) → StrategyExecutor → TransactionalExecutor → IB API → Orders
                      ↓
                Position Monitor → Alerts → Caretaker decisions
```

### Order Lifecycle
```
1. Strategy generates Signal with TradeSignal (legs metadata)
2. StrategyExecutor validates signal and converts to TradeParams
3. TransactionalExecutor places orders (OCA or ComboLegs)
4. IB executes orders and fires callbacks
5. OrderManager updates order status via callbacks
6. PositionMonitor monitors positions and closes on TP/SL
7. All state logged to database
```

### Complete ML Pipeline
```
RAW DATA COLLECTION (20 views)
    ↓
FEATURE ENGINEERING (deduplicate, merge with targets)
    ↓
WOE TRANSFORMATION (OptBinning, IV calculation)
    ↓
FEATURE SELECTION (top 100 by IV > 0.02)
    ↓
MODEL TRAINING (Bayesian optimization, TimeSeriesSplit CV)
    ↓
PRODUCTION INFERENCE (load model, transform, predict, store)
```

## Integration Points

**Strategy ↔ ML:**
- Strategies consume predictions from daily_predictions table
- ML probability (0.0-1.0) routed via StrategyRouter
- BinaryPredictionStrategy loads model directly for custom inference

**Strategy ↔ Execution:**
- Signal → TradeParams conversion via StrategyExecutor
- Margin queries via IB's whatIfOrder API
- Atomic execution via TransactionalExecutor

**Execution ↔ IB:**
- ib_async library (async-first but supports sync)
- Event-driven architecture (callbacks for order status, fills, errors)
- Connection pooling for parallel operations
- Rate limiting with auto-adjust

**All Layers ↔ Database:**
- V4: SQLite with 30s timeout (locking issues)
- V5 target: Delta Lake with Parquet files

## Key Files by Category

**Strategies:**
- v4/strategies/base_strategy.py - AbstractStrategy base class
- v4/strategies/strategy_factory.py - Registration pattern
- v4/strategies/strategy_router.py - ML probability routing
- v4/strategies/strategy_builder.py - IB-based strike selection
- v4/strategies/*_strategy.py - Concrete strategy implementations

**ML Pipeline:**
- v4/ml/run_production_pipeline.py - Production orchestrator
- v4/ml/train_production_models.py - Model training pipeline
- v4/ml/production_inference.py - Inference execution
- v4/ml/load_production_features.py - Feature loading
- v4/ml/optbinning_features.py - WoE transformation

**Execution:**
- v4/execution/ib_connection.py - Connection lifecycle
- v4/execution/connection_pool.py - Parallel fetching
- v4/execution/strategy_executor.py - Signal to order conversion
- v4/execution/transactional_executor.py - Atomic multi-leg execution
- v4/execution/position_monitor.py - Position monitoring and auto-close
- v4/execution/order_manager.py - Order placement and tracking

## Database Tables

**Strategy Execution:**
- strategy_executions - Strategy metadata (symbol, oca_group, status)
- option_legs - Individual legs (strike, expiration, entry_price, delta, status)

**ML Pipeline:**
- model_targets - Binary targets (binary_forward_5d_zscore)
- trades_indicators - Main feature table (symbol-prefixed)
- woe_bins - OptBinning transformers (pickle)
- feature_information_value - IV scores, strength, selected flag
- production_models - Trained models (pickle), imputer, metadata
- feature_importance - Feature ranking by importance
- daily_predictions - Prediction results (date, model_id, symbol, probabilities)

## Performance Characteristics

**Data Collection:**
- Single connection: ~1 request/second bottleneck
- Pool of 4: ~4 requests/second (4x throughput)
- Reduces collection time from minutes to seconds

**Model Training:**
- 50 Bayesian optimization evaluations with TimeSeriesSplit (5-fold)
- Typical training time: 5-15 minutes per symbol
- Features: 100 selected from 20+ views

**Order Execution:**
- OCA groups: ~30 seconds timeout for fill verification
- ComboLegs: Instant (single order, atomic by design)
- Position monitoring: Continuous during market hours

## Error Recovery Mechanisms

**Database:**
- @retry_db_lock decorator (5 retries, 0.5s→1s→2s→4s→8s)
- Handles "database is locked" errors from concurrent access

**IB Orders:**
- AsyncRetryExecutor (3 retries, exponential backoff)
- Retry on ConnectionError, TimeoutError

**Connection:**
- Auto-reconnect with exponential backoff (5s→10s→20s→40s→80s→160s→300s max)
- Max 3 attempts before FAILED state
- Circuit breaker pattern (implicit)

**Rate Limiting:**
- Auto-reduce rate by 50% on error codes 321, 162, 200
- Minimum 1 req/s floor
- Health checks exempt from rate limiting

## Next Steps for V5

1. **Migration Planning:**
   - SQLite → Delta Lake migration strategy
   - Identify and archive legacy scripts
   - Extract shared v4/v5 code to common module

2. **Architecture Improvements:**
   - Composable function-based collectors
   - Fully async pipeline
   - Native IB order modification support
   - Advanced circuit breakers

3. **Testing Strategy:**
   - Separate test doubles from production code
   - Dependency injection for mocking
   - Integration tests for IB interactions

4. **Documentation:**
   - API documentation for strategy interfaces
   - Data dictionary for database tables
   - Deployment runbooks

## Conclusion

V4 provides a solid foundation with proven patterns for signal-based strategies, ML-driven predictions, and robust IB integration. The codebase demonstrates mature patterns for async operations, error recovery, and separation of concerns. Key areas for V5 improvement focus on modernizing the data layer (Delta Lake), improving testability, and reducing code duplication between v4/v5.

The three analysis tasks provide comprehensive documentation of:
- **Task 1:** Strategy hierarchy, factory/router patterns, all 6 concrete strategies
- **Task 2:** Complete ML pipeline from feature engineering to inference
- **Task 3:** Execution layer, IB integration, order management, position monitoring

This documentation serves as the foundation for V6 architecture and implementation planning.
