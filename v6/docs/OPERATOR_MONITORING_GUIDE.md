# V6 Trading Bot - Operator Monitoring Guide

**Purpose:** Daily monitoring checklist for live testing operations
**Date:** 2026-02-09 (Tomorrow)
**Environment:** Paper Trading (IBKR Port 7497)

---

## Quick Reference

| Dashboard | URL | Purpose |
|-----------|-----|---------|
| Main Dashboard | `http://localhost:8501` | Visual overview |
| Logs Directory | `v6/logs/` | Raw log files |
| Delta Lake | `v6/data/lake/` | Data tables |

**Critical Log Files:**
- `v6/logs/scheduler_cron.log` - Main scheduler log
- `v6/logs/production/*.log` - Production logs
- `v6/logs/scheduler/*.log` - Scheduler job logs

**Critical Delta Lake Tables:**
- `futures_snapshots` - ES/NQ/RTY data
- `option_snapshots` - 45 DTE option chains
- `strategy_executions` - Trade executions
- `position_updates` - Position changes
- `alerts` - System alerts

---

## Pre-Market (7:00 AM - 9:30 AM ET)

### Step 1: Verify IB Gateway Connection (7:00 AM)

**Log to watch:** `v6/logs/scheduler_cron.log`
```bash
# Check for successful IB connection
tail -50 v6/logs/scheduler_cron.log | grep -i "ib.*connect"

# Should see:
# "IB connection established on port 7497"
# "IB connection healthy"
```

**Delta Lake table:** `v6/data/lake/ib_request_queue/`
```bash
# Check IB request queue is processing
ls -lt v6/data/lake/ib_request_queue/*.parquet | head -5

# Should see recent parquet files (last 5 minutes)
```

**Dashboard:** Page 4 (Health) - IB Connection Status
- ✅ Expected: "Connected" (green)
- ❌ Failed: "Disconnected" (red)

**If failed:**
```bash
# Restart IB Gateway
systemctl restart ibgateway

# Wait 30 seconds, then check log again
tail -20 v6/logs/scheduler_cron.log
```

---

### Step 1a: Quick Futures Check (7:00 AM) ⭐ NEW

**Purpose:** Futures trade 23h/day - check pre-market movement before equities open

**Delta Lake table:** `v6/data/lake/futures_snapshots/`
```bash
# Quick futures price check
cd v6
PYTHONPATH=/home/bigballs/project/bot/v6/src python -c "
from deltalake import DeltaTable
import polars as pl
from datetime import datetime, timedelta

dt = DeltaTable('data/lake/futures_snapshots/')
futures = pl.from_pandas(dt.to_pandas())

# Check if we have data in last 30 minutes
cutoff = datetime.now() - timedelta(minutes=30)
recent = futures.filter(pl.col('timestamp') > cutoff)

if recent.shape[0] == 0:
    print('⚠️ No futures data in last 30 minutes - collection may be stalled')
else:
    latest = recent.sort('timestamp', descending=True).unique(subset=['symbol'])
    print('✅ Futures data current:')
    print(latest.select(['symbol', 'last', 'bid', 'ask', 'volume']).to_pandas())
"
```

**What to look for:**
- ES (S&P 500) direction - up/down indicates market sentiment
- NQ (Nasdaq) - tech sector strength
- RTY (Russell 2000) - small cap movement
- Volume - higher volume = more conviction

**Dashboard:** Page 6 (Futures) - Check pre-market trends

---

### Step 2: Verify Scheduler Jobs (7:05 AM)

**Log to watch:** `v6/logs/scheduler_cron.log`
```bash
# Check scheduler initialization
grep "Scheduler initialized" v6/logs/scheduler_cron.log | tail -5

# Check for registered jobs
grep "Job registered" v6/logs/scheduler_cron.log | tail -10

# Should see jobs like:
# - collect_futures_snapshots (priority 30)
# - collect_option_snapshots (priority 35)
# - execute_best_strategies (priority 25)
```

**Delta Lake table:** `v6/data/lake/scheduler_config/completions/`
```bash
# Check recent job completions
ls -lt v6/data/lake/scheduler_config/completions/*.json | head -10

# Each file shows: job_name, completed_at, status, duration
cat $(ls -t v6/data/lake/scheduler_config/completions/*.json | head -1)
```

