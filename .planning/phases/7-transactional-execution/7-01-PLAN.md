# Phase 7 Plan 1: Strategy-to-Execution Integration

**Goal:** Connect Phase 6 strategy signals to Phase 2 TransactionalExecutor for real paper trading order execution.

---

## Overview

This plan integrates the strategy generation system (Phase 6) with the transactional execution system (Phase 2) to enable real order placement in IB paper trading accounts.

**What This Deliverables:**
- StrategyExecutor class to convert Signal → TradeParams
- Integration with TransactionalExecutor.execute_multi_leg_trade()
- Update execute_ml_strategies.py to call real execution
- Database logging of OCA groups and order IDs
- Paper trading test script to verify order flow

**Key Safety Features:**
- **GTT Orders**: Good-Till-Time with 1-hour auto-cancel (IB auto-cancels, prevents accumulation)
- Use far OTM strikes (won't accidentally fill)
- Conservative limit prices (50% of mid price)
- Paper trading account (can reset anytime)

---

## Implementation Tasks

### Task 0: Add GTT (Good Till Time) Support to TradeParams

**File:** `v4/execution/types.py`

**Purpose:** Add `time_in_force` field to support GTT orders with auto-cancel.

**Changes:**
```python
@dataclass
class TradeParams:
    # ... existing fields ...

    # NEW: Time in force for order
    time_in_force: str = 'GTT'  # GTT = Good Till Time
    gtt_expire_time: Optional[datetime] = None  # Auto-cancel time

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            # ... existing fields ...
            'time_in_force': self.time_in_force,
            'gtt_expire_time': self.gtt_expire_time.isoformat() if self.gtt_expire_time else None
        }
```

**Usage in StrategyExecutor:**
```python
from datetime import datetime, timedelta

def _signal_to_trade_params(self, trade_signal: TradeSignal) -> List[TradeParams]:
    legs = []

    for leg_dict in trade_signal.metadata.get('legs', []):
        params = TradeParams(
            symbol=trade_signal.symbol,
            action=leg_dict['action'],
            right=leg_dict['right'],
            strike=leg_dict['strike'],
            expiration=leg_dict['expiration'],
            dte=leg_dict.get('dte', 30),
            premium=leg_dict.get('premium', 1.0),
            quantity=1,
            order_type='LIMIT',
            limit_price=leg_dict.get('limit_price'),
            # NEW: Set GTT with 1-hour auto-cancel
            time_in_force='GTT',
            gtt_expire_time=datetime.now() + timedelta(hours=1)
        )
        legs.append(params)

    return legs
```

**IB Order Configuration:**
When creating IB Order objects in OrderManager, use:
```python
from ib_async import Order

order = Order()
order.orderType = 'LMT'  # Limit order
order.lmtPrice = params.limit_price
order.tif = 'GTT'  # Good Till Time
order.goodTillDate = params.gtt_expire_time.strftime('%Y%m%d %H:%M:%S')
```

### Task 1: Create StrategyExecutor Class

**File:** `v4/execution/strategy_executor.py`

**Purpose:** Convert Phase 6 Signal objects to Phase 2 TradeParams and execute via TransactionalExecutor.

**Methods to implement:**
```python
class StrategyExecutor:
    """Converts strategy signals to executable trades."""

    def __init__(self, config, logger_db=None):
        self.config = config
        self.logger_db = logger_db or StrategyLogger()
        self.executor = TransactionalExecutor(config)

    async def execute_strategy(
        self,
        signal: Signal,
        symbol: str,
        ml_probability: float,
        execution_date: str = None,
        dry_run: bool = False
    ) -> Dict[str, Any]:
        """
        Execute a strategy signal.

        Args:
            signal: Signal object with TradeSignal
            symbol: Underlying symbol (SPY, QQQ, IWM)
            ml_probability: ML prediction probability
            execution_date: Execution date (YYYY-MM-DD)
            dry_run: If True, skip actual execution

        Returns:
            {
                'success': bool,
                'strategy_execution_id': int,
                'oca_group': str,
                'order_ids': List[str],
                'error': str (if failed)
            }
        """

    def _signal_to_trade_params(self, trade_signal: TradeSignal) -> List[TradeParams]:
        """
        Convert TradeSignal with legs metadata to List[TradeParams].

        Args:
            trade_signal: TradeSignal from strategy

        Returns:
            List[TradeParams] for TransactionalExecutor

        Example:
            Input: TradeSignal with legs=[
                {'action': 'SELL', 'right': 'PUT', 'strike': 440, ...},
                {'action': 'BUY', 'right': 'PUT', 'strike': 435, ...}
            ]
            Output: [TradeParams(...), TradeParams(...)]
        """
```

**Conversion logic:**
- Extract legs from `trade_signal.metadata['legs']`
- Map each leg dict to TradeParams:
  - symbol → trade_signal.symbol
  - action → leg['action'] (BUY/SELL)
  - right → leg['right'] (CALL/PUT)
  - strike → leg['strike']
  - expiration → leg['expiration']
  - quantity → 1 (default)
  - order_type → 'LIMIT'
  - limit_price → leg.get('limit_price') or calculate from premium
  - **time_in_force → 'GTT'** (Good Till Time)
  - **gtt_expire_time → datetime.now() + timedelta(hours=1)** (auto-cancel after 1 hour)

### Task 2: Update execute_ml_strategies.py

**File:** `v4/scripts/execute_ml_strategies.py`

**Changes:**
1. Import StrategyExecutor
2. Add `--paper-trading` flag for real execution
3. Replace mock execution with real execution path

**Code changes:**
```python
# Add import
from v4.execution.strategy_executor import StrategyExecutor

# In main(), add paper trading flag
parser.add_argument('--paper-trading', action='store_true',
                    help='Execute real orders in paper trading account')

# In execute_strategy(), add execution path
def execute_strategy(..., paper_trading=False):
    # ... existing code to generate signal ...

    if signal and paper_trading:
        # Real execution
        executor = StrategyExecutor(config, logger_db)
        result = await executor.execute_strategy(
            signal=signal,
            symbol=symbol,
            ml_probability=ml_probability,
            execution_date=datetime.now().strftime('%Y-%m-%d'),
            dry_run=False
        )

        if result['success']:
            logger.info(f"Executed {result['strategy_type']} for {symbol}")
            logger.info(f"OCA Group: {result['oca_group']}")
            logger.info(f"Order IDs: {result['order_ids']}")
            return result['strategy_execution_id']
        else:
            logger.error(f"Execution failed: {result.get('error')}")
            return None
    elif signal and not paper_trading:
        # Original logging-only path
        execution_id = logger_db.log_strategy_execution(...)
        return execution_id
```

**Note:** Use `asyncio.run()` for async execution in sync context.

### Task 3: Update StrategyLogger.log_strategy_execution()

**File:** `v4/data/strategy_logger.py`

**Changes:**
- Add `oca_group` parameter (already exists, currently empty string)
- Store OCA group when provided
- Return strategy_execution_id for linking

**No changes needed** - method already has oca_group parameter.

### Task 4: Update option_legs with Order IDs

**File:** `v4/data/strategy_logger.py`

**Add method:**
```python
def update_option_leg_order_ids(
    self,
    strategy_execution_id: int,
    order_ids: List[str]
) -> bool:
    """
    Update option_legs with IB order IDs after execution.

    Args:
        strategy_execution_id: Parent execution ID
        order_ids: List of IB order IDs (one per leg, in order)

    Returns:
        True if updated successfully
    """
    query = """
        UPDATE option_legs
        SET order_id = ?
        WHERE strategy_execution_id = ?
        AND leg_number = ?
    """
    # Update each leg with corresponding order_id
```

**Database schema change needed:**
```sql
ALTER TABLE option_legs ADD COLUMN order_id TEXT;
```

**Migration file:** `v4/sql/add_order_id_column.sql`

### Task 5: Create Paper Trading Test Script

**File:** `v4/tests/test_paper_trading_orders.py`

**Purpose:** Test real IB order flow with paper trading account.

**Test cases:**
```python
import asyncio
import pytest
from v4.execution.strategy_executor import StrategyExecutor
from v4.strategies.strategy_router import StrategyRouter
from v4.config import Config

@pytest.mark.asyncio
async def test_single_leg_order():
    """Test 1: Create single limit order for SPY CALL."""
    # Setup
    config = Config()
    executor = StrategyExecutor(config)

    # Create mock signal for single leg
    signal = create_mock_signal(legs=[{
        'action': 'BUY',
        'right': 'CALL',
        'strike': 600,  # Far OTM (SPY ~450)
        'expiration': '2026-03-20',
        'limit_price': 0.10  # Very conservative
    }])

    # Execute
    result = await executor.execute_strategy(
        signal=signal,
        symbol='SPY',
        ml_probability=0.75,
        dry_run=False
    )

    # Verify
    assert result['success'] == True
    assert result['oca_group'] is not None
    assert len(result['order_ids']) == 1

    # Cancel immediately
    await executor.cancel_orders(result['order_ids'])

@pytest.mark.asyncio
async def test_vertical_spread_two_legs():
    """Test 2: Create SPY call spread (2 legs with OCA)."""
    # Create 2-leg signal
    signal = create_mock_signal(legs=[
        {'action': 'SELL', 'right': 'CALL', 'strike': 600, 'expiration': '2026-03-20'},
        {'action': 'BUY', 'right': 'CALL', 'strike': 605, 'expiration': '2026-03-20'}
    ])

    result = await executor.execute_strategy(...)
    assert len(result['order_ids']) == 2
    # Cancel both legs
    await executor.cancel_orders(result['order_ids'])

@pytest.mark.asyncio
async def test_iron_condor_four_legs():
    """Test 3: Create full iron condor (4 legs with OCA)."""
    signal = create_mock_signal(legs=[
        {'action': 'SELL', 'right': 'PUT', 'strike': 400, 'expiration': '2026-03-20'},
        {'action': 'BUY', 'right': 'PUT', 'strike': 395, 'expiration': '2026-03-20'},
        {'action': 'SELL', 'right': 'CALL', 'strike': 500, 'expiration': '2026-03-20'},
        {'action': 'BUY', 'right': 'CALL', 'strike': 505, 'expiration': '2026-03-20'}
    ])

    result = await executor.execute_strategy(...)
    assert len(result['order_ids']) == 4
    # Verify OCA group created
    assert result['oca_group'].startswith('OCA_')
    # Cancel all legs
    await executor.cancel_orders(result['order_ids'])
```

**Safety features in tests:**
- Use far OTM strikes (e.g., 600 when SPY~450)
- Very low limit prices (won't fill)
- Cancel orders immediately after placement
- Assert OCA group format
- Verify all orders submitted

### Task 6: Create Integration Test

**File:** `v4/tests/test_strategy_integration.py`

**Test:** End-to-end flow from prediction → strategy → execution → cancel

```python
@pytest.mark.asyncio
async def test_ml_prediction_to_execution():
    """Test 4: Load ML prediction → Route → Execute → Cancel."""
    # Setup
    config = Config()
    router = StrategyRouter(config)
    executor = StrategyExecutor(config)
    logger = StrategyLogger()

    # Load today's prediction
    predictions = load_todays_predictions()
    symbol = list(predictions.keys())[0]  # Use first symbol
    ml_prob = predictions[symbol]

    # Load market data (mock for now)
    market_data = load_market_data(symbol, config)

    # Route to strategy
    signal = router.route(symbol, ml_prob, market_data)
    assert signal is not None

    # Execute
    result = await executor.execute_strategy(
        signal=signal,
        symbol=symbol,
        ml_probability=ml_prob,
        dry_run=False
    )

    # Verify execution logged to database
    assert result['strategy_execution_id'] is not None
    executions = logger.get_executions_by_date(datetime.now().strftime('%Y-%m-%d'))
    assert len(executions) > 0

    # Cancel orders
    await executor.cancel_orders(result['order_ids'])
```

---

## File Structure

```
v4/
├── execution/
│   ├── types.py                      (MODIFY - add time_in_force, gtt_expire_time)
│   ├── strategy_executor.py          (NEW - 300 lines)
│   ├── transactional_executor.py     (EXISTS - 489 lines)
│   └── order_manager.py              (MODIFY - use GTT in IB orders)
├── data/
│   └── strategy_logger.py            (MODIFY - add update_option_leg_order_ids)
├── scripts/
│   └── execute_ml_strategies.py      (MODIFY - add paper trading flag)
├── sql/
│   └── add_order_id_column.sql       (NEW - migration)
└── tests/
    ├── test_paper_trading_orders.py  (NEW - 200 lines)
    └── test_strategy_integration.py  (NEW - 100 lines)
```

---

## Database Schema Changes

**Add order_id column to option_legs:**
```sql
-- File: v4/sql/add_order_id_column.sql

ALTER TABLE option_legs ADD COLUMN order_id TEXT;

CREATE INDEX idx_option_legs_order_id ON option_legs(order_id);
```

**Run migration:**
```bash
python v4/sql/run_migration.py v4/sql/add_order_id_column.sql
```

---

## Testing Strategy

### Unit Tests
1. Test Signal → TradeParams conversion
2. Test OCA group generation
3. Test database logging with order IDs
4. Test mock execution (dry_run=True)

### Integration Tests (Paper Trading)
1. Test 1: Single leg order (create + cancel)
2. Test 2: Vertical spread (2 legs with OCA)
3. Test 3: Iron condor (4 legs with OCA)
4. Test 4: Full flow (prediction → strategy → execution → cancel)

### Safety Verification
- All orders use far OTM strikes (50%+ away from current price)
- Limit prices at 50% of mid price (very conservative)
- Orders cancelled within 5 seconds of placement
- No accidental fills expected

### Expected Results
- Orders submitted successfully to IB
- OCA groups created (format: `OCA_YYYYMMDD_HHMMSS_<uuid8>`)
- All orders cancel cleanly
- Database logs executions with order IDs
- No fills (using far OTM strikes)

---

## Success Criteria

### Functional
- ✅ Signal → TradeParams conversion works
- ✅ TransactionalExecutor executes from StrategyExecutor
- ✅ OCA groups created and stored in database
- ✅ Order IDs logged to option_legs table
- ✅ Orders cancel cleanly

### Integration
- ✅ execute_ml_strategies.py --paper-trading flag works
- ✅ Full flow: prediction → strategy → execution → database
- ✅ Database lineage maintained (predictions → executions → legs → orders)

### Testing
- ✅ 4+ paper trading tests pass
- ✅ All orders cancel without fills
- ✅ OCA behavior verified (2-leg, 4-leg)
- ✅ Database verification passed

---

## Execution Order

1. Add GTT support to TradeParams (time_in_force, gtt_expire_time fields)
2. Update OrderManager to use GTT when creating IB orders
3. Create database migration (add_order_id_column.sql)
4. Run migration to add order_id column
5. Create StrategyExecutor class
6. Add update_option_leg_order_ids() to StrategyLogger
7. Update execute_ml_strategies.py with paper trading flag
8. Create test_paper_trading_orders.py
9. Create test_strategy_integration.py
10. Run unit tests (mock mode)
11. Run integration tests (paper trading)
12. Verify GTT orders auto-cancel after 1 hour

---

## Notes

- **GTT Orders**: All test orders use Good-Till-Time with 1-hour auto-cancel (IB auto-cancels, prevents accumulation)
- **Async execution:** execute_ml_strategies.py is synchronous, need asyncio.run() for async executor
- **IB connection:** Ensure paper trading account is connected before tests
- **Market data:** Still using mock data (real IB data in Plan 07-02)
- **Safety first:** All tests use far OTM strikes, conservative prices, and GTT auto-cancel
- **Account reset:** Paper trading account can be reset if needed

---

*Plan 07-01: Strategy-to-Execution Integration*
*Phase: 7-transactional-execution*
*Status: Ready for execution*
