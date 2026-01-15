# Phase 6: Options Strategies - Research

**Researched:** 2026-01-14
**Status:** Complete - Ready for planning

---

## Research Domains

1. **Core:** Options strategy implementation patterns (Iron Condor, Call/Put Spreads)
2. **Ecosystem:** IB API multi-leg order execution, strategy architecture
3. **Patterns:** Probability-based routing, atomic execution, per-leg lifecycle logging
4. **Pitfalls:** Partial fills, broken lineage in logging, strategy configuration management

---

## 1. Core: Options Strategy Implementation

### 1.1 Existing Strategy Patterns

**File:** `v4/strategies/base_strategy.py`

**Key Classes:**
- `AbstractStrategy` - Base class for all strategies
- `TradeAction` enum - Defines action types:
  - `SELL_PUT`, `BUY_PUT`, `SELL_CALL`, `BUY_CALL`, `IRON_CONDOR`, `NO_TRADE`
- `TradeSignal` - Signal container with:
  - symbol, action, strike, expiration, dte, premium, quantity
  - probability, confidence, zone, reason, metadata

**Strategy Interface:**
```python
def analyze(
    self,
    market_data: Dict[str, Any],
    positions: List[Dict[str, Any]] = None
) -> List[Signal]:
    """
    Returns List[Signal] with optional TradeSignal
    """
```

**Existing Strategies:**
1. `WheelStrategy` - Cash-secured puts
2. `BinaryPredictionStrategy` - ML-based with probability zones
3. `ClusterStrategy` - HDBSCAN regime detection

### 1.2 Strategy Documentation (Existing *.md Files)

**File:** `WHEEL_STRATEGY_SUMMARY.md`

**Contains:**
- Wheel strategy rules (PUT selling, Iron Condors, CALL selling)
- 3-class classification: UP (PUT), SIDEWAYS (IC), DOWN (CALL)
- Cluster-based action mapping
- Strike selection parameters

**File:** `v2/OPTIMIZED_STRATEGY.md`

**Contains:**
- **Backtest-tested probability zones:**
  - ≤ 0.3: STRONG_DOWN → SELL_CALL
  - 0.4-0.6: SIDEWAYS → IRON_CONDOR (72% accuracy!)
  - ≥ 0.7: STRONG_UP → SELL_PUT
  - 0.3-0.4, 0.6-0.7: NO_TRADE (weak zones)
- **Take profit/stop loss rules:**
  - TP: Buy back at $0.10-$0.20 (80-90% profit)
  - SL: Option hits 2x premium OR |delta| > 0.30
- **Example iron condor structure:**
  - Sell $510 CALLs for $0.50
  - Sell $490 PUTs for $0.50
  - Buy $515 CALLs (wing) for $0.20
  - Buy $485 PUTs (wing) for $0.20
  - Net credit: $0.60

### 1.3 Iron Condor Structure

**Four legs:**
1. **Short PUT** (OTM below current price)
2. **Long PUT** (further OTM, defines max loss)
3. **Short CALL** (OTM above current price)
4. **Long CALL** (further OTM, defines max loss)

**Key Parameters:**
- Short strikes: Delta-based (typically Δ = -0.10 to -0.20 for PUTs, +0.10 to +0.20 for CALLs)
- Long strikes: Wing width (typically $5-$10 wider than shorts)
- DTE: 30-45 days at entry
- Target: Price stays between short strikes

### 1.4 Call Spread Structure

**Two legs:**
1. **Short CALL** (OTM above current price)
2. **Long CALL** (further OTM, defines max loss)

**Key Parameters:**
- Short strike: Delta-based (typically Δ = +0.20 to +0.30)
- Long strike: Wing width (typically $5 wider)
- DTE: 30-45 days at entry
- Target: Price stays below short strike

### 1.5 Put Spread Structure

**Two legs:**
1. **Short PUT** (OTM below current price)
2. **Long PUT** (further OTM, defines max loss)

**Key Parameters:**
- Short strike: Delta-based (typically Δ = -0.20 to -0.30)
- Long strike: Wing width (typically $5 wider)
- DTE: 30-45 days at entry
- Target: Price stays above short strike

---

## 2. Ecosystem: IB API Multi-Leg Orders

### 2.1 Transactional Execution Framework (Phase 2)

**File:** `v4/execution/transactional_executor.py`

