# V3 Tasty Strategy Paper Trading System

## Overview

V3 is a **fully automated paper trading system** implementing the **Tasty Strategy** - selling premium options from ~45 DTE to 21 DTE with daily monitoring, data updates, and model predictions.

### Key Features

✅ **Daily Automation** - Data updates, predictions, and monitoring Mon-Fri
✅ **Tasty Strategy** - Enter at 45±5 DTE, exit at 21 DTE
✅ **Asset-Specific Models** - Separate XGBoost models for SPY, QQQ, IWM
✅ **Cross-Asset Prediction** - Prevents data leakage (models use other assets' features)
✅ **Database Logging** - SQLite for reliable data storage
✅ **Production-Ready** - Health checks, error handling, testing

### Quick Links

📖 **[MONDAY_GUIDE.md](MONDAY_GUIDE.md)** - Complete Monday morning walkthrough
📋 **[QUICK_REFERENCE.txt](QUICK_REFERENCE.txt)** - Fast lookup for zones, commands, queries

---

## CRITICAL: V2-V3 Integration

### What V3 Reuses from V2 (SHARED)

**V2 Database** (`db/sentiment_data.db`):
- `market_data` table - Historical market data from IB/TWS
- `targets` table - Target labels
- `trading` table - Trading configurations

**V2 Pipeline** (`pipeline.py`):
1. `tws_data_fetcher.py` - Fetches data from Interactive Brokers TWS
2. `fgh.py` - Generates features from V2 database
3. `create_pca_features_all_targets.py` - Creates PCA features

**V2 Feature Files**:
- `features_with_wheel_targets.parquet` - Main feature file
- `final_features_all_targets.parquet` - Final features
- `pca_features_all_targets.parquet` - PCA features

**V2 Model**:
- `v2/wheel_binary_classifier_v2.pkl` - Trained XGBoost model

### What V3 Has Separate (NEW)

**V3 Database** (`v3/database/trading.db`):
- `trades` table - Paper trade records
- `positions` table - Open positions
- `daily_summaries` table - Daily trading logs
- `model_predictions` table - Model prediction history
- `system_health` table - Health check logs

### Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                         V2 (Data Layer)                          │
│  ┌─────────────────┐    ┌─────────────────┐                    │
│  │ IB/TWS API      │───▶│ market_data     │                    │
│  │ (tws_data_fetch)│    │ targets         │                    │
│  └─────────────────┘    │ trading         │                    │
│                         └─────────────────┘                    │
│                                 │                               │
│                                 ▼                               │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │ V2 Pipeline (pipeline.py)                               │   │
│  │  1. tws_data_fetcher.py (fetch from IB)                │   │
│  │  2. fgh.py (generate features)                          │   │
│  │  3. create_pca_features_all_targets.py (PCA)            │   │
│  └─────────────────────────────────────────────────────────┘   │
│                                 │                               │
│                                 ▼                               │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │ Feature Files                                            │   │
│  │  - features_with_wheel_targets.parquet                  │   │
│  │  - final_features_all_targets.parquet                   │   │
│  │  - pca_features_all_targets.parquet                     │   │
│  └─────────────────────────────────────────────────────────┘   │
│                                 │                               │
│                                 ▼                               │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │ V2 Model                                                 │   │
│  │  - v2/wheel_binary_classifier_v2.pkl                    │   │
│  └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                            │
                            │ (Shared)
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                         V3 (Trading Layer)                       │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │ V3 Components                                            │   │
│  │  - model_engine.py (uses V2 model)                      │   │
│  │  - dte_selector.py (Tasty Strategy)                     │   │
│  │  - paper_trader.py (trade execution)                    │   │
│  │  - position_monitor.py (monitoring)                     │   │
│  │  - scheduler.py (automation)                            │   │
│  └─────────────────────────────────────────────────────────┘   │
│                                 │                               │
│                                 ▼                               │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │ V3 Database (v3/database/trading.db)                    │   │
│  │  - trades (paper trade records)                         │   │
│  │  - positions (open positions)                           │   │
│  │  - daily_summaries (daily logs)                         │   │
│  │  - model_predictions (prediction history)               │   │
│  │  - system_health (health checks)                        │   │
│  └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

---

## Directory Structure

```
project/
├── V2 Data Layer (Shared)
│   ├── db/
│   │   └── sentiment_data.db          # V2 database (market data)
│   ├── tws_data_fetcher.py            # TWS data fetcher
│   ├── pipeline.py                    # V2 pipeline orchestrator
│   ├── fgh.py                         # Feature generator
│   ├── create_pca_features_*.py       # PCA generator
│   ├── features_with_wheel_targets.parquet  # Feature file
│   ├── v2/
│   │   ├── wheel_binary_classifier_v2.pkl  # Model
│   │   └── top_50_binary_features.txt      # Feature list
│   └── v2/ (other V2 files)
│
├── V3 Trading Layer (New)
│   ├── v3/
│   │   ├── config/
│   │   │   ├── config.yaml            # V3 configuration
│   │   │   └── strike_config.json     # Strike rules (from V2)
│   │   ├── database/
│   │   │   ├── schema.sql             # V3 database schema
│   │   │   └── trading.db             # V3 database (trades)
│   │   ├── src/
│   │   │   ├── v2_pipeline_integration.py  # V2 integration
│   │   │   ├── model_engine.py        # Ensemble (uses V2 model)
│   │   │   ├── dte_selector.py        # DTE selection
│   │   │   ├── paper_trader.py        # Trade execution
│   │   │   ├── position_monitor.py    # Position monitoring
│   │   │   └── scheduler.py           # Automation
│   │   ├── logs/
│   │   └── scripts/
│   │       ├── setup_v3.sh
│   │       └── view_positions.py
│   └── README.md
```

---

## Tasty Strategy Overview

**Entry**: Sell options at 45 DTE (±5 day flexibility: 40-50 DTE range)
**Management**: Monitor positions daily Mon-Fri
**Exit**: Close positions at 21 DTE or earlier on TP/SL signals
**Goal**: Capture theta decay while minimizing gamma risk near expiration

### Trading Rules

- **STRONG_UP** (prob ≥ 0.7): SELL_PUT
- **SIDEWAYS** (prob 0.4-0.6): IRON_CONDOR (72% win rate - best zone!)
- **STRONG_DOWN** (prob ≤ 0.3): SELL_CALL
- **WEAK zones** (prob 0.3-0.4 or 0.6-0.7): NO_TRADE (skip)

### Exit Conditions

1. **Take Profit**: Close at 85% profit (buy back at 15% of premium)
2. **Stop Loss**: Close at 1.8x credit loss
3. **Delta Stop**: Close if |delta| ≥ 0.25
4. **DTE Exit**: Close at 21 DTE (Tasty Strategy rule)
5. **Expiry**: Close at 1 DTE (safety close)

---

## Daily Workflow (Mon-Fri)

### 7:00 AM ET - Data Update (V2 Pipeline)
```bash
# Uses V2 pipeline to fetch data and generate features
python3 pipeline.py --update-db
```

**What happens**:
1. `tws_data_fetcher.py` fetches latest market data from IB/TWS
2. Stores data in `db/sentiment_data.db` (V2 database)
3. `fgh.py` generates features from V2 database
4. Creates `features_with_wheel_targets.parquet`

### 7:30 AM ET - Model Prediction (V3)
```bash
python3 v3/src/scheduler.py --prediction
```

**What happens**:
1. Loads V2 model (`v2/wheel_binary_classifier_v2.pkl`)
2. Loads V2 features (`features_with_wheel_targets.parquet`)
3. Makes prediction using V2's zone logic
4. Saves prediction to V3 database

### 9:30 AM ET - Execute Trades (V3)
```bash
python3 v3/src/scheduler.py --execute-trades
```

**What happens**:
1. Loads today's prediction from V3 database
2. Skips if low confidence zone
3. Finds optimal DTE (40-50 range, target 45)
4. Calculates strike and premium (V2 logic)
5. Validates and executes paper trade
6. Logs to V3 database

### 3:00 PM ET - Monitor Positions (V3)
```bash
python3 v3/src/scheduler.py --monitor
```

**What happens**:
1. Loads open positions from V3 database
2. Fetches current option prices (V2 price_fetcher)
3. Checks exit signals (TP/SL/DTE)
4. Closes positions if signals
5. Updates V3 database

### 4:00 PM ET - Daily Summary (V3)
```bash
python3 v3/src/scheduler.py --summary
```

**What happens**:
1. Generates daily summary report
2. Logs to V3 database and file
3. Prints summary to console

---

## Installation

### Prerequisites

V3 requires V2 to be set up first:
- V2 database (`db/sentiment_data.db`)
- V2 model (`v2/wheel_binary_classifier_v2.pkl`)
- V2 feature files (`features_with_wheel_targets.parquet`)

### 1. Set Up V3 Environment

```bash
# Copy environment template
cp v3/.env.example v3/.env

# Edit v3/.env with your configuration
nano v3/.env
```

### 2. Create V3 Database

```bash
# Database is created automatically on first run
# Or manually:
cd v3/database
sqlite3 trading.db < schema.sql
```

### 3. Test V2-V3 Integration

```bash
# Test V2 pipeline integration
python3 v3/src/v2_pipeline_integration.py
```

This will check:
- V2 database accessibility
- Data freshness
- V2 model availability
- Feature file loading

### 4. Test V3 Components

```bash
# Test model engine (uses V2 model)
python3 v3/src/model_engine.py

# Test DTE selector
python3 v3/src/dte_selector.py

# Test paper trader
python3 v3/src/paper_trader.py
```

### 5. Install Cron Jobs (Optional)

```bash
# Edit crontab
crontab -e

# Add the following lines:
# Daily 7:00 AM ET - Data Update (V2 pipeline)
0 7 * * 1-5 cd /home/bigballs/project/bot && python3 pipeline.py --update-db >> v3/logs/data_update.log 2>&1

# Daily 7:30 AM ET - Model Prediction (V3)
30 7 * * 1-5 cd /home/bigballs/project/bot && python3 v3/src/scheduler.py --prediction >> v3/logs/prediction.log 2>&1

# Daily 9:30 AM ET - Execute Trades (V3)
30 9 * * 1-5 cd /home/bigballs/project/bot && python3 v3/src/scheduler.py --execute-trades >> v3/logs/trading.log 2>&1

# Daily 3:00 PM ET - Monitor Positions (V3)
0 15 * * 1-5 cd /home/bigballs/project/bot && python3 v3/src/scheduler.py --monitor >> v3/logs/monitoring.log 2>&1

# Daily 4:00 PM ET - Daily Summary (V3)
0 16 * * 1-5 cd /home/bigballs/project/bot && python3 v3/src/scheduler.py --summary >> v3/logs/summary.log 2>&1
```

---

## Configuration

Edit `v3/config/config.yaml` to customize:

```yaml
# V2 Integration (DO NOT CHANGE)
database_v2:
  path: db/sentiment_data.db  # V2 database (shared)

v2_pipeline:
  pipeline_script: pipeline.py  # V2 pipeline (shared)

features:
  features_file: features_with_wheel_targets.parquet  # V2 features (shared)

models:
  primary: v2/wheel_binary_classifier_v2.pkl  # V2 model (shared)

# V3 Trading Configuration (CUSTOMIZE)
trading:
  capital_per_trade: 1000  # $1K per trade
  max_positions: 3  # Max concurrent positions
  dte_target: 45  # Target DTE for entry
  dte_min: 40  # Minimum DTE
  dte_max: 50  # Maximum DTE
  dte_exit: 21  # Exit DTE
  tp_percent: 85  # Take profit at 85%
  sl_multiplier: 1.8  # Stop loss at 1.8x
  sl_delta: 0.25  # Delta stop threshold

# V3 Database (SEPARATE from V2)
database_v3:
  path: v3/database/trading.db  # V3 database (trades only)
```

---

## Database Queries

### V2 Database (Market Data)

```sql
-- View latest market data
SELECT * FROM market_data
ORDER BY date DESC
LIMIT 10;

-- View data by symbol
SELECT * FROM market_data
WHERE symbol = 'SPY'
ORDER BY date DESC
LIMIT 10;
```

### V3 Database (Trades)

```sql
-- View open positions
SELECT * FROM v_open_positions;

-- View closed trades
SELECT * FROM v_closed_trades
ORDER BY exit_date DESC
LIMIT 10;

-- View zone performance
SELECT * FROM v_zone_performance;

-- View daily summaries
SELECT * FROM v_daily_performance
LIMIT 10;
```

---

## Key Differences from V2

| V2 | V3 |
|----|----|
| Manual Monday execution | Fully automated daily trading (Mon-Fri) |
| Multi-DTE testing (5, 15, 30, 45, 60) | Single DTE target: 45±5 days |
| JSON file logging | SQLite database (V3) - separate from V2 |
| Manual monitoring | Automated daily position checks |
| Single model | Ensemble of 3 models (uses V2 model) |
| Paper trading | Still paper trading (Tasty Strategy) |
| V2 database (market data + trades) | V2 database (market data) + V3 database (trades) |

---

## Success Metrics

### Target Performance

- **Win Rate**: >65% (based on V2 SIDEWAYS zone 72%)
- **Sharpe Ratio**: >1.5
- **Max Drawdown**: <20% of capital
- **Monthly Return**: 5-10%

### System Reliability

- **Execution Success**: >95% of trades execute successfully
- **System Uptime**: >99% (no missed monitoring cycles)
- **Data Freshness**: 100% of data updates complete within 5 min

---

## Troubleshooting

### V2 Database Not Found

```bash
# Check V2 database exists
ls -lh db/sentiment_data.db

# If missing, run V2 setup first
python3 pipeline.py --update-db
```

### V2 Model Not Found

```bash
# Check V2 model exists
ls -lh v2/wheel_binary_classifier_v2.pkl

# If missing, train V2 model first
python3 v2/train_xgboost_binary.py
```

### Feature Files Not Found

```bash
# Check feature files exist
ls -lh features_with_wheel_targets.parquet

# If missing, generate features
python3 pipeline.py --skip-fetch
```

### V3 Database Locked

```bash
# Check if database is open
lsof v3/database/trading.db

# Kill the process if needed
kill -9 <PID>
```

---

## Next Steps

1. ✅ Ensure V2 is set up (database, model, features)
2. ✅ Run V2 pipeline integration test
3. ✅ Test V3 components
4. ⏳ Run 2-week paper trading validation
5. ⏳ Install cron jobs (optional)
6. ⏳ Start production paper trading

---

## References

- V2 System: `v2/QUICKSTART.md`, `v2/OPERATIONS_MANUAL.md`
- V3 Spec: `v3/spec.pdf`
- Implementation Plan: `/home/bigballs/.claude/plans/adaptive-wandering-storm.md`

---

## Notes

- This is a **paper trading system** - no real money is used
- All trades are simulated and logged to V3 database
- System is designed for **forward testing** and validation
- V3 reuses V2's data pipeline and model
- V3 has separate database for trades/positions
- Once validated in paper trading for 2-3 months, consider live trading
