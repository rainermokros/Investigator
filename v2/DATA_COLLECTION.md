# Paper Trading Data Collection - Complete Reference

## What Data We Save for Analysis

---

## 📁 File Locations

All data saved in `v2/paper_trades/`:

```
v2/paper_trades/
├── trades.json              # Complete trade history
├── current_positions.json   # Currently open positions
├── trading_log.txt          # Human-readable log
└── trades_summary_*.csv     # Weekly CSV exports
```

---

## 📊 Complete Trade Record Structure

### Every Trade Contains These Fields:

```json
{
  "trade_id": "trade_20250113_090000",

  // === ENTRY DATA ===
  "entry_date": "2025-01-13",
  "entry_time": "09:00:00",
  "current_price": 622.21,

  // === MODEL PREDICTION ===
  "prob_up": 0.85,
  "zone": "STRONG_UP",
  "action": "SELL_PUT",
  "dte": 21,

  // === STRIKE DETAILS ===
  "strikes": {
    "strike_price": 610.85,
    "otm_percentage": 0.018,
    "expected_delta": 0.28,
    "breakeven": 604.74,
    "distance_from_price": 11.36
  },

  // === EXPIRATION ===
  "expiration_date": "2025-02-03",

  // === STATUS TRACKING ===
  "status": "CLOSED",  // or "OPEN"

  // === EXIT DATA (when closed) ===
  "exit_date": "2025-01-17",
  "exit_price": 625.50,
  "days_held": 4,
  "profit_loss_pct": 75.0,
  "result": "WIN",

  // === NOTES ===
  "notes": [
    "Price change: +0.5%",
    "Closed at target profit"
  ]
}
```

---

## 📋 Data Fields Explained

### 1. Identification
- **trade_id**: Unique identifier (timestamp-based)
- **entry_date**: Date trade opened (YYYY-MM-DD)
- **entry_time**: Time trade opened (HH:MM:SS)

### 2. Market Data
- **current_price**: QQQ price at trade entry
- **exit_price**: QQQ price at trade exit
- **expiration_date**: Options expiration date

### 3. Model Prediction
- **prob_up**: Model's predicted probability of UP movement (0.0-1.0)
- **zone**: Trading zone (STRONG_UP, STRONG_DOWN, SIDEWAYS, WEAK_DOWN, WEAK_UP)
- **action**: Trading action (SELL_PUT, SELL_CALL, IRON_CONDOR, NO_TRADE)

### 4. Trade Parameters
- **dte**: Days to expiration (5, 10, 21, 30, 45, or 60)
- **strikes**: Complete strike details
  - **strike_price**: Calculated strike price
  - **otm_percentage**: How far OTM (0.0-1.0)
  - **expected_delta**: Estimated option delta
  - **breakeven**: Breakeven price
  - **distance_from_price**: $ distance from current price

### 5. Status
- **status**: OPEN or CLOSED
- **days_held**: Number of days position was open

### 6. Results (When Closed)
- **profit_loss_pct**: Profit/loss percentage
- **result**: WIN or LOSS
- **notes**: Array of notes/comments

---

## 🎯 What This Data Enables Us to Analyze

### By Zone:
```python
# Win rate by zone
STRONG_UP:    66.7% (2/3 wins)
SIDEWAYS:     100.0% (3/3 wins)
STRONG_DOWN:  0.0% (0/1 wins)
```

### By DTE:
```python
# Performance by expiration period
DTE 21:  71.4% win rate, +42.5% avg profit
DTE 30:  0.0% win rate, -100.0% avg profit
```

### By Probability:
```python
# Accuracy by probability bucket
90-100% prob: 85% win rate
70-90% prob:  70% win rate
40-60% prob:  72% win rate (SIDEWAYS)
```

### By Strike Selection:
```python
# How different OTM percentages perform
1.8% OTM:  80% win rate, +75% profit
3.5% OTM:  72% win rate, +70% profit
4.0% OTM:  65% win rate, +65% profit
```

### Time Analysis:
```python
# Days held analysis
Avg days held: 4.2
Median: 4
Range: 1-7
```

### Risk Analysis:
```python
# Drawdown analysis
Max drawdown: -15.0%
Max consecutive losses: 2
Avg win/loss ratio: 2.5
```

---

## 📈 Production Decision Metrics

The analysis script (`analyze_paper_trades.py`) calculates:

### 1. Overall Performance
- **Total trades**: Number of closed trades
- **Win rate**: Percentage of wins
- **Avg profit/trade**: Average P/L per trade
- **Total return**: Cumulative return

### 2. Risk-Adjusted Metrics
- **Sharpe ratio**: Return vs. volatility
- **Max drawdown**: Worst losing streak
- **Profit std dev**: Consistency of returns

### 3. Zone Analysis
- **STRONG_UP**: Bullish zone performance
- **STRONG_DOWN**: Bearish zone performance
- **SIDEWAYS**: Neutral zone performance (should be ~72%)

### 4. DTE Analysis
- Performance by days to expiration
- Optimal DTE identification

### 5. Time-Based Analysis
- **Days in test**: How long collecting data
- **Avg days held**: Position duration
- **Monthly breakdown**: Performance by month