**Key Classes:**
- `TransactionalExecutor` - Executes multi-leg trades atomically
- `TransactionResult` - Result container with:
  - success, oca_group, order_results
  - filled_legs, cancelled_legs, atomic
  - message, errors

**OCA (One-Cancels-All) Implementation:**
```python
# Place all legs simultaneously with OCA group
oca_group = f"OCA_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:8]}"

# When one leg fills, IB auto-cancels all others
# This ensures atomic execution (0 or 1 leg fills)
```

**Execution Flow:**
1. Generate unique OCA group ID
2. Place all legs simultaneously with OCA group
3. Monitor for fills (30-second timeout)
4. Verify atomicity (0 or 1 leg filled)
5. Store transaction record
6. Rollback on error (cancel all orders)

**Atomicity Check:**
```python
atomic = await self._verify_atomicity(oca_group, order_results)
# True if 0 or 1 leg filled
# False if > 1 leg filled (partial fill - should not happen with OCA)
```

### 2.2 Trade Parameters

**File:** `v4/execution/types.py`

**TradeParams** dataclass contains:
- symbol, action (BUY/SELL)
- strike, expiration, right (PUT/CALL)
- quantity, order_type (LIMIT/MARKET)
- limit_price, reference_price

### 2.3 Order Manager

**File:** `v4/execution/order_manager.py`

**Key Features:**
- Order placement with IB API
- Order status tracking
- Fill monitoring
- Error handling

**Order Status Enum:**
- PENDING_SUBMITTED, SUBMITTED, FILLED, CANCELLED, REJECTED

---

## 3. Patterns: Probability-Based Strategy Routing

### 3.1 ML Probability Bands (User's Vision)

**From 6-CONTEXT.md:**
```
Probability 0.00 - 0.33 → Put Spread (bearish)
Probability 0.33 - 0.66 → Iron Condor (neutral)
Probability 0.66 - 1.00 → Call Spread (bullish)
```

**Key Insight:** This is different from v2/OPTIMIZED_STRATEGY.md
- Phase 6: Fixed bands (0.33, 0.66)
- v2: Optimized bands (0.3, 0.4, 0.6, 0.7) with skip zones
- **Phase 6 approach is simpler, trades more frequently**

### 3.2 Probability Routing Pattern

**Implementation Pattern (from BinaryPredictionStrategy):**
```python
PROBABILITY_ZONES = {
    'STRONG_UP': {
        'threshold': 0.70,
        'action': TradeAction.SELL_PUT,
    },
    'STRONG_DOWN': {
        'threshold': 0.30,
        'action': TradeAction.SELL_CALL,
    },
    'SIDEWAYS': {
        'range': (0.40, 0.60),
        'action': TradeAction.IRON_CONDOR,
    }
}

# Route probability to action
if probability >= 0.66:
    action = TradeAction.BUY_CALL  # Call Spread
elif probability >= 0.33:
    action = TradeAction.IRON_CONDOR
else:
    action = TradeAction.BUY_PUT  # Put Spread
```

### 3.3 Strategy Factory Pattern

**File:** `v4/strategies/strategy_factory.py`

**Usage:**
```python
factory = StrategyFactory(config)
strategy = factory.create('iron_condor_strategy')
signals = strategy.analyze(market_data)
```

**Registration:**
```python
class IronCondorStrategy(AbstractStrategy):
    # ...

# Register in factory
factory.register('iron_condor', IronCondorStrategy)
```

---

## 4. Database Schema for Per-Leg Logging

### 4.1 Existing V3 Schema (Reference)

**File:** `v3/database/schema.sql`

**Key Tables:**

**`trades` table:**
- id, entry_date, dte_entry, strike, action
- premium, entry_price
- exit_date, dte_exit, exit_price, exit_reason
- profit_loss, win_loss
- prediction, probability, zone
- take_profit, stop_loss
- delta, vix_entry, spy_price_at_entry
- status (OPEN, CLOSED)

**`positions` table:**
- id, trade_id (FK to trades)
- current_price, current_delta, current_dte
- unrealized_pnl, unrealized_pnl_percent
- current_spy_price, current_vix
- status, last_updated

**`daily_summaries` table:**
- date, zone, probability, action, confidence
- trades_opened, trades_closed, open_positions
- daily_pnl, total_pnl, daily_win_rate
- Various status fields

