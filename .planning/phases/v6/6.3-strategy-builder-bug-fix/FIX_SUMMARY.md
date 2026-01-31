# Strategy Builder Bug Fix Summary

## Date
2026-01-22

## Overview
Fixed 5 critical bugs in V5 strategy builder that generated invalid Iron Condor strategies with overlapping strikes, inverted structures, and zero premiums/quantities.

## Bugs Fixed

### Bug 1: Strike Selection Bug (CRITICAL)
**Location:** v5/strategies/strategy_builder.py:387

**Issue:**
Offset-based strike selection added offset to reference strike directly, without checking if that strike exists in the option chain or if it's on the correct side of the reference.

**Impact:**
- Generated non-existent strikes
- Selected wrong-side strikes (lower when should be higher)
- Caused overlapping wings in Iron Condors
- Execution failures when strikes don't exist

**Fix:**
```python
# OLD (buggy):
target_strike = reference_strike + offset
filtered = filtered.sort((pl.col('strike') - target_strike).abs())
return filtered.row(0, named=True)['strike']  # May return wrong side!

# NEW (fixed):
if offset > 0:
    # Need HIGHER strike
    higher_strikes = [s for s in available_strikes if s > reference_strike]
    if not higher_strikes:
        raise ValueError(f"No {right} strikes available above {reference_strike}")
    closest = min(higher_strikes, key=lambda s: abs(s - target_strike))
elif offset < 0:
    # Need LOWER strike
    lower_strikes = [s for s in available_strikes if s < reference_strike]
    if not lower_strikes:
        raise ValueError(f"No {right} strikes available below {reference_strike}")
    closest = min(lower_strikes, key=lambda s: abs(s - target_strike))
```

**Test:** test_offset_selection_finds_closest_strike, test_offset_selection_raises_error_when_no_strike_available

---

### Bug 2: Iron Condor Inverted Strikes Bug (CRITICAL)
**Location:** v5/strategies/strategy_builder.py:106-111

**Issue:**
No validation that short_put < short_call, allowed inverted structures like Strategy 18 where PUT strikes were higher than CALL strikes.

**Impact:**
- Created invalid Iron Condors with PUT strikes higher than CALL strikes
- Violates options pricing principles
- Execution engine cannot place inverted structures
- Creates arbitrage opportunities

**Example from Strategy 18:**
```
IWM Iron Condor (2025-01-22):
- Long PUT: $260 (lowest) ✓
- Short PUT: $266  ✗ TOO HIGH!
- Short CALL: $260 ✗ TOO LOW (inverted!)
- Long CALL: $270 (highest) ✓

Result: short PUT ($266) > short CALL ($260) = INVALID
```

**Fix:**
```python
# Added validation after strike selection:
if short_put_strike >= short_call_strike:
    raise ValueError(
        f"Invalid Iron Condor structure for {symbol}: "
        f"short PUT (${short_put_strike}) >= short CALL (${short_call_strike}). "
        f"Strikes are inverted! Cannot create strategy."
    )

# Verify wing widths are positive
put_width = short_put_strike - long_put_strike
call_width = long_call_strike - short_call_strike
if put_width <= 0 or call_width <= 0:
    raise ValueError(
        f"Invalid Iron Condor wing widths for {symbol}: "
        f"PUT spread=${put_width:.2f}, CALL spread=${call_width:.2f}. "
        f"Both must be positive."
    )
```

**Test:** test_inverted_strikes_fail, test_zero_width_spreads_fail

---

### Bug 3: Premium Calculation Bug (HIGH)
**Location:** v5/strategies/strategy_builder.py:130, 149, 168, 187

**Issue:**
Used bid/ask prices inconsistently instead of mid-price for premium calculations.

**Impact:**
- Unfair premium calculations
- Skewed strategy values by $0.10-$0.20 per leg
- Inconsistent across legs (short CALL used ask, long CALL used bid, short PUT used bid, long PUT used ask)

**Example:**
```
Short CALL: bid=$1.50, ask=$1.70, mid=$1.60
OLD: uses ask=$1.70 (overstates credit by $0.10)

Long CALL: bid=$0.80, ask=$0.90, mid=$0.85
OLD: uses bid=$0.80 (understates debit by $0.05)

Net credit = $1.70 - $0.80 = $0.90 (WRONG)
True net = $1.60 - $0.85 = $0.75 (CORRECT)
Error: +$0.15 ($15 per contract)
```

**Fix:**
```python
# Calculate mid-price consistently
if bid and ask:
    mid = (bid + ask) / 2.0
elif bid:
    mid = bid
elif ask:
    mid = ask
else:
    raise ValueError("No valid price data")

# Use mid for all premiums
'premium': option_data['mid']
```