---

## 🔍 Example Analysis Queries

After 3-6 months, you can analyze:

### "Which zone performs best?"
```python
sideways_trades = [t for t in trades if t['zone'] == 'SIDEWAYS']
sideways_win_rate = len([t for t in sideways_trades if t['result'] == 'WIN']) / len(sideways_trades)
```

### "What DTE is optimal?"
```python
dte_21_trades = [t for t in trades if t['dte'] == 21]
dte_30_trades = [t for t in trades if t['dte'] == 30]

# Compare win rates and profits
```

### "How accurate are probabilities?"
```python
high_prob_trades = [t for t in trades if t['prob_up'] >= 0.8]
high_prob_win_rate = calculate_win_rate(high_prob_trades)

# Expected: >80% win rate for prob >= 0.8
```

### "Should we go to production?"
```python
# Criteria checked:
if total_trades >= 50 and win_rate >= 55 and sharpe_ratio >= 1.0:
    print("READY FOR PRODUCTION")
```

---

## 📊 Data Export Formats

### JSON Format (Complete Data)
```json
[
  {
    "trade_id": "trade_20250113_090000",
    "entry_date": "2025-01-13",
    "prob_up": 0.85,
    "zone": "STRONG_UP",
    "result": "WIN",
    "profit_loss_pct": 75.0
  },
  ...
]
```

### CSV Format (For Excel)
```csv
trade_id,entry_date,prob_up,zone,action,dte,result,profit_loss_pct
trade_20250113_090000,2025-01-13,0.85,STRONG_UP,SELL_PUT,21,WIN,75.0
trade_20250120_090000,2025-01-20,0.45,SIDEWAYS,IRON_CONDOR,30,WIN,70.0
...
```

---

## 📝 Trading Log (Human-Readable)

`trading_log.txt` format:
```
[2025-01-13 09:00:00] NEW TRADE: trade_20250113_090000
[2025-01-13 09:00:01]   Zone: STRONG_UP | Action: SELL_PUT | DTE: 21
[2025-01-13 09:00:02]   Entry Price: $622.21
[2025-01-13 09:00:03]   Probability UP: 85.0%
[2025-01-13 09:00:04]   Strike: $610.85 | Delta: 0.28
[2025-01-13 09:00:05]   Expiration: 2025-02-03
[2025-01-13 09:00:06] ======================================================================
[2025-01-17 15:30:00] CLOSE POSITION: trade_20250113_090000
[2025-01-17 15:30:01]   Entry: $622.21 | Exit: $625.50
[2025-01-17 15:30:02]   Days Held: 4
[2025-01-17 15:30:03]   Result: WIN | P/L: +75.0%
[2025-01-17 15:30:04] ======================================================================
```

---

## 🎯 Minimum Data Required for Production Decision

### Must Have (50+ trades):
- ✅ Entry date & price
- ✅ Model probability & zone
- ✅ Strike & delta
- ✅ Exit date & price
- ✅ Win/Loss result
- ✅ Profit/Loss %

### Nice to Have:
- Days held (duration analysis)
- Notes (context for decisions)
- DTE (optimize expiration)

### What We Don't Track (Intentionally):
- ❌ Real option premiums (not available in paper trading)
- ❌ Bid-ask spreads (paper trading limitation)
- ❌ Fill quality (not relevant yet)
- ❌ Emotional state (subjective)

---

## 💡 Key Insights from Data

### What We'll Learn After 50 Trades:

1. **Zone Accuracy**
   - Is SIDEWAYS really 72% winners?
   - Do STRONG zones work as expected?

2. **Probability Calibration**
   - Does 90% prob = 90% win rate?
   - Is model well-calibrated?

3. **Optimal DTE**
   - Which expiration period performs best?
   - Trade-off between theta and gamma?

4. **Strike Selection**
   - Is 1.8% OTM too tight?
   - Should we widen to 2.5%?

5. **Production Readiness**
   - Ready to risk real capital?
   - What position size is safe?

---

## 📞 View Your Data Anytime

```bash
# View all trades (JSON)
cat v2/paper_trades/trades.json

# View open positions
cat v2/paper_trades/current_positions.json

# View human-readable log
cat v2/paper_trades/trading_log.txt

# Export to CSV
python3 v2/daily_monitor.py --summary

# Analyze
python3 v2/analyze_paper_trades.py
```

---

## ✅ Summary

### We Collect:
- ✅ **Entry data**: Date, price, probability, zone
- ✅ **Trade params**: Action, DTE, strikes, delta
- ✅ **Exit data**: Date, price, days held
- ✅ **Results**: Win/loss, profit %
- ✅ **Metadata**: Notes, timestamps

### We Can Analyze:
- ✅ Win rate by zone
- ✅ Performance by DTE
- ✅ Probability accuracy
- ✅ Risk metrics (Sharpe, drawdown)
- ✅ Production readiness

### We Don't Need:
- ❌ Real option prices (using estimated P/L)
- ❌ Complex Greeks (delta is enough)
- ❌ Volume data (not relevant for our strategy)

---

**The data collected is everything needed for a production decision!** 🎯
