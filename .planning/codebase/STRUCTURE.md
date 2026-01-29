# Codebase Structure

**Analysis Date:** 2026-01-29

## Directory Layout

```
bot/
├── v2/                    # Legacy version (deprecated)
├── v3/                    # Intermediate version (deprecated)
├── v4/                    # Current production version
│   ├── config/            # Configuration management
│   ├── caretaker/         # Caretaker monitoring (moved to v5)
│   ├── data/              # Data access layer
│   ├── dashboard/         # Streamlit UI
│   ├── execution/         # Trading execution services
│   ├── ml/                # Machine learning pipeline
│   ├── pipelines/         # Data pipelines (moved to v5)
│   ├── schedulers/        # Task scheduling
│   ├── scripts/           # Operational scripts (50+ files)
│   ├── sql/               # Database schemas
│   ├── strategies/        # Trading strategies
│   ├── tests/             # Unit tests
│   ├── utils/             # Common utilities
│   └── [misc files]       # Various root-level scripts
├── v5/                    # Caretaker monitoring system
│   ├── caretaker/         # Monitoring services
│   ├── config/            # Caretaker configuration
│   ├── data/              # Data logging (copied from v4)
│   ├── execution/         # Execution (copied from v4)
│   ├── pipelines/         # ML pipelines
│   ├── scripts/           # Caretaker entry points
│   ├── sql/               # Caretaker schemas
│   ├── strategies/        # Strategy building (copied from v4)
│   ├── tests/             # Tests
│   └── utils/             # Utilities
├── market_regime/         # 6-class market regime classification (greenfield)
│   ├── .planning/         # Project planning and phase documentation
│   ├── data/              # Data storage (raw, features, metadata)
│   │   ├── raw/           # Historical daily bars (Parquet)
│   │   └── features/      # Feature matrices with versions
│   ├── scripts/           # Operational scripts (backfill, compute, validate)
│   ├── src/               # Source code
│   │   ├── config/        # Configuration management
│   │   ├── features/      # Feature engineering (rolling, normalization, exogenous)
│   │   ├── ingestion/     # IBKR data collection (connection, fetcher, validator)
│   │   └── utils/         # Pandas helpers and validation utilities
│   ├── tests/             # Unit tests
│   └── requirements.txt   # Python dependencies
├── .planning/             # Project planning and docs
├── [80+ root scripts]     # Legacy scripts (chaotic)
└── [config files]        # Various configs
```

## Directory Purposes

