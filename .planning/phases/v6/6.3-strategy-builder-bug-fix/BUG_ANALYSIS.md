# Strategy Builder Bug Analysis

## Date: 2026-01-22

## Overview
Critical bugs found in v5/strategies/strategy_builder.py that generate invalid Iron Condor strategies with overlapping strikes, inverted structures, and zero premiums/quantities.

## Comparison: V4 (working) vs V5 (buggy)

---

## Bug 1: Strike Selection Bug (CRITICAL)

**Location:** v5/strategies/strategy_builder.py:387

**V4 Implementation (CORRECT):**
```python
# v4/strategies/strategy_builder.py:45-103
async def _find_strike_by_delta(
    self,
    ib_conn,
    symbol: str,
    strikes: List[float],
    expiration: str,
    right: str,
    target_delta: float
) -> float:
    """Find strike with delta closest to target."""
    from ib_async import Option

    closest_strike = None
    min_delta_diff = float('inf')

    # Query IB for EACH strike to get actual delta
    for strike in strikes:
        opt = Option(symbol, expiration, strike, right, 'SMART')
        await ib_conn.ib.qualifyContractsAsync(opt)

        [ticker] = await ib_conn.ib.reqTickersAsync(opt)

        if ticker.modelGreeks and ticker.modelGreeks.delta:
            delta_diff = abs(ticker.modelGreeks.delta - target_delta)

            if delta_diff < min_delta_diff:
                min_delta_diff = delta_diff
                closest_strike = strike

    if closest_strike is None:
        raise ValueError("NO DELTA DATA - cannot select strikes")

    return closest_strike
```

**V5 Implementation (BUGGY):**
```python
# v5/strategies/strategy_builder.py:354-395
def _select_strike(
    self,
    options_df: pl.DataFrame,
    right: str,
    reference_strike: float,
    delta_range: Optional[tuple] = None,
    offset: Optional[int] = None
) -> float:
    """Select a strike based on criteria."""
    filtered = options_df.filter(pl.col('right') == right)

    if delta_range:
        # Delta selection works OK
        min_delta, max_delta = delta_range
        filtered = filtered.filter(
            (pl.col('delta') >= min_delta) &
            (pl.col('delta') <= max_delta)
        )
        if not filtered.is_empty():
            return filtered.row(0, named=True)['strike']

    if offset:
        # BUG HERE: Line 387
        target_strike = reference_strike + offset
        # Find closest strike
        filtered = filtered.sort(
            (pl.col('strike') - target_strike).abs()
        )
        return filtered.row(0, named=True)['strike']  # May return non-existent strike!

    return reference_strike
```

**Root Cause:**
Line 387 calculates `target_strike = reference_strike + offset`, then finds the closest strike to that target. However:
1. If target_strike = 267 (260 + 7 offset), but strikes are [250, 255, 260, 265, 270, 275]
2. The closest strike to 267 is 265 or 270
3. This doesn't guarantee the strike is on the correct SIDE of reference_strike
4. Can select 265 when we wanted something >260 (should be 270)

**Why it causes invalid strategies:**
- Iron Condor PUT wing: `long_put = short_put - 10` (should be LOWER strike)
- If reference=260, offset=-10, target=250, but closest=252.5 (non-standard strike)
- Returns closest available strike which might be HIGHER than reference
- Creates overlapping or inverted structures

**Test Case:**
```python
# Given available strikes: [250, 255, 260, 265, 270, 275]
# reference = 260, offset = -10 (want lower strike)
# Expected: 250 (the closest available strike below 260)
# Actual: 255 (closest to target=250, but not on correct side)
```

**Fix:**
Validate that selected strike is on correct side of reference_strike:
- If offset > 0: strike must be > reference_strike
- If offset < 0: strike must be < reference_strike

---

## Bug 2: Iron Condor Structure Bug (CRITICAL)

**Location:** v5/strategies/strategy_builder.py:106-111

**V4 Implementation (CORRECT):**
```python
# v4/strategies/strategy_builder.py:176-190
# Build IC strikes using delta-based selection (15 delta target)
short_put = await self._find_strike_by_delta(
    ib_conn, symbol, strikes, expiration_str, 'PUT', -0.15
)
long_put = short_put - put_width  # Explicit width calculation

short_call = await self._find_strike_by_delta(
    ib_conn, symbol, strikes, expiration_str, 'CALL', 0.15
)
long_call = short_call + call_width  # Explicit width calculation

# V4 doesn't validate structure, but delta-based selection prevents inversion
```