### 4.2 Multi-Leg Logging Requirements

**User's Requirement (from 6-CONTEXT.md):**
> "We need an exact logging because we need to see the performance of each leg and we need to know which leg is for which days strategy"

**Interpretation:**
1. **Per-leg lifecycle tracking** - Each option leg gets its own log entry
2. **Lineage to parent strategy** - Each leg references the parent strategy execution
3. **Day-specific strategy** - Each leg tied to specific day's ML prediction
4. **Performance by leg** - Track P/L, entry/exit for each leg

**Proposed Schema for Phase 6:**

**`strategy_executions` table (parent):**
- id, execution_date, symbol, ml_probability
- strategy_type (IRON_CONDOR, CALL_SPREAD, PUT_SPREAD)
- oca_group (links to execution)
- total_premium, status
- created_at

**`option_legs` table (child):**
- id, strategy_execution_id (FK)
- leg_number (1, 2, 3, 4)
- action (BUY/SELL), right (PUT/CALL)
- strike, expiration, dte_entry
- entry_price, premium, quantity
- exit_price, exit_date, exit_reason
- profit_loss
- delta, vega, theta, gamma (Greeks at entry)
- status (OPEN, CLOSED)
- created_at, updated_at

**Foreign Key Relationship:**
```
strategy_executions (1) → (N) option_legs
```

**Lineage Tracking:**
```
strategy_executions.ml_probability → daily_predictions table
strategy_executions.execution_date → trading day
option_legs.strategy_execution_id → parent strategy
```

### 4.3 Audit Trail Requirements

**From CONTEXT.md - "Exact Logging":**

**What must be logged:**
1. **Entry:**
   - ML probability that triggered strategy
   - Date/time of execution
   - Strike selection logic (delta used, wing width)
   - Premium received/paid per leg
   - OCA group ID

2. **Exit:**
   - Exit price per leg
   - Exit reason (TP, SL, DTE, manual)
   - Days held
   - Final P/L per leg

3. **Performance:**
   - Total P/L per strategy
   - P/L contribution by leg
   - Win/Loss per strategy
   - Win/Loss per leg

4. **Lineage:**
   - Which day's ML prediction triggered this strategy?
   - Which legs belong to which strategy execution?
   - What was the ML probability that routed to this strategy?

---

## 5. Implementation Patterns

### 5.1 Strategy Class Structure

**Pattern from existing strategies:**

