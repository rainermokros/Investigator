# Data Flow: From Trade to Decision

## Visual Map of How Data Becomes Insights

---

## 📊 The Complete Data Pipeline

```
┌─────────────────────────────────────────────────────────────────────┐
│                         MONDAY MORNING                             │
│  Execute Trade (monday_paper_trade.py)                            │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      MODEL PREDICTION                               │
│  ┌─────────────┬─────────────┬─────────────┬─────────────┐       │
│  │ prob_up:    │ zone:       │ action:     │ dte:        │       │
│  │ 0.85        │ STRONG_UP   │ SELL_PUT    │ 21          │       │
│  └─────────────┴─────────────┴─────────────┴─────────────┘       │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    STRIKE CALCULATION                              │
│  ┌─────────────┬─────────────┬─────────────┬─────────────┐       │
│  │ strike:     │ otm_pct:    │ delta:      │ breakeven:  │       │
│  │ $610.85     │ 1.8%        │ 0.28        │ $604.74     │       │
│  └─────────────┴─────────────┴─────────────┴─────────────┘       │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      SAVE TO trades.json                           │
│  {                                                                 │
│    "trade_id": "trade_20250113_090000",                            │
│    "entry_date": "2025-01-13",                                     │
│    "current_price": 622.21,                                       │
│    "prob_up": 0.85,  ←───────────┐                                │
│    "zone": "STRONG_UP",            │                                │
│    "action": "SELL_PUT",           │ These fields enable          │
│    "dte": 21,                      │ all analysis!                 │
│    "strikes": {...},               │                                │
│    "status": "OPEN"                │                                │
│  }                             ┌───┘                                │
└────────────────────────────────┼──────────────────────────────────┘
                                 │
                                 │ (4 days later)
                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      FRIDAY - CLOSE TRADE                          │
│  Update trade with:                                                │
│  ┌─────────────┬─────────────┬─────────────┐                     │
│  │ exit_price: │ result:     │ profit_pct: │                     │
│  │ $625.50     │ WIN         │ +75.0%      │                     │
│  └─────────────┴─────────────┴─────────────┘                     │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      SAVE TO trades.json                           │
│  {                                                                 │
│    ...entry data...,                                               │
│    "status": "CLOSED",                                            │
│    "exit_date": "2025-01-17",                                     │
│    "exit_price": 625.50,                                          │
│    "days_held": 4,                                                │
│    "profit_loss_pct": 75.0,  ←───┐                                │
│    "result": "WIN"                   │                                │
│  }                               │ These create metrics!          │
└────────────────────────────────┼──────────────────────────────────┘
                                 │
                                 │ (repeat 50+ times over 3-6 months)
                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│              ANALYZE PAPER TRADES (Month 3-6)                      │
│  python3 v2/analyze_paper_trades.py --production                  │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                   ANALYSIS ENGINE                                  │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │                   GROUP BY ZONE                              │   │
│  │  STRONG_UP trades → win_rate, avg_profit                   │   │
│  │  SIDEWAYS trades  → win_rate, avg_profit                   │   │
│  │  STRONG_DOWN trades→ win_rate, avg_profit                   │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                   │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │                   GROUP BY DTE                               │   │
│  │  DTE 21 trades → win_rate, avg_profit                      │   │
│  │  DTE 30 trades → win_rate, avg_profit                      │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                   │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │                   CALCULATE METRICS                          │   │
│  │  Sharpe ratio, max drawdown, win rate, total return         │   │
│  └─────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                   PRODUCTION DECISION                              │
│  ┌──────────────┬──────────────┬──────────────┐                  │
│  │ Total trades │ Win rate     │ Sharpe ratio │                  │
│  │     50+      │    >55%      │    >1.0      │                  │
│  └──────────────┴──────────────┴──────────────┘                  │
│                                                                   │
│  IF all pass → ✅ READY FOR PRODUCTION                            │
│  ELSE        → ❌ CONTINUE PAPER TRADING                          │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 🎯 Data Field → Analysis Metric Mapping

### Entry Data → Zone Analysis
```
prob_up + zone + action → Zone Performance
├─ STRONG_UP trades (prob_up ≥ 0.7, action = SELL_PUT)
│  └─ Calculate: win rate, avg profit, total profit
├─ SIDEWAYS trades (0.4 ≤ prob_up ≤ 0.6, action = IRON_CONDOR)
│  └─ Calculate: win rate, avg profit, total profit
└─ STRONG_DOWN trades (prob_up ≤ 0.3, action = SELL_CALL)
   └─ Calculate: win rate, avg profit, total profit
```

### Trade Params → DTE Analysis
```
dte + result + profit_loss_pct → DTE Performance
├─ DTE 21 trades
│  └─ Calculate: win rate, avg profit, consistency
├─ DTE 30 trades
│  └─ Calculate: win rate, avg profit, consistency
└─ DTE 45 trades
   └─ Calculate: win rate, avg profit, consistency