**V5 Implementation (BUGGY):**
```python
# v5/strategies/strategy_builder.py:106-111
# Short strikes: ATM or slightly OTM
short_call_strike = self._select_strike(options_df, 'CALL', atm_strike, delta_range=(0.30, 0.40))
short_put_strike = self._select_strike(options_df, 'PUT', atm_strike, delta_range=(-0.40, -0.30))

# Long strikes: further OTM for protection
long_call_strike = self._select_strike(options_df, 'CALL', short_call_strike, offset=10)
long_put_strike = self._select_strike(options_df, 'PUT', short_put_strike, offset=-10)

# NO VALIDATION THAT short_put < short_call!
# BUG: Strikes can invert like Strategy 18
```

**Example from Strategy 18:**
```
IWM Iron Condor (2025-01-22):
- Long PUT: $260 (lowest)
- Short PUT: $266  ← TOO HIGH!
- Short CALL: $260 ← TOO LOW (inverted!)
- Long CALL: $270 (highest)

Result: short PUT ($266) > short CALL ($260) = INVALID STRUCTURE
```

**Root Cause:**
1. No validation that `short_put_strike < short_call_strike`
2. Delta ranges (-0.40 to -0.30 for PUT, 0.30 to 0.40 for CALL) may overlap
3. When underlying is volatile, PUT and CALL deltas can select same price region
4. Offset-based wing selection (Bug 1) compounds the problem

**Why it causes invalid strategies:**
- Iron Condor requires: long_put < short_put < short_call < long_call
- Inversion violates options pricing principles
- Execution engine cannot place inverted structures
- Creates arbitrage opportunities (if filled)

**Test Case:**
```python
# ATM = 263
# short_put delta (-0.35) → selects $265
# short_call delta (0.35) → selects $260
# Result: short_put ($265) > short_call ($260) = INVERTED!
```

**Fix:**
Add validation after strike selection:
```python
if short_put_strike >= short_call_strike:
    raise ValueError(
        f"Invalid Iron Condor: short PUT (${short_put_strike}) >= "
        f"short CALL (${short_call_strike}). Strikes are inverted!"
    )
```

---

## Bug 3: Premium Calculation Bug (HIGH)

**Location:** v5/strategies/strategy_builder.py:130, 149, 168, 187

**V4 Implementation (CORRECT):**
```python
# v4/strategies/strategy_builder.py:206-209
# Use mid price consistently
if ticker.bid and ticker.ask:
    premium = (ticker.bid + ticker.ask) / 2  # Mid-price
else:
    premium = ticker.last or ticker.marketPrice() or 0
```

**V5 Implementation (BUGGY):**
```python
# v5/strategies/strategy_builder.py:119-136 (Short Call)
legs.append({
    'premium': short_call['ask'],  # Uses ASK for SELL (unfair)

    # Line 130
})

# v5/strategies/strategy_builder.py:138-155 (Long Call)
legs.append({
    'premium': long_call['bid'],  # Uses BID for BUY (unfair)

    # Line 149
})

# v5/strategies/strategy_builder.py:157-174 (Short Put)
legs.append({
    'premium': short_put['bid'],  # Uses BID for SELL (inconsistent!)

    # Line 168
})

# v5/strategies/strategy_builder.py:176-193 (Long Put)
legs.append({
    'premium': long_put['ask'],  # Uses ASK for BUY (unfair)

    # Line 187
})
```

**Root Cause:**
Inconsistent use of bid/ask for premium calculation:
- Short CALL uses ask (should use mid)
- Long CALL uses bid (should use mid)
- Short PUT uses bid (should use mid, different from short CALL!)
- Long PUT uses ask (should use mid, different from long CALL!)

**Why it causes skewed strategy values:**
- SELL legs should receive MID price (fair value)
- BUY legs should pay MID price (fair value)
- Using bid for SELL undervalues credit received
- Using ask for BUY overvalues debit paid
- Inconsistent across legs creates unfair pricing

**Example:**
```
Short CALL: bid=$1.50, ask=$1.70, mid=$1.60
V5 uses ask=$1.70 (overstates credit by $0.10)

Long CALL: bid=$0.80, ask=$0.90, mid=$0.85
V5 uses bid=$0.80 (understates debit by $0.05)

Net credit = $1.70 - $0.80 = $0.90 (WRONG)
True net = $1.60 - $0.85 = $0.75 (CORRECT)
Error: +$0.15 ($20 per contract)
```

**Fix:**
Use mid-price consistently for all legs:
```python
def _get_option_data(self, options_df: pl.DataFrame, strike: float, right: str):
    # ... get row ...

    bid = float(row['bid']) if row['bid'] and row['bid'] > 0 else None
    ask = float(row['ask']) if row['ask'] and row['ask'] > 0 else None

    if bid and ask:
        mid = (bid + ask) / 2.0
    elif bid:
        mid = bid
    elif ask:
        mid = ask
    else:
        raise ValueError("No valid price data")

    return {
        'bid': bid,
        'ask': ask,
        'mid': mid,  # Use this for premiums
        # ...
    }

# Then in all legs:
'premium': option_data['mid']  # Consistent
```

