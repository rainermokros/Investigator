# 📅 V4 Trading Bot - Tomorrow's Schedule

## 🌅 Pre-Market (Before 9:30 AM ET)

### 8:00 AM - One-Command Startup! 🚀
```bash
cd /home/bigballs/project/bot
bash start_trading_day.sh
```

**This automated script does everything:**
- ✅ Checks IB Gateway is running
- ✅ Updates market data
- ✅ Generates ML predictions
- ✅ Starts Streamlit dashboard

### Manual Steps (If Needed)

**8:00 AM** - Verify IB Gateway
- Make sure TWS/IB Gateway is running on port 4002
- Paper Trading account

**8:15 AM** - Update Market Data
```bash
python3 v4/scripts/refresh_market_data.py --update-db
```

**8:30 AM** - Generate ML Predictions
```bash
python3 v4/ml/run_production_pipeline.py
```

**9:00 AM** - Start Dashboard
```bash
streamlit run v4/dashboard/app.py
```
Open browser: http://localhost:8501

---

## 📊 Market Open (9:30 AM ET)

### 9:30 AM - Review & Execute

1. **Review Planned Orders**
   - Go to "📋 Planned Orders" page
   - Check what ML recommends
   - Review confidence levels

2. **Execute Strategies**
   - Click "⚡ Execute All Strategies"
   - Verify "📝 Paper Trading Mode" is CHECKED
   - Wait for results

3. **Start Monitoring** (New Terminal)
```bash
python3 v4/scripts/monitor_tp_sl.py --force
```

---

## ⏰ During Market Hours (9:30 AM - 4:00 PM ET)

### Monitor Positions
- **Dashboard**: "💼 Open Strategies" page
- Check P&L, Greeks, TP/SL status
- Monitoring auto-closes positions at TP/SL

---

## 🌙 End of Day (4:00 PM ET)

### One-Command Shutdown! 🌙
```bash
bash stop_trading_day.sh
```

**This stops:**
- Streamlit dashboard
- Monitoring script
- All background processes

---

## 📝 Quick Reference Commands

### ML Pipeline
```bash
# Generate predictions
python3 v4/ml/run_production_pipeline.py

# Update market data
python3 v4/scripts/refresh_market_data.py --update-db
```

### Dashboard
```bash
# Start dashboard
streamlit run v4/dashboard/app.py

# Access at: http://localhost:8501
```

### Monitoring
```bash
# Start monitoring
python3 v4/scripts/monitor_tp_sl.py --force

# Or run in background
nohup python3 v4/scripts/monitor_tp_sl.py --force > /tmp/monitor.log 2>&1 &
```

### Manual Strategy Execution
```bash
# Dry run (no execution)
python3 v4/scripts/execute_ml_strategies.py --dry-run

# Paper trading execution
python3 v4/scripts/execute_ml_strategies.py --paper-trading
```

---

## 📁 Important Files

### Startup/Shutdown Scripts
- `start_trading_day.sh` - Automated startup
- `stop_trading_day.sh` - Automated shutdown

### Database
- `db/sentiment_data.db` - Main database
  - `market_data` table (1.8M rows) - HOLY, don't touch!
  - `daily_predictions` - Today's ML predictions
  - `option_legs` - Your orders
  - `strategy_executions` - Your strategies

### Configuration
- `v4/config.py` - Bot configuration
- IB Gateway: Port 4002 (Paper Trading)

---

## ✅ Ready for Tomorrow!

**At 8:00 AM ET tomorrow, just run:**
```bash
cd /home/bigballs/project/bot
bash start_trading_day.sh
```

**Everything else is automated!** 🎯