**If failed:**
```bash
# Check scheduler logs
tail -100 v6/logs/scheduler/*.log

# Restart scheduler
systemctl restart v6-scheduler
```

---

### Step 3: Verify Data Quality (7:15 AM)

**Log to watch:** `v6/logs/scheduler_cron.log`
```bash
# Check for data quality alerts
grep -i "anomaly\|stale\|missing" v6/logs/scheduler_cron.log | tail -20

# Should see: "Data quality check passed" or specific anomalies
```

**Delta Lake table:** `v6/data/lake/alerts/`
```bash
# Check for recent alerts
python -c "
import polars as pl
alerts = pl.read_parquet('v6/data/lake/alerts/')
alerts_latest = alerts.sort('timestamp', descending=True).head(10)
print(alerts_latest[['timestamp', 'severity', 'source', 'message']])
"

# Expected: Empty or low-severity (INFO) alerts only
```

**Dashboard:** Page 4 (Data Quality)
- Health Score: 80+ (green/yellow, not red)
- Active Anomalies: 0 or low

**If health score < 50:**
```bash
# Diagnose data source
python v6/scripts/diagnose_data_quality.py

# Check specific log
tail -100 v6/logs/production/data_quality.log
```

---

### Step 4: Verify Futures Data Collection (7:30 AM)

**Status:** ✅ **FULLY OPERATIONAL** - Phase 8 Complete (ES, NQ, RTY futures collection)

**Futures Tracked:**
- **ES** (E-mini S&P 500) - Leading indicator for SPY
- **NQ** (E-mini Nasdaq 100) - Leading indicator for QQQ
- **RTY** (E-mini Russell 2000) - Leading indicator for IWM

**Log to watch:** `v6/logs/scheduler_cron.log`
```bash
# Check futures collection runs
grep "collect_futures_snapshots" v6/logs/scheduler_cron.log | tail -5

# Should see:
# "Job collect_futures_snapshots completed successfully"
# "✓ Wrote 3 futures snapshots to Delta Lake"
```

**Delta Lake table:** `v6/data/lake/futures_snapshots/`
```bash
# Check latest futures data (using Delta Lake)
cd v6
PYTHONPATH=/home/bigballs/project/bot/v6/src python -c "
from deltalake import DeltaTable
import polars as pl
dt = DeltaTable('data/lake/futures_snapshots/')
futures = pl.from_pandas(dt.to_pandas())
latest = futures.sort('timestamp', descending=True).head(3)
print(latest.select(['timestamp', 'symbol', 'last', 'bid', 'ask', 'volume', 'expiry']))
"

# Expected: ES, NQ, RTY data from last collection cycle
```

**Quick verification command:**
```bash
cd v6 && PYTHONPATH=/home/bigballs/project/bot/v6/src /home/bigballs/miniconda3/envs/ib/bin/python scripts/collect_futures_snapshots.py --dry-run
```

**Dashboard:** Page 6 (Futures)
- All 3 symbols showing real-time data
- Bid/Ask prices and volume
- Contract expiry information
- Historical sparkline charts (5-day)

**If no recent data:**
```bash
# Manual collection
cd v6
PYTHONPATH=/home/bigballs/project/bot/v6/src /home/bigballs/miniconda3/envs/ib/bin/python scripts/collect_futures_snapshots.py

# Check for errors
tail -50 /tmp/v6_futures.log 2>/dev/null || tail -50 logs/scheduler/collect_futures_snapshots.log
```

**Notes:**
- Futures data is collected every 15 minutes during market hours (via scheduler)
- Uses front-month contracts (currently ESH6, NQH6, RTYH6 - March 2026 expiry)
- Direct IB connection (client_id 9981) to avoid "competing session" errors
- Schema includes: symbol, timestamp, bid, ask, last, volume, expiry, is_front_month, plus change metrics

---

### Step 5: Verify Option Snapshots (8:00 AM - 8:30 AM)

**Log to watch:** `v6/logs/scheduler_cron.log`
```bash
# Check option collection runs
grep "collect_option_snapshots" v6/logs/scheduler_cron.log | tail -5

# Should see:
# "Job collect_option_snapshots completed successfully"
# "Filtered to 45 DTE options"
```

