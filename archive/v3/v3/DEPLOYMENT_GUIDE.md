# V3 Tasty Strategy - Deployment Guide

**Version:** 3.0
**Last Updated:** 2026-01-10
**Status:** Production Ready

---

## Table of Contents

1. [System Requirements](#system-requirements)
2. [Installation](#installation)
3. [Configuration](#configuration)
4. [Database Setup](#database-setup)
5. [IB Gateway Setup](#ib-gateway-setup)
6. [Environment Variables](#environment-variables)
7. [Cron Jobs Setup](#cron-jobs-setup)
8. [Service Configuration](#service-configuration)
9. [Deployment Checklist](#deployment-checklist)
10. [Verification Steps](#verification-steps)

---

## System Requirements

### Hardware

**Minimum:**
- CPU: 4 cores
- RAM: 8 GB
- Disk: 50 GB SSD
- Network: Stable internet connection

**Recommended:**
- CPU: 8 cores
- RAM: 16 GB
- Disk: 100 GB SSD
- Network: Low-latency connection to IB servers

### Software

**Operating System:**
- Linux (Ubuntu 20.04+ or similar) - Recommended
- macOS 10.15+ - Supported
- Windows 10/11 with WSL2 - Supported

**Python:**
- Python 3.9 or higher
- pip package manager

**Dependencies:**
- Interactive Brokers Gateway/Workstation
- SQLite 3
- cron (Linux/macOS) or Task Scheduler (Windows)

---

## Installation

### 1. Clone Repository

```bash
cd /home/bigballs/project/bot
# Already cloned if you're reading this
```

### 2. Install Python Dependencies

```bash
# Create virtual environment (recommended)
python3 -m venv v3_env
source v3_env/bin/activate

# Install dependencies
pip install -r requirements.txt
```

**Create `requirements.txt`:**

```txt
# Core dependencies
pandas>=2.0.0
numpy>=1.24.0
scipy>=1.10.0
scikit-learn>=1.3.0
xgboost>=2.0.0

# Database
sqlalchemy>=2.0.0

# IB API
ib-async>=1.0.0

# Visualization
plotly>=5.18.0
matplotlib>=3.7.0

# Utilities
python-dotenv>=1.0.0
pyyaml>=6.0
requests>=2.31.0

# Dashboard (optional)
streamlit>=1.28.0

# Testing
pytest>=7.4.0
pytest-asyncio>=0.21.0
```

### 3. Install Models

Models should already be in `v3/models/`:

```bash
ls -lh v3/models/
# spy_regime_model.pkl
# qqq_regime_model.pkl
# iwm_regime_model.pkl
```

If not, train them:

```bash
python3 v2/train_v3_models.py --asset SPY
python3 v2/train_v3_models.py --asset QQQ
python3 v2/train_v3_models.py --asset IWM
```

### 4. Verify Installation

```bash
python3 -c "import v3.scheduler; print('✓ V3 imports working')"
python3 -c "import ib_async; print('✓ ib_async installed')"
```

---

## Configuration

### 1. Main Configuration File

Create `v3/config/config.yaml`:

```yaml
# V3 Tasty Strategy Configuration

# Trading Parameters
trading:
  capital_per_trade: 1000      # $1,000 per trade
  max_positions: 3             # Maximum concurrent positions
  max_daily_trades: 1           # Maximum trades per day

  # DTE (Days to Expiration) targeting
  dte_target: 45               # Target DTE
  dte_min: 40                  # Minimum acceptable DTE
  dte_max: 50                  # Maximum acceptable DTE

  # Strike Selection
  strike_delta_target: 0.30    # Target delta for strikes
  strike_delta_tolerance: 0.05 # Delta tolerance

  # Take Profit & Stop Loss
  tp_percent: 0.85             # Take profit at 85% of premium
  sl_multiplier: 1.8           # Stop loss at 1.8x premium
  sl_delta: 0.25              # Delta stop (close if |delta| ≥ 0.25)
  dte_exit: 21                 # Exit at 21 DTE

# Probability Thresholds (for zones)
probability_thresholds:
  STRONG_UP: 0.70              # ≥ 70% probability
  WEAK_UP: 0.55               # ≥ 55% probability
  SIDEWAYS: [0.45, 0.55]      # 45-55% probability
  WEAK_DOWN: 0.45             # ≤ 45% probability
  STRONG_DOWN: 0.30            # ≤ 30% probability

# Risk Management
risk_management:
  max_portfolio_delta: 50      # Max absolute portfolio delta
  max_portfolio_vega: 500      # Max vega exposure
  min_portfolio_theta: -100    # Min theta (collecting premium)
  max_portfolio_gamma: 100     # Max gamma exposure

  max_correlation_risk: 2      # Max positions in same direction

  # Early assignment
  assignment_probability_threshold: 0.20  # Close if >20% assignment risk
  itm_days_threshold: 3        # Days before ex-div to close ITM

# Database Paths
databases:
  v2_db: ../db/sentiment_data.db
  v3_db: v3/database/trading.db
  features_file: ../pca_features_all_targets.parquet

# Model Paths
models:
  spy_model: v3/models/spy_regime_model.pkl
  qqq_model: v3/models/qqq_regime_model.pkl
  iwm_model: v3/models/iwm_regime_model.pkl

# IB Connection
ib_connection:
  host: 127.0.0.1
  paper_port: 4002            # Paper trading port
  live_port: 7497             # Live trading port (NOT used yet)
  client_id: 1
  max_reconnect_attempts: 5
  reconnect_delay: 10
  health_check_interval: 300   # 5 minutes

# Logging
logging:
  level: INFO                  # DEBUG, INFO, WARNING, ERROR
  file: v3/logs/v3.log
  max_bytes: 10485760          # 10 MB
  backup_count: 5

# Scheduler
scheduler:
  timezone: America/New_York

  # Daily schedule (all times ET)
  data_update_time: "07:00"    # 7:00 AM - Data update
  prediction_time: "07:30"     # 7:30 AM - Model prediction
  execution_time: "09:30"      # 9:30 AM - Execute trades
  monitor_time: "15:00"        # 3:00 PM - Monitor positions
  summary_time: "16:00"        # 4:00 PM - Daily summary

# Advanced Features (optional)
advanced_features:
  trailing_stop_enabled: true
  dynamic_position_sizing: true
  limit_order_walking: false    # Enable in production
  combo_order_execution: true   # Use combo orders for spreads

  # Feature versioning
  track_model_versions: true
  auto_retrain_on_degradation: false

  # Correlation management
  adjust_for_correlation: true

# Paper Trading Validation
paper_trading:
  min_duration_days: 90        # Minimum 3 months
  min_trades: 50               # Minimum 50 trades
  min_win_rate: 0.65           # 65% win rate
  min_sharpe_ratio: 1.5        # 1.5 Sharpe ratio
  max_drawdown_pct: 0.20       # 20% max drawdown
```

### 2. Environment Variables

Create `.env` file:

```bash
# V3 Configuration
V3_ENV=production
V3_CONFIG_PATH=v3/config/config.yaml

# Database Paths
V2_DB_PATH=../db/sentiment_data.db
V3_DB_PATH=v3/database/trading.db

# Model Paths
SPY_MODEL_PATH=v3/models/spy_regime_model.pkl
QQQ_MODEL_PATH=v3/models/qqq_regime_model.pkl
IWM_MODEL_PATH=v3/models/iwm_regime_model.pkl

# IB Connection (Paper Trading)
IB_HOST=127.0.0.1
IB_PAPER_PORT=4002
IB_CLIENT_ID=1

# Logging
LOG_LEVEL=INFO
LOG_FILE=v3/logs/v3.log

# Advanced Features
ENABLE_TRAILING_STOP=true
ENABLE_DYNAMIC_SIZING=true
ENABLE_CORRELATION_ADJUSTMENT=true
```

Load environment variables:

```python
from dotenv import load_dotenv
load_dotenv()
```

---

## Database Setup

### 1. Initialize V3 Database

```bash
cd v3/database

# Create database and schema
sqlite3 trading.db < schema.sql

# Verify tables
sqlite3 trading.db ".tables"
# Should show: trades, positions, daily_summaries, etc.
```

### 2. Create Required Tables

```bash
python3 << 'EOF'
import sqlite3

conn = sqlite3.connect('v3/database/trading.db')
cursor = conn.cursor()

# Additional tables for new features
tables = [
    # Model health monitoring
    """CREATE TABLE IF NOT EXISTS model_predictions_log (...)""",
    """CREATE TABLE IF NOT EXISTS model_retraining_log (...)""",

    # Correlation management
    """CREATE TABLE IF NOT EXISTS correlation_decisions_log (...)""",

    # Error handling
    """CREATE TABLE IF NOT EXISTS error_log (...)""",

    # Portfolio Greeks
    """CREATE TABLE IF NOT EXISTS portfolio_greeks_history (...)""",

    # Assignment risk
    """CREATE TABLE IF NOT EXISTS assignment_risk_log (...)""",

    # Paper trading validation
    """CREATE TABLE IF NOT EXISTS paper_trading_validation_reports (...)""",

    # Feature versioning
    """CREATE TABLE IF NOT EXISTS model_versions (...)""",
    """CREATE TABLE IF NOT EXISTS feature_set_versions (...)""",
    """CREATE TABLE IF NOT EXISTS config_versions (...)""",
    """CREATE TABLE IF NOT EXISTS model_performance_history (...)""",

    # Threshold optimization
    """CREATE TABLE IF NOT EXISTS threshold_optimization_results (...)"""
]

conn.close()
print("✓ All tables created")
EOF
```

### 3. Verify Database

```bash
python3 -c "
import sqlite3
conn = sqlite3.connect('v3/database/trading.db')
cursor = conn.cursor()
cursor.execute(\"SELECT name FROM sqlite_master WHERE type='table'\")
tables = cursor.fetchall()
print('Tables:', [t[0] for t in tables])
conn.close()
"
```

---

## IB Gateway Setup

### 1. Install IB Gateway

**Download:** https://www.interactivebrokers.com/en/trading/softwaregateway.php

**Paper Trading Account:**
1. Log in to IB Account Management
2. Create paper trading account
3. Note down account ID

### 2. Configure IB Gateway

**Settings:**

```
Port: 4002 (Paper Trading)
Read-Only API: No (Need trading permissions)
Order Type: Limit
Market Data: Delayed (free for paper)
```

### 3. Start IB Gateway

```bash
# Linux
/opt/ibgateway/ibgateway &

# macOS
open /Applications/IBGateway.app

# Windows
"C:\Jts\ibgateway\IB Gateway.exe"
```

### 4. Test Connection

```bash
python3 << 'EOF'
import asyncio
from ib_async import IB

async def test_connection():
    ib = IB()
    await ib.connectAsync('127.0.0.1', 4002, clientId=1, timeout=10)
    print(f"✓ Connected to IB")
    print(f"Account: {ib.accounts()[0]}")
    await ib.disconnect()

asyncio.run(test_connection())
EOF
```

---

## Environment Variables

### 1. Load Environment Variables

```bash
# In shell
export V3_ENV=production
export V3_CONFIG_PATH=v3/config/config.yaml

# Or use .env file
python -c "from dotenv import load_dotenv; load_dotenv(); print('✓ Environment loaded')"
```

### 2. Verify Configuration

```bash
python3 << 'EOF'
import os
import yaml

# Load config
with open('v3/config/config.yaml') as f:
    config = yaml.safe_load(f)

# Verify key settings
print("Configuration loaded:")
print(f"  Trading capital: ${config['trading']['capital_per_trade']}")
print(f"  Max positions: {config['trading']['max_positions']}")
print(f"  IB Port: {config['ib_connection']['paper_port']}")

# Check environment
print("\nEnvironment variables:")
print(f"  V3_ENV: {os.getenv('V3_ENV', 'Not set')}")
print(f"  V2_DB_PATH: {os.getenv('V2_DB_PATH', 'Not set')}")
EOF
```

---

## Cron Jobs Setup

### 1. Create Crontab

```bash
crontab -e
```

### 2. Add Scheduled Tasks

```cron
# V3 Tasty Strategy Scheduler
# All times are ET (ensure system timezone is set correctly)

# Data Update Pipeline (7:00 AM ET daily)
0 7 * * 1-5 cd /home/bigballs/project/bot && python3 v2_pipeline_integration.py >> v3/logs/data_update.log 2>&1

# Model Prediction (7:30 AM ET daily)
30 7 * * 1-5 cd /home/bigballs/project/bot && python3 v3/generate_predictions.py >> v3/logs/prediction.log 2>&1

# Trade Execution (9:30 AM ET daily)
30 9 * * 1-5 cd /home/bigballs/project/bot && python3 v3/execute_trades.py >> v3/logs/execution.log 2>&1

# Position Monitoring (3:00 PM ET daily)
0 15 * * 1-5 cd /home/bigballs/project/bot && python3 v3/monitor_positions.py >> v3/logs/monitoring.log 2>&1

# Daily Summary (4:00 PM ET daily)
0 16 * * 1-5 cd /home/bigballs/project/bot && python3 v3/generate_daily_summary.py >> v3/logs/summary.log 2>&1

# Model Health Check (daily at 5:00 PM)
0 17 * * 1-5 cd /home/bigballs/project/bot && python3 v3/model_health_monitor.py --check >> v3/logs/health.log 2>&1

# Database Backup (daily at 6:00 PM)
0 18 * * * cd /home/bigballs/project/bot && python3 v3/backup_database.py >> v3/logs/backup.log 2>&1

# Weekly Feature Update (Saturday 2:00 AM)
0 2 * * 6 cd /home/bigballs/project/bot && python3 pipeline.py --skip-fetch >> v3/logs/features.log 2>&1
```

### 3. Verify Cron Jobs

```bash
crontab -l | grep v3
```

---

## Service Configuration (Optional)

### Systemd Service (Linux)

Create `/etc/systemd/system/v3-trading.service`:

```ini
[Unit]
Description=V3 Trading Bot
After=network.target

[Service]
Type=simple
User=bigballs
WorkingDirectory=/home/bigballs/project/bot
Environment="PATH=/home/bigballs/project/bot/v3_env/bin"
ExecStart=/home/bigballs/project/bot/v3_env/bin/python v3/scheduler.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable v3-trading
sudo systemctl start v3-trading
sudo systemctl status v3-trading
```

---

## Deployment Checklist

### Pre-Deployment

- [ ] Python 3.9+ installed
- [ ] Virtual environment created
- [ ] All dependencies installed
- [ ] Models trained and available
- [ ] IB Gateway installed and configured
- [ ] Paper trading account created
- [ ] Configuration file created
- [ ] Environment variables set

### Database Setup

- [ ] V3 database created
- [ ] Schema applied
- [ ] All tables created
- [ ] Indexes created
- [ ] Views created
- [ ] Test data inserted

### IB Connection

- [ ] IB Gateway installed
- [ ] Paper trading account configured
- [ ] Port 4002 enabled
- [ ] Connection tested successfully
- [ ] Account number noted

### Scheduled Tasks

- [ ] Cron jobs configured
- [ ] Data update pipeline scheduled
- [ ] Model prediction scheduled
- [ ] Trade execution scheduled
- [ ] Position monitoring scheduled
- [ ] Daily summary scheduled
- [ ] Health checks scheduled

### Monitoring

- [ ] Dashboard accessible
- [ ] Log files created
- [ ] Error alerts configured
- [ ] Health checks running
- [ ] System metrics monitored

### Testing

- [ ] IB connection test passed
- [ ] Database read/write test passed
- [ ] Model prediction test passed
- [ ] Trade execution test passed
- [ ] Full end-to-end test passed

---

## Verification Steps

### 1. Test IB Connection

```bash
python3 v3/test_ib_connection.py
```

Expected output:
```
✓ Connected to IB at 127.0.0.1:4002
✓ Account: DU1234567 (Paper Trading)
✓ Market data available
```

### 2. Test Database

```bash
python3 v3/test_database.py
```

Expected output:
```
✓ V3 database accessible
✓ All tables present
✓ Can read/write data
```

### 3. Test Model Loading

```bash
python3 v3/test_models.py
```

Expected output:
```
✓ SPY model loaded (96.37% accuracy)
✓ QQQ model loaded (95.04% accuracy)
✓ IWM model loaded (84.65% accuracy)
```

### 4. Test Scheduler

```bash
python3 v3/scheduler.py --dry-run
```

Expected output:
```
✓ Scheduler initialized
✓ Configuration loaded
✓ All components ready
```

### 5. Full System Test

```bash
python3 v3/run_full_test.py
```

This should:
- Connect to IB
- Load models
- Generate predictions
- Simulate trade execution
- Monitor positions
- Generate summary

---

## Troubleshooting

### Issue: IB Connection Failed

**Symptoms:**
```
✗ Connection failed: [Errno 111] Connection refused
```

**Solutions:**
1. Check IB Gateway is running:
   ```bash
   ps aux | grep ibgateway
   ```

2. Verify port 4002 is configured in IB Gateway

3. Test with telnet:
   ```bash
   telnet 127.0.0.1 4002
   ```

4. Check firewall settings

### Issue: Model Not Found

**Symptoms:**
```
FileNotFoundError: v3/models/spy_regime_model.pkl
```

**Solutions:**
1. Train missing model:
   ```bash
   python3 v2/train_v3_models.py --asset SPY
   ```

2. Check model paths in config.yaml

3. Verify files exist:
   ```bash
   ls -lh v3/models/
   ```

### Issue: Database Locked

**Symptoms:**
```
sqlite3.OperationalError: database is locked
```

**Solutions:**
1. Check for other processes using database:
   ```bash
   lsof v3/database/trading.db
   ```

2. Close other connections

3. Enable WAL mode:
   ```sql
   PRAGMA journal_mode=WAL;
   ```

### Issue: Cron Jobs Not Running

**Symptoms:**
Cron jobs don't execute

**Solutions:**
1. Check cron logs:
   ```bash
   grep CRON /var/log/syslog
   ```

2. Verify cron syntax:
   ```bash
   crontab -l | grep v3
   ```

3. Test cron job manually:
   ```bash
   /bin/bash -l -c "cd /home/bigballs/project/bot && python3 v3/scheduler.py"
   ```

4. Check file permissions:
   ```bash
   chmod +x v3/*.py
   ```

### Issue: Out of Memory

**Symptoms:**
```
MemoryError: Unable to allocate array
```

**Solutions:**
1. Reduce batch sizes in processing

2. Process data in chunks

3. Add swap space:
   ```bash
   sudo fallocate -l 4G /swapfile
   sudo chmod 600 /swapfile
   sudo mkswap /swapfile
   sudo swapon /swapfile
   ```

---

## Post-Deployment

### 1. Monitor First Week

Check logs daily:
```bash
tail -f v3/logs/v3.log
```

### 2. Validate Trades

After first week:
```bash
python3 v3/paper_trading_validator.py --check
```

### 3. Review Performance

After 30 days:
```bash
python3 v3/backtester.py --mode ml --start-date 2024-12-01 --end-date 2024-12-31
```

### 4. Optimize Thresholds

After 90 days:
```bash
python3 v3/probability_threshold_backtester.py --optimize SPY sharpe_ratio
```

---

## Security Considerations

### 1. API Keys

- Never commit API keys to git
- Use environment variables
- Rotate keys periodically

### 2. Database Backups

```bash
# Daily backup
0 18 * * * cp v3/database/trading.db v3/backups/trading_$(date +\%Y\%m\%d).db

# Keep last 30 days
find v3/backups -name "trading_*.db" -mtime +30 -delete
```

### 3. Access Control

```bash
# Restrict file permissions
chmod 700 v3/database/*.db
chmod 600 v3/config/*.yaml
chmod 600 .env
```

### 4. Log Rotation

```bash
# Create /etc/logrotate.d/v3-trading
v3/logs/*.log {
    daily
    rotate 30
    compress
    delaycompress
    missingok
    notifempty
    create 644 bigballs bigballs
}
```

---

## Next Steps

After deployment:

1. **Monitor system** for 1 week
2. **Review logs** daily
3. **Validate trades** weekly
4. **Optimize settings** monthly
5. **Plan for production** after paper trading validation passes

---

**Status:** Ready for deployment
