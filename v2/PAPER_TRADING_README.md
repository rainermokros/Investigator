# V2 Paper Trading System - Forward Testing Guide

## 🎯 Purpose

**Forward test (not backtest)** your V2 Binary Strategy with **real market data** over 3-6 months to make production decisions.

Since we don't have historical options pricing data, we collect **real-time data going forward** and analyze it to determine if the strategy is ready for live trading.

---

## 📋 What You Need

1. ✅ Trained V2 binary model (`v2/wheel_binary_classifier_v2.pkl`)
2. ✅ Current features data (`features_with_wheel_targets.parquet`)
3. ✅ yfinance installed (for QQQ price) ✓ Already installed
4. ✅ 3-6 months of patience (real-time data collection)

---

## 🚀 Quick Start

### Week 1 - Monday Morning (Execute First Trade)

```bash
# Execute paper trade based on model prediction
python3 v2/monday_paper_trade.py
```

**What happens:**
1. Loads V2 binary model
2. Makes prediction for current week
3. Determines zone (STRONG_UP, SIDEWAYS, etc.)
4. Executes paper trade with 21-day DTE (default)
5. Logs trade to `v2/paper_trades/trades.json`

**Output:**
```
✓ PREDICTION: UP probability = 85%
✓ ZONE: STRONG_UP
✓ ACTION: SELL_PUT
✓ DTE: 21 days
✓ Strike: $609.30

Trade ID: trade_20250113_090000
```

---

### Week 1 - Tuesday to Thursday (Monitor)

```bash
# Check open positions
python3 v2/daily_monitor.py
```

**What happens:**
- Shows current QQQ price vs. entry price
- Checks if price is near your strikes
- Warns if position is in trouble
- Calculates unrealized P/L

**Output:**
```
Open Positions: 1

Trade: trade_20250113_090000
Action: SELL_PUT
Entry: $620.47
Current: $625.30 (+$4.83, +0.8%)
Strike: $609.30
Breakeven: $603.21

✓ Price above strike (good for PUT seller)
```

---

### Week 1 - Friday (Close Position)

```bash
# Close positions interactively
python3 v2/daily_monitor.py --close
```

**What happens:**
1. Lists all open positions
2. Shows entry vs. current price
3. Estimates result (WIN/LOSS) based on price movement
4. Allows you to accept or adjust
5. Logs result and updates statistics

**Output:**
```
Which position to close?
1. trade_20250113_090000

Estimated Result: WIN
Estimated P/L: +80.0%

Accept estimated result? (Y/N): Y

✓ Closed: trade_20250113_090000
Result: WIN
P/L: +80.0%
```

---

### Week 2+ - Repeat

Every Monday:
```bash
python3 v2/monday_paper_trade.py
```

Every Tuesday-Thursday:
```bash
python3 v2/daily_monitor.py
```

Every Friday:
```bash
python3 v2/daily_monitor.py --close
```

---

## 📊 Check Progress Anytime

```bash
# View current status
python3 v2/daily_monitor.py --summary

# View detailed analysis
python3 v2/analyze_paper_trades.py
```

---

## 📈 After 3-6 Months - Make Production Decision

```bash
# Full analysis with production readiness assessment
python3 v2/analyze_paper_trades.py --production
```

**Output:**
```
PRODUCTION READINESS ASSESSMENT
================================

Score: 85/100
Status: READY

✅ All criteria met!

RECOMMENDATIONS:
✅ Strategy is ready for production trading!
   Consider starting with small position sizes (0.5x)
   and gradually increasing as you gain confidence.
```

---

## 📁 Data Structure

All data saved in `v2/paper_trades/`:

```
v2/paper_trades/
├── trades.json              # All trades (open + closed)
├── current_positions.json   # Currently open positions
├── trading_log.txt          # Human-readable log
├── trades_summary_YYYYMMDD.csv  # Weekly CSV exports
└── analysis_YYYYMMDD.csv    # Analysis exports
```

