# Strategy Builder: Rules and Results Analysis

**Generated:** 2026-01-22
**Purpose:** Document the written rules used by the strategy builder and analyze results from existing data

---

## Part 1: Strategy Builder Rules (Code Logic)

### Iron Condor Strategy Rules

**Entry Rules:**
```python
# From v5/strategies/strategy_builder.py:build_iron_condor()

1. Get underlying price from IB
2. Fetch option snapshots from Delta Lake (option_snapshots table)
3. Find ATM (at-the-money) strike

4. Select short strikes using DELTA ranges:
   - Short Call: delta 0.30 to 0.40 (slightly OTM)
   - Short Put: delta -0.40 to -0.30 (slightly OTM)

5. Select long strikes using OFFSET from shorts:
   - Long Call: short_call_strike + $10 (wing protection)
   - Long Put: short_put_strike - $10 (wing protection)

6. VALIDATION (NEW - after bug fix):
   - ✓ short_put_strike < short_call_strike (prevent inversion)
   - ✓ put_width > 0 (short_put - long_put must be positive)
   - ✓ call_width > 0 (long_call - short_call must be positive)

7. Build 4 legs with mid-price premiums:
   Leg 1: SELL CALL @ short_call_strike
   Leg 2: BUY CALL @ long_call_strike
   Leg 3: SELL PUT @ short_put_strike
   Leg 4: BUY PUT @ long_put_strike
```

**Target Structure:**
```
Long Put < Short Put < Short Call < Long Call
  (wing)    (short)    (short)     (wing)

Example: 250 < 255 < 265 < 270 (valid Iron Condor)
```

---

### Call Spread Strategy Rules

**Entry Rules:**
```python
# From v5/strategies/strategy_builder.py:build_call_spread()

1. Get underlying price from IB
2. Fetch option snapshots from Delta Lake
3. Find ATM strike

4. Select strikes:
   - Short Call: delta 0.30 to 0.40
   - Long Call: short_call_strike + $10 (offset)

5. Build 2 legs:
   Leg 1: SELL CALL @ short_strike
   Leg 2: BUY CALL @ long_strike (wing protection)
```

**Target Structure:**
```
Long Call > Short Call
  (wing)    (short)

Example: Buy $615, Sell $605 (bearish spread)
```

---

### Put Spread Strategy Rules

**Entry Rules:**
```python
# From v5/strategies/strategy_builder.py:build_put_spread()

1. Get underlying price from IB
2. Fetch option snapshots from Delta Lake
3. Find ATM strike

4. Select strikes:
   - Short Put: delta -0.40 to -0.30
   - Long Put: short_put_strike - $10 (offset)

5. Build 2 legs:
   Leg 1: SELL PUT @ short_strike
   Leg 2: BUY PUT @ long_strike (wing protection)
```

**Target Structure:**
```
Short Put > Long Put
  (short)    (wing)

Example: Sell $266, Buy $256 (bullish spread)
```

---

## Part 2: Analysis of Existing Strategy Data

### Data Overview

**Total Strategies Analyzed:** 59 strategies
**Strategies with Bugs:** Multiple issues identified

---

### Critical Bug: Strategy 18, 22, 24, 27 (Inverted Iron Condors)

**Strategy 18 - IWM Iron Condor:**
```
Leg 1: SELL CALL @ $260.00  (short call)
Leg 2: BUY  CALL @ $270.00  (long call wing)
Leg 3: SELL PUT  @ $266.00  ❌ (short put TOO HIGH)
Leg 4: BUY  PUT  @ $260.00  (long put wing)

PROBLEM: short_put ($266) >= short_call ($260)
This is an INVERTED Iron Condor structure!

VALIDATION FAILED:
✗ Should be: Long Put < Short Put < Short Call < Long Call
✗ Actually is: 260 < 266 < 260 < 270
                  ↑         ↑
               (LP=260) (SP=266 > SC=260) ← INVERSION!

Net Premium Received: $8.43 + $4.77 - $7.75 - $5.12 = $0.33
Credit: Small (inverted structure reduces credit)

Greeks:
- Net Delta: 0.696 - 0.540 - 0.384 + 0.360 = 0.132 (slightly bullish)
- Should be near-neutral for IC
```

