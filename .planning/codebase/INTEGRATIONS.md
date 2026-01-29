# External Integrations

**Analysis Date:** 2026-01-29

## APIs & External Services

**Trading Execution:**
- Interactive Brokers TWS Gateway - Primary trading execution
  - SDK/Client: ib_async >= 1.0.0
  - Auth: Account ID + port connection
  - Endpoints used: Order placement, market data, position queries, account updates
  - Ports: 4002 (paper trading), 7497 (live trading)

**Market Data (Fallback):**
- Yahoo Finance - Backup market data source
  - Integration method: yfinance Python package
  - Auth: None (public API)
  - Rate limits: Yahoo's undocumented limits
  - Used when: IB connection unavailable or for historical data

**External APIs:**
- None detected - No other external API integrations

**market_regime Data Collection:**
- Interactive Brokers - Historical daily bars for SPY, QQQ, IWM, VIX, GLD
  - SDK/Client: ib_async >= 1.0.0 (same as v4/v5)
  - Connection: `market_regime/src/ingestion/ib_connection.py` with exponential backoff retry
  - Features: Pacing compliance for IBKR rate limits (60 requests/10min, 15s identical request rule)
  - Data types: STK (SPY, QQQ, IWM, GLD), IND (VIX)
  - Storage: Parquet files in `market_regime/data/raw/`
  - No other external data sources (yfinance not used in market_regime)

## Data Storage

**Databases (Mixed Architecture - Migration In Progress):**

**Delta Lake (V5 - Primary for Market/ML Data):**
- Location: `v5/data/lake/`
- Client: deltalake Python library with Polars for data manipulation
- Tables (already migrated):
  - `option_snapshots` (574 rows) - Historical options data
  - `market_data_daily` (1.6M rows) - Daily OHLCV bars
  - `predictions` (61 rows) - ML predictions
  - `features_technical` - Technical indicators
  - `features_normalized` - Normalized features
- Partitioning: By date (`snapshot_date`, `date`, `prediction_date`)
- Z-ordering: By symbol for data skipping
- Status: Market/ML data fully migrated; trading data pending
- See: `.planning/codebase/DELTA_LAKE_MIGRATION_PLAN.md`

**SQLite (V4 - Still Used for Trading Data):**
- Location: `db/sentiment_data.db`
- Connection: sqlite3 directly (no SQLAlchemy)
- Tables (still in SQLite):
  - `strategy_executions` (0 rows) - Parent table for strategies
  - `option_legs` (0 rows) - Child table for individual legs
  - `option_snapshots` (195 rows) - Also in Delta Lake (legacy)
  - `market_data_daily` (537K rows) - Also in Delta Lake (legacy)
  - `daily_predictions` (60 rows) - Also in Delta Lake (legacy)
- Usage: V5 Caretaker still reads V4's SQLite for position monitoring
- Status: Deprecation pending completion of Delta Lake migration
- See: `.planning/codebase/DELTA_LAKE_MIGRATION_PLAN.md`

**File Storage:**
- Local filesystem - Model persistence and data exports
  - Model storage: joblib serialization
  - Export location: Various directories under v4/

**Caching:**
- In-memory cache - Market data cache in `v4/data/market_data.py`
  - Connection: Python dict with TTL
  - No external caching layer (Redis, Memcached)

## Authentication & Identity

**Auth Provider:**
- Interactive Brokers - Trading account authentication
  - Implementation: Account ID + connection to IB Gateway
  - Token storage: Not applicable (session-based)
  - Session management: IB-managed TCP connection

**OAuth Integrations:**
- None detected - No OAuth integrations

## Monitoring & Observability

**Error Tracking:**
- File-based logging - Local log files only
  - Location: v5/logs/ directory
  - No third-party error tracking (Sentry, etc.)

**Analytics:**
- None - No product analytics or usage tracking

**Logs:**
- Local file logging only (`v5/logs/*.log`)
  - Rotation: Not configured
  - Retention: Manual
  - No centralized log management

## CI/CD & Deployment

**Hosting:**
- Local server execution - No cloud hosting
  - Deployment: Manual script execution
  - Environment variables: .env files
  - No containerization (Docker)

**CI Pipeline:**
- None detected - No GitHub Actions, GitLab CI, etc.

## Environment Configuration

**Development:**
- Required env vars: IB account ID, database paths
- Secrets location: .env files (not in repository)
- Mock/stub services: IB paper trading account, SQLite test databases

**Staging:**
- Not applicable - No staging environment

**Production:**
- Secrets management: Local .env files
- Failover/redundancy: None (single server)
- Backup: Manual database file copies

## Webhooks & Callbacks

**Incoming:**
- None - No webhook endpoints

**Outgoing:**
- None - No outbound webhooks or notifications

## Additional Integrations

**ML/Data:**
- scikit-learn - Local model training and inference
- xgboost - Gradient boosting models
- hdbscan - Clustering algorithms
- optbinning - Feature engineering

**Visualization:**
- Streamlit - Local web dashboard
- Plotly - Interactive charts
- matplotlib, seaborn - Static plots

---

*Integration audit: 2026-01-19*
*Update when adding/removing external services*
