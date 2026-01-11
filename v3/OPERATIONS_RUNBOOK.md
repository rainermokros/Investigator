# V3 Tasty Strategy - Operations Runbook

**Version:** 3.0
**Last Updated:** 2026-01-10
**Purpose:** Operational procedures for V3 trading system

---

## Table of Contents

1. [Daily Operations](#daily-operations)
2. [Monitoring Procedures](#monitoring-procedures)
3. [Incident Response](#incident-response)
4. [Maintenance Tasks](#maintenance-tasks)
5. [Troubleshooting](#troubleshooting)
6. [Emergency Procedures](#emergency-procedures)

---

## Daily Operations

### Morning Routine (Before Market Open)

**Time: 6:30 AM ET - 9:00 AM ET**

#### 1. System Health Check

```bash
# Check IB Gateway is running
pgrep -lf ibgateway

# Check database is accessible
sqlite3 v3/database/trading.db "SELECT COUNT(*) FROM trades;"

# Check logs for errors
tail -100 v3/logs/v3.log | grep ERROR
```

**Expected Output:**
- IB Gateway process running
- Database query returns count
- No critical errors in logs

#### 2. Verify IB Connection

```bash
python3 v3/test_ib_connection.py
```

**If Connection Fails:**
1. Restart IB Gateway
2. Check network connection
3. Verify port 4002 is configured
4. See [Troubleshooting](#troubleshooting)

#### 3. Check Model Health

```bash
python3 v3/model_health_monitor.py --check
```

**Review:**
- Model health status (HEALTHY/WARNING/CRITICAL)
- Prediction confidence trends
- Accuracy metrics
- Any degradation warnings

#### 4. Review Open Positions

```bash
python3 -c "
import sqlite3
conn = sqlite3.connect('v3/database/trading.db')
import pandas as pd
positions = pd.read_sql_query('SELECT symbol, action, unrealized_pnl FROM positions WHERE exit_date IS NULL', conn)
print(positions)
conn.close()
"
```

**Document:**
- Current unrealized P&L
- Days held for each position
- Delta exposure

#### 5. Preview Today's Predictions

```bash
# Manual prediction check (runs at 7:30 AM)
python3 v3/generate_predictions.py --dry-run
```

---

### During Trading Hours (9:30 AM - 4:00 PM ET)

#### Monitor Dashboard

```bash
# Start Streamlit dashboard
streamlit run v3/dashboard.py --server.port 8501
```

**Check:**
- Open positions and P&L
- Portfolio Greeks
- System health status

#### Monitor Positions (Every 30 Minutes)

```bash
python3 v3/monitor_positions.py --check
```

**Look For:**
- Positions near take-profit
- Positions near stop-loss
- High delta positions (|delta| ≥ 0.25)
- Positions near 21 DTE

#### Check for Early Assignment Risk

```bash
python3 v3/assignment_risk_monitor.py --check
```

**Action Required If:**
- Any position has assignment probability > 20%
- Consider closing ITM positions before ex-dividend

---

### End of Day (4:00 PM - 5:00 PM ET)

#### 1. Run Daily Summary

```bash
python3 v3/generate_daily_summary.py
```

**Review:**
- Total P&L for the day
- Trades opened/closed
- Win rate
- System health metrics

#### 2. Update Model Performance

```bash
# Log prediction outcomes for closed trades
python3 v3/model_health_monitor.py --update-outcomes
```

#### 3. Backup Database

```bash
cp v3/database/trading.db v3/backups/trading_$(date +%Y%m%d).db
```

#### 4. Review Logs

```bash
# Check for errors
grep ERROR v3/logs/v3.log

# Check warnings
grep WARNING v3/logs/v3.log

# Summary statistics
grep "✓" v3/logs/v3.log | wc -l
grep "✗" v3/logs/v3.log | wc -l
```

---

## Monitoring Procedures

### System Health Dashboard

Access at: `http://localhost:8501`

**Key Metrics to Monitor:**

| Metric | Healthy | Warning | Critical | Action |
|--------|---------|---------|----------|--------|
| **IB Connection** | Connected | - | Disconnected | Restart IB Gateway |
| **Database** | Accessible | Slow | Locked | Check connections |
| **Model Health** | Healthy | Degraded | Critical | Consider retraining |
| **Open Positions** | 0-3 | 3 | >3 | No new trades |
| **Portfolio Delta** | <50 | 50-75 | >75 | Reduce exposure |
| **Unrealized P&L** | Positive | Mixed | Negative | Monitor closely |
| **System Uptime** | >99% | 95-99% | <95% | Investigate |

### Log Monitoring

```bash
# Real-time log monitoring
tail -f v3/logs/v3.log

# Filter by level
tail -f v3/logs/v3.log | grep ERROR
tail -f v3/logs/v3.log | grep WARNING

# Filter by component
tail -f v3/logs/v3.log | grep "model_health"
tail -f v3/logs/v3.log | grep "trading"
```

### Performance Monitoring

**Daily:**
- Check total P&L
- Review win rate
- Count trades executed

**Weekly:**
- Calculate Sharpe ratio
- Review max drawdown
- Analyze by zone

**Monthly:**
- Full performance report
- Zone performance comparison
- Model accuracy trends

---

## Incident Response

### Incident Severity Levels

**Severity 1 (Critical):** System down, cannot trade
**Severity 2 (High):** Major component failing, partial impact
**Severity 3 (Medium):** Degraded performance, workaround available
**Severity 4 (Low):** Minor issue, no impact on trading

### Incident Procedures

#### Severity 1: System Down

**Symptoms:**
- Entire system not responding
- Cannot connect to IB
- Database inaccessible

**Immediate Actions:**
1. **Acknowledge:** "System is down, investigating"
2. **Assess:** Check component status
   ```bash
   # IB Gateway
   pgrep -lf ibgateway

   # Database
   sqlite3 v3/database/trading.db "SELECT 1;"

   # Python processes
   ps aux | grep python
   ```
3. **Restart:** Based on assessment
   ```bash
   # Restart IB Gateway
   pkill -f ibgateway
   # Start IB Gateway (manually)

   # Restart scheduler
   pkill -f scheduler.py
   python3 v3/scheduler.py &
   ```
4. **Verify:** System is operational
5. **Document:** Create incident report

**Escalation:** If unresolved in 15 minutes, escalate to system administrator

#### Severity 2: IB Connection Lost

**Symptoms:**
- "Connection refused" errors
- Cannot place orders
- Market data stale

**Immediate Actions:**
1. **Check IB Gateway:**
   ```bash
   pgrep -lf ibgateway
   ```
2. **Test Connection:**
   ```bash
   python3 v3/test_ib_connection.py
   ```
3. **Auto-Reconnect:**
   - The system should auto-reconnect
   - Monitor logs: `tail -f v3/logs/v3.log | grep reconnect`
4. **Manual Restart:**
   ```bash
   # If auto-reconnect fails
   pkill -f ibgateway
   # Manually start IB Gateway
   ```
5. **Verify:** Connection restored

**Prevention:** Enable auto-reconnect in IB connection manager

#### Severity 3: Model Degradation

**Symptoms:**
- Model health shows WARNING or CRITICAL
- Prediction confidence dropping
- Accuracy below threshold

**Immediate Actions:**
1. **Check Model Health:**
   ```bash
   python3 v3/model_health_monitor.py --check
   ```
2. **Review Predictions:**
   - Are predictions reasonable?
   - Confidence levels?
   - Zone distribution?
3. **Consider Retraining:**
   ```bash
   python3 v2/train_v3_models.py --asset SPY
   ```
4. **Fallback:** Use regime rules if model failed
5. **Document:** Log degradation event

**Prevention:** Monitor model health daily

#### Severity 4: High Correlation Risk

**Symptoms:**
- 3 positions all bullish or bearish
- Portfolio delta > 75
- Correlation warning triggered

**Immediate Actions:**
1. **Check Correlation:**
   ```bash
   python3 v3/correlation_manager.py --check
   ```
2. **Review Positions:**
   - Are all 3 assets aligned?
   - What is total delta?
3. **Action:**
   - Consider closing highest-risk position
   - Or skip new trades until alignment changes
4. **Document:** Log correlation event

**Prevention:** Correlation manager auto-adjusts position sizes

---

## Maintenance Tasks

### Daily Maintenance

**Time: 5:00 PM ET (after market close)**

1. **Review Logs:**
   ```bash
   grep ERROR v3/logs/v3.log
   grep WARNING v3/logs/v3.log
   ```

2. **Backup Database:**
   ```bash
   cp v3/database/trading.db v3/backups/trading_$(date +%Y%m%d).db
   ```

3. **Check Open Positions:**
   ```bash
   sqlite3 v3/database/trading.db "SELECT symbol, action, unrealized_pnl FROM positions WHERE exit_date IS NULL;"
   ```

4. **Update Model Performance:**
   ```bash
   python3 v3/model_health_monitor.py --update-outcomes
   ```

### Weekly Maintenance

**Day: Sunday (after market close)**

1. **Full Performance Report:**
   ```bash
   python3 v3/backtester.py --mode ml --start-date $(date -d 'monday last week' +%Y-%m-%d) --end-date $(date +%Y-%m-%d)
   ```

2. **Review Model Health:**
   ```bash
   python3 v3/model_health_monitor.py --check
   ```

3. **Check System Health:**
   ```bash
   python3 v3/ib_error_handler.py --summary 168
   ```

4. **Clean Old Logs:**
   ```bash
   find v3/logs -name "*.log" -mtime +30 -delete
   ```

5. **Review Assignment Risk:**
   ```bash
   python3 v3/assignment_risk_monitor.py --check
   ```

### Monthly Maintenance

**Day: First Saturday of month**

1. **Feature Correlation Analysis:**
   ```bash
   python3 v3/feature_correlation_analyzer.py --test
   ```

2. **Optimize Probability Thresholds:**
   ```bash
   python3 v3/probability_threshold_backtester.py --optimize SPY sharpe_ratio
   ```

3. **Validate Paper Trading Progress:**
   ```bash
   python3 v3/paper_trading_validator.py --check
   ```

4. **Database Optimization:**
   ```bash
   sqlite3 v3/database/trading.db "VACUUM;"
   sqlite3 v3/database/trading.db "ANALYZE;"
   ```

5. **Review System Capacity:**
   - Disk space usage
   - Memory usage trends
   - Log file sizes

### Quarterly Maintenance

**Each Quarter**

1. **Model Retraining:**
   ```bash
   python3 v2/train_v3_models.py --asset SPY
   python3 v2/train_v3_models.py --asset QQQ
   python3 v2/train_v3_models.py --asset IWM
   ```

2. **Walk-Forward Validation:**
   ```bash
   python3 v3/walk_forward_validator.py SPY 10
   ```

3. **Full System Audit:**
   - Review all components
   - Update documentation
   - Security review

4. **Performance Review:**
   - Compare vs targets
   - Identify improvement areas
   - Plan optimizations

---

## Troubleshooting

### Common Issues and Solutions

#### Issue: No Trades Executed

**Diagnosis:**
```bash
# Check if predictions generated
sqlite3 v3/database/trading.db "SELECT COUNT(*) FROM model_predictions WHERE date >= date('now');"

# Check if any trade signals
sqlite3 v3/database/trading.db "SELECT zone, COUNT(*) FROM model_predictions WHERE date >= date('now') GROUP BY zone;"
```

**Possible Causes:**
1. All predictions SIDEWAYS → No trades
2. Model not predicting strongly enough
3. Max positions already open
4. Trading blocked by risk management

**Solutions:**
1. Review prediction confidence levels
2. Lower probability thresholds if needed
3. Close existing positions if at max
4. Check risk limits

#### Issue: Poor Win Rate

**Diagnosis:**
```bash
# Check win rate by zone
sqlite3 v3/database/trading.db "
SELECT zone,
       COUNT(*) as total,
       SUM(CASE WHEN win_loss='WIN' THEN 1 ELSE 0 END) as wins,
       CAST(wins AS FLOAT)/COUNT(*) as win_rate
FROM trades
WHERE status='CLOSED'
GROUP BY zone;
"
```

**Possible Causes:**
1. Model accuracy degraded
2. Market regime change
3. Strike selection issues
4. Risk management too loose/tight

**Solutions:**
1. Check model health
2. Optimize probability thresholds
3. Review strike selection logic
4. Consider adjusting TP/SL levels

#### Issue: High Drawdown

**Diagnosis:**
```bash
# Calculate current drawdown
python3 -c "
import sqlite3
import pandas as pd
conn = sqlite3.connect('v3/database/trading.db')
trades = pd.read_sql_query('SELECT profit_loss FROM trades WHERE status=\"CLOSED\" ORDER BY exit_date', conn)
cumsum = trades['profit_loss'].cumsum()
running_max = cumsum.expanding().max()
drawdown = (cumsum - running_max).min()
print(f'Max Drawdown: \${drawdown:.2f}')
conn.close()
"
```

**Possible Causes:**
1. Multiple consecutive losers
2. Large position sizes
3. Market going against predictions
4. Stop losses not triggering

**Solutions:**
1. Reduce position sizes
2. Tighten stop losses
3. Check model accuracy
4. Consider pausing trading

---

## Emergency Procedures

### Emergency Shutdown

**When:**
- Critical system failure
- Uncontrollable losses
- Data integrity issues

**Steps:**

1. **Stop Trading Immediately:**
   ```bash
   # Kill scheduler
   pkill -f scheduler.py

   # Kill any active trade execution
   pkill -f execute_trades.py
   ```

2. **Close All Positions:**
   ```bash
   python3 v3/emergency_close_all_positions.py
   ```

3. **Disconnect from IB:**
   ```bash
   python3 -c "
   import asyncio
   from ib_async import IB
   async def disconnect():
       ib = IB()
       if ib.isConnected():
           await ib.disconnectAsync()
           print('✓ Disconnected from IB')
   asyncio.run(disconnect())
   "
   ```

4. **Backup Everything:**
   ```bash
   cp v3/database/trading.db v3/backups/emergency_$(date +%Y%m%d_%H%M%S).db
   tar -czf v3/emergency_backup_$(date +%Y%m%d_%H%M%S).tar.gz v3/ v2/
   ```

5. **Document Incident:**
   ```bash
   echo "EMERGENCY SHUTDOWN at $(date)" >> v3/logs/emergency.log
   echo "Reason: " >> v3/logs/emergency.log
   ```

### Manual Trade Cancellation

**When:**
- Need to cancel specific trades
- IB order stuck

**Steps:**

1. **Get Order ID:**
   ```bash
   sqlite3 v3/database/trading.db "SELECT * FROM trades WHERE status='OPEN' ORDER BY entry_date DESC LIMIT 5;"
   ```

2. **Connect to IB:**
   ```python
   from ib_async import IB
   ib = IB()
   await ib.connectAsync('127.0.0.1', 4002)
   ```

3. **Cancel Order:**
   ```python
   # Get open orders
   orders = ib.openOrders()

   # Cancel specific order
   for order in orders:
       if order.orderId == ORDER_ID:
           ib.cancelOrder(order)
           print(f"Cancelled order {ORDER_ID}")
   ```

### Database Recovery

**When:**
- Database corrupted
- Accidental data deletion

**Steps:**

1. **Stop All Processes:**
   ```bash
   pkill -f scheduler.py
   pkill -f monitor_positions.py
   ```

2. **Restore from Backup:**
   ```bash
   # Find latest backup
   ls -lt v3/backups/trading_*.db | head -1

   # Restore
   cp v3/backups/trading_LATEST.db v3/database/trading.db
   ```

3. **Verify Integrity:**
   ```bash
   sqlite3 v3/database/trading.db "PRAGMA integrity_check;"
   ```

4. **Restart Processes:**
   ```bash
   # Verify restore worked
   python3 v3/test_database.py

   # Resume normal operation
   python3 v3/scheduler.py &
   ```

---

## Communication Procedures

### Alert Notifications

**Configure alerts for:**

1. **System Down** (Severity 1)
   - Send immediately
   - Include timestamp, error message
   - Escalate if not resolved in 15 min

2. **Trading Halted** (Severity 2)
   - Send within 5 minutes
   - Include reason, impact
   - Document for post-mortem

3. **Degraded Performance** (Severity 3)
   - Send within 1 hour
   - Include metrics, trend
   - Plan for review

4. **Informational** (Severity 4)
   - Log only
   - Review in daily summary

### Incident Reporting

**Create Incident Report Template:**

```markdown
# Incident Report

**Date:** YYYY-MM-DD HH:MM:SS
**Severity:** 1-4
**Component:** System component name
**Reporter:** Your name

## Summary
Brief description of incident

## Impact
- Trading affected: Yes/No
- Positions affected: Number
- P&L impact: $Amount
- Data loss: Yes/No

## Timeline
- HH:MM: Incident detected
- HH:MM: Investigation started
- HH:MM: Resolution implemented
- HH:MM: Service restored

## Root Cause
What caused the incident

## Resolution
How it was fixed

## Prevention
What will prevent recurrence

## Lessons Learned
What was learned
```

---

## Appendix

### Useful Commands

```bash
# System status
python3 v3/status.py --full

# Quick health check
python3 v3/status.py --health

# View open positions
python3 v3/monitor_positions.py --list

# Force close position
python3 v3/close_position.py --position-id 123

# Model health
python3 v3/model_health_monitor.py --check

# Correlation check
python3 v3/correlation_manager.py --check

# Greeks verification
python3 v3/greeks_verifier.py --check-all

# Generate report
python3 v3/generate_daily_summary.py --report-type full
```

### Contact Information

**System Administrator:** [Your email/phone]
**IB Support:** https://www.interactivebrokers.com/en/support.php
**Documentation:** v3/README.md

---

**Remember:** When in doubt, prioritize capital preservation over profits.
