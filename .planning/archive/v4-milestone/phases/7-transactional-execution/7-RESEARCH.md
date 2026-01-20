# Phase 7: Transactional Execution - Research

**Researched:** 2026-01-14
**Status:** Complete - Ready for planning with real paper trading testing

---

## Existing Infrastructure (Phase 2)

### TransactionalExecutor (489 lines)
**File:** `v4/execution/transactional_executor.py`

**Key Features Already Implemented:**
- ✅ OCA (One-Cancels-All) order grouping
- ✅ Simultaneous multi-leg placement
- ✅ Fill monitoring with 30-second timeout
- ✅ Atomicity verification (0 or 1 leg filled)
- ✅ Rollback on error (cancels all orders)
- ✅ TransactionResult dataclass
- ✅ Mock mode for testing

**Methods:**
```python
async def execute_multi_leg_trade(legs: List[TradeParams], timeout: float = 30.0) -> TransactionResult
async def _place_all_legs(legs, oca_group) -> List[OrderInfo]
async def _monitor_fills(oca_group, order_results, timeout)
async def _verify_atomicity(oca_group, order_results) -> bool
async def _rollback_trade(oca_group)
```

### OrderManager (16760 bytes)
**File:** `v4/execution/order_manager.py`

**Features:**
- Order placement with IB API
- Order status tracking
- Fill monitoring
- Error handling
- OrderStatus enum (PENDING_SUBMITTED, SUBMITTED, FILLED, CANCELLED, REJECTED)

### IBConnection
**File:** `v4/execution/ib_connection.py`

**Features:**
- Global connection manager
- Rate limiting (from Phase 2)
- Connection pooling (from Phase 2)
- Error handling for IB API

---

## Phase 7 Goals

### What's Missing (Phase 7 Deliverables)

**1. Strategy-to-Execution Integration**
- Convert Phase 6 strategy signals to TradeParams
- Call TransactionalExecutor from execute_ml_strategies.py
- Store OCA group in strategy_executions table
- Update option_legs with order IDs

**2. Order Validation**
- Validate order parameters before placement
- Check account margin requirements
- Verify position limits
- Validate strike/expiry exist in option chain

**3. Take Profit / Stop Loss Automation**
- Monitor open positions for TP/SL conditions
- Auto-close positions:
  - TP: 80% profit (premium down to $0.10-$0.20)
  - SL: 2x premium OR |delta| > 0.30
  - DTE: ≤ 5 days
- Log exits to database (exit_price, exit_date, exit_reason)

**4. Retry Logic with Exponential Backoff**
- Retry failed orders with exponential backoff
- Respect rate limits (from Phase 2)
- Max retries: 3
- Backoff: 1s, 2s, 4s

---

## Paper Trading Test Plan

**Account:** Paper Trading (can be reset anytime)

### Test Scenarios

**Test 1: Single Leg Order**
- Create 1 limit order for SPY CALL
- Verify submission
- Cancel immediately
- Confirm cancellation

**Test 2: Vertical Spread (2 legs)**
- Create SPY call spread (2 legs with OCA)
- Monitor fills (may not fill in paper trading)
- Cancel both legs
- Verify atomic cancellation

**Test 3: Iron Condor (4 legs)**
- Create full iron condor (4 legs with OCA)
- Verify all 4 orders submitted
- Cancel all legs
- Verify OCA cancellation

**Test 4: Strategy Integration**
- Load ML prediction from database
- Route to strategy
- Execute multi-leg trade
- Cancel immediately
- Log to database

**Test 5: TP/SL Monitoring**
- Create position (mock or real)
- Monitor for TP/SL conditions
- Verify exit logic
- Log exit to database

---

## Implementation Order

### Plan 07-01: Strategy-to-Execution Integration
1. Create `execute_strategy()` function
2. Convert Signal with TradeSignal → List[TradeParams]
3. Call TransactionalExecutor.execute_multi_leg_trade()
4. Update database with OCA group and order IDs
5. Test with paper trading (create + cancel orders)

