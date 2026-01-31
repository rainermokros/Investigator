# Discovery: Caretaker Bot Fixes - Phase 6.3 (FINAL CORRECTION)

**Date**: 2026-01-22
**Priority**: URGENT - Production system has critical bugs
**Status**: Ready for implementation

---

## CRITICAL CLARIFICATION: Caretaker Scope

**CARETAKER DOES NOT ENTER POSITIONS** - Caretaker only MONITORS existing positions and makes EXIT/ROLL decisions!

### What Caretaker Does:
- ✅ Monitors open positions (entered by separate system)
- ✅ Evaluates exit rules (take profit, stop loss, DTE roll, etc.)
- ✅ Places exit/roll orders (CLOSE, ROLL)
- ✅ Reconciles IB vs Delta Lake
- ✅ Detects and closes naked positions

### What Caretaker Does NOT Do:
- ❌ Enter new positions (done by `daily_rule_based_entry.py` or other system)
- ❌ Evaluate VIX/IV for ENTRY decisions (entry system's job)
- ❌ Decide WHEN to enter (entry system's job)

### Separation of Concerns:
- **Entry System**: Decides WHEN to enter, based on VIX/IV ranges, ML predictions, etc.
- **Caretaker**: Monitors existing positions, decides WHEN to exit/roll

---

## Problem Statement

The V5 Caretaker Bot (`v5/scripts/run_caretaker.py`) has several critical issues:

### Issue 1: Wrong P&L Field (CRITICAL)
**Problem**: Code uses `realizedPNL` (always 0.0) instead of `unrealizedPNL` (actual P&L)

**Impact**: Take profit and stop loss never trigger (always see 0% P&L)

### Issue 2: DTE Ranges Incorrect
**Wrong**: Entry 45 DTE (fixed), Exit 21 DTE (fixed)

**Correct**:
- **Entry DTE**: Variable (40-50 range) - handled by ENTRY system, not caretaker!
- **Exit/Roll DTE**: 21 DTE (FIXED) - caretaker's responsibility

### Issue 3: Reconciliation Not Running (SHOWSTOPPER)
**Problem**: Reconciliation between IB and Delta Lake is not automatic

**Impact**: MARGIN PROBLEMS - Delta Lake doesn't match IB reality

### Issue 4: Naked Position Detection (MARGIN CRITICAL)
**Problem**: Incomplete strategies not detected and closed immediately

**Impact**: MARGIN CALL RISK - naked positions have unlimited risk

### Issue 5: Stop Loss Too Loose
**Problem**: Iron Condor stop loss at -200% is too risky

**Required**: Tighter stop loss - less than 200% (e.g., -150% or -100%)

### Issue 6: VIX/IV Rules Misapplied
**Wrong**: VIX/IV used as "entry filters" in caretaker

**Correct**: VIX/IV used as EXIT SIGNALS only (entry is not caretaker's job!)

**VIX Exit Signals**:
- VIX spike > 35 → consider closing existing positions
- VIX change > +5 points → consider closing existing positions

**IV Exit Signals**:
- IV percentile drops < 30th → close if profitable (IV crush)
- IV drops > 30% in 1 hour → close if profitable (existing rule)

---

## Proposed Solutions

### Solution 1: Fix P&L Field Usage
```python
# WRONG:
unrealized_pnl = portfolio_item.realizedPNL  # Always 0.0!

# CORRECT:
unrealized_pnl = portfolio_item.unrealizedPNL  # Actual current P&L
```

### Solution 2: Clarify DTE Ranges
```python
# v5/config/caretaker_config.py

"dte_roll": {
    "roll_window_start": 25,  # Start considering rolls at 25 DTE
    "roll_window_end": 21,    # Must roll by 21 DTE (FIXED!)
    "force_roll_dte": 21,     # Force roll at 21 DTE (FIXED!)
    "target_dte": 45,         # Target DTE for rolled position (variable)
    # Note: Entry DTE is handled by ENTRY SYSTEM, not caretaker!
}
```

**Documentation Update**:
- **Entry DTE**: 40-50 range (variable) - handled by `daily_rule_based_entry.py`
- **Exit/Roll DTE**: 21 DTE (FIXED) - caretaker monitors this
- **Roll Target**: 45 DTE (target for new legs when rolling)

### Solution 3: Integrated Reconciliation (SHOWSTOPPER)
Runs every monitoring cycle as STEP 0 (before anything else).

### Solution 4: Naked Position Closure (MARGIN CRITICAL)
Detects incomplete strategies and closes ALL legs at MARKET immediately.

### Solution 5: Tighter Stop Loss
```python
"stop_loss": {
    "max_loss_percent": -150,  # Tighter (was -200%)
    "accelerated_stop_loss": -50,  # If DTE < 7
}
```

### Solution 6: VIX/IV Exit Signals (NOT Entry Filters)

**VIX Exit Signals** (for existing positions):
```python
"vix_exit": {
    "enabled": True,
    "vix_spike_threshold": 35,      # Close if VIX > 35
    "vix_change_threshold": 5,      # Close if VIX +5 points
}
```

**IV Exit Signals** (for existing positions):
```python
"iv_percentile_exit": {
    "enabled": True,
    "iv_percentile_threshold": 30,  # Close if IV < 30th percentile
    "min_profit_percent": 20,       # Only if profit > 20%
}
```

**Remove**: All "entry filter" logic from caretaker (that's entry system's job!)

---

## Decision Priority Order (CARETAKER ONLY)

The caretaker evaluates these rules for EXISTING positions:

1. **Reconciliation** (SHOWSTOPPER) - Verify IB = Delta Lake
2. **Naked Position Closure** (MARGIN CRITICAL) - Close incomplete strategies
3. **Catastrophe Protection** - Market crash (-3% in 1hr) or IV explosion (+50%)
4. **VIX Spike Exit** - VIX > 35 or VIX +5 points → CLOSE
5. **Take Profit** - UPL ≥ 80% (or 50% → close 50%)
6. **Stop Loss** - UPL ≤ -150% (or -50% if DTE<7)
7. **Delta Risk** - |net_delta| > limit
8. **IV Low Percentile Exit** - IV < 30th AND profit > 20%
9. **IV Crush** - IV drop >30% AND profit >20%
10. **DTE Roll** - 21-25 DTE (roll) or ≤21 DTE (force)
11. **Gamma Risk** - |gamma| >0.10 AND DTE<14
12. **Time Exit** - DTE ≤ 1

**NOT INCLUDED** (Entry system's job):
- VIX range for entry (15-40)
- IV percentile for entry (≥50th)
- Entry timing decisions
- Strategy selection

---

## Technical Implementation

### DTE Configuration (Corrected)
```python
# v5/config/caretaker_config.py

"dte_roll": {
    "enabled": True,
    "roll_window_start": 25,  # Start considering rolls
    "roll_window_end": 21,    # Must roll by 21 DTE (FIXED!)
    "force_roll_dte": 21,     # Force roll at 21 DTE (FIXED!)
    "target_dte": 45,         # Target for rolled position (variable 40-50)
    "action": "ROLL",
    "urgency": "HIGH",
}
```

### VIX Exit Rules (Caretaker Only)
```python
# v5/config/caretaker_config.py

"vix_exit": {
    "enabled": True,
    "vix_spike_threshold": 35,      # Exit if VIX > 35
    "vix_change_threshold": 5,      # Exit if VIX +5 points
    "action": "CLOSE",
    "urgency": "HIGH",
}
```

### IV Percentile Exit (Caretaker Only)
```python
# v5/config/caretaker_config.py

"iv_percentile_exit": {
    "enabled": True,
    "iv_percentile_threshold": 30,  # Exit if IV < 30th percentile
    "min_profit_percent": 20,       # Only if profit > 20%
    "action": "CLOSE",
    "urgency": "NORMAL",
}
```

---

## System Architecture

### Entry System (`daily_rule_based_entry.py`)
- Decides WHEN to enter new positions
- Evaluates VIX range (15-40)
- Evaluates IV percentile (≥50th)
- Evaluates ML predictions
- Places entry orders
- Logs new strategies to Delta Lake

### Caretaker Bot (`run_caretaker.py`)
- Monitors EXISTING positions from Delta Lake
- Evaluates exit rules (take profit, stop loss, DTE roll, etc.)
- Evaluates VIX/IV exit signals (for existing positions)
- Places exit/roll orders
- Reconciles IB vs Delta Lake
- Detects and closes naked positions
- Updates leg data in Delta Lake

**Key Point**: Caretaker never enters new positions!

---

## Success Criteria

Phase 6.3 is complete when:
1. ✅ Reconciliation runs every cycle (SHOWSTOPPER)
2. ✅ Caretaker uses `unrealizedPNL` for all P&L calculations
3. ✅ All leg-level data persisted to Delta Lake every cycle
4. ✅ Naked positions detected and closed at MARKET (margin critical)
5. ✅ DTE ranges correct: Exit/Roll at 21 DTE (FIXED), Entry DTE NOT in caretaker scope
6. ✅ Stop loss: -150% (tighter for Iron Condor)
7. ✅ VIX exit signals: VIX > 35 or +5 points → CLOSE
8. ✅ IV exit signals: IV < 30th percentile AND profit > 20% → CLOSE
9. ✅ NO entry logic in caretaker (only monitoring and exit)
10. ✅ Strategy rules documented with correct scope
11. ✅ IB portfolio matches Delta Lake (reconciliation succeeds)
12. ✅ Take profit triggers at 80% profit
13. ✅ Stop loss triggers at -150% loss

---

## References

- Entry System: `v5/scripts/daily_rule_based_entry.py`
- Caretaker: `v5/scripts/run_caretaker.py`
- Caretaker Config: `v5/config/caretaker_config.py`
- Decision Engine: `v5/caretaker/decision_engine.py`