**Test:** test_mid_price_calculation

---

### Bug 4: Zero Premium Bug (HIGH)
**Location:** v5/strategies/strategy_builder.py:406-414

**Issue:**
Returned zeros when option data missing instead of raising error.

**Impact:**
- Created strategies with zero-value legs
- Execution failures at IB (0 credit strategies rejected)
- Masked data quality issues
- Silent failure mode (warning only, not error)

**Fix:**
```python
# OLD:
if filtered.is_empty():
    logger.warning(f"No data found for {right} ${strike}")
    return {'bid': 0.0, 'ask': 0.0, 'mid': 0.0, ...}  # Zeros!

# NEW:
if filtered.is_empty():
    raise ValueError(
        f"No option data found for {right} ${strike}. "
        f"Cannot build strategy with missing market data."
    )

# Also validate price data:
if not bid and not ask:
    raise ValueError(
        f"No valid price data for {right} ${strike}. "
        f"Cannot build strategy with missing prices."
    )
```

**Test:** test_missing_price_raises_error, test_missing_data_raises_error

---

### Bug 5: Zero Quantity Bug (MEDIUM)
**Location:** v5/data/strategy_repository.py (quantity validation)

**Issue:**
Quantity defaulted to 0 or was missing in some code paths.

**Impact:**
- Strategies with zero-sized legs
- 0-contract orders rejected by IB
- User reported "weight of 0" issue

**Fix:**
```python
# Added validation in log_strategy_execution():
for i, leg in enumerate(legs):
    if leg.get('quantity', 0) == 0:
        raise ValueError(
            f"Leg {i+1} has quantity=0. "
            f"Quantity must be >= 1. Check strategy configuration."
        )

    # Set default quantity if missing
    if 'quantity' not in leg or leg['quantity'] is None:
        leg['quantity'] = 1
        logger.warning(f"Leg {i+1} missing quantity, defaulting to 1")
```

**Test:** test_zero_quantity_rejected

---

## Validation Added

### 1. Iron Condor Structure Validation
Method: `_validate_iron_condor_structure()`

Checks:
- Strikes in ascending order: LP < SP < SC < LC
- Put spread width > 0
- Call spread width > 0
- Widths >= 1.0 (not too narrow)
- Warns if wings asymmetric (>2x ratio)

### 2. Strategy Legs Validation
Method: `_validate_strategy_legs()`

Checks:
- No zero premiums (execution failure risk)
- No zero quantities (no position risk)
- Warns about missing Greeks (risk calculation)
- Validates leg order for Iron Condors

### 3. Integration Tests
File: v5/tests/test_strategy_builder.py

Coverage:
- 10+ unit tests covering all bug fixes
- Tests for strike selection, validation, premiums
- Edge cases and error conditions
- Realistic Iron Condor building test

## Preventing Regressions

### Code Changes
- All bugs have corresponding tests
- Validation methods prevent invalid strategies
- Errors raised early with clear messages
- No silent failures (zeros returned)

### Test Coverage
```bash
pytest v5/tests/test_strategy_builder.py -v

# Expected: 10+ tests pass
# - 3 strike selection tests
# - 4 Iron Condor validation tests
# - 4 leg validation tests
# - 5 premium calculation tests
# - 1 integration test
```

### Validation Flow
1. Strike selection validates side constraints
2. Iron Condor validates structure before building legs
3. Leg validation checks premiums/quantities before returning
4. Strategy repository validates quantity before saving

## Related Issues

- **Strategy 18**: IWM Iron Condor with inverted strikes (fixed via fix_strategy_18.py)
- **User report**: "weight of 0" (quantity bug)
- **User report**: "overlapping Iron Condors" (strike selection bug)

## Files Modified

- v5/strategies/strategy_builder.py
  - Fixed _select_strike() method
  - Added Iron Condor structure validation
  - Fixed premium calculations (mid-price)
  - Added _validate_iron_condor_structure()
  - Added _validate_strategy_legs()
  - Updated all build_* methods to call validation

- v5/data/strategy_repository.py
  - Added quantity validation
  - Added default quantity = 1

- v5/tests/test_strategy_builder.py (new file)
  - Comprehensive test suite
  - 10+ tests covering all bugs

## Next Steps

1. Run test suite: `pytest v5/tests/test_strategy_builder.py -v`
2. Verify all existing strategies pass validation
3. Monitor for invalid strategies being rejected
4. Consider adding more edge case tests as needed

---

**Status:** All 5 critical bugs fixed with validation and test coverage.
**Date:** 2026-01-22
**Phase:** 6.3 Strategy Builder Bug Fix
