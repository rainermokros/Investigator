# V2 Paper Trading System - Operations Manual

## Complete Step-by-Step Guide

---

## 📋 Table of Contents

1. [Pre-Flight Checks](#1-pre-flight-checks)
2. [Monday Morning Routine](#2-monday-morning-routine)
3. [Daily Monitoring (Tue-Thu)](#3-daily-monitoring-tue-thu)
4. [Friday Close Routine](#4-friday-close-routine)
5. [Monthly Review](#5-monthly-review)
6. [After 3-6 Months](#6-after-3-6-months)
7. [Troubleshooting](#7-troubleshooting)

---

## 1. Pre-Flight Checks

### 1.1 Start IB Gateway (Paper Trading Mode)

**Every week before Monday trading:**

1. Open IB Gateway on your computer
2. Login with your paper trading account
3. Verify:
   - ✅ Account shows "Paper Trading"
   - ✅ Port 4002 is enabled
   - ✅ "ActiveX/Socket Clients" is checked
   - ✅ "Allow connections from localhost" is checked

**Test Connection:**
```bash
python3 v2/test_ib_connection.py
```

Expected output:
```
✅ Connected!
✅ Account: DU7017947
✅ QQQ Price: $622.21
```

---

### 1.2 Verify System Files

**Check these files exist:**
```bash
# Model file
ls -lh v2/wheel_binary_classifier_v2.pkl

# Features data
ls -lh features_with_wheel_targets.parquet

# Paper trades directory
ls -lh v2/paper_trades/
```

Expected: All files should exist.

---

### 1.3 Check Current Positions

```bash
python3 v2/daily_monitor_multi_dte.py --summary
```

Note: How many positions are currently open? (This week you'll add 5 more)

---

## 2. Monday Morning Routine

### 2.1 Update Database with Current Market Data

**Every Monday morning (before market open):**

```bash
python pipeline.py --update-db
```

**What This Does:**
1. Fetches new market data from TWS/IB Gateway
2. Updates the SQLite database (`db/sentiment_data.db`)
3. Generates `final_features_all_targets.parquet` from the database
4. Generates `pca_features_all_targets.parquet` using PCA transformation

**Why This Step Is Critical:**
- The V2 model needs fresh market data to make accurate predictions
- Features like price changes, volatility, sentiment indicators must be current
- Without this step, the model would use stale data from previous weeks

**Expected Output:**
```
============================================================
SENTIMENT DATA PIPELINE
============================================================
Started at: 2025-01-13 08:00:00

============================================================
STEP 0: Checking database
============================================================
✓ Database found: db/sentiment_data.db
  Tables: market_data, sentiment_data, features

============================================================
STEP 1: Updating database with new data from TWS
============================================================
Running: tws_data_fetcher.py
Started at: 2025-01-13 08:00:05
[... data fetching progress ...]
✓ STEP 1: Updating database with new data from TWS completed successfully

============================================================
STEP 2: Generating final_features_all_targets.parquet
============================================================
Running: fgh.py
Started at: 2025-01-13 08:05:00
[... feature generation progress ...]
✓ STEP 2: Generating final_features_all_targets.parquet completed successfully
✓ Input file found: final_features_all_targets.parquet (45.2 MB)

============================================================
STEP 3: Generating pca_features_all_targets.parquet
============================================================
Running: create_pca_features_all_targets.py
Started at: 2025-01-13 08:06:00
[... PCA transformation progress ...]
✓ STEP 3: Generating pca_features_all_targets.parquet completed successfully
✓ Input file found: pca_features_all_targets.parquet (12.8 MB)

============================================================
PIPELINE COMPLETED SUCCESSFULLY
============================================================
Finished at: 2025-01-13 08:07:00

Output files:
  • final_features_all_targets.parquet
  • pca_features_all_targets.parquet

Database: db/sentiment_data.db

✓ Ready for the next step!
```

**Troubleshooting:**
- If IB Gateway is not running, start it first
- If TWS connection fails, run: `python3 v2/test_ib_connection.py`
- If database update fails, you can skip it with: `python pipeline.py --skip-fetch`
- This regenerates features from existing data (not recommended for weekly trading)

---

### 2.2 Test IB Connection

**Verify IB Gateway is connected:**

```bash
python3 v2/test_ib_connection.py
```

Expected output:
```
✅ Connected!
✅ Account: DU7017947
✅ QQQ Price: $622.21
```

---

### 2.3 Execute Multi-DTE Trades

**Every Monday morning (before market open):**

```bash
python3 v2/monday_multi_dte.py
```

**What This Does:**
1. Loads your V2 binary model
2. Gets current week's features (from updated database)
3. Makes prediction
4. Determines zone (STRONG_UP, SIDEWAYS, STRONG_DOWN)
5. Opens 5 paper trades with different DTEs (60, 45, 30, 15, 5 days)

**Expected Output:**
```
======================================================================
V2 MULTI-DTE PAPER TRADE EXECUTOR
======================================================================

Date: 2025-01-13
Time: 09:00:00

1. Loading V2 binary model...
   ✓ Model loaded
   ✓ Classes: ['DOWN', 'UP']

2. Getting current week's features...
   ✓ Features loaded
   ✓ Date: 2025-01-10

3. Aligning features with model...
   ✓ Feature shape: (1, 50)

4. Making prediction...
   ✓ Prediction complete
   P(DOWN) = 15.0%
   P(UP) = 85.0%

5. Determining trading zone...
   Zone: STRONG_UP
   Action: SELL_PUT
   Reason: Strong UP: 85.0% ≥ 70%

======================================================================
EXECUTING MULTI-DTE TRADES
======================================================================

Current QQQ Price: $622.21
Probability UP: 85.0%
Zone: STRONG_UP
Action: SELL_PUT

Will open 5 trades with DTE: [60, 45, 30, 15, 5]

──────────────────────────────────────────────────────────────────────
Trade 1/5: DTE = 60 days
──────────────────────────────────────────────────────────────────────
✓ Trade opened: trade_20250113_090001
   DTE: 60
   Strike: $600.25
   Delta: 0.32

──────────────────────────────────────────────────────────────────────
Trade 2/5: DTE = 45 days
──────────────────────────────────────────────────────────────────────
✓ Trade opened: trade_20250113_090002
   DTE: 45
   Strike: $602.50
   Delta: 0.31

──────────────────────────────────────────────────────────────────────
Trade 3/5: DTE = 30 days
──────────────────────────────────────────────────────────────────────
✓ Trade opened: trade_20250113_090003
   DTE: 30
   Strike: $605.12
   Delta: 0.29

──────────────────────────────────────────────────────────────────────
Trade 4/5: DTE = 15 days
──────────────────────────────────────────────────────────────────────
✓ Trade opened: trade_20250113_090004
   DTE: 15
   Strike: $608.05
   Delta: 0.27

──────────────────────────────────────────────────────────────────────
Trade 5/5: DTE = 5 days
──────────────────────────────────────────────────────────────────────
✓ Trade opened: trade_20250113_090005
   DTE: 5
   Strike: $610.85
   Delta: 0.26

======================================================================
TRADES OPENED SUMMARY
======================================================================

Trade ID                           DTE    Strike     Delta
──────────────────────────────────────────────────────────────────────
trade_20250113_090001              60     $600.25    0.32
trade_20250113_090002              45     $602.50    0.31
trade_20250113_090003              30     $605.12    0.29
trade_20250113_090004              15     $608.05    0.27
trade_20250113_090005              5      $610.85    0.26

✓ 5 trades opened successfully
```

### 2.2 Verify Trades Were Logged

```bash
cat v2/paper_trades/trading_log.txt | tail -20
```

Expected: You should see the 5 new trades logged.

### 2.3 Check Current Status

```bash
python3 v2/daily_monitor_multi_dte.py --summary
```

Expected: Total trades increased by 5.

---

## 3. Daily Monitoring (Tue-Thu)

### 3.1 Check All Positions

**Every Tuesday, Wednesday, Thursday:**

```bash
python3 v2/daily_monitor_multi_dte.py
```

**What This Does:**
- Shows all open positions grouped by DTE
- Displays current price vs entry price
- Warns if positions are in trouble
- Shows which positions expire soon

**Expected Output:**
```
======================================================================
OPEN POSITIONS - GROUPED BY DTE
======================================================================

Current QQQ Price: $625.50
Total Open Positions: 25

──────────────────────────────────────────────────────────────────────
DTE 5 DAYS - 5 position(s)
──────────────────────────────────────────────────────────────────────

trade_20250113_090005
   Action: SELL_PUT | Zone: STRONG_UP
   Entry: 2025-01-13 | DTE: 5
   Entry Price: $622.21
   Current Price: $625.50
   Change: +$3.29 (+0.5%)
   Strike: $610.85
   Breakeven: $604.74
   Delta: 0.26
   ✓ Price above strike (good for PUT seller)
   Days Held: 2
   🔔 Expiration in 3 days

[... 4 more DTE 5 positions ...]

──────────────────────────────────────────────────────────────────────
DTE 30 DAYS - 8 position(s)
──────────────────────────────────────────────────────────────────────

[... 8 positions ...]

======================================================================
```

### 3.2 What to Look For

**✅ Good Signs:**
- Price moving in expected direction
- For SELL_PUT: Price above strike
- For SELL_CALL: Price below strike
- For IRON_CONDOR: Price within range

**⚠️ Warning Signs:**
- Price moving against you
- Approaching breakeven
- Delta increasing (getting ITM)
- Stop loss approaching

**🔔 Action Items:**
- Positions expiring this week
- Positions that hit stop loss
- Positions at take profit

---

## 4. Friday Close Routine

### 4.1 Close Expiring Positions

**Every Friday:**

```bash
python3 v2/daily_monitor_multi_dte.py --close
```

**What This Does:**
- Lists all open positions
- Shows estimated P/L for each
- Allows you to select which to close
- Logs results to trades.json

**Expected Interaction:**
```
======================================================================
CLOSE POSITION - SELECT BY DTE
======================================================================

Current QQQ Price: $625.50

DTE 5:
  1. trade_20250113_090005
     SELL_PUT | Entry: $622.21 | Change: +0.5%

DTE 15:
  2. trade_20250106_090004
     SELL_PUT | Entry: $620.50 | Change: +0.8%

[... more positions ...]

Which position to close? (1-25)
> 1

──────────────────────────────────────────────────────────────────────
Closing: trade_20250113_090005
   DTE: 5
   Action: SELL_PUT
   Entry Price: $622.21
   Current Price: $625.50

Estimated Result: WIN
Estimated P/L: +75.0%

Accept estimated result? (Y/N):
> y

✓ Closed trade_20250113_090005: WIN (+75.0%)

[DTE PERFORMANCE COMPARISON SHOWN]
```

### 4.2 Review Updated DTE Performance

After closing positions, the system automatically shows updated DTE comparison:
```
DTE PERFORMANCE COMPARISON
======================================================================

DTE    Total  Closed  Wins  Losses  Win Rate   Avg Profit
─────────────────────────────────────────────────────────────────
5        18     18     14    4      77.8%      +43.5%
15       15     12     9     3      75.0%      +38.2%
30       15     10     8     2      80.0%      +42.0%
45       12      6     4     2      66.7%      +25.0%
60       10      3     2     1      66.7%      +15.0%
```

### 4.3 Weekly Summary

```bash
python3 v2/daily_monitor_multi_dte.py --summary
```

Shows:
- Total trades (closed + open)
- Overall win rate
- Total return
- DTE breakdown

---

## 5. Monthly Review

### 5.1 Run Full Analysis

**Once per month:**

```bash
python3 v2/analyze_paper_trades.py
```

**What This Shows:**
```
======================================================================
PAPER TRADING ANALYSIS
======================================================================

📊 OVERALL PERFORMANCE
   Days in Test: 45
   Start Date: 2024-12-01
   Total Trades: 25
   Closed Trades: 18
   Open Positions: 7

📈 PERFORMANCE
   Wins: 14 | Losses: 4
   Win Rate: 77.8%
   Avg Profit/Trade: +42.5%
   Total Profit: +765.0%
   Sharpe Ratio: 1.8

──────────────────────────────────────────────────────────────────────
PERFORMANCE BY ZONE
──────────────────────────────────────────────────────────────────────

STRONG_UP:
   Trades: 8
   Win Rate: 75.0%
   Avg Profit: +38.0%

SIDEWAYS:
   Trades: 7
   Win Rate: 85.7%
   Avg Profit: +50.0%

STRONG_DOWN:
   Trades: 3
   Win Rate: 66.7%
   Avg Profit: +30.0%

──────────────────────────────────────────────────────────────────────
PERFORMANCE BY DTE
──────────────────────────────────────────────────────────────────────

DTE 5:
   Trades: 8
   Win Rate: 87.5%
   Avg Profit: +48.0%

DTE 30:
   Trades: 6
   Win Rate: 83.3%
   Avg Profit: +52.0%

[... more DTEs ...]

======================================================================
```

### 5.2 Export to CSV for Excel

The analysis automatically exports CSV files:
```bash
ls -lh v2/paper_trades/analysis_*.csv
```

Open in Excel for custom charts and analysis.

### 5.3 Check Progress Toward Production Goal

**Criteria to Track:**

| Metric | Current | Goal (50 trades) |
|--------|---------|------------------|
| Total Trades | 25 | 50+ |
| Days in Test | 45 | 90+ |
| Win Rate | 77.8% | >55% |
| Total Return | +765% | Positive |
| Sharpe Ratio | 1.8 | >1.0 |
| SIDEWAYS Zone | 85.7% | >65% |

**Current Status:**
- ✅ Win rate above target
- ✅ Sharpe ratio above target
- ⏳ Need more trades (25/50)
- ⏳ Need more time (45/90 days)

---

## 6. After 3-6 Months

### 6.1 Run Production Readiness Assessment

**After 50+ closed trades:**

```bash
python3 v2/analyze_paper_trades.py --production
```

**Expected Output:**
```
======================================================================
PRODUCTION READINESS ASSESSMENT
======================================================================

Score: 85/100
Status: READY

✅ All criteria met!

RECOMMENDATIONS:
✅ Strategy is ready for production trading!
   Consider starting with small position sizes (0.5x)
   and gradually increasing as you gain confidence.

OPTIMAL SETTINGS IDENTIFIED:
- DTE for STRONG_UP: 30 days
- DTE for SIDEWAYS: 45 days
- DTE for STRONG_DOWN: 15 days

EXPECTED PERFORMANCE:
- Win Rate: ~75-80%
- Monthly Return: +8-10%
- Max Drawdown: -15%
```

### 6.2 Make Go/No-Go Decision

**Score 80-100: GO FOR PRODUCTION**
- Start with 0.5x position size
- Use optimal DTEs identified
- Monitor emotional responses
- Increase to 1x over 2-3 months

**Score 60-79: IMPROVE NEEDED**
- Continue paper trading
- Address issues identified
- Re-assess in 3 months

**Score < 60: NOT READY**
- Continue paper trading
- Fix major issues
- Consider model retraining

---

## 7. Troubleshooting

### 7.1 IB Gateway Not Connecting

**Error:**
```
❌ Connection failed
```

**Solutions:**
1. Check IB Gateway is running
2. Verify port 4002 is enabled:
   - Open IB Gateway
   - Click Configure → API → Settings
   - Check "Socket Port" = 4002
3. Verify "ActiveX/Socket Clients" is checked
4. Restart IB Gateway

**Test:**
```bash
python3 v2/test_ib_connection.py
```

---

### 7.2 Model Not Found

**Error:**
```
✗ Error loading model: wheel_binary_classifier_v2.pkl
```

**Solution:**
```bash
# Train the model first
python3 v2/train_xgboost_binary.py
```

---

### 7.3 No Current Price

**Error:**
```
✗ Failed to fetch QQQ price
```

**Solutions:**
1. Check internet connection
2. Try yfinance directly:
   ```bash
   python3 -c "import yfinance as yf; print(yf.Ticker('QQQ').info['currentPrice'])"
   ```
3. If market is closed, it uses last close price (normal)

---

### 7.4 Trade Not Logging

**Error:**
```
Error saving trade
```

**Solutions:**
1. Check directory exists:
   ```bash
   mkdir -p v2/paper_trades
   ```
2. Check write permissions
3. Check disk space

---

### 7.5 Zone is NO_TRADE

**Message:**
```
⚠ NO TRADE - Low confidence zone
```

**This is Normal!** It means:
- Model probability is 30-40% or 60-70%
- These zones have poor historical accuracy
- Strategy says: stay in cash this week

**What to Do:**
- Wait for next week
- Better to sit out than trade with low odds

**Override (not recommended):**
```bash
python3 v2/monday_multi_dte.py --force
```

---

## 📅 Complete Weekly Schedule

### Monday (9:00 AM - Before Market Open):
```bash
# 1. Start IB Gateway (if not running)

# 2. Update database with current market data (CRITICAL!)
python pipeline.py --update-db

# 3. Test connection
python3 v2/test_ib_connection.py

# 4. Execute 5 paper trades
python3 v2/monday_multi_dte.py

# 5. Verify trades logged
cat v2/paper_trades/trading_log.txt | tail -20
```

### Tuesday (9:00 AM):
```bash
# Monitor positions
python3 v2/daily_monitor_multi_dte.py

# Check for warnings
# Note positions approaching expiry
```

### Wednesday (9:00 AM):
```bash
# Monitor positions
python3 v2/daily_monitor_multi_dte.py

# Same as Tuesday
```

### Thursday (9:00 AM):
```bash
# Monitor positions
python3 v2/daily_monitor_multi_dte.py

# Check which positions expire tomorrow
```

### Friday (9:00 AM - Before Market Close):
```bash
# Close expiring positions
python3 v2/daily_monitor_multi_dte.py --close

# Review DTE performance
python3 v2/daily_monitor_multi_dte.py --summary
```

### Monthly (1st of Month):
```bash
# Full analysis
python3 v2/analyze_paper_trades.py

# Export to CSV
python3 v2/daily_monitor_multi_dte.py --summary

# Review progress
# Check if closer to production goal
```

---

## 🎯 Quick Reference Card

### Weekly Commands:
```bash
# Monday (Complete workflow)
python pipeline.py --update-db              # Update database first!
python3 v2/test_ib_connection.py           # Test connection
python3 v2/monday_multi_dte.py             # Execute 5 trades

# Tue-Thu
python3 v2/daily_monitor_multi_dte.py

# Friday
python3 v2/daily_monitor_multi_dte.py --close

# Anytime
python3 v2/daily_monitor_multi_dte.py --summary
```

### Analysis Commands:
```bash
# Quick status
python3 v2/daily_monitor_multi_dte.py --summary

# Full analysis
python3 v2/analyze_paper_trades.py

# By zone
python3 v2/analyze_paper_trades.py --by-zone

# By DTE
python3 v2/analyze_paper_trades.py --by-dte

# Production assessment
python3 v2/analyze_paper_trades.py --production
```

### Testing Commands:
```bash
# Test IB connection
python3 v2/test_ib_connection.py

# View trades
cat v2/paper_trades/trades.json

# View log
cat v2/paper_trades/trading_log.txt
```

---

## ✅ Pre-Trade Checklist

### Before Running Monday Script:

- [ ] IB Gateway is running (Paper Trading mode)
- [ ] Port 4002 is enabled
- [ ] **Database updated with current market data** (`python pipeline.py --update-db`)
- [ ] Connection test successful
- [ ] Model file exists
- [ ] Features file exists (`final_features_all_targets.parquet` and `pca_features_all_targets.parquet`)
- [ ] Weekend passed (trading on Monday)

### Before Closing Position:

- [ ] Checked current price
- [ ] Verified estimated result
- [ ] Confirmed trade is ready to close
- [ ] Result looks reasonable

---

## 📞 Emergency Procedures

### If You Make a Mistake:

**Mistake: Closed wrong position**
```bash
# Trades are in v2/paper_trades/trades.json
# You can manually edit the JSON to reopen a trade
# Change "status": "CLOSED" to "status": "OPEN"
# Clear exit_date, exit_price, result, profit_loss_pct
```

**Mistake: Wrong DTE used**
```bash
# No problem! Just note it in the trade's "notes" field
# The analysis will still work - it groups by actual DTE used
```

**Mistake: System crashed**
```bash
# All data is saved in v2/paper_trades/
# Just restart from where you left off
# No data is lost
```

---

## 🎯 Success Indicators

### Week 1:
- [ ] Successfully opened 5 trades
- [ ] All trades logged to trades.json
- [ ] Can view positions with daily monitor

### Month 1:
- [ ] 20-25 trades total
- [ ] 10-15 trades closed
- [ ] Can see DTE performance comparison

### Month 3:
- [ ] 60-75 trades total
- [ ] 40-50 trades closed
- [ ] Clear DTE winner emerging
- [ ] Win rate stabilizing

### Month 6:
- [ ] 120+ trades total
- [ ] 50+ trades closed per DTE
- [ ] Production decision possible
- [ ] Optimal settings identified

---

## 📚 Related Documentation

- `v2/QUICKSTART.md` - Quick start guide
- `v2/PAPER_TRADING_README.md` - Paper trading guide
- `v2/MULTI_DTE_GUIDE.md` - Multi-DTE testing guide
- `v2/DATA_SUMMARY.md` - What data we save
- `v2/OPERATIONS_MANUAL.md` - **THIS FILE**

---

## ✅ You're Ready!

**Follow this manual and you'll successfully:**
1. ✅ Open 5 trades per week
2. ✅ Monitor all positions
3. ✅ Close positions at expiry
4. ✅ Collect 3-6 months of data
5. ✅ Make production decision
6. ✅ Start trading with real money (confidently!)

**Good luck! 🚀**