**Delta Lake table:** `v6/data/lake/option_snapshots/`
```bash
# Check latest option data
python -c "
import polars as pl
options = pl.read_parquet('v6/data/lake/option_snapshots/')
latest = options.filter(pl.col('timestamp') > pl.datetime.now() - pl.duration(hours=1))
print(f'Options collected: {latest.shape[0]} rows')
print(latest.group_by('symbol').agg(pl.len()).sort('len', descending=True))
"

# Expected: 70+ ETFs with option chains
```

**If collection incomplete:**
```bash
# Check option collection log
tail -100 v6/logs/scheduler/collect_option_snapshots.log

# Look for: "Filtered to N options", "Skipped symbols: [...]"
```

---

### Step 5a: Final Futures Pre-Market Check (8:45 AM) ⭐ NEW

**Purpose:** Final futures check 45 minutes before market open - last chance to see overnight gaps

**Why important:** Futures at 8:45 AM show:
- Overnight gap from previous close (4 PM ET yesterday)
- Pre-market institutional positioning
- Opening direction indication

**Delta Lake table:** `v6/data/lake/futures_snapshots/`
```bash
# Compare futures to previous close
cd v6
PYTHONPATH=/home/bigballs/project/bot/v6/src python -c "
from deltalake import DeltaTable
import polars as pl
from datetime import datetime, timedelta

dt = DeltaTable('data/lake/futures_snapshots/')
futures = pl.from_pandas(dt.to_pandas())

# Get latest prices
latest = futures.sort('timestamp', descending=True).unique(subset=['symbol'])
print('=== FINAL PRE-MARKET FUTURES (8:45 AM) ===')
print(latest.select(['symbol', 'last', 'bid', 'ask', 'volume']).to_pandas())

# Calculate overnight change (compare to 4 PM close yesterday)
# For now, show % change from yesterday's close in futures
# This helps predict market open direction
"
```

**What to look for:**
- **Gap up (>0.5%)** - Bullish open expected, consider bullish strategies
- **Gap down (<-0.5%)** - Bearish open expected, consider defensive strategies
- **Flat (±0.2%)** - Neutral open expected

**Dashboard:** Page 6 (Futures) + Page 8 (Market Stress)
- Check correlation between futures movement and VIX
- High futures + High VIX = volatile open possibility

**Decision impact:**
- Strong futures move → Adjust entry strategy bias
- Futures diverging (ES up, RTY down) → Selective symbol exposure

---

### Step 6: Verify Greeks Budget (8:45 AM)

**Delta Lake table:** `v6/data/lake/position_updates/`
```bash
# Check latest position state
python -c "
import polars as pl
positions = pl.read_parquet('v6/data/lake/position_updates/')
latest = positions.sort('timestamp', descending=True).head(1)
print('Portfolio Greeks:')
print(latest.select([
    'total_delta', 'total_gamma', 'total_theta', 'total_vega',
    'remaining_delta_budget', 'remaining_gamma_budget'
]))
"

# Expected:
# - total_delta: -30 to +30
# - remaining_delta_budget: >70% of max
# - remaining_gamma_budget: >70% of max
```

**Dashboard:** Page 2 (Portfolio)
- Greeks Budget section
- Remaining capacity percentages

**If budget exhausted:**
```bash
# Check position log
tail -50 v6/logs/production/position_sync.log

# Review existing positions
python v6/scripts/check_positions.py
```

---

## Market Hours (9:30 AM - 4:00 PM ET)

### Step 7: Monitor Entry Execution (10:00 AM - Critical)

**Log to watch:** `v6/logs/scheduler/execute_best_strategies.log`
```bash
# Watch entry execution in real-time
tail -f v6/logs/scheduler/execute_best_strategies.log

# Should see:
# "ScoringEngine evaluated N rules"
# "Selected strategy: IronCondor(symbol=SPY, ...)"
# "Bracket order created: BRACKET_XXX"
# "Order submitted to IBKR"
```

**Delta Lake table:** `v6/data/lake/strategy_executions/`
```bash
# Check today's executions
python -c "
import polars as pl
executions = pl.read_parquet('v6/data/lake/strategy_executions/')
today = executions.filter(pl.col('timestamp').dt.date() == pl.date.today())
print(f'Executions today: {today.shape[0]}')
print(today[['timestamp', 'symbol', 'strategy', 'status', 'net_premium']])
"

# Expected: 0-5 executions, status='filled' or 'pending'
```