**Trade Record Structure:**
```json
{
  "trade_id": "trade_20250113_090000",
  "entry_date": "2025-01-13",
  "entry_time": "09:00:00",
  "current_price": 620.47,
  "prob_up": 0.85,
  "zone": "STRONG_UP",
  "action": "SELL_PUT",
  "dte": 21,
  "expiration_date": "2025-02-03",
  "strikes": {
    "strike_price": 609.30,
    "otm_percentage": 0.018,
    "expected_delta": 0.28
  },
  "status": "OPEN",  # or "CLOSED"
  "exit_date": null,
  "exit_price": null,
  "days_held": 0,
  "profit_loss_pct": 0.0,
  "result": null  # "WIN" or "LOSS"
}
```

---

## 🎯 Production Decision Criteria

After 3-6 months, the system checks:

| Criteria | Threshold | Why |
|----------|-----------|-----|
| Minimum Trades | 50+ | Statistical significance |
| Minimum Duration | 90 days | 3+ months of data |
| Win Rate | > 55% | Better than random |
| Total Return | Positive | Actually profitable |
| Sharpe Ratio | > 1.0 | Good risk-adjusted returns |
| SIDEWAYS Zone | > 65% | Match backtest expectations |

**Scoring:**
- **Score 80-100**: READY for production
- **Score 60-79**: Needs improvement
- **Score < 60**: Not ready

---

## 🔧 Advanced Options

### Specify Different DTE

```bash
# Use 30-day options instead of 21-day
python3 v2/monday_paper_trade.py --dte 30
```

### Force Trade in Low Confidence Zones

```bash
# Override NO_TRADE zone (not recommended)
python3 v2/monday_paper_trade.py --force
```

### Manual Trade Entry

```bash
# Manually log a trade
python3 v2/paper_trader.py \
  --action execute \
  --prob-up 0.85 \
  --zone STRONG_UP \
  --action-type SELL_PUT \
  --dte 21
```

### Manual Position Close

```bash
# Manually close a position
python3 v2/paper_trader.py \
  --action close \
  --trade-id trade_20250113_090000 \
  --exit-price 625.30 \
  --result WIN \
  --profit 80.0
```

---

## 📊 Analysis Examples

### Quick Status Check

```bash
python3 v2/daily_monitor.py --summary
```

**Output:**
```
PAPER TRADING STATUS
======================================================================

📊 OVERALL STATISTICS
   Days in Test: 45
   Start Date: 2024-12-01
   Total Trades: 8
   Open Positions: 1
   Closed Trades: 7

📈 PERFORMANCE
   Wins: 5 | Losses: 2
   Win Rate: 71.4%
   Avg Profit/Trade: +42.5%
   Total Profit: +297.5%
```

### Detailed Analysis by Zone

```bash
python3 v2/analyze_paper_trades.py --by-zone
```

**Output:**
```
PERFORMANCE BY ZONE
======================================================================

STRONG_UP:
   Trades: 3
   Win Rate: 66.7%
   Avg Profit: +35.0%
   Total Profit: +105.0%

SIDEWAYS:
   Trades: 3
   Win Rate: 100.0%
   Avg Profit: +65.0%
   Total Profit: +195.0%

STRONG_DOWN:
   Trades: 1
   Win Rate: 0.0%
   Avg Profit: -100.0%
   Total Profit: -100.0%
```

### Detailed Analysis by DTE

```bash
python3 v2/analyze_paper_trades.py --by-dte
```

**Output:**
```
PERFORMANCE BY DTE
======================================================================

DTE 21 days:
   Trades: 7
   Win Rate: 71.4%
   Avg Profit: +42.5%

DTE 30 days:
   Trades: 1
   Win Rate: 0.0%
   Avg Profit: -100.0%
```

---

## 📅 Weekly Workflow Summary

