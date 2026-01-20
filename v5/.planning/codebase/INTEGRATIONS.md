# External Integrations

**Analysis Date:** 2026-01-19

## APIs & External Services

**Trading Execution:**
- Interactive Brokers (IB) Gateway - Order placement and market data
  - SDK/Client: ib_async library
  - Auth: IB_HOST, IB_PORT, client_id (local connection)
  - Endpoints used: Order placement, market data streaming, position queries

**Market Data:**
- IB Gateway - Real-time options data and Greeks
  - Integration method: ib_async library with streaming
  - Rate limits: IB pacing rules (managed by retry logic)

## Data Storage

**Databases:**
- Delta Lake - Primary lakehouse storage (file-based)
  - Connection: Local filesystem path (V5_LAKE_DIR)
  - Client: deltalake Python library
  - Migrations: `v5/pipelines/migrate_sqlite_to_deltalake.py`

**File Storage:**
- Local filesystem - All data stored in v5/data/
  - Directories: lake/, execution/, logs/
  - No cloud storage integration

**Caching:**
- None detected (all queries read from Delta Lake)

## Authentication & Identity

**Auth Provider:**
- None (local system only)
  - Implementation: Direct IB Gateway connection (no cloud auth)
  - Token storage: Not applicable
  - Session management: IB connection state managed in-memory

**OAuth Integrations:**
- None

## Monitoring & Observability

**Error Tracking:**
- None (local logging only)

**Analytics:**
- None (self-contained trading system)

**Logs:**
- Python logging module - File-based logs
  - Location: v5/logs/
  - Retention: Manual cleanup required
  - Format: Structured text with timestamps

## CI/CD & Deployment

**Hosting:**
- Self-hosted Linux server
  - Deployment: Manual execution or cron jobs
  - Environment vars: .env file configuration

**CI Pipeline:**
- None (local development)

## Environment Configuration

**Development:**
- Required env vars: IB_HOST, IB_PORT, IB_CLIENT_ID_MIN, IB_CLIENT_ID_MAX
- Secrets location: .env (gitignored), .env.example provided
- Mock/stub services: None (tests avoid IB connection)

**Staging:**
- Not applicable (single environment)

**Production:**
- Secrets management: .env file on server
- Failover/redundancy: None (single server)

## Webhooks & Callbacks

**Incoming:**
- None (system initiates all actions)

**Outgoing:**
- None (no external notifications)

## External Dependencies

**V4 Integration (Legacy):**
- V4 codebase referenced in some modules
  - Purpose: ML model predictions, feature lists
  - Location: `../v4/` relative path
  - Migration: In progress (V5 native implementation planned)

**Trading Calendar:**
- NYSE trading days - Market timing
  - Implementation: `v5/utils/trading_calendar.py`
  - Data: Pandas market calendar library

---

*Integration audit: 2026-01-19*
*Update when adding/removing external services*