```python
class IronCondorStrategy(AbstractStrategy):
    """
    Iron Condor strategy with ML-driven signals.

    Entry Conditions:
        - ML probability 0.33-0.66 (neutral zone)
        - Sufficient DTE (30-45 days)
        - Adequate premium available

    Exit Conditions:
        - 50% profit target
        - DTE ≤ 5 days
        - |delta| > 0.30 (assignment risk)
    """

    def __init__(self, config: Config, **kwargs):
        super().__init__(config)

        # Strategy parameters
        self.target_dte = kwargs.get('target_dte', 35)
        self.min_premium = kwargs.get('min_premium', 0.50)
        self.delta_short = kwargs.get('delta_short', 0.15)
        self.wing_width = kwargs.get('wing_width', 5.0)

        # Take profit / stop loss (from *.md files)
        self.tp_percent = kwargs.get('tp_percent', 0.80)  # 80% profit
        self.sl_multiplier = kwargs.get('sl_multiplier', 2.0)  # 2x premium

    def analyze(
        self,
        market_data: Dict[str, Any],
        positions: List[Dict[str, Any]] = None
    ) -> List[Signal]:
        """
        Generate iron condor signals based on ML probability.

        Args:
            market_data: {
                'symbol': 'SPY',
                'price': 450.0,
                'ml_probability': 0.55,  # From Phase 5
                'option_chain': {...},
                'greeks': {...}
            }
            positions: Current open positions

        Returns:
            List[Signal] with TradeSignal for iron condor
        """
        signals = []

        # Extract ML probability
        ml_prob = market_data.get('ml_probability', 0.5)

        # Check if in neutral zone
        if 0.33 <= ml_prob <= 0.66:
            # Build iron condor
            legs = self._build_iron_condor(market_data)

            # Create TradeSignal
            trade_signal = TradeSignal(
                symbol=market_data['symbol'],
                action=TradeAction.IRON_CONDOR,
                reason=f"ML probability {ml_prob:.2f} in neutral zone (0.33-0.66)",
                probability=ml_prob,
                confidence=0.7,
                zone='NEUTRAL',
                metadata={
                    'strategy': 'iron_condor',
                    'legs': legs,
                    'take_profit': self.tp_percent,
                    'stop_loss': self.sl_multiplier
                }
            )

            signal = Signal(
                signal_type=SignalType.ENTRY,
                symbol=market_data['symbol'],
                confidence=0.7,
                reason=f"Neutral zone: ML prob {ml_prob:.2f}",
                trade_signal=trade_signal
            )

            signals.append(signal)

        return signals

    def _build_iron_condor(
        self,
        market_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Build iron condor legs based on current market data.

        Returns:
            List of 4 legs: [short_put, long_put, short_call, long_call]
        """
        symbol = market_data['symbol']
        current_price = market_data['price']
        option_chain = market_data['option_chain']

        legs = []

        # 1. Short PUT (delta -0.15)
        short_put_strike = self._find_strike_by_delta(
            option_chain, 'PUT', -self.delta_short, current_price
        )
        legs.append({
            'action': 'SELL',
            'right': 'PUT',
            'strike': short_put_strike,
            'quantity': 1
        })

        # 2. Long PUT (wing: short_strike - wing_width)
        long_put_strike = short_put_strike - self.wing_width
        legs.append({
            'action': 'BUY',
            'right': 'PUT',
            'strike': long_put_strike,
            'quantity': 1
        })

        # 3. Short CALL (delta +0.15)
        short_call_strike = self._find_strike_by_delta(
            option_chain, 'CALL', self.delta_short, current_price
        )
        legs.append({
            'action': 'SELL',
            'right': 'CALL',
            'strike': short_call_strike,
            'quantity': 1
        })

        # 4. Long CALL (wing: short_strike + wing_width)
        long_call_strike = short_call_strike + self.wing_width
        legs.append({
            'action': 'BUY',
            'right': 'CALL',
            'strike': long_call_strike,
            'quantity': 1
        })

        return legs

    def _find_strike_by_delta(
        self,
        option_chain: Dict[str, Any],
        right: str,
        target_delta: float,
        current_price: float
    ) -> float:
        """Find strike with closest delta to target."""
        # Implementation: scan option chain for closest delta
        # Returns: strike price
        pass
```

### 5.2 Strategy Router Pattern

**New Component:** `StrategyRouter`

```python
class StrategyRouter:
    """
    Routes ML predictions to appropriate options strategies.

    Probability Bands:
        0.00 - 0.33 → Put Spread (bearish)
        0.33 - 0.66 → Iron Condor (neutral)
        0.66 - 1.00 → Call Spread (bullish)
    """

    def __init__(self, config: Config):
        self.config = config
        self.factory = StrategyFactory(config)

        # Create strategy instances
        self.put_spread = self.factory.create('put_spread_strategy')
        self.iron_condor = self.factory.create('iron_condor_strategy')
        self.call_spread = self.factory.create('call_spread_strategy')

    def route(
        self,
        symbol: str,
        ml_probability: float,
        market_data: Dict[str, Any]
    ) -> Optional[Signal]:
        """
        Route ML probability to appropriate strategy.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            ml_probability: ML prediction probability (0.0-1.0)
            market_data: Market data for strategy analysis

        Returns:
            Signal with TradeSignal from selected strategy
        """
        # Add ML probability to market_data
        market_data['ml_probability'] = ml_probability

        # Route to appropriate strategy
        if ml_probability < 0.33:
            # Bearish → Put Spread
            signals = self.put_spread.analyze(market_data)
        elif ml_probability < 0.66:
            # Neutral → Iron Condor
            signals = self.iron_condor.analyze(market_data)
        else:
            # Bullish → Call Spread
            signals = self.call_spread.analyze(market_data)

        # Return first signal (or None)
        return signals[0] if signals else None
```

### 5.3 Integration with Daily Predictions

**From Phase 5:** `daily_predictions` table

**Columns:**
- date, model_id, symbol
- probabilities (probability score)
- predicted_class (0=DOWN, 1=UP)
- confidence

**Integration Pattern:**

