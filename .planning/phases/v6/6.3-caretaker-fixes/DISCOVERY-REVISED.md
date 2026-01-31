# Discovery: Caretaker Bot Fixes - Phase 6.3 (REVISED)

**Date**: 2026-01-22
**Priority**: URGENT - Production system has critical bugs
**Status**: Ready for implementation

---

## Problem Statement

The V5 Caretaker Bot (`v5/scripts/run_caretaker.py`) has several critical issues that prevent proper position monitoring and risk management:

### Issue 1: Wrong P&L Field (CRITICAL)
**Problem**: Code uses `realizedPNL` (always 0.0 for open positions) instead of `unrealizedPNL` (actual current profit/loss)

**Evidence from logs**:
```
v5/logs/caretaker.out:30:...unrealizedPNL=-17.02, realizedPNL=0.0...
v5/logs/caretaker.out:31:...unrealizedPNL=-224.04, realizedPNL=0.0...
```

**Impact**:
- Take profit decisions are based on 0% profit (never trigger)
- Stop loss decisions are based on 0% loss (never trigger)
- Positions are not managed properly

**Location**: `v5/caretaker/caretaker_bot.py` line 603 (in `_sync_ib_positions_to_deltalake`)

### Issue 2: Data Not Saved to Delta Lake
**Problem**: Leg-level data fetched from IB is not persisted to Delta Lake

**Impact**:
- Historical position data is lost
- Cannot analyze past performance
- RL training data is incomplete
- IB reconciliation fails

### Issue 3: Reconciliation Not Running (SHOWSTOPPER)
**Problem**: Reconciliation between IB and Delta Lake is manual, not automatic

**Impact**:
- **MARGIN PROBLEMS**: Delta Lake doesn't match IB reality
- Positions can get out of sync
- Naked positions not detected until too late
- No verification that "source of truth" (IB) matches Delta Lake

**Required**: Reconciliation MUST run every monitoring cycle automatically

### Issue 4: Naked Position Detection (CRITICAL - MARGIN)
**Problem**: If strategy execution fails (e.g., one leg cancelled), the system doesn't detect and close naked positions immediately

**Current behavior**:
- `_reconcile_ib_positions()` exists but only checks if legs exist
- Doesn't actively close naked positions at market price
- No alerting for incomplete strategies

**Impact**: **MARGIN PROBLEMS** - Naked positions have unlimited risk and can cause margin calls

**Required behavior**:
- Detect any strategy with missing legs in IB portfolio
- Immediately close ALL remaining legs at MARKET (not limit)
- Log critical error for manual review
- Pause all new entries until resolved

### Issue 5: Wrong DTE Ranges
**Problem**: Documentation shows wrong DTE ranges

**Correct Ranges**:
- **Entry**: 45 DTE (± few days acceptable)
- **Exit/Roll**: 21 DTE (not 7-10 DTE as previously documented)

### Issue 6: Stop Loss Too Loose
**Problem**: Iron Condor stop loss at -200% is too risky

**Required**: **TIGHTER stop loss** - less than 200% (e.g., -150% or -100%)

### Issue 7: VIX and IV Not Used in Strategy Decisions
**Problem**: VIX streaming and IV data are collected but not used for entry/exit decisions

**Current State**:
- VIX streamed real-time (good!)
- IV data fetched (good!)
- But only used for "catastrophe protection" (IV spike >50%)

**Missing Opportunities**:
- **VIX Range**: Enter strategies when VIX is in favorable range
- **IV Percentile**: High IV = better option selling opportunities
- **IV Rank**: Compare current IV to historical range
- **VIX/IV Correlation**: Adjust position sizes based on volatility regime

---

## Proposed Solutions

### Solution 1: Fix P&L Field Usage
**Change**:
```python
# BEFORE (wrong):
unrealized_pnl = portfolio_item.realizedPNL  # Always 0.0!

# AFTER (correct):
unrealized_pnl = portfolio_item.unrealizedPNL  # Actual current P&L
```

**Files to modify**:
- `v5/caretaker/caretaker_bot.py` (line 603)
- Any other locations using `realizedPNL` for open positions

### Solution 2: Save All Data to Delta Lake
**Changes needed**:
1. Ensure `_update_leg_premiums_in_db()` is called every monitoring cycle
2. Add leg-level snapshots to Delta Lake (not just strategy-level)
3. Save IB portfolio data to audit table for reconciliation
4. Log all decision executions with actual fill prices

