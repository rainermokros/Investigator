# V5 Caretaker Bot - Deployment Guide

Complete guide for deploying V5 Caretaker Bot to production.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Installation](#installation)
3. [Configuration](#configuration)
4. [Database Setup](#database-setup)
5. [IB Gateway Setup](#ib-gateway-setup)
6. [Cron Scheduling](#cron-scheduling)
7. [Testing](#testing)
8. [Monitoring](#monitoring)
9. [Troubleshooting](#troubleshooting)

---

## Prerequisites

### System Requirements

- **Operating System:** Linux (Ubuntu 20.04+ recommended)
- **Python:** 3.11+
- **Memory:** 4GB+ RAM minimum
- **Disk:** 10GB+ free space
- **Network:** Stable internet connection

### Software Requirements

- IB Gateway (TWS Gateway recommended for headless operation)
- Delta Lake dependencies
- Polars for data processing
- ib_async for IB connection

---

## Installation

### Step 1: Install Python 3.11

```bash
# Check Python version
python --version

# If not 3.11, install via pyenv or conda
# Using conda:
conda create -n v5 python=3.11
conda activate v5
```

### Step 2: Install Dependencies

```bash
cd /home/bigballs/project/bot

# Install Python dependencies
pip install -r v5/requirements.txt  # Create if not exists

# Key dependencies:
pip install deltalake polars ib_async pandas-market-calendars
pip install pandas numpy pyarrow
```

### Step 3: Create `v5/requirements.txt`

```bash
cat > v5/requirements.txt << 'EOF'
# Core V5 dependencies
deltalake>=0.15.0
polars>=0.20.0
ib_async>=2.0.0
pandas-market-calendars>=4.0.0
pandas>=2.0.0
numpy>=1.24.0
pyarrow>=14.0.0

# Additional utilities
python-dateutil>=2.8.0
pytz>=2023.3

# Testing
pytest>=7.0.0
pytest-asyncio>=0.21.0
EOF
```

### Step 4: Install Dependencies

```bash
pip install -r v5/requirements.txt
```

---

## Configuration

### Step 1: Create Environment File

```bash
# Copy example template
cp v5/.env.example v5/.env

# Edit with your settings
nano v5/.env
```

### Step 2: Configure IB Gateway

Edit `v5/.env`:

```bash
# IB Gateway Configuration
IB_HOST=127.0.0.1
IB_PORT=4002
IB_CLIENT_ID_MIN=4096
IB_CLIENT_ID_MAX=8192

# Data Directories (optional)
V5_DATA_DIR=/home/bigballs/project/bot/v5/data
V5_LAKE_DIR=/home/bigballs/project/bot/v5/data/lake

# Logging
LOG_LEVEL=INFO
```

### Step 3: Validate Configuration

```bash
python -c "
from v5.config.caretaker_config import validate_config, CARETAKER_CONFIG
validate_config(CARETAKER_CONFIG)
print('✓ Configuration is valid')
"
```

---

## Database Setup

### Step 1: Create Data Directories

```bash
# Create Delta Lake directory structure
mkdir -p v5/data/lake
mkdir -p v5/logs

# Verify permissions
ls -la v5/data/
```

### Step 2: Initialize Delta Lake Tables

```bash
# Create initialization script
cat > v5/scripts/initialize_lake.py << 'EOF'
"""
Initialize Delta Lake tables for V5.
"""
import deltalake as dl
from pathlib import Path

# Define table schemas
TABLES = {
    "option_snapshots": """
    {
        "type": "struct",
        "fields": [
            {"name": "snapshot_id", "type": "int64", "nullable": False},
            {"name": "symbol", "type": "string", "nullable": False},
            {"name": "snapshot_date", "type": "date", "nullable": False},
            {"name": "timestamp", "type": "timestamp", "nullable": False},
            {"name": "spot_price", "type": "double", "nullable": True},
            {"name": "iv", "type": "double", "nullable": True}
        ]
    }
    """,

    # Add other table schemas...
}

# Create tables
from v5.config.constants import DELTA_TABLES

for table_name, table_path in DELTA_TABLES.items():
    if not (table_path / "_delta_log").exists():
        print(f"Creating {table_name}...")
        dl.DeltaTable.create(table_path)
    else:
        print(f"✓ {table_name} already exists")

print("✓ Delta Lake tables initialized")
EOF

python v5/scripts/initialize_lake.py
```

---

## IB Gateway Setup

### Step 1: Install IB Gateway

1. Download IB Gateway from Interactive Brokers website
2. Install to default location
3. Do NOT launch yet

### Step 2: Configure IB Gateway

1. Launch IB Gateway
2. Login with your IB account
3. Go to **Configure → Settings → API**
4. Enable ActiveX/Socket Clients
5. Set socket port to **4002** (for TWS Gateway)
6. Uncheck "Read-Only API" (we need trading permission)
7. Click **OK** and **Exit**

### Step 3: Run IB Gateway in Background

```bash
# Kill any existing IB Gateway processes
pkill -f "IBC" || true

# Start IB Gateway (headless)
IBC &

# Verify it's running
ps aux | grep IBC
```

### Step 4: Test IB Connection

```bash
python -c "
import asyncio
from v5.utils.ib_connection import IBConnectionManager

async def test():
    ib_conn = IBConnectionManager()
    success = await ib_conn.connect()
    if success:
        print('✓ IB Gateway connection successful')
    else:
        print('✗ IB Gateway connection failed')
    await ib_conn.disconnect()

asyncio.run(test())
"
```

---

## Cron Scheduling

### Step 1: Create DST-Aware Wrapper

The `run_at_et.py` wrapper already exists in `v5/scripts/`.

### Step 2: Edit Crontab

```bash
# Export current crontab
crontab -l > /tmp/crontab_backup.txt

# Edit crontab
crontab -e
```

Add the following entries:

```bash
# V5 Caretaker Bot - DST-aware scheduling
# Caretaker: 7:00 AM ET
0 7 * * 1-5 /home/bigballs/miniconda3/envs/ib/bin/python -u /home/bigballs/project/bot/v5/scripts/run_at_et.py 7:0 /home/bigballs/project/bot/v5/scripts/run_caretaker.py >> /home/bigballs/project/bot/v5/logs/caretaker.log 2>&1

# Data Refresh: 8:05 AM ET (after trade execution)
5 8 * * 1-5 /home/bigballs/miniconda3/envs/ib/bin/python -u /home/bigballs/project/b5/v5/scripts/run_at_et.py 8:5 /home/bigballs/project/bot/v4/scripts/daily_refresh_and_predict.py >> /home/bigballs/project/bot/v5/logs/data_refresh.log 2>&1
```

### Step 3: Verify Crontab

```bash
# View crontab
crontab -l

# Test DST wrapper
python v5/scripts/run_at_et.py 7:0 echo "DST test"
```

---

## Testing

### Step 1: Dry Run Test

```bash
# Run caretaker in dry-run mode
python v5/scripts/run_caretaker.py --dry-run
```

### Step 2: Integration Tests

```bash
# Run integration tests
pytest v5/tests/test_integration.py -v
```

### Step 3: Manual Trade Test

```bash
# Test with small position (manual intervention)
python v5/scripts/run_caretaker.py  # Without --dry-run
```

**WARNING:** Only run without --dry-run after thorough testing!

---

## Monitoring

### Step 1: Log Files

Monitor these log files:

```bash
# Caretaker bot logs
tail -f v5/logs/caretaker.log

# Data refresh logs
tail -f v5/logs/data_refresh.log
```

### Step 2: Health Checks

```bash
# Check if caretaker process is running
ps aux | grep run_caretaker

# Check Delta Lake table sizes
du -sh v5/data/lake/*

# Check recent Delta Lake commits
ls -lt v5/data/lake/*/_delta_log/
```

### Step 3: Circuit Breaker Status

```bash
python -c "
from v5.utils.circuit_breaker import IB_TWS_BREAKER
import json
print(json.dumps(IB_TWS_BREAKER.get_stats(), indent=2, default=str))
"
```

---

## Troubleshooting

### Issue: IB Gateway Connection Failed

**Symptoms:** `ConnectionError: Failed to connect to IB Gateway`

**Solutions:**
1. Check IB Gateway is running: `ps aux | grep IBC`
2. Verify port 4002 is not in use: `netstat -an | grep 4002`
3. Check firewall settings
4. Restart IB Gateway

### Issue: DST Mismatch

**Symptoms:** Jobs run at wrong time

**Solutions:**
1. Verify `run_at_et.py` is being used in crontab
2. Check system timezone: `timedatectl`
3. Verify TZ environment variable is set

### Issue: Delta Lake Tables Not Found

**Symptoms:** `ValueError: Table doesn't exist`

**Solutions:**
1. Run `python v5/scripts/initialize_lake.py`
2. Check directory permissions: `ls -la v5/data/lake/`
3. Verify V5_DATA_DIR environment variable

### Issue: Circuit Breaker Always OPEN

**Symptoms:** All operations rejected with "Circuit breaker is OPEN"

**Solutions:**
1. Wait for timeout (default 30-60 seconds)
2. Reset circuit breaker:
```bash
python -c "from v5.utils.circuit_breaker import IB_TWS_BREAKER; IB_TWS_BREAKER.reset()"
```
3. Check for repeated connection failures in logs

### Issue: Position Not Closing

**Symptoms:** Take profit rule triggered but position not closed

**Solutions:**
1. Check if market is open (non-IMEDIATE urgency orders skipped when market closed)
2. Verify execution_engine dry_run=False
3. Check order status in IB Gateway
4. Review logs for errors: `grep "CLOSE" v5/logs/caretaker.log`

### Issue: High Memory Usage

**Symptoms:** Process using excessive memory

**Solutions:**
1. Run Delta Lake vacuum:
```bash
python v5/utils/delta_optimizer.py --optimize
```
2. Reduce cache sizes in configuration
3. Restart caretaker bot

---

## Performance Tuning

### Optimize Feature Calculations

Feature calculations are already vectorized for 5-10x performance improvement.

### Optimize Delta Lake Queries

```bash
# Run optimization (weekly recommended)
python v5/utils/delta_optimizer.py --optimize
```

### Monitor Cache Performance

```bash
python -c "
from v5.utils.query_cache import position_cache, market_data_cache
print('Position Cache:', position_cache.get_stats())
print('Market Data Cache:', market_data_cache.get_stats())
"
```

---

## Security Best Practices

### 1. Credentials Management

- ✅ Use `.env` file (NEVER commit `.env` with real credentials)
- ✅ `.env.example` template provided
- ✅ File permissions: `chmod 600 v5/.env`

### 2. Input Validation

- ✅ Symbol whitelist validation (SPY, QQQ, IWM only)
- ✅ Enum validation with error handling
- ✅ Configuration validation at startup

### 3. SQL Injection Prevention

- ✅ Use parameterized queries (Delta Lake merge operations)
- ✅ No string concatenation in SQL

---

## Backup and Recovery

### Backup Strategy

```bash
#!/bin/bash
# Daily backup script

BACKUP_DIR="/backup/v5/$(date +%Y%m%d)"
mkdir -p "$BACKUP_DIR"

# Backup Delta Lake tables
cp -r v5/data/lake "$BACKUP_DIR/lake"

# Backup logs
cp -r v5/logs "$BACKUP_DIR/logs"

# Backup config
cp v5/.env "$BACKUP_DIR/.env"

# Keep last 30 days
find /backup/v5/ -type d -mtime +30 -exec rm -rf {} \;
```

### Restore Procedure

```bash
# Stop caretaker
pkill -f run_caretaker

# Restore from backup
cp -r /backup/v5/20240119/lake/* v5/data/lake/

# Restart caretaker
nohup python v5/scripts/run_caretaker.py &
```

---

## Maintenance Tasks

### Weekly

1. Review logs for errors: `grep -i error v5/logs/caretaker.log`
2. Check disk usage: `df -h`
3. Optimize Delta Lake tables: `python v5/utils/delta_optimizer.py --optimize`

### Monthly

1. Review and update Take Profit/Stop Loss thresholds
2. Check for IB Gateway updates
3. Review performance metrics (cache hit rate, etc.)
4. Rotate and compress old logs

### Quarterly

1. Full system backup
2. Security audit
3. Performance review and optimization

---

## Upgrade Procedure

### Upgrading V5

1. **Backup current version:**
   ```bash
   cp -r v5 v5_backup_$(date +%Y%m%d)
   ```

2. **Pull latest changes:**
   ```bash
   git pull origin master
   ```

3. **Install new dependencies:**
   ```bash
   pip install -r v5/requirements.txt --upgrade
   ```

4. **Stop running bot:**
   ```bash
   pkill -f run_caretaker
   ```

5. **Run tests:**
   ```bash
   pytest v5/tests/ -v
   ```

6. **Restart bot:**
   ```bash
   nohup python v5/scripts/run_caretaker.py &
   ```

---

## Support and Resources

### Documentation

- API Documentation: `v5/API_DOCUMENTATION.md`
- Codebase Review: `v5/V5_COMPREHENSIVE_REVIEW.md`
- Branching Strategy: `v5/BRANCHING_STRATEGY.md`

### Logs

- Caretaker: `v5/logs/caretaker.log`
- Data Refresh: `v5/logs/data_refresh.log`

### Health Check Commands

```bash
# Test IB connection
python v5/utils/ib_connection.py

# Validate configuration
python -c "from v5.config.caretaker_config import validate_config, CARETAKER_CONFIG; validate_config(CARETAKER_CONFIG)"

# Run tests
pytest v5/tests/ -v

# Check market status
python -c "from v5.utils.trading_calendar import get_market_status; import json; print(json.dumps(get_market_status(), indent=2, default=str))"
```

---

## Quick Reference

### Start Caretaker Bot

```bash
# Dry run (testing)
python v5/scripts/run_caretaker.py --dry-run

# Live (production)
python v5/scripts/run_caretaker.py
```

### Check Status

```bash
# Process status
ps aux | grep run_caretaker

# Recent logs
tail -f v5/logs/caretaker.log

# Circuit breaker status
python -c "from v5.utils.circuit_breaker import IB_TWS_BREAKER; print(IB_TWS_BREAKER.state)"
```

### Emergency Stop

```bash
# Stop caretaker
pkill -f run_caretaker

# Or if using nohup
pkill -f run_caretaker.py
```

---

**Last Updated:** 2026-01-19
**Version:** 5.0.0
**Deployment Status:** Production Ready
