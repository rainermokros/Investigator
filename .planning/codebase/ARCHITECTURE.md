# Architecture

**Analysis Date:** 2026-01-29

## Pattern Overview

**Overall:** Clean Architecture Layered Monolith

**Key Characteristics:**
- Multi-version evolution (v2 → v3 → v4 → v5)
- Clear separation of concerns across layers
- Dependency injection pattern throughout
- Signal-based strategy pattern (strategies return signals, not execute trades)
- Repository pattern for data access
- Observer pattern for connection events

## Layers

**Strategies Layer:**
- Purpose: Generate trading signals from market data and ML predictions
- Contains: IronCondor, CallSpread, PutSpread strategies
- Location: `v4/strategies/*.py`
- Depends on: Base strategy abstractions, configuration
- Used by: Strategy executor, rule-based entry scripts

**Execution Layer:**
- Purpose: Handle order placement, position monitoring, IB communication
- Contains: IB connection, order manager, position monitor, transactional executor
- Location: `v4/execution/*.py`
- Depends on: IB API, data layer for persistence
- Used by: All trading scripts, caretaker

**Data Layer:**
- Purpose: Market data retrieval, persistence, logging
- Contains: Market data handler, strategy logger, RL logger, repositories
- Location: `v4/data/*.py`, `v4/ml/`
- Depends on: Database (SQLite), IB API, yfinance (fallback)
- Used by: All layers for data access

**Scheduling Layer:**
- Purpose: Automate recurring tasks (data collection, monitoring)
- Contains: Morning scheduler, intraday scheduler
- Location: `v4/schedulers/*.py`
- Depends on: Scripts it orchestrates
- Used by: Cron jobs

**Dashboard Layer:**
- Purpose: Monitoring UI for positions, predictions, system health
- Contains: Streamlit pages, components, charts
- Location: `v4/dashboard/*.py`
- Depends on: Data layer, execution layer for status
- Used by: Users via web browser

**Utils Layer:**
- Purpose: Cross-cutting utilities and helpers
- Contains: Logging, error handling, calculations, formatters, validators
- Location: `v4/utils/*.py`
- Depends on: Python standard library, external packages
- Used by: All layers

**Market Regime Layer (market_regime/):**
- Purpose: 6-class market regime classification for v6 strategies
- Contains: Data ingestion, feature engineering, normalization, regime prediction
- Location: `market_regime/src/`
- Depends on: IBKR (ib_async), pandas, numpy, pyarrow
- Used by: v6 strategies for regime-aware positioning
- Status: Greenfield project - data pipeline implemented, ML training pending

## Data Flow

**Daily Trading Pipeline:**

1. **9:35 AM ET** - `v5/scripts/fetch_daily_option_snapshots.py` collects option chains
   - Fetches SPY, QQQ, IWM option data from IB
   - Stores in `option_snapshots` table
   - Health check validates data sufficiency

2. **10:00 AM ET** - `v5/scripts/daily_rule_based_entry.py` executes strategies
   - Builds all 3 strategies (IC, CS, PS)
   - Selects best by net credit
   - Executes in paper trading via IB
   - Logs to database and RL experience logger

3. **10:05 AM ET** - `v5/scripts/run_caretaker.py` starts monitoring
   - Runs during market hours (until 4:00 PM ET)
   - Monitors positions, Greeks, P&L
   - Makes roll/close decisions based on rules

4. **2:35 PM ET** - `v5/scripts/daily_option_snapshot_job.py` updates data
   - Refreshes option data for open positions
   - Updates Greeks for monitoring

**State Management:**
- Database-backed: All state persisted to SQLite
- No in-memory state between script runs
- Each cron job is independent execution

## Key Abstractions

**Strategy:**
- Purpose: Generate trading signals (not execute)
- Examples: `v4/strategies/iron_condor_strategy.py`, `v4/strategies/call_spread_strategy.py`
- Pattern: AbstractStrategy base class, concrete implementations
- Method: `analyze(market_data, ml_probability) -> TradeSignal`

**TradeExecutor:**
- Purpose: Execute trades atomically via IB
- Examples: `v4/execution/strategy_executor.py`, `v4/execution/transactional_executor.py`
- Pattern: Executor with retry logic and error handling
- Method: `execute_strategy(signal) -> ExecutionResult`

**Repository:**
- Purpose: Abstract data access behind clean interface
- Examples: Database operations in `v4/data/strategy_logger.py`
- Pattern: Direct SQLite access with connection pooling
- Method: Query with retry logic for concurrent access

**Dashboard:**
- Purpose: Visualize system state and trading activity
- Examples: `v4/dashboard/pages/overview.py`, `v4/dashboard/pages/planned_orders.py`
- Pattern: Streamlit multipage app with component separation
- Pages: Overview (health), Planned Orders (upcoming), Open Strategies (active)

## Entry Points

**Primary Dashboard:**
- Location: `v4/dashboard/app.py`
- Triggers: `streamlit run v4/dashboard/app.py`
- Responsibilities: Multi-page UI for monitoring

**Daily Trading Scripts (Cron):**
- Location: `v5/scripts/fetch_daily_option_snapshots.py`, `daily_rule_based_entry.py`, `run_caretaker.py`
- Triggers: Cron jobs at 9:35 AM, 10:00 AM, 10:05 AM
- Responsibilities: Automated trading pipeline

**Manual Scripts:**
- Location: `v4/scripts/*.py` (50+ scripts)
- Triggers: Manual execution for testing, data collection, ML training
- Responsibilities: Various operational tasks

**V5 Caretaker:**
- Location: `v5/scripts/run_caretaker.py`
- Triggers: Cron at 7:00 AM ET, runs until 4:00 PM
- Responsibilities: Intraday monitoring and decision engine

## Error Handling

**Strategy:** Exception bubbling with retry logic at boundaries

**Patterns:**
- Database operations: `execute_with_retry()` in `v4/utils/db.py`
- IB operations: Connection retry in `v4/execution/ib_connection.py`
- Order placement: `retry_ib_operation()` wrapper functions
- Logging: Comprehensive error logging before re-raising

## Cross-Cutting Concerns

**Logging:**
- Custom logger in `v4/utils/logging_setup.py`
- Structured logging with timestamps and levels
- File and console handlers
- Centralized log configuration

**Validation:**
- Order validation in `v4/execution/order_validator.py`
- Market data validation in data layer
- Configuration validation in loader

**Authentication:**
- IB authentication via account ID
- Paper trading vs live trading by port number
- No additional auth layer (IB handles it)

**Rate Limiting:**
- IB API rate limiting in connection layer
- Configurable requests per second
- Burst capacity handling

---

*Architecture analysis: 2026-01-19*
*Update when major patterns change*