```python
import sqlite3
import pandas as pd

def load_todays_predictions():
    """Load today's ML predictions from Phase 5."""
    conn = sqlite3.connect('db/sentiment_data.db')

    query = """
        SELECT
            date,
            symbol,
            probabilities,
            predicted_class,
            confidence
        FROM daily_predictions
        WHERE date = (
            SELECT MAX(date) FROM daily_predictions
        )
    """

    df = pd.read_sql_query(query, conn)
    conn.close()

    return df

def execute_strategies_from_predictions():
    """Execute strategies based on today's ML predictions."""
    # 1. Load predictions
    predictions = load_todays_predictions()

    # 2. Initialize router
    router = StrategyRouter(config)

    strategy_signals = []

    # 3. For each symbol (SPY, QQQ, IWM)
    for _, row in predictions.iterrows():
        symbol = row['symbol']
        ml_probability = row['probabilities']  # Float 0.0-1.0

        # 4. Get current market data
        market_data = get_market_data(symbol)

        # 5. Route to strategy
        signal = router.route(symbol, ml_probability, market_data)

        if signal and signal.trade_signal:
            strategy_signals.append(signal)

    # 6. Execute signals
    for signal in strategy_signals:
        execute_strategy(signal)
```

---

## 6. Pitfalls and Solutions

### 6.1 Partial Fill Risk

**Problem:** Multi-leg orders fill partially, leaving unhedged positions

**Solution (from Phase 2):**
- Use OCA (One-Cancels-All) orders
- All legs placed simultaneously with same OCA group
- When one fills, IB auto-cancels others
- Verify atomicity after execution
- Rollback if non-atomic

**Code:**
```python
result = await executor.execute_multi_leg_trade(legs)

if not result.atomic:
    logger.error(f"Non-atomic execution: {result.filled_legs} legs filled")
    # Rollback: cancel all orders
    await executor._rollback_trade(result.oca_group)
```

### 6.2 Broken Logging Lineage

**Problem:** Can't trace which leg belongs to which strategy execution

**Solution:**
- Foreign key relationships in database
- `option_legs.strategy_execution_id` → `strategy_executions.id`
- `strategy_executions.ml_probability` → `daily_predictions.probabilities`
- `strategy_executions.execution_date` → trading day

**Query Pattern:**
```sql
-- Find all legs for today's strategies
SELECT
    se.id as strategy_id,
    se.execution_date,
    se.ml_probability,
    se.strategy_type,
    ol.leg_number,
    ol.action,
    ol.right,
    ol.strike,
    ol.premium,
    ol.profit_loss
FROM strategy_executions se
JOIN option_legs ol ON ol.strategy_execution_id = se.id
WHERE se.execution_date = '2026-01-14'
ORDER BY se.id, ol.leg_number;
```

### 6.3 Strike Selection Complexity

**Problem:** Finding optimal strikes based on delta, DTE, premium

**Solution:**
- Reuse existing strike selection logic from v3/v2
- Use delta-based strike selection (Δ = ±0.15 for shorts)
- Configurable wing width ($5-$10)
- Minimum premium threshold ($0.50)

**Reference Files:**
- `v3/src/strike_selector.py`
- `v2/strike_selector.py`

### 6.4 Strategy Configuration Management

**Problem:** Strategy parameters spread across *.md files, hard to maintain

**Solution:**
- Centralize in database or YAML config
- Load parameters at strategy initialization
- Version control for strategy configs

**Proposed Table:** `strategy_configs`
```sql
CREATE TABLE strategy_configs (
    id INTEGER PRIMARY KEY,
    strategy_type TEXT NOT NULL,  -- IRON_CONDOR, CALL_SPREAD, PUT_SPREAD
    parameter_name TEXT NOT NULL,
    parameter_value REAL NOT NULL,
    version INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(strategy_type, parameter_name, version)
);
```

**Example Data:**
```sql
INSERT INTO strategy_configs (strategy_type, parameter_name, parameter_value) VALUES
('IRON_CONDOR', 'target_dte', 35),
('IRON_CONDOR', 'min_premium', 0.50),
('IRON_CONDOR', 'delta_short', 0.15),
('IRON_CONDOR', 'wing_width', 5.0),
('IRON_CONDOR', 'tp_percent', 0.80),
('IRON_CONDOR', 'sl_multiplier', 2.0);
```

### 6.5 Take Profit / Stop Loss Execution

**Problem:** TP/SL defined in *.md but no automated execution