### Plan 07-02: Order Validation & Confirmation
1. Validate order parameters (strike, expiry, right, action)
2. Check margin requirements
3. Verify position limits
4. Add pre-flight checks
5. Test with invalid orders (should reject)

### Plan 07-03: TP/SL Automation & Retry Logic
1. Create position monitor
2. Implement TP/SL checks
3. Add retry logic with exponential backoff
4. Test TP/SL triggers
5. End-to-end test: prediction → execution → monitoring → exit

---

## Key Technical Decisions

### OCA Groups
- **Reuse Phase 2 implementation** - already working
- Format: `OCA_YYYYMMDD_HHMMSS_<uuid8>`
- Store in `strategy_executions.oca_group`

### Order Validation
- **Pre-flight checks** before placing orders
- Validate: strike exists, expiry valid, quantity > 0
- Check: margin available, position limits
- Reject invalid orders before IB submission

### TP/SL Monitoring
- **Daily checks** (Tuesday-Thursday)
- Conditions:
  - TP: current_premium ≤ entry_premium * 0.20 (80% profit)
  - SL: current_premium ≥ entry_premium * 2.0 (2x loss)
  - DTE: current_dte ≤ 5
  - Delta: |current_delta| > 0.30
- Auto-close via MarketOrder
- Log exit_reason to database

### Retry Logic
- **Exponential backoff**: 1s, 2s, 4s (max 3 retries)
- **Respect rate limits**: Phase 2 rate limiter
- **Don't retry**: Validation errors, insufficient margin
- **Retry**: Network errors, IB timeout, temporary failures

---

## Testing Strategy

### Paper Trading Advantages
- ✅ Real IB API (not mocks)
- ✅ No real money at risk
- ✅ Can reset account anytime
- ✅ Test order flow end-to-end
- ✅ Verify OCA behavior

### Test Safety
- **Cancel immediately** after placement
- **Use limit orders far from market** (won't fill)
- **Small quantities** (1 contract)
- **Monitor account** for accidental fills
- **Paper trading reset** if needed

### Expected Results
- Orders submitted successfully
- OCA groups created
- Orders cancel cleanly
- Database logs all actions
- No accidental fills (using far OTM strikes)

---

## Success Criteria

### Functional
- ✅ Execute iron condor (4 legs) with OCA
- ✅ Execute vertical spreads (2 legs) with OCA
- ✅ All orders cancel atomically
- ✅ Database logs executions and order IDs
- ✅ TP/SL monitoring works
- ✅ Retry logic handles failures

### Quality
- ✅ No partial fills (atomic execution)
- ✅ Orders validated before submission
- ✅ Errors handled gracefully
- ✅ Comprehensive logging

### Testing
- ✅ 10+ paper trading tests pass
- ✅ All orders cancel cleanly
- ✅ Database lineage verified
- ✅ TP/SL triggers correctly

---

## Risks & Mitigations

### Risk: Accidental Fills in Paper Trading
**Mitigation:**
- Use strikes far from current price
- Use limit orders with conservative prices
- Cancel immediately after placement
- Monitor account for fills
- Can reset paper trading account

### Risk: Order Validation Too Strict
**Mitigation:**
- Log rejected orders with reasons
- Allow override for testing
- Adjust validation based on results

### Risk: TP/SL Monitoring Misses Positions
**Mitigation:**
- Query all OPEN positions daily
- Check multiple conditions (TP, SL, DTE, delta)
- Log all checks for audit trail

---

## Summary

**Phase 7 builds on Phase 2 and Phase 6:**
- Phase 2: TransactionalExecutor (OCA, atomic execution) ✅
- Phase 6: 3 strategies (Iron Condor, Call Spread, Put Spread) ✅
- Phase 7: Integration + validation + TP/SL + testing 🎯

**Ready for planning with real paper trading fun!**

*Research completed: 2026-01-14*
*Phase: 7-transactional-execution*
*Status: Ready for planning*