**Delta Lake table:** `v6/data/lake/executions/` (fill tracking)
```bash
# Check fill rates
python -c "
import polars as pl
fills = pl.read_parquet('v6/data/lake/executions/')
today = fills.filter(pl.col('timestamp').dt.date() == pl.date.today())
fill_rate = today.filter(pl.col('filled') == True).shape[0] / today.shape[0] * 100
print(f'Fill rate today: {fill_rate:.1f}%')
"

# Expected: >80% fill rate
```

**Dashboard:** Page 1 (Positions) - Check new positions appear

**If execution fails:**
```bash
# Check for errors
grep -i "error\|failed" v6/logs/scheduler/execute_best_strategies.log | tail -20

# Check gatekeeper status
grep "Gatekeeper" v6/logs/scheduler/execute_best_strategies.log | tail -5
```

---

### Step 8: Monitor Position Changes (Every 30 minutes)

**Log to watch:** `v6/logs/scheduler/position_monitoring.log`
```bash
# Check monitoring workflow
tail -50 v6/logs/scheduler/position_monitoring.log

# Should see:
# "Position monitoring check completed"
# "N positions active, 0 actions required"
# OR: "Exit triggered: Position XXX (reason: ...)"
```

**Delta Lake table:** `v6/data/lake/position_updates/`
```bash
# Check for recent position changes
python -c "
import polars as pl
updates = pl.read_parquet('v6/data/lake/position_updates/')
recent = updates.filter(pl.col('timestamp') > pl.datetime.now() - pl.duration(minutes=30))
print(recent[['timestamp', 'symbol', 'position_id', 'event_type', 'delta']])
"

# event_type: 'entry', 'exit', 'adjustment', 'roll'
```

**Dashboard:** Page 1 (Positions) - Verify positions match Delta Lake

---

### Step 9: Monitor Market Stress (Every hour)

**Log to watch:** `v6/logs/scheduler/market_stress.log`
```bash
# Check stress calculations
grep "Stress score" v6/logs/scheduler/market_stress.log | tail -5

# Should see:
# "Stress score: 25 (NORMAL)"
# "Stress score: 45 (CAUTIOUS)"
```

**Delta Lake table:** `v6/data/lake/market_regimes/`
```bash
# Check current regime
python -c "
import polars as pl
regimes = pl.read_parquet('v6/data/lake/market_regimes/')
current = regimes.sort('timestamp', descending=True).head(1)
print(current[['timestamp', 'regime', 'vix', 'market_mode']])
"

# market_mode: NORMAL, CAUTIOUS, DEFENSIVE, CAPITAL_PRESERVATION
```

**Dashboard:** Page 8 (Market Stress)
- Stress score (0-100)
- Current market mode
- Strategy availability table

**If stress > 60:**
```bash
# Check which strategies are blocked
grep "blocked" v6/logs/scheduler/market_stress.log | tail -10

# Verify gatekeeper is working correctly
```

---

### Step 10: Monitor Alerts (Ongoing)

**Log to watch:** `v6/logs/scheduler_cron.log` (grep ALERT)
```bash
# Watch for alerts
tail -f v6/logs/scheduler_cron.log | grep -i "alert"

# Alert types:
# - DATA_STALE: Data not updated
# - ANOMALY_DETECTED: IsolationForest found anomaly
# - CORRELATION_DIVERGENCE: Futures-ETF divergence
# - GREEKS_BUDGET_WARNING: 80% utilized
# - GREEKS_BUDGET_CRITICAL: 90% utilized
```

**Delta Lake table:** `v6/data/lake/alerts/`
```bash
# Check recent alerts by severity
python -c "
import polars as pl
alerts = pl.read_parquet('v6/data/lake/alerts/')
recent = alerts.filter(pl.col('timestamp') > pl.datetime.now() - pl.duration(hours=1))
critical = recent.filter(pl.col('severity') == 'CRITICAL')
print(f'Critical alerts (last hour): {critical.shape[0]}')
if critical.shape[0] > 0:
    print(critical[['timestamp', 'source', 'message']])
"

# severity: CRITICAL, WARNING, INFO
```

**Dashboard:** Page 3 (Alerts)

---

### Step 11: Monitor Stop Loss / Take Profit (Ongoing)

**Log to watch:** `v6/logs/scheduler/entry_execution.log`
```bash
# Check bracket order status
grep "BRACKET" v6/logs/scheduler/entry_execution.log | tail -10

# Should see:
# "Bracket order created: BRACKET_XXX (SL=1.5x, TP=0.8x)"
# "OCA group: BRACKET_XXX"
```