**Solution (from v2/OPTIMIZED_STRATEGY.md):**
- TP: Close at 80-90% profit (premium down to $0.10-$0.20)
- SL: Close at 2x premium OR |delta| > 0.30
- Monitor daily (Tuesday-Thursday)
- Auto-close at Friday close if still open

**Implementation Pattern:**
```python
def check_exit_conditions(position, current_market_data):
    """Check if position should be closed."""

    # Take profit: 80% profit
    current_pnl_percent = (position.entry_price - current_market_data['mid_price']) / position.entry_price
    if current_pnl_percent >= position.tp_percent:
        return {'exit': True, 'reason': 'TP', 'price': current_market_data['mid_price']}

    # Stop loss: 2x premium
    if current_market_data['mid_price'] >= position.entry_price * position.sl_multiplier:
        return {'exit': True, 'reason': 'SL', 'price': current_market_data['mid_price']}

    # Delta risk: |delta| > 0.30
    if abs(current_market_data['delta']) > 0.30:
        return {'exit': True, 'reason': 'DELTA', 'price': current_market_data['mid_price']}

    # DTE limit: ≤ 5 days
    if current_market_data['dte'] <= 5:
        return {'exit': True, 'reason': 'DTE', 'price': current_market_data['mid_price']}

    return {'exit': False}
```

---

## 7. Key Architectural Decisions

### 7.1 Probability Band Thresholds

**User's Specification (from CONTEXT.md):**
```
Probability 0.00 - 0.33 → Put Spread (bearish)
Probability 0.33 - 0.66 → Iron Condor (neutral)
Probability 0.66 - 1.00 → Call Spread (bullish)
```

**Decision:** Use fixed thresholds (0.33, 0.66) instead of v2 optimized bands (0.3, 0.4, 0.6, 0.7)

**Rationale:**
- Simpler implementation
- Trades more frequently (no skip zones)
- User explicitly requested this approach

### 7.2 Auto-Execution vs Manual Approval

**User's Requirement (from CONTEXT.md):**
> "The execution should be automatic and atomic - all legs of the strategy execute simultaneously as a single unit. There's no manual approval step."

**Decision:** Full auto-execution
- No manual approval step
- Strategies fire immediately when ML prediction generated
- User relies on ML model quality and risk management

**Implications:**
- Must have robust rollback on partial fills
- Must have comprehensive logging for post-trade analysis
- Must have circuit breakers for extreme conditions

### 7.3 Per-Leg Lifecycle Logging

**User's Requirement:**
> "We need an exact logging because we need to see the performance of each leg and we need to know which leg is for which days strategy"

**Decision:** Foreign key lineage tracking
- `strategy_executions` (parent) → `option_legs` (child)
- `strategy_executions.ml_probability` → `daily_predictions.probabilities`
- `option_legs.profit_loss` tracked individually

**Benefits:**
- Clear lineage from ML prediction → strategy execution → option legs
- Performance analysis by leg, by strategy, by day
- Easy to debug which legs contributed to P/L

### 7.4 Database Schema Choice

**Decision:** Create new tables for Phase 6 (not reuse v3 schema)

**Rationale:**
- V4 uses `db/sentiment_data.db` (different from v3)
- Phase 6 has different requirements (per-leg lineage)
- Can migrate v3 patterns but not tables

**New Tables:**
1. `strategy_executions` - Parent strategy executions
2. `option_legs` - Child option leg details
3. `strategy_configs` - Strategy parameters (optional)

---

## 8. Integration Points

### 8.1 Phase 5 Integration (ML Predictions)

**Source:** `daily_predictions` table (from Phase 5)

**Integration:**
```python
# Load today's predictions
query = """
    SELECT
        date,
        symbol,
        probabilities,
        predicted_class,
        confidence
    FROM daily_predictions
    WHERE date = (SELECT MAX(date) FROM daily_predictions)
"""

# For each symbol (SPY, QQQ, IWM):
for symbol in ['SPY', 'QQQ', 'IWM']:
    ml_probability = predictions[symbol]['probabilities']

    # Route to strategy
    signal = router.route(symbol, ml_probability, market_data)

    # Execute if signal exists
    if signal:
        execute_strategy(signal)
```

### 8.2 Phase 2 Integration (Transactional Execution)

**Source:** `TransactionalExecutor` (from Phase 2)

