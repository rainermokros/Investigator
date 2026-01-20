# Technology Stack

**Analysis Date:** 2026-01-19

## Languages

**Primary:**
- Python 3.10+ - All application code

**Secondary:**
- SQL - Delta Lake queries and migrations
- Bash - Shell scripts for cron job wrappers

## Runtime

**Environment:**
- Python 3.10+ (asyncio support required)
- Linux environment (NYSE market timing dependencies)

**Package Manager:**
- pip (Python package manager)
- No lockfile detected (consider using poetry or requirements.txt)

## Frameworks

**Core:**
- asyncio - Async/await for concurrent operations
- ib_async - Interactive Brokers API client library

**Data Processing:**
- delta-lake (deltalake) - Lakehouse storage
- polars - High-performance dataframes
- pyarrow - Arrow memory format for Delta Lake

**Testing:**
- pytest (implied from test files)
- Custom test runner in `v5/scripts/test_caretaker.py`

**Build/Dev:**
- Not applicable (pure Python, no build step)

## Key Dependencies

**Critical:**
- ib_async - IB Gateway connection and trading operations
- deltalake - Delta Lake storage operations
- polars - Data manipulation and feature engineering
- pyarrow - Arrow format support

**Infrastructure:**
- asyncio - Built-in async framework
- zoneinfo - Timezone handling (Python 3.9+)
- pathlib - Path operations
- logging - Built-in logging

**Data/ML:**
- scikit-learn - ML models (in V4 integration)
- pandas/polars - Data processing
- numpy - Numerical computing

## Configuration

**Environment:**
- .env files for IB credentials and data directories
- .env.example present for template
- Config modules in `v5/config/`

**Build:**
- No build configuration (pure Python)
- Configuration via Python modules:
  - `v5/config/constants.py` - Global constants
  - `v5/config/caretaker_config.py` - Trading rules and thresholds

## Platform Requirements

**Development:**
- Linux (NYSE trading calendar dependencies)
- Python 3.10+
- IB Gateway running locally or accessible
- Delta Lake compatible filesystem

**Production:**
- Linux server with stable internet connection
- IB Gateway for trade execution
- Cron or similar scheduler for periodic jobs
- Sufficient disk space for Delta Lake storage

---

*Stack analysis: 2026-01-19*
*Update after major dependency changes*