**Why This Happened:**
The delta-based selection picked:
- Short Call at delta ~0.30-0.40 → $260
- Short Put at delta ~-0.40 to -0.30 → $266
- But $266 > $260 creates an invalid structure!

**Impact of Inverted Structure:**
1. **Risk Profile Wrong:** Not a proper Iron Condor risk/reward
2. **Margin Higher:** Brokers may require more margin
3. **Execution May Fail:** Some brokers reject inverted structures
4. **Greeks Off:** Net delta not neutral as intended

---

### Valid Strategies: Call Spreads

**Strategies 4-17, 19-21, 23, 25-26: Call Spreads (Valid)**

**Example: Strategy 5 - SPY Call Spread:**
```
Leg 1: SELL CALL @ $618.00  (short)
Leg 2: BUY  CALL @ $624.00  (long wing)

✓ VALID: Long Call ($624) > Short Call ($618)
Width: $6

Premium Received: $13.81 - $10.69 = $3.12 (credit)
Max Profit: $3.12
Max Loss: $6.00 - $3.12 = $2.88

Greeks:
- Net Delta: 0.467 - 0.403 = 0.064 (slightly bullish)
- Net Theta: -0.243 + 0.226 = -0.017 (time decay helps)
```

**Analysis:**
- ✓ All call spreads have valid structure
- ✓ Widths consistent ($5-10)
- ✓ Premiums reasonable
- ✓ Greeks as expected for spreads

---

### Current Open Positions

**Strategies 28-59: Currently OPEN**

**Observations:**
1. **Most are single legs** (not complete strategies)
2. **Strategies 29-37, 39-59:** Only showing 1-2 legs each
3. **Possible incomplete execution:** Some strategies may have legs that failed to fill

**Example: Strategy 40**
```
Leg 1: BUY CALL @ $615.00, Qty: 4 (4 contracts!)

Note: Quantity of 4 is unusual - most strategies use qty=1
```

---

### Patterns Identified

**1. Repeated Strike Prices:**
```
$693 CALL (SPY): Strategies 4, 7, 10, 13, 16, 19, 21, 25, 31-38, 40-59
$695 CALL (SPY): Strategies 4, 7, 10, 13, 16, 19, 21, 25
$605 CALL (IWM): Strategies 8, 11, 14, 17, 20, 23, 26, 29, 36, 39, 42, 45, 48, 51, 54, 57
$615 CALL (IWM): Strategies 17, 20, 23, 26, 30, 37, 40, 43, 46, 49, 52, 55, 58
$260 CALL (IWM): Strategies 6, 9, 12, 15, 18, 22, 24, 27
```

**Pattern:** Same strikes used repeatedly across multiple strategies
- **Possible Issue:** Not adjusting for underlying price changes
- **Possible Issue:** Stale strike selection logic

**2. Quantity Variations:**
```
Most strategies: Qty = 1
Strategy 28: Qty = 1
Strategy 40, 43, 46, 49, 52, 55, 58: Qty = 4 (unusual!)
```

**Pattern:** Some strategies have 4x position size
- **Question:** Is this intentional scaling or a bug?
- **Risk:** 4x size = 4x risk

**3. Zero Greeks in Some Legs:**
```
Strategy 28:
  Leg 1: SELL PUT @ $266.00
  Delta: 0.000, Theta: 0.000 (missing Greeks!)
```

**Pattern:** Some legs have zero Greeks
- **Indicates:** Missing data from IB or Delta Lake
- **Risk:** Cannot accurately assess position risk

---

### Bug Summary

