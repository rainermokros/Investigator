# Architecture

**Analysis Date:** 2026-01-19

## Pattern Overview

**Overall:** Event-Driven Trading System with Lakehouse Storage

**Key Characteristics:**
- Async/await for concurrent operations
- Delta Lake for ACID-compliant data storage
- Modular component design
- Rule-based decision engine
- Fault-tolerant IB connection management

## Layers

**Orchestration Layer:**
- Purpose: Main bot lifecycle and scheduling
- Contains: CaretakerBot main loop, cron job wrappers
- Location: `v5/caretaker/caretaker_bot.py`, `v5/scripts/`
- Depends on: All lower layers
- Used by: Cron scheduler, manual execution

**Business Logic Layer:**
- Purpose: Trading decisions and position management
- Contains: DecisionEngine, ExecutionEngine, RollingLogic
- Location: `v5/caretaker/decision_engine.py`, `v5/caretaker/execution_engine.py`, `v5/caretaker/rolling_logic.py`
- Depends on: Data layer for position state, IB layer for execution
- Used by: Orchestration layer

**Data Access Layer:**
- Purpose: Persistent storage abstraction
- Contains: StrategyRepository, RLExperienceLogger
- Location: `v5/data/strategy_repository.py`, `v5/data/rl_logger.py`
- Depends on: Delta Lake storage
- Used by: All layers requiring persistence

**Infrastructure Layer:**
- Purpose: External service integration
- Contains: IBConnectionManager, circuit breakers, retry logic
- Location: `v5/utils/ib_connection.py`, `v5/utils/circuit_breaker.py`, `v5/utils/retry.py`
- Depends on: IB Gateway, filesystem
- Used by: Business logic and orchestration layers

## Data Flow

**Caretaker Bot Monitoring Loop:**

1. Schedule trigger (cron) → `v5/scripts/run_at_et.py`
2. Initialize CaretakerBot → `v5/caretaker/caretaker_bot.py:start()`
3. Connect to IB Gateway → `v5/utils/ib_connection.py:connect()`
4. Wait for market open (NYSE calendar)
5. Start monitoring loop (every 5 min):
   - Fetch open positions from Delta Lake
   - Fetch live Greeks from IB API
   - Evaluate decision rules (priority order)
   - Execute orders if triggered
   - Log snapshots and decisions to Delta Lake
6. Market close → final cycle and disconnect
7. Exit

**State Management:**
- Persistent state in Delta Lake (no in-memory state beyond bot session)
- Each cycle is independent (stateless design)
- Delta Lake provides ACID guarantees for concurrent writes

## Key Abstractions

**PositionSnapshot:**
- Purpose: Aggregate position state with live Greeks
- Examples: `v5/caretaker/models.py:PositionSnapshot`
- Pattern: Dataclass with computed properties

**Decision:**
- Purpose: Rule-based action determination
- Examples: `v5/caretaker/models.py:Decision`
- Pattern: Enum action + reason + urgency

**StrategyRepository:**
- Purpose: Delta Lake operations abstraction
- Examples: `v5/data/strategy_repository.py`
- Pattern: Repository pattern with Delta Lake backend

**IBConnectionManager:**
- Purpose: Fault-tolerant IB connection
- Examples: `v5/utils/ib_connection.py:IBConnectionManager`
- Pattern: Singleton with auto-reconnect and circuit breaker

## Entry Points

**Cron Entry Point:**
- Location: `v5/scripts/run_at_et.py`
- Triggers: Cron scheduler at specified ET time
- Responsibilities: DST-aware time handling, execute target script

**Main Bot Entry:**
- Location: `v5/scripts/run_caretaker.py`
- Triggers: Called by run_at_et.py or manual execution
- Responsibilities: Initialize and run CaretakerBot

**Data Collection Scripts:**
- Location: `v5/scripts/fetch_daily_option_snapshots.py`
- Triggers: Scheduled cron jobs
- Responsibilities: Fetch and store daily options data

## Error Handling

**Strategy:** Throw exceptions, catch with retry logic, log to file

**Patterns:**
- IB operations: Retry with exponential backoff (`v5/utils/retry.py`)
- Connection failures: Circuit breaker pattern (`v5/utils/circuit_breaker.py`)
- Data validation: ValueError for invalid inputs
- Logging: All errors logged before re-raising

## Cross-Cutting Concerns

**Logging:**
- Python logging module to files in `v5/logs/`
- Structured logging with timestamps and log levels

**Validation:**
- Input validation in decision engine rules
- Configuration validation in config modules
- Market data validation in data fetcher

**Concurrency:**
- asyncio for concurrent IB operations
- Delta Lake WAL mode for concurrent writes
- Locking for connection state changes

---

*Architecture analysis: 2026-01-19*
*Update when major patterns change*
