# Data Fields Quick Reference

## Every Trade - What Gets Saved & Why

---

## ENTRY DATA (When Trade Opens)

| Field | Type | Example | Why It Matters |
|-------|------|---------|----------------|
| `trade_id` | string | "trade_20250113_090000" | Unique identifier for tracking |
| `entry_date` | date | "2025-01-13" | Track when trade opened |
| `entry_time` | time | "09:00:00" | Exact timing for analysis |
| `current_price` | float | 622.21 | QQQ price at entry |
| `prob_up` | float | 0.85 | Model's confidence (0.0-1.0) |
| `zone` | string | "STRONG_UP" | Market regime (3 main zones) |
| `action` | string | "SELL_PUT" | Trade type (3 actions) |
| `dte` | int | 21 | Days until expiration |
| `strikes` | object | {...} | Strike price & delta details |
| `expiration_date` | date | "2025-02-03" | When option expires |

---

## STRIKE DETAILS (Inside `strikes` Object)

| Field | Type | Example | Why It Matters |
|-------|------|---------|----------------|
| `strike_price` | float | 610.85 | Exact option strike to trade |
| `otm_percentage` | float | 0.018 | How far OTM (1.8% = conservative) |
| `expected_delta` | float | 0.28 | Risk measure (0.28 = moderate) |
| `breakeven` | float | 604.74 | Where we break even |
| `distance_from_price` | float | 11.36 | $ distance from QQQ price |

---

## EXIT DATA (When Trade Closes)

| Field | Type | Example | Why It Matters |
|-------|------|---------|----------------|
| `exit_date` | date | "2025-01-17" | When trade closed |
| `exit_price` | float | 625.50 | QQQ price at exit |
| `days_held` | int | 4 | How long position was open |
| `profit_loss_pct` | float | 75.0 | Profit/loss percentage |
| `result` | string | "WIN" | Binary outcome (WIN/LOSS) |
| `notes` | array | ["Closed at target"] | Context for decisions |

---

## STATUS TRACKING

| Field | Type | Values | Why It Matters |
|-------|------|--------|----------------|
| `status` | string | "OPEN" or "CLOSED" | Track position state |

---

## How Data Flows

### Trade Lifecycle:
```
1. OPEN trade → Save entry data + strikes
2. Monitor   → Status = "OPEN"
3. CLOSE     → Add exit data + result + P/L
4. Analyze   → Use all fields for metrics
```

### Example Timeline:
```
Day 0 (Mon): Open trade
  - Save: entry_date, current_price, prob_up, zone, action, dte, strikes
  - Status: "OPEN"

Day 1 (Tue): Monitor
  - Status: "OPEN" (unchanged)

Day 4 (Fri): Close trade
  - Add: exit_date, exit_price, days_held, profit_loss_pct, result
  - Status: "CLOSED"

Month 6: Analyze
  - Use: All fields to calculate win rates, profits, Sharpe ratio
```

---

## Analysis - What We Can Calculate

### By Zone:
```python
# Use: zone, result, profit_loss_pct
STRONG_UP wins / STRONG_UP total = zone win rate
```

### By DTE:
```python
# Use: dte, result, profit_loss_pct
DTE 21 wins / DTE 21 total = DTE win rate
```

### By Probability:
```python
# Use: prob_up, result
prob >= 0.8 wins / prob >= 0.8 total = model calibration
```

### Strike Selection:
```python
# Use: strikes.otm_percentage, result
1.8% OTM wins / 1.8% OTM total = strike accuracy
```

### Risk Metrics:
```python
# Use: profit_loss_pct
sharpe_ratio = mean(profits) / std(profits) * sqrt(52)

# Use: All profit_loss_pct values in sequence
max_drawdown = max cumulative loss

# Use: result
win_rate = wins / total trades
```

---

## Minimum Fields Needed

### For Production Decision (Must Have):
- ✅ `entry_date`, `exit_date` → Calculate duration
- ✅ `prob_up` → Group by probability buckets
- ✅ `zone` → Analyze by market regime
- ✅ `result` → Calculate win rate
- ✅ `profit_loss_pct` → Calculate returns
- ✅ `dte` → Optimize expiration

### For Optimization (Nice to Have):
- ✅ `strikes.expected_delta` → Risk analysis
- ✅ `strikes.otm_percentage` → Strike tuning
- ✅ `days_held` → Duration analysis
- ✅ `notes` → Context for outliers

### Not Critical:
- ⚪ `entry_time` (exact time not needed for weekly trades)
- ⚪ `expiration_date` (DTE is enough)
- ⚪ `trade_id` (just for tracking, not analysis)

---

## Data Quality Checks

### Every Trade Must Have:
```python
assert 'entry_date' in trade
assert 'current_price' in trade
assert 'prob_up' in trade
assert 'zone' in trade
assert 'action' in trade
assert 'dte' in trade
assert 'strikes' in trade
```

### Closed Trades Must Have:
```python
assert trade['status'] == 'CLOSED'
assert 'exit_date' in trade
assert 'exit_price' in trade
assert 'result' in trade  # "WIN" or "LOSS"
assert 'profit_loss_pct' in trade
```

---

## Sample Data After 3 Trades

```json
[
  {
    "trade_id": "trade_20250113_090000",
    "entry_date": "2025-01-13",
    "current_price": 622.21,
    "prob_up": 0.85,
    "zone": "STRONG_UP",
    "action": "SELL_PUT",
    "dte": 21,
    "strikes": {
      "strike_price": 610.85,
      "otm_percentage": 0.018,
      "expected_delta": 0.28
    },
    "status": "CLOSED",
    "exit_date": "2025-01-17",
    "exit_price": 625.50,
    "days_held": 4,
    "profit_loss_pct": 75.0,
    "result": "WIN",
    "notes": ["Price change: +0.5%"]
  },
  {
    "trade_id": "trade_20250120_090000",
    "entry_date": "2025-01-20",
    "current_price": 625.50,
    "prob_up": 0.45,
    "zone": "SIDEWAYS",
    "action": "IRON_CONDOR",
    "dte": 30,
    "strikes": {
      "short_call": 642.19,
      "short_put": 598.75,
      "expected_range": [589.77, 651.82]
    },
    "status": "OPEN"
  },
  ...
]
```

---

## Quick Analysis Examples

### "What's my win rate?"
```python
wins = [t for t in trades if t.get('result') == 'WIN']
win_rate = len(wins) / len(trades) * 100
```

### "What's my total return?"
```python
total_return = sum(t['profit_loss_pct'] for t in trades if t.get('result'))
```

### "Which zone is best?"
```python
for zone in ['STRONG_UP', 'SIDEWAYS', 'STRONG_DOWN']:
    zone_trades = [t for t in trades if t['zone'] == zone]
    zone_wr = len([t for t in zone_trades if t['result'] == 'WIN']) / len(zone_trades)
    print(f"{zone}: {zone_wr*100:.1f}%")
```

---

## Summary

### We Save:
- ✅ **21 data fields** per trade
- ✅ **Everything needed** for production decision
- ✅ **JSON + CSV + TXT** formats
- ✅ **Automatically logged** as you trade

### We Can Analyze:
- ✅ **Win rates** by zone, DTE, probability
- ✅ **Risk metrics**: Sharpe, drawdown, consistency
- ✅ **Optimization**: Best DTE, strike width
- ✅ **Production readiness**: Go/no-go decision

### You Don't Need to:
- ❌ Manually track anything
- ❌ Use spreadsheets (auto-exported)
- ❌ Remember data (all saved)

---

**All data is automatically saved - you just trade!** 🎯