**Integration:**
```python
from v4.execution.transactional_executor import TransactionalExecutor
from v4.execution.ib_connection import IBConnection

# Connect to IB
ib_conn = IBConnection(config)
await ib_conn.connect()

# Create executor
executor = TransactionalExecutor(ib_conn, config)

# Execute multi-leg trade
result = await executor.execute_multi_leg_trade(legs)

# Verify atomicity
if result.atomic:
    logger.info(f"✓ Atomic execution: {result.filled_legs} filled")
else:
    logger.error(f"✗ Non-atomic: {result.filled_legs} filled")
```

### 8.3 Existing Infrastructure Reuse

**Reuse from V4:**
- `v4/strategies/base_strategy.py` - AbstractStrategy base class
- `v4/strategies/strategy_factory.py` - StrategyFactory pattern
- `v4/execution/transactional_executor.py` - OCA multi-leg execution
- `v4/execution/types.py` - TradeParams dataclass
- `v4/config/` - Configuration system

**Reuse from V3/V2 (patterns, not code):**
- V3 `trades` table schema - Trade logging structure
- V2 `strike_selector.py` - Delta-based strike selection
- `v2/OPTIMIZED_STRATEGY.md` - TP/SL rules
- `WHEEL_STRATEGY_SUMMARY.md` - Iron condor structure

---

## 9. Open Questions for Planning

### 9.1 Strike Selection Logic

**Question:** How to select strikes for each strategy?

**Options:**
1. **Delta-based** - Use option delta to find strikes (e.g., Δ = ±0.15)
2. **Price-based** - Use fixed distance from current price (e.g., ±$10)
3. **Premium-based** - Target specific premium (e.g., $0.50 credit)

**Recommendation:** Delta-based (most robust, adjusts for volatility)

**Reference:** `v3/src/strike_selector.py`, `v2/strike_selector.py`

### 9.2 Wing Width Configuration

**Question:** How wide should the wings be for vertical spreads and iron condors?

**Options:**
1. **Fixed width** - $5 wings for all strategies
2. **Symbol-based** - $5 for SPY, $10 for QQQ/IWM
3. **Volatility-based** - Adjust wings based on IV

**Recommendation:** Fixed width with symbol override (simple, predictable)

### 9.3 Take Profit / Stop Loss Implementation

**Question:** Should TP/SL be automated or manual monitoring?

**Options:**
1. **Automated** - System monitors and closes positions automatically
2. **Manual** - System alerts, user closes manually
3. **Hybrid** - Automated TP, manual SL (SL requires judgment)

**Recommendation:** Automated (user wants auto-execution, consistent with vision)

**Implementation:**
- Monitor positions Tuesday-Thursday (daily)
- Auto-close at TP/SL thresholds
- Auto-close at Friday close
- Log all exits with reason

### 9.4 Database Location

**Question:** Should strategy execution tables go in `db/sentiment_data.db` or separate database?

**Options:**
1. **Same DB** - Add `strategy_executions`, `option_legs` to `db/sentiment_data.db`
2. **Separate DB** - Create `db/strategy_executions.db`

**Recommendation:** Same DB (simpler, joins with `daily_predictions`)

### 9.5 Strategy Configuration Storage

**Question:** How to store strategy parameters (TP, SL, delta, wing width)?

**Options:**
1. **Database** - `strategy_configs` table
2. **YAML** - `v4/config/strategy_configs.yaml`
3. **Code** - Hardcoded in strategy classes

**Recommendation:** YAML with database override (flexible, version-controlled)

---

## 10. Recommended Implementation Order

### Plan 06-01: Enhance Iron Condor Strategy
1. Create `IronCondorStrategy` class (inherit `AbstractStrategy`)
2. Implement `_build_iron_condor()` method
3. Implement delta-based strike selection
4. Load TP/SL from config
5. Create database tables (`strategy_executions`, `option_legs`)
6. Write per-leg logging logic
7. Test with market data (no execution yet)

### Plan 06-02: Implement Call Spread Strategy
1. Create `CallSpreadStrategy` class
2. Implement `_build_call_spread()` method (2 legs)
3. Reuse strike selection from 06-01
4. Add per-leg logging for 2 legs
5. Test with market data