---

## Bug 4: Zero Premium Bug (HIGH)

**Location:** v5/strategies/strategy_builder.py:406-414

**V4 Implementation (CORRECT):**
```python
# v4/strategies/strategy_builder.py:206-209
if ticker.bid and ticker.ask:
    premium = (ticker.bid + ticker.ask) / 2
else:
    premium = ticker.last or ticker.marketPrice() or 0

# V4 doesn't explicitly handle missing data, but IB returns prices
```

**V5 Implementation (BUGGY):**
```python
# v5/strategies/strategy_builder.py:397-425
def _get_option_data(self, options_df: pl.DataFrame, strike: float, right: str):
    filtered = options_df.filter(
        (pl.col('strike') == strike) &
        (pl.col('right') == right)
    )

    if filtered.is_empty():
        logger.warning(f"No data found for {right} ${strike}")
        return {
            'bid': 0.0,
            'ask': 0.0,
            'mid': 0.0,
            'delta': 0.0,
            # ... ALL ZEROS!
        }

    row = filtered.row(0, named=True)
    return {
        'bid': float(row['bid']) if row['bid'] and row['bid'] > 0 else 0.0,
        'ask': float(row['ask']) if row['ask'] and row['ask'] > 0 else 0.0,
        'mid': float(row['mid']) if row['mid'] and row['mid'] > 0 else 0.0,
        # Returns zeros if missing!
    }
```

**Root Cause:**
When option data is missing from Delta Lake:
1. Logs a warning (non-fatal)
2. Returns zeros for all fields
3. Strategy builder continues with zero-value legs
4. Creates invalid strategies with zero premiums

**Why it causes invalid strategies:**
- Zero premium legs = no credit received
- Iron Condor with 0 premiums = execution will fail
- Masks data quality issues (missing option snapshots)
- Silent failure mode (warning only, not error)

**Example:**
```
Strategy 18 had legs with:
- Long PUT: premium=0 (missing data)
- Short PUT: premium=0 (missing data)
- Short CALL: premium=0 (missing data)
- Long CALL: premium=0 (missing data)

Result: Total credit = $0 (INVALID)
```

**Fix:**
Raise error when critical data missing:
```python
if filtered.is_empty():
    raise ValueError(
        f"No option data found for {right} ${strike}. "
        f"Cannot build strategy with missing market data."
    )

# Validate price data exists
bid = float(row['bid']) if row['bid'] and row['bid'] > 0 else None
ask = float(row['ask']) if row['ask'] and row['ask'] > 0 else None

if not bid and not ask:
    raise ValueError(
        f"No valid price data for {right} ${strike}. "
        f"Cannot build strategy with missing prices."
    )
```

---

## Bug 5: Zero Quantity Bug (MEDIUM)

**Location:** v5/data/strategy_repository.py (quantity initialization)

**V4 Implementation:**
```python
# v4/strategies/strategy_builder.py:216
legs.append({
    'quantity': 1,  # Hard-coded to 1
    # ...
})
```

**V5 Implementation (POTENTIALLY BUGGY):**
```python
# v5/strategies/strategy_builder.py:130
legs.append({
    'quantity': 1,  # Hard-coded to 1
    # ...
})

# v5/data/strategy_repository.py:531
legs_data.append({
    'quantity': leg['quantity'],  # Takes from leg dict
    # ...
})

# If quantity is missing from leg dict, defaults to None
# Then Delta Lake write may fail or insert NULL
```

**Root Cause:**
1. Strategy builder hard-codes `quantity: 1` (OK)
2. Strategy repository reads `leg['quantity']` (OK)
3. No validation that quantity > 0
4. If quantity somehow becomes 0, silent failure

**Why it causes invalid strategies:**
- User reported "weight of 0" (likely quantity field)
- Zero quantity = no position opened
- Execution engine may place 0-contract orders (IB rejects)
- Database allows zero quantities (no validation)

**Test Case:**
```python
# If quantity field is missing or set to 0:
legs = [{
    'quantity': 0,  # Invalid
    'premium': 1.50,
}]

# Strategy repository accepts this without error
# Execution fails with "0 contracts"
```

**Fix:**
Add quantity validation in strategy_repository.py:
```python
def log_strategy_execution(self, ..., legs: List[Dict[str, Any]], ...):
    for leg in legs:
        if leg.get('quantity', 0) == 0:
            raise ValueError(
                f"Leg has quantity=0. Quantity must be >= 1. "
                f"Check strategy configuration."
            )

        # Set default if missing
        if 'quantity' not in leg or leg['quantity'] is None:
            leg['quantity'] = 1
            logger.warning("Leg missing quantity, defaulting to 1")
```

