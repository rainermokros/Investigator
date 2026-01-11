# V2 Strategy - Quick Start Guide

## You Have 3 Options Now

### Option 1: Test Strike Selection (Immediate)
```bash
# See how probability-based strikes work
python3 v2/demo_strike_calculation.py

# Test different DTE values
python3 v2/demo_dte_selection.py
```

### Option 2: Start Paper Trading (Recommended)
```bash
# Monday morning - Execute first paper trade
python3 v2/monday_paper_trade.py

# Check status
python3 v2/daily_monitor.py --summary

# Friday - Close position
python3 v2/daily_monitor.py --close
```

### Option 3: View Current System Status
```bash
# View V2 prediction (no trade)
python3 v2/predict_binary_optimized.py

# View DTE analysis
python3 v2/backtest_dte_impact.py
```

---

## What to Do This Week

### Monday Morning:
```bash
# 1. Execute paper trade
python3 v2/monday_paper_trade.py

# This will:
# - Load V2 model
# - Make prediction
# - Determine zone/action
# - Execute paper trade
# - Log everything
```

### Tuesday-Thursday:
```bash
# 2. Monitor position
python3 v2/daily_monitor.py
```

### Friday:
```bash
# 3. Close position
python3 v2/daily_monitor.py --close
```

### Repeat for 3-6 Months!

---

## Files You Can Use Now

| File | Purpose | When to Use |
|------|---------|-------------|
| `v2/monday_paper_trade.py` | Execute weekly trades | Monday mornings |
| `v2/daily_monitor.py` | Monitor/close positions | Tue-Fri |
| `v2/analyze_paper_trades.py` | Analyze progress | Monthly |
| `v2/demo_strike_calculation.py` | See strike selection | Anytime |
| `v2/demo_dte_selection.py` | Compare DTE values | Anytime |

---

## What Gets Created

After first trade:
```
v2/paper_trades/
├── trades.json              # Your trade history
├── current_positions.json   # Open positions
├── trading_log.txt          # Human-readable log
└── trades_summary_*.csv     # Weekly exports
```

---

## Timeline to Production

| Time | Trades | Action |
|------|--------|--------|
| **Week 1** | 1-2 | Start paper trading |
| **Month 1** | 4-5 | Review early results |
| **Month 3** | ~15 | Identify patterns |
| **Month 6** | ~30 | Full production assessment |

**At Month 6:**
```bash
# Make production decision
python3 v2/analyze_paper_trades.py --production
```

---

## Key Documents

1. **This File** - Quick start guide
2. **`v2/PAPER_TRADING_README.md`** - Complete paper trading guide
3. **`v2/DTE_TRADING_GUIDE.md`** - DTE selection guide
4. **`v2/OPTIMIZED_STRATEGY.md`** - Original strategy documentation

---

## Quick Reference

### Execute Trade (Monday):
```bash
python3 v2/monday_paper_trade.py [--dte 21]
```

### Check Status:
```bash
python3 v2/daily_monitor.py --summary
```

### Analyze Progress:
```bash
python3 v2/analyze_paper_trades.py
```

### Close Position (Friday):
```bash
python3 v2/daily_monitor.py --close
```

---

## Remember

- ✅ We're **forward testing** (collecting real data)
- ❌ NOT backtesting (no historical options prices)
- ⏱ Takes 3-6 months
- 🎯 Goal: 50+ trades for production decision

---

**Ready to start? Run:**
```bash
python3 v2/monday_paper_trade.py
```

**Good luck! 🚀**
