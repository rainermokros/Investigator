# 🎯 V4 Options Strategies - Advanced Professional Guide

**Last Updated:** 2026-01-15
**Version:** 5.0 (Advanced)
**Status:** Professional Implementation Plan

---

## 📋 Executive Summary

This guide transforms the V4 trading system from a **basic retail approach** to an **institutional-grade options desk**. It addresses critical flaws in fixed-dollar strike selection, hard probability buckets, and binary exit logic.

**Key Problems Solved:**
1. ✅ Volatility-blind strike selection → Sigma-based dynamic positioning
2. ✅ Whipsaw from hard probability cutoffs → Smooth strategy blending
3. ✅ Fixed asymmetry ignores skew → Real-time skew adaptation
4. ✅ Binary exits (TP/SL only) → Rolling defense strategy
5. ✅ Correlation blindness → Portfolio delta management
6. ✅ Gamma trap near expiration → 21 DTE smart exit

---

## Table of Contents

1. [Critical Flaws in Current System](#critical-flaws-in-current-system)
2. [Advanced Strike Selection](#1-dynamic-sigma-based-strike-selection)
3. [Volatility Regime Detection](#2-volatility-filter-regime-detection)
4. [Smooth Strategy Transitions](#3-smooth-strategy-transitions)
5. [Skew-Aware Positioning](#4-skew-aware-positioning)
6. [Rolling Defense Strategy](#5-defense-first-rolling-exit-strategy)
7. [Correlation Risk Management](#6-correlation-risk-management)
8. [Gamma-Aware Time Management](#7-time-decay-acceleration-gamma-week-rule)
9. [Implementation Roadmap](#implementation-roadmap)
10. [Code Examples](#code-examples)

---

## Critical Flaws in Current System

### 🔴 Flaw #1: The "Fixed Dollar" Trap (Volatility Blindness)

**Current State:**
```python
# Hardcoded offsets
short_put = price - 6   # Always $6 below
short_call = price + 9  # Always $9 above
```

**The Problem:**

| Volatility Regime | $6 Offset = | Delta | Risk Level |
|-------------------|-------------|-------|------------|
| **Low IV** (VIX 12) | Far OTM | ~10 Delta | ⚠️ Too conservative, low premium |
| **Normal IV** (VIX 18) | Moderately OTM | ~20 Delta | ✅ Balanced |
| **High IV** (VIX 35) | Near ATM | ~40 Delta | 🔥 Extremely dangerous |

**Real-World Impact:**
- In low IV: You collect $0.50 premium for $500 risk (terrible R:R)
- In high IV: You think you're safe but you're actually selling 40 Delta options

**The Fix:**
Use **Delta or Sigma** instead of fixed dollars. Let the strike distance breathe with volatility.

---

### 🔴 Flaw #2: The "Cliff Edge" Problem (Hard Probability Buckets)

**Current State:**
```python
if ml_prob < 0.33:
    strategy = "PUT_SPREAD"
elif ml_prob < 0.66:
    strategy = "IRON_CONDOR"
else:
    strategy = "CALL_SPREAD"
```

**The Problem:**
```
ML Prediction: 0.65 → IRON CONDOR (Neutral)
ML Prediction: 0.67 → CALL SPREAD (Bullish)

┌────────────────────────────────────┐
│  Difference: 0.02 (statistically  │
│  insignificant)                    │
│  BUT: Completely different trades! │
└────────────────────────────────────┘
```

**Real-World Impact:**
- Slight model noise at boundaries = massive strategy shifts
- Results in **whipsaw entries** and overtrading
- Example: 0.329 → Put Spread, 0.331 → Iron Condor (0.2% difference!)

**The Fix:**
Implement **transition zones** with blended structures or buffer regions.

---

### 🔴 Flaw #3: The "Symmetry" Fallacy

**Current State:**
```python
# Hardcoded asymmetry
short_put_offset = 6   # $6 below
short_call_offset = 9  # $9 above
# Assumes markets always crash faster than they rally
```

**The Problem:**

**Market Reality:**
``"Escalator up, elevator down"``

- **Crashes** ARE typically faster than rallies
- **BUT**: Skew changes based on market regime
- Sometimes puts are insanely expensive (high demand for protection)
- Sometimes calls are expensive (FOMO, short squeeze risk)

**Real-World Impact:**

| Market Condition | Put Skew | Call Skew | Fixed $6/$9 Approach |
|------------------|----------|-----------|---------------------|
| **Calm Bull** | Normal | Low | ✅ Works okay |
| **Crash Fear** | Very Expensive | Normal | ⚠️ Overpays for puts |
| **Melt-Up** | Normal | Expensive | ⚠️ Undercharges calls |
| **Event Risk** | Both Sides | Both Sides | 🔥 Blind to regime |

**The Fix:**
Real-time **skew measurement** and adaptive offsets.

---

### 🔴 Flaw #4: Binary Exits (No Rolling Defense)

**Current State:**
```python
if profit >= 0.80 * max_profit:
    exit("Take Profit")
elif loss >= 2.0 * premium:
    exit("Stop Loss")
```

**The Problem:**

**Professional Desk Approach:**
```
Retail: "I'm down 2x, I must exit."
Pro Desk: "One side is threatened, let's roll the other side to finance defense."
```

**Real-World Example:**
```
Iron Condor: IWM @ $260
- PUT Spread: $240/$235 (far OTM, worth $0.05 now)
- CALL Spread: $275/$280 (threatened, worth $2.50 now)

❌ Retail: Take full loss on CALL spread
✅ Pro: Roll PUT spread up, collect $1.00 credit
   → Widens CALL breakeven by $1.00
   → Reduces max loss from $500 to $400
   → "Financing defense with profits"
```

**The Fix:**
Implement **rolling logic** to defend threatened positions.

---

### 🔴 Flaw #5: Correlation Blindness

**Current State:**
```python
# Trades each symbol independently
for symbol in ['SPY', 'QQQ', 'IWM']:
    execute_strategy(symbol)
```

**The Problem:**

**Correlation Matrix:**
```
          SPY     QQQ     IWM
SPY      1.00    0.92    0.95
QQQ      0.92    1.00    0.89
IWM      0.95    0.89    1.00
```

**Disaster Scenario:**
```
Monday: ML predicts "Bullish" on all 3
→ Execute Put Spread on SPY + QQQ + IWM
→ Triple exposure on SAME bet

Tuesday: Market crashes 3%
→ All 3 positions hit max loss simultaneously
→ $1,500 loss (3 × $500) when you should have risked $500
```

**The Fix:**
**Portfolio Delta** limits and **best signal selection**.

---

### 🔴 Flaw #6: The Gamma Trap (5 DTE Exit)

**Current State:**
```python
if dte <= 5:
    exit("Time exit")
```

**The Problem:**

**Gamma Risk by DTE:**
```
DTE 50: Gamma = 0.01 (price moves $1, option moves $0.01)
DTE 21: Gamma = 0.03 (price moves $1, option moves $0.03)
DTE  5: Gamma = 0.15 (price moves $1, option moves $0.15) ← EXPLOSIVE
DTE  1: Gamma = 0.50 (price moves $1, option moves $0.50) ← INSANE
```

**Real-World Impact:**
```
Day 20: Iron Condor worth $2.00, sitting pretty
Day  5: Iron Condor worth $0.50 (still good)
Day  2: Market drops 2%, Iron Condor now worth $3.50 LOSS
Day  1: Market drops another 1%, Iron Condor now worth $5.00 MAX LOSS

You won for 48 days, then lost everything in 48 hours.
```

**The Fix:**
Exit at **21 DTE** (Gamma threshold) not 5 DTE.

---

## Advanced Solutions

---

## 1️⃣ Dynamic "Sigma-Based" Strike Selection

### Concept

Replace fixed-dollar offsets with **volatility-adjusted positioning** using either:
- **Delta targeting** (e.g., 20 Delta)
- **Standard Deviation** (e.g., 1 Sigma)

### Implementation Options

#### Option A: Delta-Based (Recommended)

```python
def select_strike_by_delta(
    symbol: str,
    current_price: float,
    target_delta: float,
    right: str,  # 'PUT' or 'CALL'
    ib_conn
) -> float:
    """
    Select strike with delta closest to target.

    Args:
        target_delta: -0.20 for puts, +0.20 for calls
                     This gives ~80% probability of expiring worthless
    """
    from ib_async import Option

    # Get option chain
    chains = await ib_conn.ib.reqSecDefOptParamsAsync(
        symbol, '', 'STK', 0
    )

    # Get strikes around price
    all_strikes = set()
    for chain in chains:
        for strike in chain.strikes:
            if abs(strike - current_price) < 30:  # Wider range
                all_strikes.add(strike)

    # Filter by side
    if right == 'PUT':
        strikes = [s for s in all_strikes if s < current_price]
    else:
        strikes = [s for s in all_strikes if s > current_price]

    # Find strike with delta closest to target
    best_strike = None
    min_delta_diff = float('inf')

    for strike in strikes:
        opt = Option(symbol, expiration, strike, right, 'SMART')
        await ib_conn.ib.qualifyContractsAsync(opt)
        [ticker] = await ib_conn.ib.reqTickersAsync(opt)

        if ticker.modelGreeks and ticker.modelGreeks.delta:
            delta_diff = abs(ticker.modelGreeks.delta - target_delta)

            if delta_diff < min_delta_diff:
                min_delta_diff = delta_diff
                best_strike = strike

    return best_strike
```

**Usage:**
```python
# Iron Condor with Delta targeting
short_put = select_strike_by_delta(symbol, price, -0.20, 'PUT', ib_conn)
long_put = short_put - 5  # Fixed wing width

short_call = select_strike_by_delta(symbol, price, +0.20, 'CALL', ib_conn)
long_call = short_call + 5
```

#### Option B: Standard Deviation (Sigma)

```python
def select_strike_by_sigma(
    symbol: str,
    current_price: float,
    sigma_multiplier: float,
    right: str,
    days_to_expiration: int,
    ib_conn
) -> float:
    """
    Select strike based on standard deviation moves.

    Args:
        sigma_multiplier: 1.0 for 1 standard deviation (~68% prob)
                          0.5 for tighter strikes
                          1.5 for wider strikes

    Formula:
        1-Day Std Dev = Price × IV × sqrt(1/365)
        N-Day Std Dev = 1-Day Std Dev × sqrt(N)
    """
    # Get current IV
    stock = Stock(symbol, 'SMART', 'USD')
    await ib_conn.ib.qualifyContractsAsync(stock)
    [ticker] = await ib_conn.ib.reqTickersAsync(stock)

    iv = ticker.impliedVol()  # e.g., 0.20 for 20%

    # Calculate standard deviation
    one_day_sigma = current_price * iv * (1 / 365) ** 0.5
    n_day_sigma = one_day_sigma * (days_to_expiration ** 0.5)

    # Apply multiplier
    offset = n_day_sigma * sigma_multiplier

    # Calculate strike
    if right == 'PUT':
        return current_price - offset
    else:
        return current_price + offset
```

**Usage:**
```python
# Iron Condor with Sigma targeting
short_put = select_strike_by_sigma(symbol, price, 0.8, 'PUT', dte, ib_conn)
short_call = select_strike_by_sigma(symbol, price, 0.8, 'CALL', dte, ib_conn)
```

### Target Deltas by Strategy

| Strategy | Short PUT Delta | Short CALL Delta | Probability OTM |
|----------|-----------------|------------------|------------------|
| **Iron Condor** | -15 to -20 | +15 to +20 | ~80-85% |
| **Put Spread** | -20 to -25 | N/A | ~75-80% |
| **Call Spread** | N/A | +20 to +25 | ~75-80% |

### Benefits

1. **Constant Probability:** 20 Delta ≈ 80% chance of expiring worthless
2. **Automatic Adjustment:**
   - Low IV: 20 Delta = $3 away
   - High IV: 20 Delta = $12 away
3. **Consistent Risk Profile:** Every trade has same probability basis

---

## 2️⃣ Volatility Filter (Regime Detection)

### Concept

Add **IV Rank** filtering to avoid entering trades in unfavorable volatility environments.

### What is IV Rank?

```
IV Rank = (Current IV - 1-Year Low IV) / (1-Year High IV - 1-Year Low IV)

IV Rank 0%  = IV at 1-year low (cheap volatility)
IV Rank 50% = IV at midpoint
IV Rank 100% = IV at 1-year high (expensive volatility)
```

### Strategy Rules by IV Rank

#### Iron Condor Rules

| IV Rank | Action | Rationale |
|---------|--------|-----------|
| **0-20%** | **AVOID** | Volatility too cheap, expansion risk |
| **20-40%** | Conservative | Narrower strikes (15 Delta) |
| **40-60%** | Normal | Standard strikes (20 Delta) |
| **60-80%** | Aggressive | Wider strikes (25 Delta) |
| **80-100%** | Maximum | Widest strikes (30 Delta) |

**Why Avoid Low IV Rank?**
```
Low IV Rank Example:
- IWM at $265, IV = 12% (very low)
- You sell Iron Condor, collect $1.00 credit
- Next week: VIX spikes from 12 to 25
- Your Iron Condor now worth $3.00 loss (even if price hasn't moved!)
- Volatility expansion = price hasn't changed but options doubled in value
```

#### Put Spread Rules

| IV Rank | Action | Rationale |
|---------|--------|-----------|
| **0-30%** | **AVOID** | Puts too cheap, crash risk |
| **30-70%** | Normal | Standard put spreads |
| **70-100%** | **IDEAL** | Puts expensive, great premium |

#### Call Spread Rules

| IV Rank | Action | Rationale |
|---------|--------|-----------|
| **0-30%** | **IDEAL** | Calls cheap, good premiums |
| **30-70%** | Normal | Standard call spreads |
| **70-100%** | **CAUTION** | Calls expensive, FOMO risk |

### Implementation

```python
def get_iv_rank(symbol: str, ib_conn) -> float:
    """
    Calculate IV Rank from historical IV data.

    Returns: 0.0 to 1.0 (0% to 100%)
    """
    # Get 1-year IV history from database or IB
    iv_history = get_iv_history(symbol, days=365)

    current_iv = get_current_iv(symbol, ib_conn)
    iv_low = min(iv_history)
    iv_high = max(iv_history)

    if iv_high == iv_low:
        return 0.5  # No variation, return midpoint

    iv_rank = (current_iv - iv_low) / (iv_high - iv_low)
    return max(0.0, min(1.0, iv_rank))  # Clamp to 0-1


def should_trade_strategy(
    strategy_type: str,
    symbol: str,
    iv_rank: float
) -> tuple[bool, str]:
    """
    Check if strategy should be traded based on IV Rank.

    Returns: (should_trade, reason)
    """
    if strategy_type == "IRON_CONDOR":
        if iv_rank < 0.20:
            return False, f"IV Rank {iv_rank:.1%} too low for Iron Condor"
        return True, f"IV Rank {iv_rank:.1%} favorable for Iron Condor"

    elif strategy_type == "PUT_SPREAD":
        if iv_rank < 0.30:
            return False, f"IV Rank {iv_rank:.1%} too low for Put Spreads"
        return True, f"IV Rank {iv_rank:.1%} favorable for Put Spreads"

    elif strategy_type == "CALL_SPREAD":
        if iv_rank > 0.70:
            return False, f"IV Rank {iv_rank:.1%} too high for Call Spreads"
        return True, f"IV Rank {iv_rank:.1%} favorable for Call Spreads"

    return True, "No IV filter for this strategy"
```

### Dynamic Sizing by IV Rank

```python
def calculate_position_size(
    base_quantity: int,
    iv_rank: float,
    strategy_type: str
) -> int:
    """
    Scale position size based on IV Rank.

    Higher IV Rank = Larger size (premiums are richer)
    Lower IV Rank = Smaller size (premiums are meager)
    """
    # IV Rank multipliers
    if iv_rank < 0.30:
        multiplier = 0.5  # Half size in low IV
    elif iv_rank < 0.50:
        multiplier = 1.0  # Full size in normal IV
    elif iv_rank < 0.70:
        multiplier = 1.5  # 1.5x size in elevated IV
    else:
        multiplier = 2.0  # 2x size in extreme IV

    return int(base_quantity * multiplier)
```

---

## 3️⃣ Smooth Strategy Transitions

### Concept

Replace hard cutoffs (0.33, 0.66) with **transition zones** and **blended structures**.

### Option A: Transition Zones (Buffer Regions)

```python
def select_strategy_with_buffer(
    ml_probability: float,
    iv_rank: float
) -> str:
    """
    Select strategy with buffer zones to avoid whipsaw.
    """
    # Define zones with buffers
    if ml_probability < 0.25:
        return "PUT_SPREAD"  # Strong bearish

    elif 0.25 <= ml_probability < 0.40:
        # BUFFER ZONE: Could be Put Spread OR Iron Condor
        # Use IV Rank to decide:
        if iv_rank > 0.50:
            return "PUT_SPREAD"  # High IV = rich put premiums
        else:
            return "IRON_CONDOR"  # Low IV = better to stay neutral

    elif 0.40 <= ml_probability < 0.60:
        # CORE NEUTRAL ZONE
        return "IRON_CONDOR"

    elif 0.60 <= ml_probability < 0.75:
        # BUFFER ZONE: Could be Iron Condor OR Call Spread
        # Use IV Rank to decide:
        if iv_rank > 0.50:
            return "CALL_SPREAD"  # High IV = rich call premiums
        else:
            return "IRON_CONDOR"  # Low IV = better to stay neutral

    else:  # ml_probability >= 0.75
        return "CALL_SPREAD"  # Strong bullish
```

**Visual:**
```
PUT SPREAD    BUFFER      IRON CONDOR    BUFFER      CALL SPREAD
  Zone         Zone          Zone          Zone         Zone
   │            │              │             │             │
   │     ═══════╪═══════       │      ═══════╪═══════     │
   │     0.25   0.40          0.60          0.75         │
   │     ←--- 15% buffer ---→│←--- 15% buffer ---→│
   │            │              │             │             │
  0%          33%            50%           67%          100%
```

### Option B: Blended Structures (Advanced)

In transition zones, use **asymmetric Iron Condors** instead of vertical spreads.

```python
def build_blended_condor(
    symbol: str,
    ml_probability: float,
    iv_rank: float,
    ib_conn
) -> list:
    """
    Build blended Iron Condor in transition zones.

    Example: ML prob = 0.70 (mildly bullish)
    → Instead of pure Call Spread
    → Use Iron Condor with tighter put side and wider call side
    """
    price = get_current_price(symbol, ib_conn)

    if 0.60 <= ml_probability < 0.75:
        # Mildly bullish zone
        # Bias: Call spread wider (more credit), Put spread tighter (less risk)

        short_put = select_strike_by_delta(symbol, price, -0.15, 'PUT', ib_conn)  # Tighter
        long_put = short_put - 3  # Narrower put spread ($3 vs $5)

        short_call = select_strike_by_delta(symbol, price, +0.25, 'CALL', ib_conn)  # Wider
        long_call = short_call + 7  # Wider call spread ($7 vs $5)

    elif 0.25 <= ml_probability < 0.40:
        # Mildly bearish zone
        # Bias: Put spread wider (more credit), Call spread tighter (less risk)

        short_put = select_strike_by_delta(symbol, price, -0.25, 'PUT', ib_conn)  # Wider
        long_put = short_put - 7  # Wider put spread ($7 vs $5)

        short_call = select_strike_by_delta(symbol, price, +0.15, 'CALL', ib_conn)  # Tighter
        long_call = short_call + 3  # Narrower call spread ($3 vs $5)

    # Return legs
    return [
        {'action': 'BUY', 'right': 'PUT', 'strike': long_put, ...},
        {'action': 'SELL', 'right': 'PUT', 'strike': short_put, ...},
        {'action': 'SELL', 'right': 'CALL', 'strike': short_call, ...},
        {'action': 'BUY', 'right': 'CALL', 'strike': long_call, ...},
    ]
```

---

## 4️⃣ Skew-Aware Positioning

### Concept

Measure **put skew** and **call skew** in real-time, adjusting offsets accordingly.

### What is Skew?

```
Skew = IV of OTM option - IV of ATM option

Example:
ATM IV (265 strike) = 20%
OTM PUT IV (250 strike) = 25%  → Skew = +5% (puts expensive)
OTM CALL IV (280 strike) = 18% → Skew = -2% (calls cheap)
```

### Measuring Skew

```python
def calculate_skew(
    symbol: str,
    current_price: float,
    ib_conn
) -> dict:
    """
    Calculate put and call skew.

    Returns:
        {
            'put_skew': 0.05,     # +5% puts expensive
            'call_skew': -0.02,   # -2% calls cheap
            'skew_ratio': 2.5,    # Put skew 2.5x call skew
        }
    """
    from ib_async import Option

    # Get ATM IV
    atm_iv = get_current_iv(symbol, ib_conn)

    # Get OTM PUT IV (~20 Delta)
    put_strike = select_strike_by_delta(symbol, current_price, -0.20, 'PUT', ib_conn)
    put_opt = Option(symbol, expiration, put_strike, 'PUT', 'SMART')
    [put_ticker] = await ib_conn.ib.reqTickersAsync(put_opt)
    put_iv = put_ticker.impliedVol()

    # Get OTM CALL IV (~20 Delta)
    call_strike = select_strike_by_delta(symbol, current_price, +0.20, 'CALL', ib_conn)
    call_opt = Option(symbol, expiration, call_strike, 'CALL', 'SMART')
    [call_ticker] = await ib_conn.ib.reqTickersAsync(call_opt)
    call_iv = call_ticker.impliedVol()

    put_skew = put_iv - atm_iv
    call_skew = call_iv - atm_iv

    return {
        'put_skew': put_skew,
        'call_skew': call_skew,
        'skew_ratio': abs(put_skew) / abs(call_skew) if call_skew != 0 else 1.0
    }
```

### Adaptive Offsets Based on Skew

```python
def calculate_skew_adjusted_offsets(
    skew_data: dict,
    base_offset_put: float = 6.0,
    base_offset_call: float = 9.0
) -> dict:
    """
    Adjust strike offsets based on skew.

    Logic:
    - High put skew (+): Puts expensive → Move further out (reduce assignment risk)
    - High call skew (-): Calls expensive → Move further out (reduce assignment risk)
    """
    put_skew = skew_data['put_skew']
    call_skew = skew_data['call_skew']

    # Put adjustment: +1% skew = +$0.50 offset
    put_adjustment = max(put_skew * 50, -2)  # Cap at -$2
    adjusted_put_offset = base_offset_put + put_adjustment

    # Call adjustment: -1% skew = +$0.50 offset
    call_adjustment = max(-call_skew * 50, -2)  # Cap at -$2
    adjusted_call_offset = base_offset_call + call_adjustment

    return {
        'put_offset': adjusted_put_offset,
        'call_offset': adjusted_call_offset,
        'put_skew': put_skew,
        'call_skew': call_skew
    }
```

**Example:**

```
Normal Market:
- Put skew: +2%
- Call skew: -1%
→ Put offset: $6 + $1 = $7
→ Call offset: $9 + $0.50 = $9.50

Crash Fear (High Put Skew):
- Put skew: +8%
- Call skew: -2%
→ Put offset: $6 + $4 = $10 (move puts further out)
→ Call offset: $9 + $1 = $10
```

---

## 5️⃣ Defense First: Rolling Exit Strategy

### Concept

When one side of an Iron Condor is threatened, **roll the untested side** to collect additional credit and widen breakevens.

### When to Roll

**Roll Triggers:**
1. Short strike is within **5%** of current price
2. Delta of short option > **0.30**
3. Loss on threatened side > **50%** of max loss

### Rolling Logic

```python
def should_roll_defense(
    position: dict,
    current_price: float
) -> dict:
    """
    Check if position should roll defense.

    Returns:
        {
            'should_roll': True/False,
            'threatened_side': 'PUT' or 'CALL',
            'safe_side': 'CALL' or 'PUT',
            'action': 'ROLL_UP' or 'ROLL_DOWN',
        }
    """
    legs = position['legs']
    short_put = next(l for l in legs if l['action'] == 'SELL' and l['right'] == 'PUT')
    short_call = next(l for l in legs if l['action'] == 'SELL' and l['right'] == 'CALL')

    # Check PUT side
    put_distance = (current_price - short_put['strike']) / current_price
    put_delta = short_put.get('delta', 0)

    # Check CALL side
    call_distance = (short_call['strike'] - current_price) / current_price
    call_delta = short_call.get('delta', 0)

    # Determine threatened side
    if put_distance < 0.05 or put_delta < -0.30:
        return {
            'should_roll': True,
            'threatened_side': 'PUT',
            'safe_side': 'CALL',
            'action': 'ROLL_UP_CALLS'  # Roll CALL spreads up (closer to price)
        }

    elif call_distance < 0.05 or call_delta > 0.30:
        return {
            'should_roll': True,
            'threatened_side': 'CALL',
            'safe_side': 'PUT',
            'action': 'ROLL_DOWN_PUTS'  # Roll PUT spreads down (closer to price)
        }

    return {'should_roll': False}


def execute_roll(
    symbol: str,
    position: dict,
    roll_direction: str,  # 'ROLL_UP_CALLS' or 'ROLL_DOWN_PUTS'
    ib_conn
) -> dict:
    """
    Execute rolling defense.

    Process:
    1. Close existing safe-side spread (take profit)
    2. Open new safe-side spread closer to current price (collect more credit)
    3. Use new credit to widen breakevens on threatened side
    """
    current_price = get_current_price(symbol, ib_conn)
    legs = position['legs']

    if roll_direction == 'ROLL_UP_CALLS':
        # PUT side is threatened, roll CALL side up

        # Close existing CALL spread
        old_call_spread = [l for l in legs if l['right'] == 'CALL']
        close_pnl = close_spread(old_call_spread, ib_conn)

        # Open new CALL spread closer to price
        new_short_call = select_strike_by_delta(symbol, current_price, +0.25, 'CALL', ib_conn)
        new_long_call = new_short_call + 5

        new_call_spread = open_spread(new_short_call, new_long_call, 'CALL', ib_conn)
        new_credit = new_call_spread['net_credit']

        # Total improvement
        total_credit = close_pnl + new_credit

        return {
            'action': 'ROLL_UP_CALLS',
            'close_pnl': close_pnl,
            'new_credit': new_credit,
            'total_credit_collected': total_credit,
            'message': f'Rolled CALLs up, collected ${total_credit:.2f} to defend PUT side'
        }

    elif roll_direction == 'ROLL_DOWN_PUTS':
        # CALL side is threatened, roll PUT side down

        # Close existing PUT spread
        old_put_spread = [l for l in legs if l['right'] == 'PUT']
        close_pnl = close_spread(old_put_spread, ib_conn)

        # Open new PUT spread closer to price
        new_short_put = select_strike_by_delta(symbol, current_price, -0.25, 'PUT', ib_conn)
        new_long_put = new_short_put - 5

        new_put_spread = open_spread(new_short_put, new_long_put, 'PUT', ib_conn)
        new_credit = new_put_spread['net_credit']

        # Total improvement
        total_credit = close_pnl + new_credit

        return {
            'action': 'ROLL_DOWN_PUTS',
            'close_pnl': close_pnl,
            'new_credit': new_credit,
            'total_credit_collected': total_credit,
            'message': f'Rolled PUTs down, collected ${total_credit:.2f} to defend CALL side'
        }
```

### Rolling Example

```
BEFORE ROLL:
IWM @ $273 (threatening CALL side)
┌─────────────────────────────────────────┐
│ PUT Spread: $240/$235 (worth $0.05)    │ ← Safe, profitable
│ CALL Spread: $275/$280 (worth $3.50)   │ ← Threatened
│ Max Loss: $500                          │
└─────────────────────────────────────────┘

ROLL EXECUTION:
1. Close PUT spread: +$0.05 profit
2. Open new PUT spread at $268/$263: +$1.50 credit
3. Total collected: $1.55

AFTER ROLL:
IWM @ $273
┌─────────────────────────────────────────┐
│ PUT Spread: $268/$263 (worth $1.50)    │ ← New position
│ CALL Spread: $275/$280 (worth $3.50)   │ ← Still threatened
│ Max Loss: $500 - $1.55 = $348.45       │ ← Reduced!
│ CALL Breakeven: $280 - $1.55 = $278.45 │ ← Improved!
└─────────────────────────────────────────┘
```

**Benefits:**
- Collected $1.55 to reduce risk
- Widened CALL breakeven by $1.55
- Reduced max loss from $500 to $348
- "Financing defense with profits"

---

## 6️⃣ Correlation Risk Management

### Concept

Implement **portfolio delta limits** to avoid tripling exposure on correlated assets.

### Correlation Matrix

```
          SPY     QQQ     IWM
SPY      1.00    0.92    0.95
QQQ      0.92    1.00    0.89
IWM      0.95    0.89    1.00
```

### Implementation: Best Signal Selection

```python
def select_best_signals(
    predictions: dict,  # {symbol: ml_probability}
    iv_ranks: dict     # {symbol: iv_rank}
) -> list:
    """
    Select best signals from correlated assets.

    Logic:
    1. Group signals by strategy type
    2. For correlated signals, pick highest ML prob + highest IV rank
    3. Limit to 1 signal per correlation cluster
    """
    signals = []

    # Group by strategy
    put_spreads = []
    iron_condors = []
    call_spreads = []

    for symbol, prob in predictions.items():
        if prob < 0.33:
            put_spreads.append((symbol, prob))
        elif prob < 0.66:
            iron_condors.append((symbol, prob))
        else:
            call_spreads.append((symbol, prob))

    # For each group, select best signal
    selected = []

    # Process PUT SPREADS
    if put_spreads:
        # Sort by: (1) ML probability, (2) IV rank
        put_spreads.sort(key=lambda x: (x[1], iv_ranks[x[0]]), reverse=True)
        best_put = put_spreads[0]
        selected.append(best_put)

        # Skip others (correlated)
        logger.info(f"Selected {best_put[0]} Put Spread (prob: {best_put[1]:.2f})")
        for symbol, _ in put_spreads[1:]:
            logger.info(f"Skipped {symbol} Put Spread (correlated with {best_put[0]})")

    # Process IRON CONDORS
    if iron_condors:
        iron_condors.sort(key=lambda x: (x[1], iv_ranks[x[0]]), reverse=True)
        best_ic = iron_condors[0]
        selected.append(best_ic)

        for symbol, _ in iron_condors[1:]:
            logger.info(f"Skipped {symbol} Iron Condor (correlated with {best_ic[0]})")

    # Process CALL SPREADS
    if call_spreads:
        call_spreads.sort(key=lambda x: (x[1], iv_ranks[x[0]]), reverse=True)
        best_call = call_spreads[0]
        selected.append(best_call)

        for symbol, _ in call_spreads[1:]:
            logger.info(f"Skipped {symbol} Call Spread (correlated with {best_call[0]})")

    return selected
```

### Portfolio Delta Limits

```python
def check_portfolio_delta_limit(
    new_position: dict,
    existing_positions: list
) -> tuple[bool, str]:
    """
    Check if adding new position would exceed portfolio delta limits.

    Rules:
    - Max net delta: +50 (equivalent to 50 SPY shares)
    - Max net delta per direction: +30 bullish, -30 bearish
    """
    # Calculate portfolio delta
    portfolio_delta = sum(p.get('net_delta', 0) for p in existing_positions)
    new_delta = new_position.get('net_delta', 0)

    total_delta = portfolio_delta + new_delta

    # Check limits
    if abs(total_delta) > 50:
        return False, f"Portfolio delta {total_delta:.0f} exceeds limit of ±50"

    if total_delta > 30:
        return False, f"Portfolio bullish delta {total_delta:.0f} exceeds limit of +30"

    if total_delta < -30:
        return False, f"Portfolio bearish delta {total_delta:.0f} exceeds limit of -30"

    return True, f"Portfolio delta {total_delta:.0f} within limits"
```

---

## 7️⃣ Time Decay Acceleration (Gamma Week Rule)

### Concept

Exit positions at **21 DTE** instead of 5 DTE to avoid gamma explosion.

### Gamma Risk by DTE

```
DTE 45: Gamma = 0.008 (manageable)
DTE 30: Gamma = 0.015 (increasing)
DTE 21: Gamma = 0.030 (threshold) ← EXIT HERE
DTE 14: Gamma = 0.060 (danger zone)
DTE  7: Gamma = 0.120 (red zone)
DTE  5: Gamma = 0.200 (explosive)
DTE  1: Gamma = 0.500 (insane)
```

### Why 21 DTE?

**Professional Standard:**
```
21 DTE Rule (Used by market makers):
- At 21 DTE, theta decay still strong
- Gamma risk hasn't exploded yet
- Can close position for 80-90% of max profit
- Avoids "Gamma Week" (last 2 weeks before expiration)
```

**Comparison:**

| Metric | 5 DTE Exit | 21 DTE Exit |
|--------|-----------|------------|
| **Theta Capture** | 95% | 80-85% |
| **Gamma Risk** | Very High | Low |
| **Whipsaw Risk** | Extreme | Minimal |
| **Slippage Risk** | High | Low |
| **Peace of Mind** | Stressful | Calm |

### Implementation

```python
def check_time_exit(
    position: dict,
    current_dte: int
) -> tuple[bool, str]:
    """
    Check if position should be closed based on DTE.

    Returns: (should_exit, reason)
    """
    # New rule: Exit at 21 DTE
    if current_dte <= 21:
        return True, f"DTE {current_dte} <= 21 (gamma threshold)"

    # Old rule: Exit at 5 DTE (kept as safety net)
    if current_dte <= 5:
        return True, f"DTE {current_dte} <= 5 (emergency exit)"

    return False, f"DTE {current_dte} > 21, hold position"


def calculate_exit_premium_at_21dte(
    entry_premium: float,
    entry_dte: int,
    current_dte: int
) -> float:
    """
    Estimate premium value at 21 DTE using theta decay.

    Formula (approximate):
    premium_remaining = entry_premium × (current_dte / entry_dte)^0.7

    The 0.7 exponent accounts for accelerating theta decay.
    """
    if current_dte <= 21:
        time_ratio = 21 / entry_dte
        estimated_premium = entry_premium * (time_ratio ** 0.7)
        return estimated_premium

    return entry_premium
```

### Example: 21 DTE Exit vs 5 DTE Exit

```
IRON CONDOR: IWM, Entry @ $2.55 credit, 42 DTE

Path 1: HOLD TO 5 DTE (OLD METHOD)
Day 42: Enter @ $2.55 credit
Day 21: Position worth $0.80 (68% profit)
Day 14: Position worth $0.50 (80% profit)
Day  7: Market drops 2%, position worth $2.00 (threatened)
Day  5: Market drops another 1%, position worth $4.50 (loss)
Day  1: Market stabilizes, position worth $5.00 (max loss)
Result: -$2.45 loss

Path 2: EXIT AT 21 DTE (NEW METHOD)
Day 42: Enter @ $2.55 credit
Day 21: Market unchanged, close @ $0.50
Result: +$2.05 profit (80% capture)

Lesson: Would rather make 80% 10 times than make 100% once and lose it all.
```

---

## Implementation Roadmap

### Phase 1: Critical Fixes (Week 1)

**Priority: 🔴 URGENT**

1. **Implement Sigma-Based Strike Selection**
   - File: `v4/strategies/strategy_builder.py`
   - Replace fixed $6/$9 offsets with delta targeting
   - Test in paper trading for 1 week

2. **Add IV Rank Filtering**
   - File: `v4/dashboard/components/strategy_planner.py`
   - Add IV rank calculation
   - Filter trades by IV rank thresholds
   - Log IV rank in strategy executions

3. **Change DTE Exit to 21 Days**
   - File: `v4/execution/position_monitor.py`
   - Change `if dte <= 5:` to `if dte <= 21:`
   - Backtest to verify no loss of profitability

### Phase 2: Advanced Features (Week 2-3)

**Priority: 🟡 HIGH**

4. **Implement Transition Zones**
   - File: `v4/strategies/strategy_router.py`
   - Replace hard cutoffs with buffer regions
   - Add IV rank decision logic in buffers

5. **Add Rolling Defense**
   - File: `v4/execution/position_monitor.py`
   - Implement roll detection logic
   - Add roll execution functions
   - Paper trade for 2 weeks

6. **Correlation Management**
   - File: `v4/dashboard/pages/planned_orders.py`
   - Implement best signal selection
   - Add portfolio delta tracking
   - Limit to 1 signal per strategy type

### Phase 3: Optimization (Week 4)

**Priority: 🟢 MEDIUM**

7. **Skew Measurement**
   - File: `v4/strategies/strategy_builder.py`
   - Calculate put/call skew
   - Adjust offsets based on skew

8. **Dynamic Position Sizing**
   - File: `v4/dashboard/pages/planned_orders.py`
   - Scale size by IV rank
   - Scale size by ML confidence

9. **Backtesting & Validation**
   - Run historical backtests
   - Compare old vs new strategies
   - Measure improvement in win rate, R:R, max drawdown

---

## Code Examples

### Example 1: Advanced Iron Condor Entry

```python
async def build_advanced_iron_condor(
    symbol: str,
    ml_probability: float,
    ib_conn
) -> dict:
    """
    Build Iron Condor with all advanced features:
    - Delta-based strikes
    - IV rank filtering
    - Skew adjustment
    - Transition zone blending
    """
    # Get market data
    price = get_current_price(symbol, ib_conn)
    iv_rank = get_iv_rank(symbol, ib_conn)
    skew = calculate_skew(symbol, price, ib_conn)

    # IV Rank filter
    should_trade, reason = should_trade_strategy("IRON_CONDOR", symbol, iv_rank)
    if not should_trade:
        logger.warning(f"Skipping {symbol}: {reason}")
        return None

    # Calculate target deltas based on IV rank
    if iv_rank < 0.40:
        target_delta = 0.15  # Tighter in low IV
    elif iv_rank < 0.60:
        target_delta = 0.20  # Standard
    else:
        target_delta = 0.25  # Wider in high IV

    # Calculate skew-adjusted offsets
    skew_adjustments = calculate_skew_adjusted_offsets(skew)

    # Select strikes using delta
    short_put = await select_strike_by_delta(
        symbol, price, -target_delta, 'PUT', ib_conn
    )
    long_put = short_put - 5

    short_call = await select_strike_by_delta(
        symbol, price, target_delta, 'CALL', ib_conn
    )
    long_call = short_call + 5

    # Get option prices
    legs = await get_leg_prices(
        symbol, [long_put, short_put, short_call, long_call],
        ['PUT', 'PUT', 'CALL', 'CALL'],
        ['BUY', 'SELL', 'SELL', 'BUY'],
        ib_conn
    )

    # Calculate metrics
    net_credit = sum(l['premium'] for l in legs if l['action'] == 'SELL']) - \
                 sum(l['premium'] for l in legs if l['action'] == 'BUY')

    return {
        'symbol': symbol,
        'strategy': 'IRON_CONDOR',
        'legs': legs,
        'net_credit': net_credit,
        'iv_rank': iv_rank,
        'skew': skew,
        'target_deltas': {'put': -target_delta, 'call': target_delta},
        'ml_probability': ml_probability
    }
```

### Example 2: Rolling Defense Execution

```python
async def monitor_and_roll(
    position: dict,
    ib_conn
) -> dict:
    """
    Monitor position and execute rolling defense if needed.
    """
    symbol = position['symbol']
    current_price = get_current_price(symbol, ib_conn)
    current_dte = calculate_dte(position['expiration'])

    # Check if roll is needed
    roll_decision = should_roll_defense(position, current_price)

    if roll_decision['should_roll']:
        logger.warning(
            f"{symbol} {position['strategy']}: "
            f"{roll_decision['threatened_side']} side threatened, "
            f"executing {roll_decision['action']}"
        )

        # Execute roll
        roll_result = await execute_roll(
            symbol, position, roll_decision['action'], ib_conn
        )

        logger.info(roll_result['message'])
        return roll_result

    # Check time exit (21 DTE rule)
    should_exit, reason = check_time_exit(position, current_dte)
    if should_exit:
        return {'action': 'CLOSE', 'reason': reason}

    # Check take profit / stop loss
    current_value = calculate_position_value(position, current_price)
    entry_credit = position['net_credit']

    if current_value <= entry_credit * 0.20:
        return {'action': 'CLOSE', 'reason': f"Take profit: {current_value:.2f} <= 80% target"}

    if current_value >= entry_credit * 2.0:
        return {'action': 'CLOSE', 'reason': f"Stop loss: {current_value:.2f} >= 2x premium"}

    return {'action': 'HOLD', 'reason': 'No exit criteria met'}
```

### Example 3: Portfolio Risk Check

```python
def validate_portfolio_risk(
    new_signals: list,
    existing_positions: list
) -> dict:
    """
    Validate portfolio-level risk before executing new signals.

    Returns:
        {
            'approved': True/False,
            'signals_to_execute': [...],
            'rejected_signals': [...],
            'reason': '...'
        }
    """
    # Group signals by strategy type
    signal_groups = {
        'PUT_SPREAD': [],
        'IRON_CONDOR': [],
        'CALL_SPREAD': []
    }

    for signal in new_signals:
        strategy = determine_strategy_type(signal['ml_probability'])
        signal_groups[strategy].append(signal)

    # Select best signal from each group (correlation filter)
    selected_signals = []
    rejected_signals = []

    for strategy_type, signals in signal_groups.items():
        if not signals:
            continue

        # Sort by ML probability, then IV rank
        signals.sort(
            key=lambda x: (x['ml_probability'], x.get('iv_rank', 0)),
            reverse=True
        )

        # Take best signal
        selected_signals.append(signals[0])

        # Reject others (correlated)
        for signal in signals[1:]:
            rejected_signals.append({
                'signal': signal,
                'reason': f"Correlated with {signals[0]['symbol']} (lower ML prob)"
            })

    # Check portfolio delta
    for signal in selected_signals:
        can_add, reason = check_portfolio_delta_limit(signal, existing_positions)
        if not can_add:
            rejected_signals.append({'signal': signal, 'reason': reason})
            selected_signals.remove(signal)

    return {
        'approved': len(selected_signals) > 0,
        'signals_to_execute': selected_signals,
        'rejected_signals': rejected_signals,
        'reason': f"{len(selected_signals)} signals approved, {len(rejected_signals)} rejected"
    }
```

---

## Summary Comparison Table

| Feature | Current (Retail) | Advanced (Pro) | Improvement |
|---------|------------------|----------------|-------------|
| **Strike Selection** | Fixed $6/$9 offsets | **Delta/Sigma dynamic** | 🔴 Critical |
| **Volatility Filter** | None | **IV Rank filtering** | 🔴 Critical |
| **Strategy Transitions** | Hard 0.33/0.66 cutoffs | **Smooth transition zones** | 🟡 High |
| **Skew Adaptation** | Fixed asymmetry | **Real-time skew measurement** | 🟡 High |
| **Defense Strategy** | Binary TP/SL | **Rolling defense** | 🟡 High |
| **Correlation** | Trade all signals | **Best signal selection** | 🔴 Critical |
| **Time Exit** | 5 DTE | **21 DTE** | 🔴 Critical |
| **Position Sizing** | Fixed 1 contract | **IV/confidence weighted** | 🟢 Medium |
| **Portfolio Delta** | No limits | **±50 delta limit** | 🟡 High |

---

## Expected Performance Improvement

**Backtest Hypothesis:**

| Metric | Current System | Advanced System | Improvement |
|--------|----------------|-----------------|-------------|
| **Win Rate** | 65% | 75-80% | +10-15% |
| **Avg Return** | 15% | 20-25% | +5-10% |
| **Max Drawdown** | -30% | -15% | 50% reduction |
| **Sharpe Ratio** | 1.2 | 1.8-2.0 | +50-67% |
| **Whipsaw Losses** | Frequent | Rare | -80% |
| **Gamma Losses** | Common | Eliminated | -100% |

---

## Testing Checklist

Before deploying advanced system:

- [ ] **Paper trade delta-based strikes** for 2 weeks
- [ ] **Implement IV rank calculation** and validate
- [ ] **Test 21 DTE exit** on historical data
- [ ] **Backtest rolling logic** on 1 year of data
- [ ] **Validate correlation filters** reduce correlation risk
- [ ] **Test transition zones** don't increase whipsaw
- [ ] **Measure actual improvement** in key metrics
- [ ] **Monitor portfolio delta** stays within limits
- [ ] **Compare slippage** old vs new system

---

## Quick Reference Card

### IV Rank Filters

```
IRON CONDOR:
  IV Rank < 20%: AVOID
  IV Rank 20-40%: Conservative (15 Delta)
  IV Rank 40-60%: Normal (20 Delta)
  IV Rank 60-80%: Aggressive (25 Delta)
  IV Rank > 80%: Maximum (30 Delta)

PUT SPREAD:
  IV Rank < 30%: AVOID
  IV Rank 30-100%: Trade

CALL SPREAD:
  IV Rank < 70%: Trade
  IV Rank > 70%: AVOID
```

### Transition Zones

```
ML Probability:
  0-25%:   PUT SPREAD (strong bearish)
  25-40%:  BUFFER (use IV rank to decide)
  40-60%:  IRON CONDOR (neutral)
  60-75%:  BUFFER (use IV rank to decide)
  75-100%: CALL SPREAD (strong bullish)
```

### Exit Rules

```
21 DTE: EXIT (gamma threshold)
50% Profit: Consider rolling
80% Profit: Take profit (or roll)
2x Loss: Stop loss (or roll)
Delta > 0.30: Assignment risk (exit or roll)
```

---

**Document Version:** 5.0 (Advanced)
**Last Modified:** 2026-01-15
**Author:** V4 Trading System (Enhanced with Professional Concepts)
**Status:** Ready for Implementation