**Delta Lake table:** `v6/data/lake/strategy_executions/`
```bash
# Check SL/TP status
python -c "
import polars as pl
executions = pl.read_parquet('v6/data/lake/strategy_executions/')
active = executions.filter(pl.col('status') == 'active')
print(active[['symbol', 'strategy', 'bracket_id', 'sl_price', 'tp_price', 'current_price']])
"

# Check if SL or TP triggered
executions.filter(pl.col('status').is_in(['sl_hit', 'tp_hit']))
```

**Dashboard:** Page 1 (Positions) - SL/TP columns

---

### Step 12: Monitor Catastrophe Risk (Ongoing)

**Log to watch:** `v6/logs/scheduler/position_monitoring.log`
```bash
# Check for catastrophe triggers
grep -i "catastrophe" v6/logs/scheduler/position_monitoring.log | tail -10

# Should be: "No catastrophe conditions met"
# OR: "CATASTROPHE TRIGGERED: Closing all positions"
```

**Dashboard:** Page 8 (Market Stress) - VIX percentile

**If VIX percentile > 90:**
```bash
# Immediate check needed
python v6/scripts/emergency_check.py
```

---

### Step 13: Monitor Assignment Risk (Every hour after noon)

**Log to watch:** `v6/logs/scheduler/position_monitoring.log`
```bash
# Check for assignment risk
grep "DTE" v6/logs/scheduler/position_monitoring.log | grep -E "([0-9]+)\s+DTE" | tail -10

# Warning: "Position XXX has 21 DTE - roll imminent"
# Critical: "Position XXX has 20 DTE - exiting"
```

**Delta Lake table:** `v6/data/lake/position_updates/`
```bash
# Check DTE for all positions
python -c "
import polars as pl
updates = pl.read_parquet('v6/data/lake/position_updates/')
latest = updates.sort('timestamp', descending=True).unique(subset=['position_id'])
print(latest.filter(pl.col('dte') <= 25)[['symbol', 'position_id', 'dte', 'days_to_expiration']])
"

# If DTE <= 20: Should auto-exit
```

---

## Post-Market (4:00 PM - 5:00 PM ET)

### Step 14: Final Position Sync (4:05 PM)

**Log to watch:** `v6/logs/scheduler/position_sync.log`
```bash
# Check final sync
tail -50 v6/logs/scheduler/position_sync.log

# Should see:
# "Position sync completed"
# "N positions synced from IBKR"
```

**Delta Lake table:** `v6/data/lake/position_updates/`
```bash
# Verify final state
python -c "
import polars as pl
positions = pl.read_parquet('v6/data/lake/position_updates/')
final = positions.sort('timestamp', descending=True).head(1)
print('Final positions:')
print(final.select([
    'timestamp', 'total_positions', 'total_delta', 'total_pnl_unrealized'
]))
"
```

---

### Step 15: Daily Performance Summary (4:15 PM)

**Delta Lake table:** `v6/data/lake/performance_metrics/`
```bash
# Export daily performance
python -c "
import polars as pl
metrics = pl.read_parquet('v6/data/lake/performance_metrics/')
today = metrics.filter(pl.col('date') == pl.date.today())
print(today[['date', 'total_pnl', 'win_rate', 'num_trades', 'sharpe_ratio']])
"

# Also check: strategy_executions for today's trades
```

**Dashboard:** Page 2 (Portfolio) - Total P&L

---

### Step 16: Data Completeness Check (4:30 PM)

**Log to watch:** `v6/logs/scheduler_cron.log`
```bash
# Check for any collection failures
grep -i "fail\|error" v6/logs/scheduler_cron.log | grep "$(date +%Y-%m-%d)" | wc -l

# Should be: 0 or minimal
```

**Delta Lake tables to verify:**
```bash
# Count futures snapshots (should be ~90 for 7 AM - 4 PM)
python -c "import polars as pl; print(pl.read_parquet('v6/data/lake/futures_snapshots/').shape[0])"

# Count option snapshots (should be ~8 for hourly)
python -c "import polars as pl; print(pl.read_parquet('v6/data/lake/option_snapshots/').shape[0])"

# Count strategy executions
python -c "import polars as pl; print(pl.read_parquet('v6/data/lake/strategy_executions/').shape[0])"
```