| Day | Action | Command |
|-----|--------|---------|
| **Monday** | Execute new trade | `python3 v2/monday_paper_trade.py` |
| **Tuesday** | Monitor positions | `python3 v2/daily_monitor.py` |
| **Wednesday** | Monitor positions | `python3 v2/daily_monitor.py` |
| **Thursday** | Monitor positions | `python3 v2/daily_monitor.py` |
| **Friday** | Close positions | `python3 v2/daily_monitor.py --close` |
| **Anytime** | Check status | `python3 v2/daily_monitor.py --summary` |
| **Monthly** | Analyze progress | `python3 v2/analyze_paper_trades.py` |
| **After 3-6 mo** | Production decision | `python3 v2/analyze_paper_trades.py --production` |

---

## 🎓 Tips for Success

### 1. Be Consistent
- Execute trades every Monday (market conditions permitting)
- Monitor positions regularly
- Close positions on Friday

### 2. Track Everything
- Don't skip weeks
- Log all trades accurately
- Review monthly summaries

### 3. Be Patient
- Need 50+ trades for statistical significance
- This takes 3-6 months of weekly trading
- Don't rush to production

### 4. Analyze by Zone
- SIDEWAYS zone should have ~72% win rate
- STRONG zones are less tested
- Identify which zones work best

### 5. Optimize DTE
- Start with 21-day DTE
- Try different DTE values (10, 30, 45)
- Use `--by-dte` analysis to find optimal

### 6. Review Regularly
- Check status monthly
- Identify patterns
- Adjust strategy if needed

---

## ⚠️ Important Notes

### We're Forward Testing, NOT Backtesting

**Why?**
- We don't have historical options pricing data
- Can't simulate realistic option premiums
- Need real market data for accurate results

**What this means:**
- Takes 3-6 months to collect data
- Can't test strategies instantly
- Must wait for real market conditions

### Paper Trading ≠ Live Trading

**What paper trading shows:**
- Win rate by zone
- Profit/loss patterns
- Strategy logic validity

**What paper trading DOESN'T show:**
- Slippage from bid-ask spreads
- Emotional decision making
- Partial fills
- Assignment risk

### Transition to Production

When ready (score ≥ 80):
1. Start with **0.5x position size**
2. Monitor emotional responses
3. Gradually increase to 1x over 2-3 months
4. Keep paper trading alongside (for comparison)

---

## 📞 Troubleshooting

### "No current price"
```bash
# Check yfinance is working
python3 v2/price_fetcher.py
```

### "Model not found"
```bash
# Train the model first
python3 v2/train_xgboost_binary.py
```

### "No trades yet"
```bash
# Execute first trade
python3 v2/monday_paper_trade.py
```

### "Zone is NO_TRADE"
- This is normal for low confidence zones (30-40%, 60-70%)
- Stay in cash - don't force trades
- Wait for clearer signals

---

## 📁 Files Created/Modified

### Core System:
- `v2/paper_trader.py` - Paper trading engine
- `v2/monday_paper_trade.py` - Monday executor
- `v2/daily_monitor.py` - Daily monitoring
- `v2/analyze_paper_trades.py` - Analysis tool

### Data Directory (auto-created):
- `v2/paper_trades/trades.json`
- `v2/paper_trades/current_positions.json`
- `v2/paper_trades/trading_log.txt`

### Documentation:
- `v2/PAPER_TRADING_README.md` - This file

---

## 🎯 Next Steps

### Week 1:
1. ✅ Run `python3 v2/monday_paper_trade.py`
2. ✅ Monitor with `python3 v2/daily_monitor.py`
3. ✅ Close with `python3 v2/daily_monitor.py --close`

### Month 1:
- Execute 4-5 trades
- Check progress: `python3 v2/analyze_paper_trades.py`
- Review zones and DTE performance

### Month 3:
- Should have ~15 trades
- More meaningful statistics
- Identify early patterns

### Month 6:
- Should have ~30 trades
- Full production assessment
- Make go/no-go decision

---

**Happy Paper Trading! 📈**

Remember: The goal is to collect **real data** over time, not to rush to production.
Quality data > fast decisions.

Generated: 2025-01-09
Version: V2 Paper Trading System
