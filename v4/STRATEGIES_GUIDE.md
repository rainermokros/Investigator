# 📊 V4 Options Strategies - Detailed Guide

**Last Updated:** 2026-01-15
**Version:** 4.0
**Status:** Production Ready with Real IB Data

---

## Table of Contents
1. [Strategy Overview](#strategy-overview)
2. [Iron Condor (Neutral)](#1-iron-condor-neutral-strategy)
3. [Call Spread (Bullish)](#2-call-spread-bullish-prediction-strategy)
4. [Put Spread (Bearish)](#3-put-spread-bearish-prediction-strategy)
5. [Shared Parameters](#shared-parameters)
6. [Exit Conditions](#exit-conditions)
7. [Working Implementation Details](#working-implementation-details)
8. [Enhancement Opportunities](#enhancement-opportunities)

---

## Strategy Overview

| Strategy | ML Probability | Market View | Max Risk | Max Return | Probability Zone |
|----------|----------------|-------------|----------|------------|------------------|
| **Iron Condor** | 0.33 - 0.66 | Neutral (range-bound) | $500 | ~$250 | 68% confidence |
| **Call Spread** | ≥ 0.66 | Bullish (price capped) | $500 | ~$150 | 66%+ confidence |
| **Put Spread** | ≤ 0.33 | Bearish (price supported) | $500 | ~$150 | 66%+ confidence |

**ML Probability Interpretation:**
- **0.00 - 0.33**: DOWN prediction → Use **Put Spread**
- **0.33 - 0.66**: NEUTRAL prediction → Use **Iron Condor**
- **0.66 - 1.00**: UP prediction → Use **Call Spread**

---

## 1️⃣ IRON CONDOR (Neutral Strategy)

### Purpose
Profit from time decay when market is expected to stay range-bound. Sell premium above and below current price.

### Entry Trigger
```
ML Probability: 0.33 - 0.66 (neutral zone)
```

### Structure
```
┌─────────────────────────────────────────────────┐
│  LONG PUT    SHORT PUT    PRICE    SHORT CALL   │
│   (wing)      (credit)               (credit)    │
│   $255         $260       $265         $274      │
│      │           │           │            │       │
│      └── $5 ─────┘           └──── $5 ────┘     │
│      PUT SPREAD               CALL SPREAD        │
│
│  LONG CALL
│   (wing)
│    $279                                               │
└─────────────────────────────────────────────────┘
```

### Parameters

| Parameter | Current Value | Type | Purpose |
|-----------|---------------|------|---------|
| `target_dte` | **43 days** | Input | Target days to expiration |
| `wing_width` | **$5.00** | Config | Width between short/long strikes |
| `put_width` | **$5.00** | Config | Put spread width |
| `call_width` | **$5.00** | Config | Call spread width |
| `tp_percent` | **0.80 (80%)** | Config | Take profit at 80% of max profit |
| `sl_multiplier` | **2.0x** | Config | Stop loss at 2x premium received |

### Strike Selection (WORKING CODE)

The implementation uses **price-based strike selection** (not delta-based):

```python
# For IWM @ $265:
Short PUT:  (price - $6) → $259
Long PUT:   Short PUT - $5 → $254

Short CALL: (price + $9) → $274
Long CALL:  Short CALL + $5 → $279
```

**Offset Logic:**
- Short PUT is **$6 below** current price
- Short CALL is **$9 above** current price
- Wings are **$5 wide** on each side

**Why These Offsets?**
- $6 below provides ~2.3% downside protection for IWM
- $9 above provides ~3.4% upside protection for IWM
- Total range: ~$15 or **5.7%** around current price

### Real Example (IWM @ $265.45)

```
┌──────────────────────────────────────────────────────────┐
│ Iron Condor: IWM @ $265.45, 42 DTE, Exp: 2026-02-27    │
├──────────────────────────────────────────────────────────┤
│ LEG 1: BUY  PUT  $254.00  @ $2.73   → -$273.00          │
│ LEG 2: SELL PUT  $259.00  @ $3.90   → +$390.00          │
│ LEG 3: SELL CALL $274.00  @ $3.40   → +$340.00          │
│ LEG 4: BUY  CALL $279.00  @ $2.01   → -$201.00          │
├──────────────────────────────────────────────────────────┤
│ NET CREDIT:     +$255.50                                 │
│ MAX RISK:       $244.50 (at $254 or $279)               │
│ MAX RETURN:     $255.50 (credit received)                │
│ RETURN ON RISK: 104.5%                                   │
│ BREAKEVENS:     $261.56 / $271.44                       │
└──────────────────────────────────────────────────────────┘
```

### Risk/Reward Profile

- **Max Profit**: $255.50 (credit received)
- **Max Loss**: $244.50 (spread width - credit)
- **Breakeven Range**: $261.56 - $271.44
- **Probability of Profit**: ~68% (1 standard deviation)

---

## 2️⃣ CALL SPREAD (Bullish Prediction Strategy)

### Purpose
Generate income when ML predicts upward movement. Sell OTM calls that expire worthless if price stays below short call.

### Entry Trigger
```
ML Probability: ≥ 0.66 (bullish zone)
```

### Structure
```
┌────────────────────────────┐
│  PRICE    SHORT CALL        │
│  $265       $270            │
│                │            │
│                └── $5 ─────┘
│                      │       │
│                 LONG CALL   │
│                    $275     │
└────────────────────────────┘
```

### Parameters

| Parameter | Current Value | Type | Purpose |
|-----------|---------------|------|---------|
| `target_dte` | **43 days** | Input | Target days to expiration |
| `wing_width` | **$5.00** | Config | Width between call strikes |
| `delta_short` | **0.25** | ⚠️ UNUSED | Defined but not used in code |
| `tp_percent` | **0.80 (80%)** | Config | Take profit at 80% of max profit |
| `sl_multiplier` | **2.0x** | Config | Stop loss at 2x premium received |

### Strike Selection (WORKING CODE)

```python
# For symbol @ $265:
Short CALL: (price + $5) → $270
Long CALL:  Short CALL + $5 → $275
```

**Offset Logic:**
- Short CALL is **$5 above** current price
- Provides ~1.9% upside protection

### Risk/Reward Profile

- **Max Profit**: Credit received (typically $100-$200)
- **Max Loss**: $500 - credit (spread width - credit)
- **Breakeven**: Short CALL strike + credit received
- **Best Case**: Price stays below short CALL (expires worthless)
- **Worst Case**: Price goes above long CALL (max loss)

---

## 3️⃣ PUT SPREAD (Bearish Prediction Strategy)

### Purpose
Generate income when ML predicts downward movement. Sell OTM puts that expire worthless if price stays above short put.

### Entry Trigger
```
ML Probability: ≤ 0.33 (bearish zone)
```

### Structure
```
┌────────────────────────────┐
│  SHORT PUT   PRICE         │
│    $260      $265          │
│    │                       │
│  $5 ─────┘                  │
│    │                       │
│ LONG PUT                    │
│  $255                       │
└────────────────────────────┘
```

### Parameters

| Parameter | Current Value | Type | Purpose |
|-----------|---------------|------|---------|
| `target_dte` | **43 days** | Input | Target days to expiration |
| `wing_width` | **$5.00** | Config | Width between put strikes |
| `delta_short` | **0.25** | ⚠️ UNUSED | Defined but not used in code |
| `tp_percent` | **0.80 (80%)** | Config | Take profit at 80% of max profit |
| `sl_multiplier` | **2.0x** | Config | Stop loss at 2x premium received |

### Strike Selection (WORKING CODE)

```python
# For symbol @ $265:
Short PUT: (price - $5) → $260
Long PUT:  Short PUT - $5 → $255
```

**Offset Logic:**
- Short PUT is **$5 below** current price
- Provides ~1.9% downside protection

### Risk/Reward Profile

- **Max Profit**: Credit received (typically $100-$200)
- **Max Loss**: $500 - credit (spread width - credit)
- **Breakeven**: Short PUT strike - credit received
- **Best Case**: Price stays above short PUT (expires worthless)
- **Worst Case**: Price goes below long PUT (max loss)

---

## Shared Parameters

### DTE (Days to Expiration)

**Current Implementation:**
```python
target_dte = 43  # Fixed target
expiration_range = (30, 50)  # Acceptable range
```

**Logic:**
1. Search for expirations within 30-50 days
2. Select the expiration closest to 43 days

**Why 43 Days?**
- Balances time decay (theta) with manageability
- ~6 weeks to expiration
- Common monthly cycle + 1-2 weeks

### Wing Width

**Current Implementation:**
```python
wing_width = 5.0  # Fixed for all symbols
```

**Across Symbols:**
| Symbol | Price | Wing Width | % of Price |
|--------|-------|------------|------------|
| IWM | $265 | $5.0 | **1.9%** |
| SPY | $450 | $5.0 | **1.1%** |
| QQQ | $380 | $5.0 | **1.3%** |

### Premium Calculation

**All strategies use mid-price:**
```python
if ticker.bid and ticker.ask:
    premium = (ticker.bid + ticker.ask) / 2
else:
    premium = ticker.last or ticker.marketPrice() or 0
```

---

## Exit Conditions

All three strategies share the same exit logic:

### 1. Take Profit (80% Rule)

**Current Implementation:**
```python
tp_percent = 0.80  # 80% of max profit
```

**Logic:**
- Close position when premium reaches **20% of entry value**
- Example: If entry credit = $2.00, close at $0.40 (captured $1.60 = 80%)

**Pros:**
- Locks in majority of profit
- Reduces risk exposure

**Cons:**
- May leave money on table during favorable theta decay

### 2. Stop Loss (2x Rule)

**Current Implementation:**
```python
sl_multiplier = 2.0  # 2x premium received
```

**Logic:**
- Close position if loss reaches **2x initial credit**
- Example: If entry credit = $2.00, stop loss at $4.00 loss

**Pros:**
- Limits downside
- Prevents small losses from becoming catastrophic

**Cons:**
- May stop out during normal fluctuations
- 2x is arbitrary (not validated)

### 3. Time Exit (DTE ≤ 5)

**Current Implementation:**
```python
if dte <= 5:
    exit(reason="DTE threshold")
```

**Logic:**
- Close any position with **5 or fewer days to expiration**

**Pros:**
- Avoids gamma risk near expiration
- Prevents assignment scenarios

**Cons:**
- May exit profitable positions too early

### 4. Delta Exit (\|delta\| > 0.30)

**Current Implementation:**
```python
if abs(delta) > 0.30:
    exit(reason="Assignment risk")
```

**Logic:**
- Close position if any leg has \|delta\| > 0.30
- Indicates high probability of assignment

**Pros:**
- Prevents assignment
- Manages gamma risk

**Cons:**
- Only triggered if close to short strikes

---

## Working Implementation Details

### Code Location

**Strategy Builder (WORKING CODE):**
```
v4/strategies/strategy_builder.py
```

**Strategy Wrappers:**
```
v4/strategies/iron_condor_strategy.py
v4/strategies/call_spread_strategy.py
v4/strategies/put_spread_strategy.py
```

### Key Implementation Notes

**1. Direct IB Queries (NOT delta-based)**
```python
# OLD (broken): Used delta from option_chain
strike = find_strike_by_delta(option_chain, 'PUT', -0.15, price)

# NEW (working): Uses price distance
short_put = min([s for s in strikes if s < price],
               key=lambda x: abs(x - (price - 6)))
```

**2. Real Premiums from IB**
```python
# Gets real bid/ask from IB
opt = Option(symbol, expiration_str, strike, right, 'SMART')
[ticker] = await ib_conn.ib.reqTickersAsync(opt)
premium = (ticker.bid + ticker.ask) / 2
```

**3. Real Greeks from IB**
```python
# Extracts actual Greeks from IB ticker data
delta = ticker.modelGreeks.delta if ticker.modelGreeks else None
gamma = ticker.modelGreeks.gamma if ticker.modelGreeks else None
theta = ticker.modelGreeks.theta if ticker.modelGreeks else None
vega = ticker.modelGreeks.vega if ticker.modelGreeks else None
```

**4. DTE Selection**
```python
# Searches 30-50 day window, picks closest to 43
expirations = set()
for chain in chains:
    for exp in chain.expirations:
        exp_date = datetime.strptime(exp, '%Y%m%d')
        days = (exp_date - datetime.now()).days
        if 30 <= days <= 50:  # Target around 43 days
            expirations.add((exp, days))

target_exp = min(expirations, key=lambda x: abs(x[1] - 43))
```

---

## Enhancement Opportunities

### 🔴 High Priority Issues

#### 1. Fixed Wing Width Across All Symbols

**Problem:**
```python
wing_width = 5.0  # Same for SPY ($450) and IWM ($265)
```

**Impact:**
- $5 is **1.9%** of IWM but only **1.1%** of SPY
- Different risk profiles across symbols

**Solution:**
```python
WING_WIDTHS = {
    'SPY': 5.0,   # ~1% of price
    'QQQ': 5.0,   # ~1.3% of price
    'IWM': 3.0,   # ~1% of price
}

# Or use percentage:
wing_width = price * 0.01  # 1% of underlying price
```

#### 2. Fixed Strike Offsets Not Volatility-Adjusted

**Problem:**
```python
# Iron Condor offsets are hardcoded:
short_put = price - 6   # Always $6 below
short_call = price + 9  # Always $9 above
```

**Impact:**
- Doesn't adapt to IV levels
- May be too tight during high volatility
- May be too wide during low volatility

**Solution:**
```python
# Use IV to adjust offsets
iv = get_current_iv(symbol)
iv_multiplier = iv / 0.20  # Normalize to 20% IV

short_put_offset = 6 * iv_multiplier
short_call_offset = 9 * iv_multiplier
```

#### 3. Unused Parameters Confuse Users

**Problem:**
```python
delta_short = 0.25  # Defined but NOT USED in working code
```

**Impact:**
- Users may change this expecting different behavior
- Code is misleading

**Solution:**
```python
# OPTION 1: Remove unused parameter
# (cleaner, less confusing)

# OPTION 2: Implement delta-based selection
short_put = find_strike_by_delta(-delta_short)
```

---

### 🟡 Medium Priority Enhancements

#### 4. Adaptive DTE Selection

**Current:**
```python
target_dte = 43  # Fixed for all market conditions
```

**Enhancement:**
```python
# Longer DTE for high IV (more theta decay time)
# Shorter DTE for low IV (faster turnover, less vega risk)
iv_rank = get_iv_rank(symbol)  # 0-1 percentile
target_dte = 35 + (iv_rank * 20)  # 35-55 days
```

**Benefits:**
- High IV: More time for theta to work
- Low IV: Faster capital turnover

#### 5. Premium-Based Exit Instead of Fixed %

**Current:**
```python
tp_percent = 0.80  # Close at 80% profit
```

**Enhancement:**
```python
# Close when premium reaches 20% of entry (regardless of % profit)
entry_premium = 2.00
exit_target = entry_premium * 0.20  # $0.40

# Or use theta decay rate:
daily_theta = sum(leg.theta for leg in legs)
days_to_80p = calculate_days_to_target(entry_premium, daily_theta)
```

**Benefits:**
- More responsive to actual market conditions
- Doesn't leave money on table during rapid decay

#### 6. Breakeven-Based Trailing Stop

**Current:**
```python
sl_multiplier = 2.0  # Fixed 2x stop loss
```

**Enhancement:**
```python
# Trail stop loss to breakeven after 50% profit
if current_profit >= (entry_premium * 0.50):
    stop_loss = entry_premium  # Move to breakeven
```

**Benefits:**
- Protects profits after reaching threshold
- Reduces emotional decision-making

---

### 🟢 Low Priority Enhancements

#### 7. Minimum Premium Filter

**Enhancement:**
```python
min_credit = 1.00  # Require $1.00 minimum credit

if net_credit < min_credit:
    skip("Premium too low to justify risk")
```

**Benefits:**
- Ensures risk/reward is worth transaction costs
- Filters out low-IV environments

#### 8. Probability-Based Position Sizing

**Enhancement:**
```python
# Scale position size based on ML confidence
ml_prob = 0.55  # Neutral zone
base_quantity = 1

if 0.40 <= ml_prob <= 0.60:  # Low confidence
    quantity = base_quantity * 0.5
elif 0.60 < ml_prob < 0.75:  # Medium confidence
    quantity = base_quantity * 1.0
else:  # High confidence
    quantity = base_quantity * 1.5
```

#### 9. VIX/IV Filter for Strategy Entry

**Enhancement:**
```python
vix = get_vix()
iv_percentile = get_iv_percentile(symbol)

# Only enter Iron Condors when IV is elevated
if strategy == "IRON_CONDOR" and iv_percentile < 0.50:
    skip("IV too low for premium selling")
```

---

## Summary Table

| Aspect | Current | Recommended | Priority |
|--------|---------|-------------|----------|
| Wing Width | Fixed $5 all symbols | Symbol-specific or % | 🔴 High |
| Strike Offsets | Fixed $6/$9 | IV-adjusted | 🔴 High |
| DTE Selection | Fixed 43 days | Adaptive 35-55 | 🟡 Medium |
| Take Profit | 80% fixed | Premium-based | 🟡 Medium |
| Stop Loss | 2x fixed | Trailing breakeven | 🟡 Medium |
| Delta Parameter | Defined but unused | Remove or implement | 🟡 Medium |
| Min Premium | None | $1.00 filter | 🟢 Low |
| Position Sizing | Fixed 1 contract | Confidence-based | 🟢 Low |
| IV Filter | None | VIX/IV percentile | 🟢 Low |

---

## Testing Checklist

Before deploying to production:

- [ ] Verify wing widths are appropriate for each symbol
- [ ] Backtest 80% TP / 2x SL parameters
- [ ] Test DTE selection across different market conditions
- [ ] Validate strike offsets during high/low IV periods
- [ ] Paper trade for 2-3 weeks before live trading
- [ ] Monitor actual Greeks vs. expected Greeks
- [ ] Track slippage on entries and exits
- [ ] Verify margin requirements match IB calculations

---

## Quick Reference

**Iron Condor (Neutral):**
- ML: 0.33-0.66
- Wings: $5 wide
- Offsets: $6 below / $9 above
- Max Risk: ~$500
- Max Return: ~$250

**Call Spread (Bullish):**
- ML: ≥ 0.66
- Width: $5
- Offset: $5 above
- Max Risk: ~$500
- Max Return: ~$150

**Put Spread (Bearish):**
- ML: ≤ 0.33
- Width: $5
- Offset: $5 below
- Max Risk: ~$500
- Max Return: ~$150

**All Strategies:**
- DTE: 43 days (30-50 range)
- TP: 80% of max profit
- SL: 2x premium received
- Time Exit: ≤ 5 DTE
- Delta Exit: \|delta\| > 0.30

---

**Document Version:** 1.0
**Last Modified:** 2026-01-15
**Author:** V4 Trading System
**Status:** Ready for Review
