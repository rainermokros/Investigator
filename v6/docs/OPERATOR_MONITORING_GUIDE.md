# V6 Trading Bot - Operator Monitoring Guide

**Purpose:** Daily monitoring checklist for live testing operations
**Date:** 2026-02-09 (Tomorrow)
**Environment:** Paper Trading (IBKR Port 7497)

---

## Quick Reference

| Dashboard | URL | Refresh Rate |
|-----------|-----|--------------|
| Main Dashboard | `http://localhost:8501` | 30s auto |
| Logs | `v6/logs/` | Real-time |
| Delta Lake Data | `v6/data/lake/` | Query as needed |

**Critical Contacts:**
- System Admin: [Your contact]
- IBKR Support: +1-312-542-6901

---

## Pre-Market (7:00 AM - 9:30 AM ET)

### System Health Checklist

**1. IBKR Connection Status**
```bash
# Check if IB Gateway is running
ps aux | grep ibgateway

# Check connection logs
tail -100 v6/logs/ib_connection.log
```
✅ **Expected:** IB Gateway process running, connection established
❌ **Action if failed:** Restart IB Gateway, check port 7497

**2. Scheduler Status**
```bash
# Check if scheduler jobs are registered
python -c "from v6.system_monitor.scheduler import get_scheduler_jobs; print(get_scheduler_jobs())"

# Check recent scheduler completions
ls -lt v6/data/lake/scheduler_config/completions/ | head -10
```
✅ **Expected:** All jobs registered, recent completions visible
❌ **Action if failed:** Check scheduler logs, restart scheduler service

**3. Data Quality Status**
- **Dashboard:** Page 4 (Data Quality)
- **Health Score:** Should be 80+ (green)
- **Last Update:** Within 5 minutes

```bash
# Check for anomalies
python -c "from v6.system_monitor.data_quality import get_health_score; print(get_health_score())"
```
✅ **Expected:** No active anomalies, all data sources healthy
❌ **Action if failed:** Check `v6/logs/data_quality.log`, investigate anomalies

**4. Futures Pre-Market Data**
- **Dashboard:** Page 6 (Futures)
- **Symbols:** ES, NQ, RTY
- **Expected:** Fresh data from 7:00 AM collection

```bash
# Check latest futures snapshots
python -c "from v6.system_monitor.data.futures_persistence import get_latest_futures; print(get_latest_futures())"
```
✅ **Expected:** ES/NQ/RTY data from last 30 minutes
❌ **Action if failed:** Check `v6/logs/futures_collection.log`

### Pre-Market Data Collection

**5. Option Snapshots (8:00 AM ET)**
```bash
# Check option chain collection
ls -lt v6/data/lake/option_snapshots/ | head -20

# Verify 45 DTE filters applied
python -c "from v6.system_monitor.data.option_snapshots import get_latest_option_count; print(get_latest_option_count())"
```
✅ **Expected:** 70+ ETFs with option chains, filtered to 45 DTE
❌ **Action if failed:** Check `v6/logs/option_collection.log`, re-run if needed

**6. Underlying Prices**
```bash
# Check latest underlying data
ls -lt v6/data/lake/underlying_prices/ | head -10
```
✅ **Expected:** All 70+ ETFs with current prices
❌ **Action if failed:** Check IBKR market data subscriptions

### Risk Limits Verification

**7. Portfolio Limits Check**
```bash
# Check current portfolio state
python -c "from v6.risk_manager.trading_workflows.monitoring import get_portfolio_state; print(get_portfolio_state())"
```
✅ **Expected:**
- Portfolio Delta: <0.30
- Open Positions: <10
- No breached limits

**8. Greeks Budget Status**
- **Dashboard:** Page 2 (Portfolio)
- **Remaining Delta:** Should show available capacity
- **Remaining Gamma:** Should show available capacity

✅ **Expected:** 80%+ budget available (not over-extended)
❌ **Action if failed:** Review existing positions, consider reducing exposure

---

## Market Hours (9:30 AM - 4:00 PM ET)

### Real-Time Monitoring

**9. Position Monitoring (Every 30 minutes)**
- **Dashboard:** Page 1 (Positions)
- **Check:**
  - Unrealized P&L for each position
  - Greeks (Delta, Gamma, Theta, Vega)
  - DTE countdown
  - Any breach alerts

```bash
# Quick position check
python -c "from v6.risk_manager.trading_workflows.monitoring import get_all_positions; print(get_all_positions())"
```

**10. Decision Engine Status**
```bash
# Check if monitoring workflow is running
ps aux | grep monitoring_workflow

# Check recent exit decisions
tail -50 v6/logs/decision_engine.log
```
✅ **Expected:** Monitoring workflow active, exit decisions logged
❌ **Action if failed:** Restart monitoring workflow

**11. Entry Execution (10:00 AM ET)**
```bash
# Check if best strategies executed
tail -100 v6/logs/entry_execution.log

# Verify bracket orders created
grep "BRACKET" v6/logs/entry_execution.log | tail -10
```
✅ **Expected:** Strategies executed, bracket orders confirmed
❌ **Action if failed:** Check EntryWorkflow logs, verify gatekeeper status

**12. Market Stress Monitoring**
- **Dashboard:** Page 8 (Market Stress)
- **Check:**
  - VIX percentile
  - Term structure slope
  - Put/Call ratio
  - Current market mode

✅ **Expected:**
- Stress score: <50 (NORMAL or CAUTIOUS)
- No blocked strategies due to stress

❌ **Action if elevated (>60):**
- Review which strategies are blocked
- Verify gatekeeper is working correctly
- Consider manual intervention if needed

### Data Quality Monitoring