### Solution 3: INTEGRATED Reconciliation (SHOWSTOPPER)
**Implementation**:
1. Create `_run_reconciliation()` method that:
   - Compares IB portfolio vs Delta Lake
   - Detects discrepancies (missing legs, quantity mismatches)
   - Logs all discrepancies
   - **RUNS EVERY MONITORING CYCLE** (not just manual)

2. Add to monitoring cycle:
```python
async def _monitor_cycle(self) -> None:
    # Step 0: RECONCILIATION (SHOWSTOPPER - must verify IB = Delta Lake)
    discrepancies = await self._run_reconciliation()
    if discrepancies:
        self.logger.error(f"⚠ SHOWSTOPPER: {len(discrepancies)} discrepancies detected!")
        # Continue but with warnings

    # Step 1: Close naked positions (CRITICAL)
    await self._close_naked_positions()
    ...
```

3. **Critical**: Reconciliation runs BEFORE any other actions
4. **Alert if**: Discrepancies found (pause new entries?)

### Solution 4: Naked Position Detection & Closure (MARGIN CRITICAL)
**Implementation**:
1. Enhance `_reconcile_ib_positions()` to actively close naked legs
2. Add `close_naked_positions()` method that:
   - Detects strategies with missing legs
   - Places MARKET orders for remaining legs (immediate execution)
   - Updates Delta Lake with closure reason
   - Sends critical alert
3. Run reconciliation BEFORE monitoring cycle (not during)

**Priority**: IMMEDIATE urgency (naked positions = margin call risk)

### Solution 5: Fix DTE Ranges
**Update configuration and documentation**:
```python
# v5/config/caretaker_config.py
"dte_roll": {
    "roll_window_start": 25,  # Start considering rolls at 25 DTE
    "roll_window_end": 21,    # Must roll by 21 DTE
    "force_roll_dte": 21,     # Force roll/exit at 21 DTE
    "target_dte": 45,         # Target DTE for new position
}
```

**Strategy Rules**:
- **Entry**: 45 DTE (± few days)
- **Exit/Roll**: 21 DTE (not 7-10!)

### Solution 6: Tighter Stop Loss for Iron Condor
**Update configuration**:
```python
# v5/config/caretaker_config.py
"stop_loss": {
    "enabled": True,
    "max_loss_percent": -150,  # Changed from -200% to -150% (tighter)
    "accelerated_stop_dte": 7,
    "accelerated_stop_loss": -50,  # -50% loss if DTE < 7
}
```

**Per-Strategy Stop Loss**:
- **Iron Condor**: -150% (was -200%)
- **Credit Spread**: -150% (same)
- **Naked**: -50% (already tighter)

### Solution 7: Add VIX and IV Range Rules

**New Decision Rules**:

##### VIX-Based Rules
```python
# v5/config/caretaker_config.py - ADD THIS
"vix_range": {
    "enabled": True,
    "entry_vix_min": 15,      # Don't enter if VIX < 15 (premium too thin)
    "entry_vix_max": 40,      # Don't enter if VIX > 40 (too volatile)
    "exit_vix_threshold": 35, # Consider closing if VIX spikes above 35
    "vix_change_threshold": 5,# Close if VIX up >5 points in 1 day
}
```

**Logic**:
- **Entry**: Only enter new positions when VIX in range [15, 40]
- **Exit**: Consider closing if VIX spikes +5 points or above 35
- **Why**: Low VIX = thin premium, high VIX = expensive hedge

##### IV Percentile Rules
```python
# v5/config/caretaker_config.py - ADD THIS
"iv_percentile": {
    "enabled": True,
    "iv_percentile_entry_min": 50,  # Only enter when IV in top 50th percentile
    "iv_percentile_exit_max": 30,   # Consider exit when IV drops below 30th percentile
    "iv_rank_window_days": 252,     # 1 year lookback for IV rank
}
```

**Logic**:
- **Entry**: Only enter when IV percentile ≥ 50 (high IV = expensive options = good for selling)
- **Exit**: Consider exit when IV percentile ≤ 30 (IV crush likely)
- **Why**: Sell options when they're expensive (high IV)

##### IV Change Rules (Already exists - enhance)
```python
# ENHANCE existing iv_crush rule
"iv_crush": {
    "enabled": True,
    "iv_crush_threshold": -30,  # IV down >30%
    "min_profit_percent": 20,    # Only if profit >20%
    "iv_change_window_minutes": 60,  # 1 hour lookback
    "action": "CLOSE",
    "urgency": "NORMAL",
}
```

