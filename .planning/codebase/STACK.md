# Technology Stack

**Analysis Date:** 2026-01-29

## Languages

**Primary:**
- Python 3.9-3.11 - All application code (v4, v5, scripts)
- Python 3.11-3.12 - market_regime specific (supports 3.11+)

**Secondary:**
- SQL - Database schema definitions
- Shell Scripting - Cron setup and automation scripts

## Runtime

**Environment:**
- Python 3.9 minimum, supports up to 3.11
- conda environment: `/home/bigballs/miniconda3/envs/ib`
- No containerization (Docker not detected)

**Package Manager:**
- pip - Primary package manager
- pyproject.toml - Modern Python packaging (`v4/pyproject.toml`)
- requirements.txt - Dependency lists (root, v4, v4-dev)

## Frameworks

**Core:**
- ib_async - Interactive Brokers API integration
- asyncio - Async/await throughout codebase
- Custom trading framework - Clean architecture pattern

**Testing:**
- pytest - Test framework (`v4/pyproject.toml`)
- pytest-asyncio - Async test support
- unittest.mock - Mocking external dependencies

**Build/Dev:**
- Black - Code formatter (100 char line length)
- isort - Import organizer
- mypy - Static type checker (strict mode)

**Dashboard:**
- Streamlit >= 1.28.0 - Web UI (`v4/dashboard/app.py`)
- Plotly >= 5.18.0 - Interactive charts
- matplotlib, seaborn - Visualization

## Key Dependencies

**Critical:**
- ib_async >= 1.0.0 - IB connection and market data (`v4/execution/ib_connection.py`)
- SQLAlchemy >= 2.0.0 - Database ORM
- scikit-learn >= 1.3.0 - ML models
- xgboost >= 2.0.0 - Gradient boosting
- aiohttp >= 3.9.0 - Async HTTP client

**Infrastructure:**
- SQLite - Embedded database (via SQLAlchemy)
- ib_async - Trading API client
- yfinance >= 0.2.0 - Fallback market data

**ML/Data:**
- optbinning - WoE encoding for features
- hdbscan - Clustering algorithms
- pandas, numpy - Data manipulation
- joblib - Model persistence
- pyarrow - Parquet file format support (market_regime)
- pytz - Timezone handling (market_regime)

## Configuration

**Environment:**
- .env files - Environment variables (v4/.env.example present)
- Constants classes - `v4/config/constants.py`
- Config loader - `v4/config/loader.py`
- Key configs: IB ports, account IDs, database paths

**Build:**
- pyproject.toml - Modern Python packaging
- setup.cfg - Not used (pyproject.toml instead)
- Black config - 100 char line length in pyproject.toml

## Platform Requirements

**Development:**
- Linux (server environment)
- Python 3.9-3.11
- Interactive Brokers TWS Gateway or IB Gateway
- conda or pip for dependencies

**Production:**
- Local server execution (no cloud deployment)
- Cron-based scheduling
- SQLite database files
- IB Gateway connection (port 4002 for paper trading)

---

*Stack analysis: 2026-01-19*
*Update after major dependency changes*