**13. Futures Collection (Every 5 minutes)**
```bash
# Verify futures data freshness
python -c "from v6.system_monitor.data.futures_persistence import get_futures_freshness; print(get_freshness())"
```
✅ **Expected:** Data <5 minutes old
❌ **Action if stale:** Check collection queue, retry failed collections

**14. Correlation Divergence Alerts**
- **Dashboard:** Page 3 (Alerts)
- **Check:** Any correlation divergence alerts

```bash
# Check recent divergences
tail -20 v6/logs/correlation_tracker.log
```
⚠️ **If alerts:** Note which pairs diverged, impact on strategy selection

### Risk Management

**15. Stop Loss / Take Profit Monitoring**
```bash
# Check bracket order status
python -c "from v6.system_monitor.execution_engine.bracket_order_manager import get_active_brackets; print(get_active_brackets())"
```
✅ **Expected:**
- SL orders active (1.5× net premium)
- TP orders active (80% of max profit)
- OCA linkage confirmed

**16. Catastrophe Monitoring**
```bash
# Check for catastrophe triggers
grep "CATASTROPHE" v6/logs/decision_engine.log | tail -5
```
⚠️ **If triggered:**
- IMMEDIATE REVIEW REQUIRED
- Market drop >3% or IV spike >50%
- All positions should be closed

**17. Assignment Risk (DTE ≤ 20)**
```bash
# Check positions approaching assignment
python -c "from v6.risk_manager.trading_workflows.monitoring import get_assignment_risk; print(get_assignment_risk())"
```
⚠️ **If DTE ≤ 20:**
- Position should auto-close
- Verify closure executed
- Manual check if still open

---

## Post-Market (4:00 PM - 5:00 PM ET)

### Daily Wrap-Up

**18. Final Position Sync**
```bash
# Run final position synchronization
python v6/scripts/sync_positions.py

# Verify all positions accounted for
python -c "from v6.risk_manager.trading_workflows.monitoring import get_final_positions; print(get_final_positions())"
```
✅ **Expected:** All IB positions synced to Delta Lake

**19. Performance Metrics**
- **Dashboard:** Page 2 (Portfolio)
- **Record:**
  - Total unrealized P&L
  - Realized P&L for closed positions
  - Number of trades executed
  - Win/Loss ratio

```bash
# Export daily performance
python v6/scripts/export_daily_performance.py
```

**20. Data Collection Summary**
```bash
# Check data collection completeness
python v6/scripts/check_data_completeness.py

# Expected outputs:
# - Futures snapshots: ~90 data points (every 5 min, 7 AM - 4 PM)
# - Option snapshots: ~12 data points (hourly)
# - Underlying prices: ~390 data points (every minute)
```

**21. Alert Summary**
```bash
# Review all alerts from today
grep "ALERT" v6/logs/*.log | sort | uniq

# Categorize by severity:
# - CRITICAL: Immediate attention needed
# - WARNING: Monitor tomorrow
# - INFO: Informational
```

### Log Archival

**22. Archive Today's Logs**
```bash
# Create daily log archive
mkdir -p v6/logs/2026-02-09
cp v6/logs/*.log v6/logs/2026-02-09/

# Compress old logs
gzip v6/logs/2026-02-09/*.log
```

**23. Backup Delta Lake Changes**
```bash
# Backup new Delta Lake data
python v6/scripts/backup_deltalake.py --date 2026-02-09
```

---

## Emergency Procedures

### System Failure

**If entire system goes down:**
```bash
# 1. Check IB Gateway
systemctl status ibgateway

# 2. Check Python processes
ps aux | grep python

# 3. Restart services
systemctl restart v6-scheduler
systemctl restart v6-monitoring

# 4. Verify recovery
tail -50 v6/logs/recovery.log
```

### Data Quality Crisis

**If health score drops below 50:**
```bash
# 1. Identify bad data source
python v6/scripts/diagnose_data_quality.py

# 2. Stop trading if critical
echo "SUSPEND_TRADING=true" >> v6/config/emergency_flags.yaml

# 3. Fix data source (manual intervention may be required)

# 4. Resume trading
sed -i '/SUSPEND_TRADING/d' v6/config/emergency_flags.yaml
```

### Position Emergency

**If position shows unexpected behavior:**
```bash
# 1. Get position details
python v6/scripts/emergency_position_check.py

# 2. Manual override if needed
python v6/scripts/manual_close_position.py --symbol SPY --position_id XXX

# 3. Log manual action
echo "Manual close: $(date)" >> v6/logs/manual_interventions.log
```

---

## Communication Log

**Use this template for logging operator notes:**

```markdown
## Date: 2026-02-09

### Pre-Market
- [ ] IB Gateway connected
- [ ] Scheduler jobs active
- [ ] Data quality score: ___
- [ ] Futures data collected
- [ ] Option chains updated

### Market Hours
- [ ] Entry execution: ___ strategies
- [ ] Active positions: ___
- [ ] SL/TP orders active
- [ ] Market stress level: ___
- [ ] Alerts received: ___

### Post-Market
- [ ] Final P&L: $___
- [ ] Trades executed: ___
- [ ] Data backup complete
- [ ] Logs archived

### Issues/Notes:
-
-
```

---

## Contact Escalation

| Severity | Response Time | Contact |
|----------|---------------|---------|
| Critical (system down) | 5 minutes | System Admin |
| High (data issues) | 15 minutes | System Admin |
| Medium (alerts) | 1 hour | Review in next check |
| Low (informational) | End of day | Note in log |

---

**Document Version:** 1.0
**Created:** 2026-02-08
**For:** Live Paper Trading Operations
