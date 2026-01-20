# V2 DTE (Days to Expiration) Trading Guide

## Overview

The V2 Binary Strategy now supports **customizable DTE (Days to Expiration)** for paper trading and optimization. You can test different expiration periods (5-60 days) to find the optimal DTE for your trading style.

---

## What's New

### ✅ Updated Components

1. **`v2/strike_selector.py`** - Now accepts `days_to_expiration` parameter
   - Single leg strategies (SELL_PUT, SELL_CALL)
   - Iron condor strategies
   - Delta estimation adjusts based on DTE

2. **`v2/backtest_dte_impact.py`** - NEW DTE backtesting script
   - Tests multiple DTE values: 5, 10, 21, 30, 45, 60 days
   - Compares win rates, P/L, and risk-adjusted returns
   - Generates JSON reports with recommendations

3. **`v2/demo_dte_selection.py`** - NEW DTE demonstration script
   - Shows how DTE affects delta and risk
   - Comparison tables for different DTE values
   - Usage examples

---

## How DTE Affects Your Trades

### Key Relationships

| DTE | Theta Decay | Gamma Risk | Delta | Best For |
|-----|-------------|------------|-------|----------|
| **5-10 days** | Fast | High | Lower (0.26-0.27) | Quick profits, high monitoring |
| **21-30 days** | Balanced | Medium | Medium (0.28-0.30) | **Most traders (RECOMMENDED)** |
| **45-60 days** | Slow | Low | Higher (0.32-0.34) | Passive trading, lower stress |

### Trade-offs Explained

**Short DTE (5-10 days)**
- ✅ **Pros**: Faster theta decay (options lose value quickly)
- ❌ **Cons**: Higher gamma risk (large price swings hurt more)
- 📊 **Delta**: Lower (safer, but less premium)

**Medium DTE (21-30 days)** ⭐ RECOMMENDED
- ✅ **Pros**: Balanced theta decay and gamma risk
- ✅ **Pros**: Time for trades to work out
- ✅ **Pros**: Manageable monitoring frequency
- 📊 **Delta**: Moderate balance

**Long DTE (45-60 days)**
- ✅ **Pros**: Lower gamma risk (more forgiving)
- ✅ **Pros**: Less frequent monitoring needed
- ❌ **Cons**: Slower theta decay (slower profits)
- 📊 **Delta**: Higher (more risk, more premium)

---

## Usage Examples

### Basic Usage: Specify DTE When Generating Strikes

```python
from v2.strike_selector import generate_strike_recommendation
from v2.price_fetcher import get_current_qqq_price

# Get current price
current_price = get_current_qqq_price()  # $620.47

# Generate strikes with 21-day DTE
strikes = generate_strike_recommendation(
    current_price=current_price,
    prob_up=0.92,           # 92% probability UP
    zone='STRONG_UP',
    action='SELL_PUT',
    days_to_expiration=21   # ← Specify DTE here
)

print(f"Strike: ${strikes['strike_price']}")  # $609.30
print(f"Delta: {strikes['expected_delta']}")  # 0.28
print(f"DTE: {strikes['dte']}")              # 21
```

### Iron Condor with Custom DTE

```python
# Iron condor with 30-day DTE
strikes = generate_strike_recommendation(
    current_price=620.47,
    prob_up=0.50,
    zone='SIDEWAYS',
    action='IRON_CONDOR',
    days_to_expiration=30  # 30-day options
)

print(f"Short Call: ${strikes['short_call']}")
print(f"Short Put: ${strikes['short_put']}")
print(f"Range: ${strikes['expected_range'][0]} - ${strikes['expected_range'][1]}")
print(f"DTE: {strikes['dte']}")
```

---

## DTE Backtesting

### Run DTE Impact Analysis

```bash
# Test all DTE ranges (5, 10, 21, 30, 45, 60 days)
python3 v2/backtest_dte_impact.py
```

**Output:**
```
DTE    Win Rate   Avg P/L   Total P/L
────────────────────────────────────────
 5     100.0%     0.00%       0.0%
10     100.0%     0.26%       2.3%
21     100.0%     0.77%       6.9%  ← BEST
30     100.0%     0.26%       2.3%
45     100.0%     0.51%       4.6%
60     100.0%     0.51%       4.6%

✅ Recommendation: Use MEDIUM DTE (21-30 days)
```

### Backtest Report

The script generates a JSON report:
```
dte_backtest_report_YYYYMMDD_HHMMSS.json
```

Contains:
- Best performing DTE
- Worst performing DTE
- Full results by DTE
- Comparison metrics

---

## DTE Selection by Strategy

### STRONG_UP / STRONG_DOWN (Directional)

**Recommendation: 21-30 day DTE**

```python
# Very bullish, 21-day options
strikes = generate_strike_recommendation(
    current_price=620.47,
    prob_up=0.92,
    zone='STRONG_UP',
    action='SELL_PUT',
    days_to_expiration=21
)
```

**Why:**
- Balanced theta decay
- Time for trend to develop
- Manageable gamma risk

### SIDEWAYS (Iron Condor)

**Recommendation: 30-45 day DTE**

```python
# Sideways, 30-day iron condor
strikes = generate_strike_recommendation(
    current_price=620.47,
    prob_up=0.50,
    zone='SIDEWAYS',
    action='IRON_CONDOR',
    days_to_expiration=30
)
```

