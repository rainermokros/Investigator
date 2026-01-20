# What Data Do We Save? - Quick Answer

## The Short Answer

**21 data fields per trade** - automatically saved in `v2/paper_trades/trades.json`

---

## 📊 What Gets Saved (Quick View)

### When Trade Opens (Entry Data):
```json
{
  "trade_id": "trade_20250113_090000",
  "entry_date": "2025-01-13",
  "entry_time": "09:00:00",
  "current_price": 622.21,
  "prob_up": 0.85,                    ← Model's prediction
  "zone": "STRONG_UP",                ← Market regime
  "action": "SELL_PUT",               ← What we're doing
  "dte": 21,                         ← Days to expiration
  "strikes": {
    "strike_price": 610.85,
    "otm_percentage": 0.018,
    "expected_delta": 0.28
  },
  "status": "OPEN"
}
```

### When Trade Closes (Exit Data Added):
```json
{
  ... (all entry data),
  "status": "CLOSED",
  "exit_date": "2025-01-17",
  "exit_price": 625.50,
  "days_held": 4,
  "profit_loss_pct": 75.0,            ← Result
  "result": "WIN"                     ← Outcome
}
```

---

## 🎯 Why These 21 Fields?

### For Production Decision (Must Have):
1. **entry_date** - Track when trades happened
2. **prob_up** - Group by confidence level
3. **zone** - Analyze by market regime
4. **action** - Strategy type (PUT/CALL/IRON CONDOR)
5. **dte** - Optimize expiration period
6. **result** - Calculate win rate
7. **profit_loss_pct** - Calculate returns

### For Optimization (Nice to Have):
8. **strikes.expected_delta** - Risk analysis
9. **strikes.otm_percentage** - Strike tuning
10. **days_held** - Duration analysis
11. **current_price** - Entry price
12. **exit_price** - Exit price

### For Tracking (Meta):
13. **trade_id** - Unique identifier
14. **entry_time** - Exact timing
15. **expiration_date** - Options expiry
16. **notes** - Context for decisions

### Strike Details (Inside `strikes` object):
17. **strike_price** - Exact option strike
18. **breakeven** - Break even point
19. **distance_from_price** - $ distance

---

## 📈 What We Can Calculate From This Data

### Win Rate Analysis:
```python
win_rate = trades with result="WIN" / total trades
```

### Zone Performance:
```python
for zone in ['STRONG_UP', 'SIDEWAYS', 'STRONG_DOWN']:
    zone_win_rate = wins in zone / total in zone
```

### DTE Optimization:
```python
for dte in [21, 30, 45]:
    dte_win_rate = wins with this DTE / total with this DTE
```

### Probability Calibration:
```python
for prob_range in [(0.7, 0.8), (0.8, 0.9), (0.9, 1.0)]:
    actual_win_rate = wins in range / total in range
    # Expected: prob_range should match actual_win_rate
```

### Risk Metrics:
```python
sharpe_ratio = (mean(profits) / std(profits)) × sqrt(52)
max_drawdown = worst cumulative loss streak
win_loss_ratio = avg_win / avg_loss
```

---

## 🎯 Production Decision Criteria

After 50+ trades, we check:

| Metric | Data Needed | Threshold |
|--------|-------------|-----------|
| **Sample Size** | count(trades) | ≥ 50 trades |
| **Duration** | entry_date to exit_date | ≥ 90 days |
| **Win Rate** | result="WIN" | ≥ 55% |
| **Total Return** | sum(profit_loss_pct) | Positive |
| **Sharpe Ratio** | mean(profits) / std(profits) | ≥ 1.0 |
| **SIDEWAYS Zone** | zone="SIDEWAYS" | Win rate ≥ 65% |

**All use data we already collect!** ✅

---

## 💡 Example: Single Trade Analysis

### Input (What We Save):
```json
{
  "entry_date": "2025-01-13",
  "current_price": 622.21,
  "prob_up": 0.85,
  "zone": "STRONG_UP",
  "action": "SELL_PUT",
  "dte": 21,
  "strikes": { "strike_price": 610.85, "expected_delta": 0.28 },
  "exit_date": "2025-01-17",
  "exit_price": 625.50,
  "days_held": 4,
  "profit_loss_pct": 75.0,
  "result": "WIN"
}
```

### What It Tells Us:
- ✅ **Zone Performance**: STRONG_UP trade was a WIN
- ✅ **Probability Calibration**: 85% confident → Won (model working)
- ✅ **DTE Effectiveness**: 21-day DTE was profitable
- ✅ **Strike Selection**: 1.8% OTM with 0.28 delta worked
- ✅ **Duration**: 4 days to reach 75% profit
- ✅ **Profit**: +75% return on this trade

After 50 trades like this, we know:
- Which zones work
- What DTE is optimal
- If probabilities are calibrated
- Whether to go live with real money

---

## 📁 Where Data Is Saved

```
v2/paper_trades/
├── trades.json              ← All 21 fields per trade
├── current_positions.json   ← Only open trades
├── trading_log.txt          ← Human-readable log
└── trades_summary_*.csv     ← Excel-compatible exports
```

---

## 🚀 Summary

### We Save:
- ✅ **Everything needed** for production decision
- ✅ **Automatically** - you just trade
- ✅ **In 3 formats** - JSON, CSV, TXT
- ✅ **21 fields per trade** - comprehensive coverage

### We Can Analyze:
- ✅ Win rate by zone (SIDEWAYS should be ~72%)
- ✅ Performance by DTE (find optimal)
- ✅ Probability accuracy (model calibration)
- ✅ Risk metrics (Sharpe, drawdown)
- ✅ Production readiness (score 0-100)

### You Don't Need To:
- ❌ Track anything manually
- ❌ Use spreadsheets (auto-exported)
- ❌ Remember what happened (all logged)
- ❌ Calculate anything manually (automated tools)

---

**The data collected is everything required for a go/no-go production decision!** 🎯

---

## 📞 View Your Data

```bash
# See all trades
cat v2/paper_trades/trades.json

# See current positions
cat v2/paper_trades/current_positions.json

# View human-readable log
cat v2/paper_trades/trading_log.txt

# Export to CSV
python3 v2/daily_monitor.py --summary

# Analyze everything
python3 v2/analyze_paper_trades.py
```

---

## 📚 Documentation

- **`DATA_COLLECTION.md`** - Complete data reference
- **`DATA_FIELDS_REFERENCE.md`** - Field-by-field guide
- **`DATA_FLOW.md`** - Visual data pipeline
- **This file** - Quick summary

---

**Answer: We save 21 data fields per trade, and that's everything needed!** ✅
