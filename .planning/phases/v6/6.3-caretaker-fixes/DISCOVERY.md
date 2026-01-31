# Discovery: Caretaker Bot Fixes - Phase 6.3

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

**Location**: `v5/caretaker/ib_data_fetcher.py` - `fetch_live_position_data` returns data but doesn't save

### Issue 3: No Naked Position Detection
**Problem**: If strategy execution fails (e.g., one leg cancelled), the system doesn't detect naked positions

**Current behavior**:
- `_reconcile_ib_positions()` exists but only checks if legs exist
- Doesn't actively close naked positions at market price
- No alerting for incomplete strategies

**Required behavior**:
- Detect any strategy with missing legs in IB portfolio
- Immediately close ALL remaining legs at MARKET (not limit)
- Log critical error for manual review
- Prevent new entries until resolved

### Issue 4: Missing Strategy Rules Documentation
**Problem**: Take profit and stop loss rules exist in code but aren't clearly documented per strategy type

**Current state**:
- `v5/config/caretaker_config.py` has rules (lines 52-70)
- No mapping between strategy types and specific rules
- No clear guidance on when to use which rules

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

**New audit table schema**:
```python
# v5/data/lake/ib_portfolio_audit/
columns: [
    'timestamp',
    'symbol',
    'right',
    'strike',
    'expiration',
    'position_qty',
    'market_price',
    'unrealized_pnl',  # Correct field!
    'average_cost',
]
```

### Solution 3: Naked Position Detection & Closure
**Implementation**:
1. Enhance `_reconcile_ib_positions()` to actively close naked legs
2. Add `close_naked_positions()` method that:
   - Detects strategies with missing legs
   - Places MARKET orders for remaining legs (immediate execution)
   - Updates Delta Lake with closure reason
   - Sends critical alert
3. Run reconciliation BEFORE monitoring cycle (not during)

**Priority**: IMMEDIATE urgency (naked positions = unlimited risk)

### Solution 4: Document Strategy Rules
**Create**: `v5/docs/strategy_rules.md` with:

```markdown
# Strategy-Specific Rules

## Iron Condor (IC)
- **Entry**: 30-45 DTE, credit ≥ $0.50
- **Take Profit**: 80% profit (close 100%) or 50% profit (close 50%)
- **Stop Loss**: -200% loss (2x premium) or -50% if DTE<7
- **Delta Limit**: |net_delta| > 0.30 → CLOSE
- **DTE Roll**: 7-10 DTE window, force at ≤5 DTE

## Credit Spread (Call/Put)
- **Entry**: 30-45 DTE, credit ≥ $0.30
- **Take Profit**: 80% profit
- **Stop Loss**: -200% loss
- **Delta Limit**: |net_delta| > 0.40 → CLOSE
- **DTE Roll**: Same as IC

## Short Naked (Not Recommended)
- **Entry**: Only for experienced traders
- **Stop Loss**: -50% loss IMMEDIATE
- **Delta Limit**: |delta| > 0.20 → CLOSE
- **DTE Exit**: ≤7 DTE
```

---

## Technical Constraints

### Must Preserve:
- Existing IB API integration (ib_async library)
- Delta Lake schema (don't break existing tables)
- Caretaker monitoring cycle (5-minute intervals)
- Bracket order execution (already working)

### Must Fix:
- P&L calculation for decision engine
- Leg-level data persistence
- Naked position handling
- Strategy rules documentation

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

### Decision Engine Logic:
The decision engine uses `snapshot.upl` (unrealized P&L) which must come from `unrealizedPNL`:
```python
# v5/caretaker/decision_engine.py (inferred)
if snapshot.upl_percent >= 80:
    return Decision(CLOSE, "take_profit_80pct")
if snapshot.upl_percent <= -200:
    return Decision(CLOSE, "stop_loss_2x")
```

If `upl` is calculated from `realizedPNL`, it's always 0, so these rules never trigger!

---

## Data Flow Diagram

```
IB Gateway (port 4002)
    ↓ portfolio()
PortfolioItem[] (with unrealizedPNL)
    ↓ _sync_ib_positions_to_deltalake()
Delta Lake (option_legs, strategy_executions)
    ↓ get_open_positions()
PositionSnapshot[] (with upl from unrealizedPNL)
    ↓ decision_engine.evaluate()
Decision (CLOSE/ROLL/HOLD)
    ↓ execution_engine.execute()
IB Orders (Market/Limit)
    ↓ _update_leg_premiums_in_db()
Delta Lake (update legs with current_premium)
```

**Bug**: The sync step uses `realizedPNL` (0) instead of `unrealizedPNL`, breaking the entire chain!

---

## Validation Plan

### Test Case 1: P&L Calculation
1. Import IB position with known unrealized P&L
2. Verify Delta Lake shows correct `upl` value
3. Verify decision engine triggers at correct thresholds

### Test Case 2: Leg Data Persistence
1. Run monitoring cycle
2. Check Delta Lake `option_legs` table for updated `current_premium`
3. Verify Greeks (delta, gamma, theta, vega) are saved

### Test Case 3: Naked Position Detection
1. Manually cancel one leg in IB TWS
2. Run reconciliation
3. Verify remaining legs closed at MARKET
4. Verify Delta Lake marked strategy CLOSED with reason

### Test Case 4: IB Reconciliation
1. Query IB portfolio
2. Query Delta Lake open positions
3. Compare: symbol, strike, expiration, right, quantity
4. Report any discrepancies

---

## Implementation Priority

**Priority 1 (CRITICAL - Do First)**:
- Fix `realizedPNL` → `unrealizedPNL` in sync code
- Verify decision engine now triggers correctly

**Priority 2 (HIGH)**:
- Implement naked position detection & closure
- Add leg-level data persistence

**Priority 3 (MEDIUM)**:
- Create IB portfolio audit table
- Document strategy rules

**Priority 4 (LOW)**:
- Add discrepancy reporting dashboard
- Create reconciliation reports

---

## Success Criteria

Phase 6.3 is complete when:
1. ✅ Caretaker uses `unrealizedPNL` for all P&L calculations
2. ✅ All leg-level data is persisted to Delta Lake every monitoring cycle
3. ✅ Naked positions are detected and closed immediately at MARKET
4. ✅ Strategy rules are documented in `v5/docs/strategy_rules.md`
5. ✅ IB portfolio matches Delta Lake (reconciliation succeeds)
6. ✅ Take profit triggers at 80% profit (verified with test data)
7. ✅ Stop loss triggers at -200% loss (verified with test data)

---

## Open Questions

1. **Should we create a separate audit table for IB portfolio snapshots?**
   - Yes, for reconciliation and debugging
   - No, too much overhead

2. **Should naked position closure use market or limit orders?**
   - Market: Immediate fill, potential slippage
   - Limit: Price control, risk of not filling

   **Recommendation**: MARKET orders (naked positions = unlimited risk, must close immediately)

3. **Should we pause all new entries when naked positions detected?**
   - Yes, until resolved manually
   - No, continue with other symbols

   **Recommendation**: Yes, pause entire system for manual review

---

## References

- IB API Documentation: `~/.claude/skills/expertise/ib-async-api/SKILL.md`
- Delta Lake Schema: `v5/.planning/codebase/ARCHITECTURE.md`
- Caretaker Config: `v5/config/caretaker_config.py`
- Current Implementation: `v5/caretaker/caretaker_bot.py`