**Add new rule**:
```python
"iv_spike_entry": {
    "enabled": True,
    "iv_spike_threshold": 20,    # IV up >20% in 1 hour
    "action": "HOLD",  # Don't enter new positions
    "urgency": "NORMAL",
}
```

**Decision Engine Integration**:
```python
# In decision_engine.evaluate()

# 1. Check IV percentile (entry filter)
if iv_percentile < 50 and position.is_new():
    return Decision(HOLD, "iv_too_low_for_entry")

# 2. Check VIX range (entry filter)
if vix < 15 or vix > 40 and position.is_new():
    return Decision(HOLD, "vix_out_of_range_for_entry")

# 3. Check VIX spike (exit signal)
if vix_change > 5:
    return Decision(CLOSE, "vix_spike_exit", urgency=HIGH)

# 4. Check IV percentile drop (exit signal)
if iv_percentile < 30 and profit > 20:
    return Decision(CLOSE, "iv_low_percentile_exit")

# 5. Continue with existing rules (catastrophe, TP, SL, etc.)
```

---

## Technical Constraints

### Must Preserve:
- Existing IB API integration (ib_async library)
- Delta Lake schema (don't break existing tables)
- Caretaker monitoring cycle (5-minute intervals)
- Bracket order execution (already working)
- VIX real-time streaming (already working)

### Must Fix:
- P&L calculation for decision engine
- Leg-level data persistence
- **Reconciliation every cycle (SHOWSTOPPER)**
- Naked position handling (margin critical)
- DTE ranges (entry 45, exit 21)
- Stop loss (tighter: -150%)
- VIX/IV range rules for entry/exit

### Must Not Break:
- Connection to IB Gateway (port 4002)
- OCA groups for rolls
- RL experience logging
- VIX real-time streaming

---

## IB API References

### PortfolioItem Fields (from ib_async):
```python
PortfolioItem:
    contract: Option (symbol, strike, expiration, right)
    position: float (negative for short, positive for long)
    marketPrice: float (current market price)
    marketValue: float (position * marketPrice * multiplier)
    averageCost: float (total cost basis)
    unrealizedPNL: float (CURRENT profit/loss) ✓ USE THIS
    realizedPNL: float (profit/loss from CLOSED positions) ✗ NOT THIS
    account: str
```

**Critical**: `unrealizedPNL` is the correct field for open position management!

---

## Data Flow Diagram (REVISED)

```
IB Gateway (port 4002)
    ↓ portfolio()
PortfolioItem[] (with unrealizedPNL)
    ↓
┌─────────────────────────────────────────┐
│  EVERY MONITORING CYCLE:                │
│                                         │
│  1. RUN_RECONCILIATION (SHOWSTOPPER)    │
│     ↓ Compare IB vs Delta Lake          │
│     ↓ Log discrepancies                  │
│     ↓ Alert if mismatch                 │
│                                         │
│  2. CLOSE_NAKED_POSITIONS (CRITICAL)    │
│     ↓ Detect incomplete strategies      │
│     ↓ MARKET orders for remaining legs  │
│     ↓ Update Delta Lake                 │
│     ↓ Critical alerts                   │
│                                         │
│  3. SYNC_IB_POSITIONS                   │
│     ↓ Import missing positions          │
│     ↓ Use unrealizedPNL (correct!)      │
│                                         │
│  4. LOG_IB_PORTFOLIO_AUDIT              │
│     ↓ Save snapshot for reconciliation  │
│                                         │
│  5. FETCH_LIVE_GREEKS                   │
│     ↓ Get current premiums + Greeks     │
│     ↓ Update leg data in Delta Lake     │
│                                         │
│  6. CHECK VIX_RANGE                     │
│     ↓ VIX in [15, 40]?                  │
│     ↓ Hold if out of range              │
│                                         │
│  7. CHECK IV_PERCENTILE                 │
│     ↓ IV percentile ≥ 50?               │
│     ↓ Hold if too low                   │
│                                         │
│  8. EVALUATE_DECISION_RULES             │
│     ↓ Catastrophe (VIX spike, IV explosion) │
│     ↓ Take Profit (80%)                 │
│     ↓ Stop Loss (-150%)                 │
│     ↓ Delta Risk                        │
│     ↓ IV Crush (-30%)                   │
│     ↓ DTE Roll (21 days)                │
│     ↓ Gamma Risk                        │
│     ↓ Time Exit                         │
│                                         │
│  9. EXECUTE_DECISIONS                   │
│     ↓ Place orders                      │
│     ↓ Update Delta Lake                 │
│                                         │
│ 10. LOG_RL_SNAPSHOTS                    │
│     ↓ State + decision for ML           │
└─────────────────────────────────────────┘
```

---

## Validation Plan (REVISED)

### Test Case 1: P&L Calculation
1. Import IB position with known unrealized P&L
2. Verify Delta Lake shows correct `upl` value
3. Verify decision engine triggers at correct thresholds (80%, -150%)

### Test Case 2: Leg Data Persistence
1. Run monitoring cycle
2. Check Delta Lake `option_legs` table for updated `current_premium`
3. Verify Greeks (delta, gamma, theta, vega) are saved

### Test Case 3: Reconciliation (SHOWSTOPPER)
1. Manually modify Delta Lake (simulate discrepancy)
2. Run monitoring cycle
3. Verify reconciliation detects discrepancy
4. Verify alert logged
5. Verify cycle continues (doesn't block)

### Test Case 4: Naked Position Detection (MARGIN CRITICAL)
1. Manually cancel one leg in IB TWS
2. Run monitoring cycle
3. Verify reconciliation detects missing leg
4. Verify naked position closure executes
5. Verify MARKET orders placed for remaining legs
6. Verify Delta Lake marked strategy CLOSED
7. Verify critical alert sent

### Test Case 5: DTE Ranges
1. Create strategy with 45 DTE (entry)
2. Advance to 21 DTE
3. Verify roll decision triggered
4. Verify new strategy has 45 DTE

### Test Case 6: Stop Loss (-150%)
1. Create position with -$1.00 premium
2. Simulate loss of -$1.50 (-150%)
3. Verify stop loss decision triggered
4. Verify position closed

### Test Case 7: VIX Range Rules
1. Set VIX = 12 (below minimum)
2. Try to enter new position
3. Verify decision = HOLD (VIX too low)
4. Set VIX = 45 (above maximum)
5. Try to enter new position
6. Verify decision = HOLD (VIX too high)

### Test Case 8: IV Percentile Rules
1. Set IV percentile = 30 (below entry threshold)
2. Try to enter new position
3. Verify decision = HOLD (IV too low)
4. Set IV percentile = 60 (good for entry)
5. Enter position
6. Drop IV percentile to 25
7. Verify close decision (IV crush)

---

## Implementation Priority (REVISED)

**Priority 0 (SHOWSTOPPER - Do First)**:
- **Integrated reconciliation** - Must run every cycle automatically
- Verify IB = Delta Lake before any other actions

**Priority 1 (CRITICAL - Margin Risk)**:
- Fix `realizedPNL` → `unrealizedPNL` in sync code
- Implement naked position detection & closure
- Verify decision engine now triggers correctly

**Priority 2 (HIGH - Strategy Rules)**:
- Fix DTE ranges (entry 45, exit 21)
- Tighten stop loss to -150%
- Add VIX range rules (entry filter, exit signal)
- Add IV percentile rules (entry filter, exit signal)

**Priority 3 (MEDIUM)**:
- Create IB portfolio audit table
- Document strategy rules

**Priority 4 (LOW)**:
- Add discrepancy reporting dashboard
- Create reconciliation reports

---

## Success Criteria (REVISED)

Phase 6.3 is complete when:
1. ✅ **Reconciliation runs every cycle** (SHOWSTOPPER)
2. ✅ Caretaker uses `unrealizedPNL` for all P&L calculations
3. ✅ All leg-level data is persisted to Delta Lake every monitoring cycle
4. ✅ Naked positions are detected and closed immediately at MARKET (margin critical)
5. ✅ DTE ranges: Entry 45, Exit/Roll 21
6. ✅ Stop loss: -150% (tighter for Iron Condor)
7. ✅ VIX range rules implemented (entry filter: 15-40, exit: >35 or +5 spike)
8. ✅ IV percentile rules implemented (entry: ≥50th percentile, exit: ≤30th percentile)
9. ✅ Strategy rules documented in `v5/docs/strategy_rules.md`
10. ✅ IB portfolio matches Delta Lake (reconciliation succeeds every cycle)
11. ✅ Take profit triggers at 80% profit (verified with test data)
12. ✅ Stop loss triggers at -150% loss (verified with test data)