```

### Strike Data → Risk Analysis
```
strikes.expected_delta + profit_loss_pct → Risk Profile
├─ High delta trades (0.30+)
│  └─ Calculate: win rate, max loss, risk/reward
├─ Medium delta trades (0.20-0.30)
│  └─ Calculate: win rate, max loss, risk/reward
└─ Low delta trades (<0.20)
   └─ Calculate: win rate, max loss, risk/reward
```

### Exit Data → Performance Metrics
```
entry_date + exit_date → Duration Analysis
├─ Days held distribution
├─ Avg days per zone
└─ Days held vs profitability

entry_price + exit_price → Price Movement Analysis
├─ Avg price change by zone
├─ Win threshold by zone
└─ Stop loss effectiveness
```

### Results → Overall Metrics
```
result + profit_loss_pct → Performance Summary
├─ Win rate = (wins / total) × 100
├─ Total return = sum(profit_loss_pct)
├─ Avg profit = mean(profit_loss_pct)
├─ Std dev = std(profit_loss_pct)
└─ Sharpe ratio = (avg_profit / std_dev) × √52
```

---

## 📊 Example: 50 Trades → Decision

### Input (trades.json):
```json
[
  { "zone": "STRONG_UP", "dte": 21, "result": "WIN", "profit_loss_pct": 75.0 },
  { "zone": "SIDEWAYS", "dte": 30, "result": "WIN", "profit_loss_pct": 70.0 },
  { "zone": "STRONG_DOWN", "dte": 21, "result": "LOSS", "profit_loss_pct": -100.0 },
  ... (47 more trades)
]
```

### Output (analysis):
```
📊 OVERALL PERFORMANCE
   Total Trades: 50
   Win Rate: 68.0%
   Avg Profit: +42.5%
   Total Return: +2125.0%
   Sharpe Ratio: 1.8

📈 BY ZONE
   STRONG_UP: 66.7% win rate, +35.0% avg
   SIDEWAYS:  72.0% win rate, +65.0% avg  ← Best!
   STRONG_DOWN: 60.0% win rate, +20.0% avg

📅 BY DTE
   DTE 21: 71.4% win rate, +42.5% avg  ← Optimal!
   DTE 30: 65.0% win rate, +35.0% avg

✅ SCORE: 85/100 → READY FOR PRODUCTION
```

---

## 🔄 Data Flow Summary

### Week 1:
```
Monday → Open trade → Save entry data
Friday → Close trade → Save exit data
```

### Month 3:
```
Load 15 trades → Analyze by zone → Identify patterns
```

### Month 6:
```
Load 30+ trades → Calculate all metrics → Production decision
```

---

## 📁 File Organization

### Primary Data (JSON):
```
v2/paper_trades/trades.json
├─ Trade 1: { entry..., exit..., result... }
├─ Trade 2: { entry..., exit..., result... }
├─ Trade 3: { entry..., status: "OPEN" }  # Still open
└─ ... (continues growing)
```

### Current Positions (JSON):
```
v2/paper_trades/current_positions.json
├─ trade_20250113: { ... }
└─ trade_20250120: { ... }
# Only contains open trades
```

### Human Readable (TXT):
```
v2/paper_trades/trading_log.txt
[2025-01-13 09:00:00] NEW TRADE: trade_20250113_090000
[2025-01-13 09:00:01]   Zone: STRONG_UP | Action: SELL_PUT | DTE: 21
...
```

### Exports (CSV):
```
v2/paper_trades/trades_summary_20250113.csv
trade_id,entry_date,prob_up,zone,action,dte,result,profit_loss_pct
trade_20250113_090000,2025-01-13,0.85,STRONG_UP,SELL_PUT,21,WIN,75.0
```

---

## 💡 Key Insight

**Every data field has a purpose:**

- `prob_up` → Model calibration analysis
- `zone` → Zone performance breakdown
- `action` → Strategy type analysis
- `dte` → Optimize expiration
- `strikes.*` → Risk tuning
- `result` → Win rate calculation
- `profit_loss_pct` → Return metrics

**Nothing is wasted - everything drives a decision!** 🎯

---

## ✅ Summary

### We Collect:
- 21 data fields per trade
- 100% of what's needed for analysis
- Automatically saved as you trade

### We Analyze:
- Win rate by zone (expect SIDEWAYS ~72%)
- Performance by DTE (find optimal)
- Risk metrics (Sharpe, drawdown)
- Production readiness (score 0-100)

### You Get:
- Clear go/no-go decision
- Optimal settings for production
- Confidence in your strategy

**Data collection is automatic - just execute trades!** 🚀