---

## Summary of Bugs

| Bug | Severity | Location | Impact |
|-----|----------|----------|--------|
| Strike Selection | CRITICAL | strategy_builder.py:387 | Non-existent strikes, overlapping wings |
| Iron Condor Structure | CRITICAL | strategy_builder.py:106-111 | Inverted strikes (Strategy 18) |
| Premium Calculation | HIGH | strategy_builder.py:130,149,168,187 | Unfair pricing, skewed values |
| Zero Premium | HIGH | strategy_builder.py:406-414 | Strategies with $0 value |
| Zero Quantity | MEDIUM | strategy_repository.py | 0-contract positions |

## Root Cause Analysis

### Why did V5 diverge from V4?

1. **Data Source Change:**
   - V4: Direct IB queries (real-time delta)
   - V5: Delta Lake snapshots (static data)

2. **Strike Selection Method:**
   - V4: Query IB for each strike's delta (accurate)
   - V5: Filter Delta Lake by delta range (may have stale data)

3. **Validation Gap:**
   - V4: Relies on IB to validate strikes exist
   - V5: Assumes Delta Lake has valid data (no validation)

4. **Premium Inconsistency:**
   - V4: Always uses mid-price (fair)
   - V5: Mixed bid/ask (unfair, inconsistent)

5. **Error Handling:**
   - V4: Raises errors when data missing (fails fast)
   - V5: Returns zeros (silent failure)

## Test Cases for Each Bug

### Bug 1: Strike Selection
```python
def test_offset_selects_correct_side():
    """Offset should select strike on correct side of reference."""
    strikes = [250, 255, 260, 265, 270, 275]

    # Positive offset should return HIGHER strike
    result = builder._select_strike(
        options_df=pl.DataFrame({'strike': strikes, 'right': ['CALL']*len(strikes)}),
        right='CALL',
        reference_strike=260,
        offset=10
    )
    assert result > 260, f"Expected >260, got {result}"
    assert result == 270, f"Expected 270, got {result}"

    # Negative offset should return LOWER strike
    result = builder._select_strike(
        options_df=pl.DataFrame({'strike': strikes, 'right': ['PUT']*len(strikes)}),
        right='PUT',
        reference_strike=260,
        offset=-10
    )
    assert result < 260, f"Expected <260, got {result}"
    assert result == 250, f"Expected 250, got {result}"
```

### Bug 2: Iron Condor Structure
```python
def test_iron_condor_rejects_inverted_strikes():
    """Should reject short_put >= short_call."""
    with pytest.raises(ValueError, match="inverted"):
        builder.build_iron_condor(
            symbol='TEST',
            ib_conn=mock_ib,
            # Forces: short_put=270, short_call=260
        )
```

### Bug 3: Premium Calculation
```python
def test_uses_mid_price():
    """Should use mid-price for all premiums."""
    result = builder._get_option_data(
        options_df=pl.DataFrame({
            'strike': [260],
            'right': ['CALL'],
            'bid': [1.50],
            'ask': [1.70],
        }),
        strike=260,
        right='CALL'
    )

    assert result['mid'] == 1.60, f"Expected 1.60, got {result['mid']}"
    assert result['bid'] == 1.50
    assert result['ask'] == 1.70
```

### Bug 4: Zero Premium
```python
def test_missing_price_raises_error():
    """Missing price data should raise error, not return zero."""
    with pytest.raises(ValueError, match="No valid price data"):
        builder._get_option_data(
            options_df=pl.DataFrame({
                'strike': [260],
                'right': ['CALL'],
                'bid': [0.0],
                'ask': [0.0],
            }),
            strike=260,
            right='CALL'
        )
```

### Bug 5: Zero Quantity
```python
def test_zero_quantity_rejected():
    """Zero quantity should be rejected."""
    with pytest.raises(ValueError, match="quantity"):
        repo.log_strategy_execution(
            symbol='TEST',
            strategy_type='IRON_CONDOR',
            legs=[{'quantity': 0, 'premium': 1.50}]
        )
```

## Next Steps

1. **Task 2:** Fix strike selection bugs (Bug 1, 2)
2. **Task 3:** Add validation tests (Bug 2, 4, 5)
3. **Task 4:** Fix quantity/weight bug (Bug 5)
4. **Task 5:** Create integration tests (all bugs)
5. **Task 6:** Update documentation

---

**Analysis Complete: 5 critical bugs identified with root cause analysis and test cases.**