---

### Step 17: Alert Summary (4:45 PM)

**Delta Lake table:** `v6/data/lake/alerts/`
```bash
# Today's alerts by severity
python -c "
import polars as pl
alerts = pl.read_parquet('v6/data/lake/alerts/')
today = alerts.filter(pl.col('timestamp').dt.date() == pl.date.today())
summary = today.group_by('severity').agg(pl.len().alias('count'))
print(summary)
"

# Export for review
python v6/scripts/export_daily_alerts.py --date 2026-02-09
```

---

### Step 18: Log Archive (4:55 PM)

```bash
# Create daily archive
mkdir -p v6/logs/2026-02-09
cp v6/logs/scheduler_cron.log v6/logs/2026-02-09/
cp v6/logs/scheduler/*.log v6/logs/2026-02-09/
cp v6/logs/production/*.log v6/logs/2026-02-09/

# Compress
gzip v6/logs/2026-02-09/*.log

# Verify
ls -lh v6/logs/2026-02-09/
```

---

## Critical Log Files Reference

| Log File | Location | What to Watch |
|----------|----------|---------------|
| Main Scheduler | `v6/logs/scheduler_cron.log` | All job executions, errors |
| Futures Collection | `v6/logs/scheduler/collect_futures_snapshots.log` | ES/NQ/RTY data collection |
| Option Collection | `v6/logs/scheduler/collect_option_snapshots.log` | Option chain collection |
| Entry Execution | `v6/logs/scheduler/execute_best_strategies.log` | Strategy execution, bracket orders |
| Position Monitoring | `v6/logs/scheduler/position_monitoring.log` | Exit decisions, catastrophe checks |
| Market Stress | `v6/logs/scheduler/market_stress.log` | Stress score, gatekeeper status |
| Position Sync | `v6/logs/scheduler/position_sync.log` | IBKR position sync |
| Data Quality | `v6/logs/production/data_quality.log` | Anomaly detection |

---

## Critical Delta Lake Tables Reference

| Table | Location | Query Frequency | Key Columns |
|-------|----------|-----------------|-------------|
| futures_snapshots | `v6/data/lake/futures_snapshots/` | Every 15 min | timestamp, symbol, last, bid, ask, volume, expiry |
| option_snapshots | `v6/data/lake/option_snapshots/` | Hourly | timestamp, symbol, strike, expiry, greeks |
| strategy_executions | `v6/data/lake/strategy_executions/` | Real-time | timestamp, symbol, strategy, status, bracket_id |
| position_updates | `v6/data/lake/position_updates/` | Every 30 min | timestamp, total_delta, total_gamma, dte |
| alerts | `v6/data/lake/alerts/` | Real-time | timestamp, severity, source, message |
| market_regimes | `v6/data/lake/market_regimes/` | Hourly | timestamp, regime, vix, market_mode |
| executions | `v6/data/lake/executions/` | Daily | timestamp, symbol, filled, slippage_pct |
| performance_metrics | `v6/data/lake/performance_metrics/` | Daily | date, total_pnl, win_rate, sharpe_ratio |

**Futures Data Notes:**
- Symbols: ES (E-mini S&P 500), NQ (E-mini Nasdaq 100), RTY (E-mini Russell 2000)
- Front-month contracts (currently H6 - March 2026)
- Purpose: Leading indicators for SPY/QQQ/IWM entry signals
- Collection: Direct IB connection (port 4002, client_id 9981)

---

## Emergency Commands

```bash
# Quick system health check
python v6/scripts/emergency_check.py

# View all critical alerts (last hour)
python -c "import polars as pl; alerts=pl.read_parquet('v6/data/lake/alerts/'); print(alerts.filter(pl.col('timestamp')>pl.datetime.now()-pl.duration(hours=1)).filter(pl.col('severity')=='CRITICAL'))"

# Force position sync
python v6/scripts/sync_positions.py --force

# Stop all trading (emergency)
echo "SUSPEND_TRADING=true" > v6/config/emergency_flags.yaml && systemctl restart v6-scheduler

# Resume trading
rm v6/data/lake/emergency_flags.yaml && systemctl restart v6-scheduler
```

---

**Document Version:** 2.0 (Updated with specific logs and tables)
**Created:** 2026-02-08
**For:** Live Paper Trading Operations
