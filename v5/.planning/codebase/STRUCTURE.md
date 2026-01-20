# Codebase Structure

**Analysis Date:** 2026-01-19

## Directory Layout

```
v5/
├── caretaker/              # Core trading bot logic
│   ├── caretaker_bot.py    # Main bot orchestrator
│   ├── decision_engine.py  # Rule-based decision making
│   ├── execution_engine.py # Order execution
│   ├── ib_data_fetcher.py  # Live data collection
│   ├── models.py           # Data models
│   ├── rolling_logic.py    # Position rolling
│   └── __init__.py
├── data/                   # Data layer and repositories
│   ├── strategy_repository.py  # Delta Lake operations
│   ├── rl_logger.py        # RL data collection
│   ├── lake/               # Delta Lake tables
│   └── __init__.py
├── scripts/                # Executable scripts
│   ├── run_caretaker.py    # Main entry point
│   ├── run_at_et.py        # DST-aware wrapper
│   ├── daily_option_snapshot_job.py
│   ├── fetch_daily_option_snapshots.py
│   ├── test_caretaker.py   # Unit tests
│   └── __init__.py
├── utils/                  # Infrastructure utilities
│   ├── ib_connection.py    # IB connection management
│   ├── db.py               # Database utilities
│   ├── delta_writer.py     # Delta Lake writes
│   ├── delta_optimizer.py  # Performance optimization
│   ├── circuit_breaker.py  # Fault tolerance
│   ├── retry.py            # Retry mechanisms
│   ├── query_cache.py      # Query optimization
│   └── trading_calendar.py # Market timing
├── config/                 # Configuration
│   ├── caretaker_config.py # Bot configuration
│   ├── constants.py        # Global constants
│   └── __init__.py
├── pipelines/              # Data processing pipelines
│   ├── migrate_sqlite_to_deltalake.py
│   ├── migrate_trading_data.py
│   ├── phase2_feature_engineering.py
│   ├── phase3_ml_predictions.py
│   └── __init__.py
├── execution/              # Execution environment (empty)
├── logs/                   # Log files
├── storage/                # Additional storage (empty)
├── sql/                    # SQL scripts
├── crontab.txt             # Crontab configuration
├── .env.example            # Environment template
└── .planning/              # Planning documents
```

## Directory Purposes

**caretaker/**
- Purpose: Core trading bot logic and decision-making
- Contains: Main bot class, decision engine, execution engine
- Key files: `caretaker_bot.py` (730 lines), `decision_engine.py` (564 lines)
- Subdirectories: None (flat structure)

**data/**
- Purpose: Data access layer and Delta Lake storage
- Contains: Repository classes, Delta Lake tables
- Key files: `strategy_repository.py` (568 lines), `rl_logger.py` (651 lines)
- Subdirectories: `lake/` (Delta Lake tables)

**scripts/**
- Purpose: Executable entry points and cron jobs
- Contains: Main scripts, tests, data collection
- Key files: `run_caretaker.py`, `run_at_et.py`, `test_caretaker.py`
- Subdirectories: None

**utils/**
- Purpose: Shared infrastructure and utilities
- Contains: IB connection, database, retry logic, circuit breakers
- Key files: `ib_connection.py` (430 lines), `delta_writer.py`, `circuit_breaker.py`
- Subdirectories: None

**config/**
- Purpose: Configuration and constants
- Contains: Caretaker rules, global constants
- Key files: `caretaker_config.py`, `constants.py`
- Subdirectories: None

**pipelines/**
- Purpose: Data processing and ML pipelines
- Contains: Migration scripts, feature engineering, ML predictions
- Key files: `migrate_sqlite_to_deltalake.py`, `phase2_feature_engineering.py`
- Subdirectories: None

## Key File Locations

**Entry Points:**
- `v5/scripts/run_caretaker.py` - Main bot execution
- `v5/scripts/run_at_et.py` - DST-aware cron wrapper
- `v5/scripts/fetch_daily_option_snapshots.py` - Data collection

**Configuration:**
- `v5/config/constants.py` - Global constants
- `v5/config/caretaker_config.py` - Trading rules and thresholds
- `v5/.env.example` - Environment variables template

**Core Logic:**
- `v5/caretaker/caretaker_bot.py` - Main orchestrator
- `v5/caretaker/decision_engine.py` - Decision rules
- `v5/caretaker/execution_engine.py` - Order execution
- `v5/data/strategy_repository.py` - Data access

**Testing:**
- `v5/scripts/test_caretaker.py` - Unit tests (418 lines)
- `v5/tests/` - Additional test files (if present)

## Naming Conventions

**Files:**
- snake_case.py for all Python modules
- run_*.py for executable scripts
- test_*.py for test files

**Directories:**
- lowercase for all directories
- Plural names for collections (scripts, utils, pipelines)

**Classes:**
- PascalCase for all classes (CaretakerBot, DecisionEngine)

**Functions:**
- snake_case for all functions (get_open_positions, log_snapshot)

**Constants:**
- UPPER_SNAKE_CASE for constants (IB_HOST, TARGET_SYMBOLS)

## Where to Add New Code

**New Feature:**
- Primary code: `v5/caretaker/` for trading logic
- Tests: `v5/scripts/test_*.py` or `v5/tests/`
- Config if needed: `v5/config/caretaker_config.py`

**New Script:**
- Implementation: `v5/scripts/script_name.py`
- Tests: `v5/scripts/test_script_name.py`

**New Utility:**
- Implementation: `v5/utils/utility_name.py`
- Tests: `v5/tests/test_utility_name.py`

**New Pipeline:**
- Implementation: `v5/pipelines/pipeline_name.py`
- Tests: `v5/tests/test_pipeline_name.py`

## Special Directories

**v5/data/lake/**
- Purpose: Delta Lake storage (persistent data)
- Source: Generated by bot operations
- Committed: No (gitignored)

**v5/logs/**
- Purpose: Log files
- Source: Generated at runtime
- Committed: No (gitignored)

**v5/execution/**
- Purpose: Execution environment (placeholder)
- Source: Empty
- Committed: Yes (placeholder)

---

*Structure analysis: 2026-01-19*
*Update when directory structure changes*