**v4/** - Production Trading System
- Purpose: Complete options trading system with strategy execution
- Contains: All trading logic, ML, scheduling, monitoring
- Key files: `daily_rule_based_entry.py`, `V4_PIPELINE_MASTER.py`, `dashboard/app.py`
- Subdirectories: 12 major directories, 50+ scripts

**v5/** - Caretaker Monitoring System
- Purpose: Real-time position monitoring and decision engine
- Contains: Caretaker bot, decision engine, ML pipelines
- Key files: `run_caretaker.py`, `caretaker_bot.py`, `decision_engine.py`
- Subdirectories: Caretaker components, pipelines, scripts
- Note: Copies some v4 files (technical debt - should use shared module)

**v2/** - Legacy Version
- Purpose: Historical version, deprecated
- Contains: Simple paper trading system
- Status: Do not use, superseded by v3

**v3/** - Intermediate Version
- Purpose: Historical version, deprecated
- Contains: Basic ML integration
- Status: Do not use, superseded by v4

**dashboard/** (v4) - Web UI
- Purpose: Streamlit-based monitoring dashboard
- Contains: Multi-page app (Overview, Planned Orders, Open Strategies)
- Key files: `app.py`, `pages/*.py`, `components/*.py`
- Usage: `streamlit run v4/dashboard/app.py`

**scripts/** (v4, v5) - Operational Scripts
- Purpose: Automation, data collection, trading execution
- Contains: 50+ scripts for various tasks
- Key files: `daily_rule_based_entry.py`, `fetch_daily_option_snapshots.py`, `V4_PIPELINE_MASTER.py`
- Organization: Flat structure with descriptive names

**market_regime/** - Market Regime Classification System
- Purpose: 6-class market regime prediction for v6 strategies
- Contains: Data ingestion, feature engineering, ML training pipeline
- Key files: `src/ingestion/ib_connection.py`, `src/features/rolling_stats.py`, `scripts/compute_features.py`
- Status: Greenfield project (Phase 1: IBKR ingestion complete, Phase 2-6: pending)
- Integration: Will provide regime signals to v6 trading strategies
- Architecture: Layered design with clear separation (ingestion → features → storage)

## Key File Locations

**Entry Points:**
- `v4/dashboard/app.py` - Streamlit dashboard entry
- `v5/scripts/run_caretaker.py` - Caretaker monitoring entry
- `v4/scripts/daily_rule_based_entry.py` - Daily trading entry (cron: 10:00 AM)
- `v5/scripts/fetch_daily_option_snapshots.py` - Data collection (cron: 9:35 AM)
- `v4/scripts/V4_PIPELINE_MASTER.py` - ML pipeline orchestrator

**Configuration:**
- `v4/config/constants.py` - Application constants (ports, paths, settings)
- `v4/config/loader.py` - Config loading from YAML/env
- `v4/.env.example` - Environment variable template
- `v4/pyproject.toml` - Modern Python packaging

**Core Logic:**
- `v4/strategies/*.py` - Trading strategy implementations
- `v4/execution/*.py` - Order execution and IB communication
- `v4/data/*.py` - Market data, logging, persistence
- `v4/ml/*.py` - Machine learning pipeline

**Testing:**
- `v4/tests/` - Main test suite
- `v4/dashboard/tests/` - Dashboard tests
- `v4/schedulers/test_*.py` - Scheduler tests

**Documentation:**
- `v4/README.md` - V4 system documentation
- `v5/CARETAKER_IMPLEMENTATION_SUMMARY.md` - Caretaker docs
- Various .md files throughout codebase

## Naming Conventions

**Files:**
- snake_case with underscores: `iron_condor_strategy.py`, `daily_rule_based_entry.py`
- Test files: `test_*.py` prefix
- Dashboard pages: `*.py` in pages/ subdirectory

**Directories:**
- Lowercase with underscores: `caretaker/`, `data_layer/`
- Plural for collections: `scripts/`, `tests/`, `utils/`
- Version prefix: `v2/`, `v3/`, `v4/`, `v5/`

**Special Patterns:**
- `__init__.py` - Python package markers
- `*.md` - Documentation files
- `*.sql` - Database schema files
- `requirements*.txt` - Dependency files

## Where to Add New Code

**New Strategy:**
- Primary code: `v4/strategies/{strategy_name}_strategy.py`
- Tests: `v4/tests/test_{strategy_name}_strategy.py`
- Config: Add to `v4/config/constants.py` if needed

**New Script:**
- Implementation: `v4/scripts/{descriptive_name}.py`
- Tests: `v4/scripts/test_{descriptive_name}.py` (if complex)
- Documentation: Add docstring with usage examples

**New Caretaker Feature:**
- Implementation: `v5/caretaker/{feature_name}.py`
- Tests: `v5/tests/test_{feature_name}.py`
- Config: Update `v5/config/caretaker_config.py`

**New Dashboard Page:**
- Implementation: `v4/dashboard/pages/{page_name}.py`
- Components: `v4/dashboard/components/{component_name}.py`
- Tests: `v4/dashboard/tests/test_{page_name}.py`

**Utilities:**
- Shared helpers: `v4/utils/{utility_name}.py`
- v5-specific: `v5/utils/{utility_name}.py` (avoid duplication)

## Special Directories

**v5/** - Caretaker System
- Purpose: Real-time monitoring and decision engine
- Source: Evolved from v4 monitoring components
- Committed: Yes (active development)
- Note: Contains copies of v4 files (technical debt)

**.planning/** - Project Documentation
- Purpose: Project planning, architecture docs
- Source: Manually created
- Committed: Yes
- Contains: This codebase map

**[80+ root scripts]** - Legacy Code
- Purpose: Historical scripts from v1/v2/v3 development
- Source: Various development phases
- Committed: Yes
- Status: Should be archived to remove clutter

---

*Structure analysis: 2026-01-19*
*Update when directory structure changes*
