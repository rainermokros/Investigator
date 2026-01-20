# V3 Tasty Strategy - System Architecture

**Version:** 3.0
**Last Updated:** 2026-01-10
**Purpose:** Complete system architecture overview

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [System Components](#system-components)
3. [Data Flow](#data-flow)
4. [Technology Stack](#technology-stack)
5. [Deployment Architecture](#deployment-architecture)
6. [Security Architecture](#security-architecture)
7. [Scalability Considerations](#scalability-considerations)

---

## Architecture Overview

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         V3 Trading System                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐  │
│  │ Data Layer   │───▶│ Model Layer  │───▶│ Trading Layer│  │
│  │              │    │              │    │              │  │
│  │ • V2 DB      │    │ • XGBoost    │    │ • IB API      │  │
│  │ • Features   │    │ • Ensemble   │    │ • Paper Trade │  │
│  │ • Market Data│    │ • Prediction │    │ • Risk Mgmt   │  │
│  └──────────────┘    └──────────────┘    └──────────────┘  │
│                                                                   │
│  ┌──────────────────────────────────────────────────────────────┐ │
│  │                  Monitoring & Risk Layer                   │ │
│  │  • Health Checks  • Greeks Monitor  • Assignment Risk     │ │
│  └──────────────────────────────────────────────────────────────┘ │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

### Component Interaction Diagram

```
Daily Schedule (ET):

7:00 AM                    7:30 AM                9:30 AM
┌─────────────┐           ┌──────────────┐        ┌─────────────┐
│ Data Update │───────────▶│ Prediction  │────────▶│ Execution   │
│ Pipeline    │           │ Engine       │        │ Engine      │
└─────────────┘           └──────────────┘        └─────────────┘
       │                          │                         │
       ▼                          ▼                         ▼
┌─────────────┐           ┌──────────────┐        ┌─────────────┐
│ V2 Database │           │ V3 Database  │        │ IB Gateway  │
│ (Market Data│           │ (Predictions/│        │ (Orders)    │
│  + Features)│           │  Trades)     │        │             │
└─────────────┘           └──────────────┘        └─────────────┘

3:00 PM                    4:00 PM
┌─────────────┐           ┌──────────────┐
│ Monitoring  │───────────▶│ Daily Summary│
│ Engine      │           │ Generator    │
└─────────────┘           └──────────────┘
```

---

## System Components

### 1. Data Layer

**Components:**
- V2 Database (`db/sentiment_data.db`)
- Features Storage (`pca_features_all_targets.parquet`)
- Market Data Fetcher (`v2/tws_data_fetcher.py`)
- Pipeline Integration (`v2_pipeline_integration.py`)

**Responsibilities:**
- Fetch market data from IB
- Store price data
- Generate/update features
- Maintain historical data

**Data Flow:**
```
IB TWS API → Market Data → SQLite → Feature Engineering → Parquet Files
```

**Tables:**
- `market_data`: Historical price data for 70+ ETFs
- Features: 100 selected features per asset

### 2. Model Layer

**Components:**
- XGBoost Models (`v3/models/spy_regime_model.pkl`, etc.)
- Prediction Engine (`v3/predictor.py`)
- Model Health Monitor (`v3/model_health_monitor.py`)
- Feature Correlation Analyzer (`v3/feature_correlation_analyzer.py`)

**Responsibilities:**
- Load trained models
- Generate predictions for SPY, QQQ, IWM
- Calculate prediction probabilities
- Classify into zones (STRONG_UP, WEAK_UP, SIDEWAYS, etc.)
- Monitor model degradation

**Model Details:**

| Asset | Model | Accuracy | Features |
|-------|-------|----------|----------|
| SPY   | XGBoost | 96.37%   | 100      |
| QQQ   | XGBoost | 95.04%   | 100      |
| IWM   | XGBoost | 84.65%   | 100      |

**Prediction Flow:**
```
Features → Model → Probability → Zone → Trading Action
```

### 3. Trading Layer

**Components:**
- IB Connection Manager (`v3/ib_connection_manager.py`)
- Trade Executor (`v3/execute_trades.py`)
- Paper Trader (`v3/paper_trader.py`)
- Limit Order Walker (`v3/limit_order_walker.py`)
- Combo Executor (`v3/combo_executor.py`)

**Responsibilities:**
- Connect to IB Gateway
- Execute trades (paper trading)
- Manage positions
- Handle order errors/retries
- Monitor fills

**Trade Types:**
- SELL_PUT (Bullish put credit spread)
- SELL_CALL (Bearish call credit spread)
- IRON_CONDOR (Sideways iron condor)

### 4. Risk Management Layer

**Components:**
- Portfolio Greeks Monitor (`v3/portfolio_greeks.py`)
- Correlation Manager (`v3/correlation_manager.py`)
- Assignment Risk Monitor (`v3/assignment_risk_monitor.py`)
- Dynamic Position Sizer (`v3/dynamic_position_sizing.py`)
- Trailing Stop Manager (`v3/trailing_stop_manager.py`)

**Responsibilities:**
- Monitor portfolio-level Greeks
- Check correlation risk
- Detect early assignment risk
- Adjust position sizes
- Trail stop losses

**Risk Limits:**

| Metric | Limit | Action |
|--------|-------|--------|
| Portfolio Delta | ±50 | No new trades |
| Portfolio Vega | ±500 | No new trades |
| Position Delta | ±30 | No new trades |
| Max Positions | 3 | No new trades |
| Correlated Positions | 2 | Adjust size |

### 5. Monitoring Layer

**Components:**
- Health Monitor (`v3/system_health.py`)
- Error Handler (`v3/ib_error_handler.py`)
- Position Monitor (`v3/monitor_positions.py`)
- Greeks Verifier (`v3/greeks_verifier.py`)
- Dashboard (`v3/dashboard.py`)

**Responsibilities:**
- Track system health
- Log errors and warnings
- Display real-time metrics
- Send alerts on critical issues
- Maintain uptime

**Health Checks:**
- Database accessible
- Models loaded
- IB connected
- Disk space OK
- Cron jobs running

### 6. Validation Layer

**Components:**
- Paper Trading Validator (`v3/paper_trading_validator.py`)
- Backtester (`v3/backtester.py`)
- Probability Threshold Backtester (`v3/probability_threshold_backtester.py`)
- Walk-Forward Validator (`v3/walk_forward_validator.py`)

**Responsibilities:**
- Validate performance against criteria
- Backtest strategies
- Optimize thresholds
- Test model stability

---

## Data Flow

### Daily Data Flow

```
1. DATA UPDATE (7:00 AM ET)

   IB TWS → tws_data_fetcher → market_data table
   market_data → pipeline.py → features → parquet files

2. PREDICTION (7:30 AM ET)

   parquet files → predictor.py → XGBoost models
   models → probability → zone → model_predictions table

3. TRADE EXECUTION (9:30 AM ET)

   predictions → executor.py → IB Gateway
   IB Gateway → fill confirmation → trades table
   trades table → positions table

4. MONITORING (3:00 PM ET)

   positions table → monitor.py → check Greeks, P&L, DTE
   monitor.py → update positions table
   monitor.py → close positions if TP/SL hit

5. DAILY SUMMARY (4:00 PM ET)

   trades table → summary.py → daily_summaries table
   summary.py → report generation → email/log
```

### Database Schema Relationships

```
model_predictions
    │
    ├─▶ trades (execution)
    │       │
    │       ├─▶ positions (monitoring)
    │       │       │
    │       │       ├─▶ portfolio_greeks_history
    │       │       │
    │       │       ├─▶ assignment_risk_log
    │       │       │
    │       │       └─▶ correlation_decisions_log
    │       │
    │       └─▶ daily_summaries
    │
    └─▶ model_predictions_log
            │
            └─▶ model_retraining_log
```

---

## Technology Stack

### Core Technologies

| Component | Technology | Version |
|-----------|------------|---------|
| **Language** | Python | 3.9+ |
| **Database** | SQLite | 3.x |
| **ML Framework** | XGBoost | 2.0+ |
| **IB API** | ib-async | 1.0+ |
| **Data Processing** | pandas, numpy | Latest |
| **Scientific** | scipy | 1.10+ |
| **Dashboard** | Streamlit | 1.28+ |
| **Scheduling** | cron/systemd | - |
| **Configuration** | YAML | - |

### Python Packages

**Core:**
- `pandas`: Data manipulation
- `numpy`: Numerical computing
- `scipy`: Scientific computing
- `xgboost`: Gradient boosting

**Database:**
- `sqlite3`: Embedded database
- `sqlalchemy`: ORM (optional)

**IB API:**
- `ib-async`: Async IB API client

**Utilities:**
- `pyyaml`: Configuration parsing
- `python-dotenv`: Environment variables
- `requests`: HTTP requests

**Dashboard:**
- `streamlit`: Web dashboard
- `plotly`: Interactive charts
- `matplotlib`: Static plots

---

## Deployment Architecture

### Production Environment

```
┌─────────────────────────────────────────────────────────┐
│                      Server                             │
│  ┌─────────────────────────────────────────────────────┐│
│  │           Application Layer                         ││
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐      ││
│  │  │Scheduler │  │Dashboard │  │Monitor   │      ││
│  │  └──────────┘  └──────────┘  └──────────┘      ││
│  └─────────────────────────────────────────────────────┘│
│                        ↕                                 │
│  ┌─────────────────────────────────────────────────────┐│
│  │              Data Layer                             ││
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐      ││
│  │  │ V3 DB    │  │ Models   │  │ V2 DB    │      ││
│  │  └──────────┘  └──────────┘  └──────────┘      ││
│  └─────────────────────────────────────────────────────┘│
│                        ↕                                 │
│  ┌─────────────────────────────────────────────────────┐│
│  │            External Services                        ││
│  │  ┌──────────┐  ┌──────────┐                     ││
│  │  │IB Gateway│  │Cron Jobs │                     ││
│  │  └──────────┘  └──────────┘                     ││
│  └─────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────┘
```

### Network Ports

| Service | Port | Protocol | Direction |
|---------|------|----------|-----------|
| IB Gateway (Paper) | 4002 | TCP | Outbound |
| IB Gateway (Live) | 7497 | TCP | Outbound |
| Streamlit Dashboard | 8501 | HTTP | Local |

### File System Structure

```
/home/bigballs/project/bot/
├── v2/                              # Data layer
│   ├── db/
│   │   └── sentiment_data.db      # Market data + features
│   ├── tws_data_fetcher.py
│   ├── pipeline.py
│   └── train_v3_models.py
│
├── v3/                              # Trading layer
│   ├── database/
│   │   ├── trading.db              # V3 trading database
│   │   └── schema.sql
│   ├── models/
│   │   ├── spy_regime_model.pkl
│   │   ├── qqq_regime_model.pkl
│   │   └── iwm_regime_model.pkl
│   ├── logs/
│   │   ├── v3.log
│   │   └── *.log
│   ├── backups/
│   ├── config/
│   │   └── config.yaml
│   ├── scheduler.py                 # Main orchestrator
│   ├── generate_predictions.py
│   ├── execute_trades.py
│   ├── monitor_positions.py
│   └── [20+ other modules]
│
└── v3/examples/                     # Usage examples
    ├── auto_reconnect_example.py
    └── ...
```

---

## Security Architecture

### Access Control

**Application Level:**
- No external API endpoints
- All access local (localhost)
- File permissions: 600 for sensitive files

**Database Level:**
- SQLite file permissions: 700
- No remote database access
- Encrypted backups (optional)

**IB Gateway:**
- Paper trading port (4002)
- No live trading port exposed
- Read-only API where possible

### Data Protection

**Sensitive Data:**
- Account IDs: Environment variables only
- API Keys: Not used (IB uses account authentication)
- Trade Secrets: Local files only

**Logging Security:**
- No sensitive data in logs
- Sanitized error messages
- Log rotation enabled

**Backup Security:**
- Daily automated backups
- Off-site backup storage recommended
- Encrypted backup option

### Security Best Practices

1. **Never commit secrets:**
   ```bash
   # .gitignore
   .env
   v3/config/secret.yaml
   ```

2. **Use environment variables:**
   ```bash
   export IB_PAPER_PORT=4002
   export V3_ENV=production
   ```

3. **File permissions:**
   ```bash
   chmod 700 v3/database/
   chmod 600 v3/database/*.db
   chmod 600 .env
   ```

4. **Audit trail:**
   - All trades logged
   - All configuration changes logged
   - All errors logged

---

## Scalability Considerations

### Current Capacity

**Assets:** 3 (SPY, QQQ, IWM)
**Max Positions:** 3 concurrent
**Trade Frequency:** 1 per day maximum
**Data Points:** ~70 ETFs × 126 days = ~8,820 daily

### Scaling Limits

**Current Architecture Limits:**

| Component | Current Limit | Bottleneck |
|-----------|---------------|-----------|
| **Assets** | 3 | Model retraining time |
| **Positions** | 3 | Risk management limits |
| **Trades/Day** | 1 | Strategy design |
| **Data Storage** | 10+ years | Disk space |
| **Compute** | 1 server | N/A |

### How to Scale

**Add More Assets:**

1. Train models for new assets
2. Add to scheduler loop
3. Update correlation manager
4. Adjust max_positions

**Increase Trade Frequency:**

1. Modify strategy for intra-day
2. Add real-time data feeds
3. Update monitoring (continuous)
4. Adjust risk limits

**Multi-Server Deployment:**

1. Separate model server
2. Load balancer for IB connections
3. Distributed database (PostgreSQL)
4. Message queue for orders

### Performance Optimization

**Database:**
- Indexes on frequently queried columns
- VACUUM and ANALYZE regularly
- Consider WAL mode

**Models:**
- Optimize feature count
- Use model sharding (per asset)
- Cache model predictions

**Network:**
- Use IB's market data snapshots
- Batch API requests
- Connection pooling

---

## Integration Points

### External Systems

**Interactive Brokers:**
- **Protocol:** IB API
- **Authentication:** Account ID + Password
- **Data:** Market data, order placement
- **Frequency:** Real-time during trading hours

**V2 Data Pipeline:**
- **Protocol:** File-based (SQLite, Parquet)
- **Data:** Features, market data
- **Frequency:** Daily updates

### Internal Integration

**Scheduler ↔ Components:**
```
Scheduler orchestrates:
├── Data Update Pipeline (V2)
├── Prediction Engine (V3)
├── Trade Execution (V3 + IB)
├── Position Monitoring (V3)
└── Daily Summary (V3)
```

**Component ↔ Database:**
```
All components read/write to:
├── v3/database/trading.db (trades, positions, logs)
└── db/sentiment_data.db (market data, features)
```

---

## Monitoring & Observability

### Metrics Collected

**System Metrics:**
- CPU usage
- Memory usage
- Disk space
- Network latency

**Trading Metrics:**
- Total P&L
- Win rate
- Sharpe ratio
- Max drawdown
- Average trade duration

**Component Metrics:**
- Model prediction confidence
- IB connection uptime
- Database query latency
- Error rates by component

### Alerting

**Critical Alerts (Immediate Action):**
- System down (IB disconnected > 5 min)
- Database inaccessible
- Model health CRITICAL
- Portfolio Greeks exceed limits

**Warning Alerts (Review Within 1 Hour):**
- Model health WARNING
- High correlation risk
- Assignment risk elevated
- Fill rate dropping

**Informational (Daily Review):**
- Daily summary available
- Performance metrics updated
- System health OK

---

## Disaster Recovery

### Backup Strategy

**Daily Backups:**
- Database: Automatic daily backups
- Logs: Rotate weekly, keep 30 days
- Models: Version controlled

**Recovery Procedures:**

**Database Loss:**
1. Stop all processes
2. Restore from latest backup
3. Verify integrity
4. Restart processes

**Model Loss:**
1. Retrain from saved features
2. Use fallback regime rules
3. Monitor performance
4. Deploy new models when ready

**Complete System Loss:**
1. Restore from off-site backup
2. Reinstall dependencies
3. Reconfigure all components
4. Verify with paper trading

### Business Continuity

**If System Down During Market Hours:**

1. **Immediate:** Manually check positions via IB TWS
2. **Short-term:** Monitor positions manually, close if needed
3. **Long-term:** Restore system, review missed trades

**If Data Pipeline Down:**

1. Use cached features (up to 1 week old)
2. Fall back to regime rules (Z-score + Slope)
3. Resume when pipeline fixed

---

## Component Dependencies

### Dependency Graph

```
scheduler.py
    ├─▶ v2_pipeline_integration.py
    │   └─▶ db/sentiment_data.db
    ├─▶ predictor.py
    │   ├─▶ v3/models/*.pkl
    │   └─▶ pca_features_all_targets.parquet
    ├─▶ execute_trades.py
    │   ├─▶ ib_connection_manager.py
    │   │   └─▶ IB Gateway (port 4002)
    │   ├─▶ dynamic_position_sizing.py
    │   └─▶ correlation_manager.py
    ├─▶ monitor_positions.py
    │   ├─▶ portfolio_greeks.py
    │   ├─▶ assignment_risk_monitor.py
    │   └─▶ trailing_stop_manager.py
    └─▶ generate_daily_summary.py
        └─▶ v3/database/trading.db
```

### Critical Path

**Trading Path:**
```
Features → Model → Prediction → Executor → IB → Fill → Position → Monitor
```

**If Any Component Fails:**

| Component | Failure Mode | Fallback |
|-----------|-------------|----------|
| **Data Pipeline** | No features | Use cached features (up to 1 week) |
| **Models** | Cannot load | Use regime rules (Z-score + Slope) |
| **IB Connection** | Cannot connect | Auto-reconnect or manual intervention |
| **Database** | Cannot write | Log to file, restore when available |

---

## Testing Architecture

### Test Layers

```
┌─────────────────────────────────────────────────┐
│              Unit Tests                         │
│  • Test individual functions                     │
│  • Mock IB connections                           │
│  • Test model predictions                        │
└─────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────┐
│            Integration Tests                     │
│  • Test component interactions                  │
│  • Test database operations                     │
│  • Test scheduler workflow                      │
└─────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────┐
│              System Tests                        │
│  • End-to-end testing                           │
│  • Paper trading simulation                     │
│  • Performance testing                          │
└─────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────┐
│              Backtests                          │
│  • Historical validation                        │
│  • Walk-forward validation                      │
│  • Stress testing                               │
└─────────────────────────────────────────────────┘
```

---

## Future Enhancements

### Potential Improvements

**Short-term (3-6 months):**
1. Add more assets (beyond SPY, QQQ, IWM)
2. Implement options spread strategies
3. Add more Greeks-based adjustments
4. Enhance monitoring dashboard

**Medium-term (6-12 months):**
1. Live trading deployment
2. Multi-server architecture
3. Real-time streaming data
4. Machine learning pipeline

**Long-term (12+ months):**
1. Multi-strategy portfolio
2. Automated parameter optimization
3. Cloud deployment
4. Mobile app for monitoring

---

## Conclusion

The V3 Tasty Strategy system is designed with:

✅ **Modularity** - Components are loosely coupled
✅ **Reliability** - Redundancy and error handling
✅ **Scalability** - Can scale to more assets/servers
✅ **Maintainability** - Well-documented codebase
✅ **Security** - Access controls and encryption
✅ **Observability** - Comprehensive monitoring

The architecture supports the current paper trading phase and can evolve to support live trading and beyond.

---

**Document Status:** Complete
**Last Review:** 2026-01-10
**Next Review:** After paper trading validation phase