**Critical Bugs Found:**

1. **Inverted Iron Condors (Strategies 18, 22, 24, 27)**
   - Short PUT > Short CALL
   - Violates Iron Condor structure
   - **Status:** FIXED by validation in v5/strategies/strategy_builder.py

2. **Zero Premium Risk**
   - Some legs could have premium = 0
   - **Status:** FIXED by validation

3. **Zero Quantity Risk**
   - Some legs could have quantity = 0
   - **Status:** FIXED by validation in strategy_repository.py

4. **Missing Greeks**
   - Some legs have delta/theta = 0
   - **Status:** Should reject or warn (validation added)

5. **Strike Selection Not Validating Availability**
   - Could select non-existent strikes
   - **Status:** FIXED by strike side validation

---

### Validation Rules Added (After Fix)

**New Validation Methods:**

```python
def _validate_iron_condor_structure(
    long_put_strike,
    short_put_strike,
    short_call_strike,
    long_call_strike,
    symbol
):
    """Enforces: LP < SP < SC < LC"""

    # Rule 1: Ascending order
    if not (long_put_strike < short_put_strike <
            short_call_strike < long_call_strike):
        raise ValueError("Strikes not in ascending order")

    # Rule 2: Positive wing widths
    put_width = short_put_strike - long_put_strike
    call_width = long_call_strike - short_call_strike
    if put_width <= 0 or call_width <= 0:
        raise ValueError("Wing widths must be positive")

    # Rule 3: Minimum widths
    if put_width < 1.0 or call_width < 1.0:
        raise ValueError("Wings too narrow (< $1)")

def _validate_strategy_legs(legs, strategy_type, symbol):
    """Validates legs before returning"""

    # Rule 1: No zero premiums
    if any(leg['premium'] == 0 for leg in legs):
        raise ValueError("Zero premium found")

    # Rule 2: No zero quantities
    if any(leg['quantity'] == 0 for leg in legs):
        raise ValueError("Zero quantity found")

    # Rule 3: Warn on missing Greeks
    if any(leg.get('delta', 0) == 0 for leg in legs
           if leg['premium'] > 0):
        logger.warning("Missing Greeks data")
```

---

## Recommendations

### Immediate Actions

1. **Review Open Strategies (28-59)**
   - Check for incomplete structures
   - Verify quantities are intentional
   - Validate Greeks data

2. **Fix Inverted Strategies**
   - Strategies 18, 22, 24, 27 have inverted Iron Condors
   - Consider closing or adjusting these positions

3. **Audit Strike Selection**
   - Why same strikes used repeatedly?
   - Should adjust for underlying price changes
   - Consider volatility-adjusted deltas

### Process Improvements

1. **Pre-Trade Validation Checklist**
   - ✓ Structure validation (LP < SP < SC < LC)
   - ✓ All premiums > 0
   - ✓ All quantities >= 1
   - ✓ Greeks data present
   - ✓ Total premium within risk limits

2. **Post-Trade Verification**
   - ✓ All legs filled correctly
   - ✓ Net Greeks within expected range
   - ✓ Margin requirements acceptable

3. **Monitoring**
   - Alert on inverted structures
   - Alert on unusual quantities (e.g., 4x)
   - Alert on missing Greeks

---

## Conclusion

**The strategy builder rules are now properly validated after the bug fixes.**

**Before Fix:**
- ❌ Could create inverted Iron Condors (Strategy 18)
- ❌ Could have zero premiums/quantities
- ❌ No structure validation

**After Fix:**
- ✅ Iron Condor structure enforced (LP < SP < SC < LC)
- ✅ Zero values rejected with errors
- ✅ Comprehensive validation prevents invalid strategies
- ✅ Clear error messages for debugging

**Next Steps:**
1. Review and potentially close inverted strategies
2. Audit open positions for completeness
3. Improve strike selection to avoid repetition
4. Add monitoring for unusual quantities