### Plan 06-03: Implement Put Spread Strategy + Router
1. Create `PutSpreadStrategy` class
2. Implement `_build_put_spread()` method (2 legs)
3. Create `StrategyRouter` class
4. Integrate with Phase 5 `daily_predictions`
5. Implement auto-execution with Phase 2 `TransactionalExecutor`
6. End-to-end test: ML prediction → router → strategy → execution → logging

---

## 11. Success Criteria

### 11.1 Functional Requirements
- ✅ Load ML predictions from `daily_predictions` table
- ✅ Route probabilities to strategies (0-0.33, 0.33-0.66, 0.66-1.0)
- ✅ Generate iron condor legs (4 legs with correct strikes)
- ✅ Generate call spread legs (2 legs)
- ✅ Generate put spread legs (2 legs)
- ✅ Execute all legs atomically using OCA orders
- ✅ Log each leg with lineage to parent strategy
- ✅ Track P/L per leg and per strategy

### 11.2 Quality Requirements
- ✅ Atomic execution (0 or 1 leg fills, never partial)
- ✅ Clear logging lineage (ML prediction → strategy → legs)
- ✅ Rollback on execution errors
- ✅ Comprehensive error handling

### 11.3 Performance Requirements
- ✅ Strike selection < 1 second per strategy
- ✅ Strategy routing < 100ms per prediction
- ✅ Atomic execution < 30 seconds (timeout from Phase 2)

---

## 12. Risks and Mitigations

### 12.1 Risk: ML Model Inaccuracy

**Impact:** Poor strategy selection, losses

**Mitigation:**
- Phase 5 tracks model drift (weekly analysis)
- Monitoring dashboard validates data freshness
- User accepts auto-execution risk (documented)

### 12.2 Risk: Partial Fills

**Impact:** Unhedged positions, large losses

**Mitigation:**
- OCA orders (Phase 2 proven approach)
- Atomicity verification after execution
- Rollback on non-atomic fills
- 30-second fill monitoring timeout

### 12.3 Risk: Logging Errors

**Impact:** Can't analyze performance, can't debug issues

**Mitigation:**
- Foreign key constraints enforce lineage
- Database transactions ensure all-or-nothing logging
- Comprehensive error logging
- Audit trail validation queries

### 12.4 Risk: Strike Selection Failures

**Impact:** Poor entries, low premium, assignment risk

**Mitigation:**
- Delta-based selection (adjusts for volatility)
- Minimum premium threshold ($0.50)
- DTE range constraints (30-45 days)
- Backtesting with historical data

---

## 13. Cross-Verification

### 13.1 Internal Consistency

**Verified:**
- ✅ Phase 2 OCA execution matches Phase 6 atomic execution requirement
- ✅ Phase 5 `daily_predictions` table provides ML probabilities
- ✅ V3 schema provides proven pattern for trade logging
- ✅ V2 strategy docs provide TP/SL rules

### 13.2 External Sources

**Verified:**
- ✅ IB API supports OCA orders (native feature)
- ✅ Iron condor structure matches industry standard
- ✅ Delta-based strike selection is best practice
- ✅ Per-leg logging aligns with audit trail requirements

### 13.3 User Vision Alignment

**Verified:**
- ✅ Probability bands (0-0.33, 0.33-0.66, 0.66-1.0) match user specification
- ✅ Auto-execution (no manual approval) matches user requirement
- ✅ Atomic execution (all legs simultaneously) matches user requirement
- ✅ Per-leg logging with lineage matches user requirement
- ✅ TP/SL from *.md files matches user requirement

---

## Summary

**Research Complete:** All domains investigated, patterns identified, risks assessed.

**Key Findings:**
1. **Infrastructure ready:** Phase 2 (OCA execution), Phase 5 (ML predictions)
2. **Patterns proven:** V3 schema, V2 strategy docs provide solid foundation
3. **User vision clear:** Probability bands, auto-execution, atomic orders, per-leg logging
4. **Implementation straightforward:** Reuse existing classes, add 3 new strategies

**Ready for Planning:** Phase 6 can be planned with high confidence.

**Estimated Effort:**
- Plan 06-01 (Iron Condor): ~2-3 hours
- Plan 06-02 (Call Spread): ~1-2 hours
- Plan 06-03 (Put Spread + Router): ~2-3 hours
- **Total:** ~5-8 hours (consistent with previous phases)

---

*Research completed: 2026-01-14*
*Phase: 6-options-strategies*
*Status: Ready for planning*