**Why:**
- More time for theta to work
- Lower gamma risk (price moves less critical)
- Range-bound strategy benefits from longer duration

---

## Paper Trading with Different DTE

### Step 1: Backtest to Find Optimal DTE

```bash
python3 v2/backtest_dte_impact.py
```

Review the report to identify best-performing DTE for your zones.

### Step 2: Paper Trade with Selected DTE

```python
# monday_startup_v2.py - Modified for DTE

from v2.strike_selector import generate_strike_recommendation
from v2.price_fetcher import get_current_qqq_price

# Get prediction from model
prob_up = model.predict_proba(features)[0][1]  # e.g., 0.85

# Determine zone
if prob_up >= 0.7:
    zone = 'STRONG_UP'
    action = 'SELL_PUT'
    recommended_dte = 21  # From backtest results
elif prob_up <= 0.3:
    zone = 'STRONG_DOWN'
    action = 'SELL_CALL'
    recommended_dte = 21
else:
    zone = 'SIDEWAYS'
    action = 'IRON_CONDOR'
    recommended_dte = 30

# Generate strikes with optimal DTE
current_price = get_current_qqq_price()
strikes = generate_strike_recommendation(
    current_price=current_price,
    prob_up=prob_up,
    zone=zone,
    action=action,
    days_to_expiration=recommended_dte
)

# Place paper trade
print(f"Paper trading {action} with {recommended_dte}-day DTE")
print(f"Strikes: {strikes}")
```

### Step 3: Track Results by DTE

Create a tracking spreadsheet:

| Date | Zone | Action | DTE | Entry Strike | Exit Price | Result | P/L % |
|------|------|--------|-----|--------------|------------|--------|-------|
| 1/9 | STRONG_UP | SELL_PUT | 21 | $609.30 | $0.15 | WIN | +80% |
| 1/16 | SIDEWAYS | IRON_CONDOR | 30 | $598-642 | $0.20 | WIN | +75% |

After 20-30 trades, analyze:
- Which DTE has highest win rate?
- Which DTE has best risk-adjusted returns?
- Any patterns by zone?

---

## Demo Scripts

### View DTE Comparison

```bash
# See how DTE affects strikes and delta
python3 v2/demo_dte_selection.py
```

Shows:
- Strike prices (same across DTE)
- Delta values (change with DTE)
- Trade-offs and recommendations

### Run DTE Backtest

```bash
# Test all DTE ranges
python3 v2/backtest_dte_impact.py
```

Generates:
- Performance comparison table
- Best/worst DTE identification
- Trend analysis
- JSON report file

---

## Quick Reference

### DTE Recommendations Summary

| Scenario | Zone | Action | Recommended DTE | Reason |
|----------|------|--------|-----------------|--------|
| Very Bullish | STRONG_UP | SELL_PUT | 21 days | Balanced theta/gamma |
| Very Bearish | STRONG_DOWN | SELL_CALL | 21 days | Balanced theta/gamma |
| Sideways | SIDEWAYS | IRON_CONDOR | 30-45 days | More theta time, less gamma |
| High Volatility | Any | Any | 30-45 days | Lower gamma risk |
| Low Volatility | Any | Any | 21 days | Faster theta decay |

### Code Snippets

**Import required modules:**
```python
from v2.strike_selector import generate_strike_recommendation
from v2.price_fetcher import get_current_qqq_price
```

**Generate strikes with DTE:**
```python
strikes = generate_strike_recommendation(
    current_price=get_current_qqq_price(),
    prob_up=0.85,
    zone='STRONG_UP',
    action='SELL_PUT',
    days_to_expiration=21  # ← Your chosen DTE
)
```

**Access DTE information:**
```python
print(f"DTE: {strikes['dte']}")  # For single legs
print(f"DTE: {strikes['dte']}")  # For iron condors
print(f"Delta: {strikes['expected_delta']}")  # Adjusts for DTE
```

---

## Next Steps

1. **Run DTE backtest:**
   ```bash
   python3 v2/backtest_dte_impact.py
   ```

2. **Review results and choose optimal DTE for each zone**

3. **Paper trade for 3-6 months with chosen DTE values**

4. **Analyze results and iterate**

5. **Optimize further** - try DTE=14, 18, 25, etc. for fine-tuning

---

## Files Modified/Created

### Modified:
- `v2/strike_selector.py` - Added DTE parameter to all functions

### Created:
- `v2/backtest_dte_impact.py` - DTE backtesting script
- `v2/demo_dte_selection.py` - DTE demonstration and comparison
- `v2/DTE_TRADING_GUIDE.md` - This document

---

## Questions?

- **How does delta change with DTE?**
  - Longer DTE = higher delta (more time to move ITM)
  - DTE 5: delta ~0.26
  - DTE 60: delta ~0.34

- **Should I use different DTE for different zones?**
  - Yes! See recommendations above
  - Directional (STRONG_UP/DOWN): 21 days
  - Neutral (SIDEWAYS): 30-45 days

- **What if backtest shows different results?**
  - Trust your backtest results
  - Market conditions change
  - Re-run backtest quarterly

- **Can I use DTE < 5 days?**
  - Technically yes, but not recommended
  - Gamma risk becomes very high
  - Requires constant monitoring

---

**Happy Trading! 🎯**

Generated: 2025-01-09
Version: V2 with DTE Support
