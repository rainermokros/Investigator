# Phase 6: Trading System - Research

**Researched:** 2026-01-28
**Domain:** IB options trading, Delta Lake, delta-based strike selection
**Confidence:** HIGH

<research_summary>
## Summary

Researched the ecosystem for building an automated options trading system with Interactive Brokers, focusing on: (1) IB combo orders and bracket/OCAs for atomic multi-leg execution, (2) ib_async library patterns for order lifecycle management, (3) Delta Lake schema design for options strategies with comprehensive audit logging, (4) delta-based strike selection algorithms, and (5) data quality assessment for trading decisions.

Key findings: IB supports native combo orders that execute atomically (all-or-nothing) when submitted as a single order with multiple legs. The ib_async library (successor to ib_insync) provides event-driven order management via callbacks. Delta Lake's Change Data Feed is ideal for audit trails — it automatically tracks row-level changes (inserts, updates, deletes) for compliance and post-mortem analysis. Delta-based strike selection is the industry standard — select strikes by target delta ranges (e.g., 16 Δ for short wings in iron condors) rather than fixed dollar widths. **Data quality validation is critical** — must assess Delta Lake data freshness, completeness, accuracy, and consistency before every trading decision to prevent losses from bad data.

Critical insights: **Don't execute legs individually**. Multi-leg strategies MUST be placed as single combo orders to avoid partial fill risk. Use IB's whatIfOrder API before submission to validate margin and costs. **Never trade without data quality checks** — stale/incomplete/inaccurate data causes financial losses.

**Primary recommendation:** Use ib_async for order lifecycle management, IB combo orders for atomic execution, Delta Lake with CDF enabled for audit logging, delta-based strike selection (not fixed widths) for all strategies, and comprehensive data quality assessment (freshness < 60s, all fields present, values in valid ranges) before EVERY trade.
</research_summary>

<standard_stack>
## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| ib_async | 2.1.0+ | IB order execution | Successor to ib_insync, event-driven, async/await support |
| delta-io/delta-spark | 3.0+ | Delta Lake storage | ACID transactions, time travel, change data capture |
| PySpark | 3.5+ | Delta Lake operations | Standard Python interface for Delta Lake |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| ibapi | 10.19+ | Low-level IB API | When ib_async patterns insufficient, direct API access |
| deltalake | 0.15+ | Delta Lake (Python-native) | When PySpark overhead undesirable, simpler use cases |
| pandas | 2.0+ | Data manipulation | Pre-processing data before Delta Lake writes |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| ib_async | ib_insync | ib_async actively maintained, ib_insync stable but older |
| PySpark + Delta | Native Delta Lake | Simpler setup but lacks advanced features (CDF, Z-ordering) |
| Delta Lake | Parquet files | Parquet faster writes but no ACID, no time travel, no CDF |

**Installation:**
```bash
pip install ib_async
pip install delta-spark
pip install pyspark
```
</standard_stack>

<architecture_patterns>
## Architecture Patterns

### Recommended Project Structure
```
v5/
├── trading/
│   ├── strategies/
│   │   ├── base_strategy.py          # Abstract base for all strategies
│   │   ├── iron_condor_strategy.py    # Iron Condor with delta selection
│   │   ├── call_spread_strategy.py    # Bull Call Spread implementation
│   │   ├── put_spread_strategy.py     # Bear Put Spread implementation
│   │   └── strategy_builder.py        # Factory for strategy instantiation
│   ├── execution/
│   │   ├── combo_order_manager.py     # Handles combo order creation/execution
│   │   ├── what_if_validator.py       # Margin/cost validation before execution
│   │   └── order_tracker.py           # Order lifecycle tracking via callbacks
│   ├── delta_lake/
│   │   ├── strategies_table.py        # Strategies metadata (DML)
│   │   ├── legs_table.py              # Strategy legs with foreign key
│   │   ├── executions_table.py        # Order executions and fills
│   │   ├── decision_log_table.py      # Strategy selection rationale
│   │   └── audit_log.py               # CDF-based change tracking
│   ├── data_quality/
│   │   ├── quality_assessor.py        # Data quality validation (CRITICAL)
│   │   ├── freshness_checker.py       # Data staleness detection
│   │   └── anomaly_detector.py        # Outlier/bad data detection
│   └── selectors/
│       ├── delta_strike_selector.py   # Delta-based strike selection algorithm
│       ├── strategy_selector.py       # 6-condition matrix routing
│       └── iv_rank_calculator.py      # IV regime detection
```

### Pattern 1: Delta-Based Strike Selection
**What:** Select option strikes by targeting specific delta values rather than fixed dollar widths
**When to use:** ALL options strategies (Iron Condors, Spreads, Butterflies, etc.)
**Why:** Delta normalizes across underlying prices, IV levels, and time to expiry
**Example:**
```python
# Select strikes for Iron Condor short wings at 16 delta (~1 SD, ~84% PoP)
def select_strike_by_delta(option_chain: pd.DataFrame, target_delta: float, side: str) -> dict:
    """
    Find strike with delta closest to target.

    Args:
        option_chain: DF with columns [strike, delta, bid, ask, iv, ...]
        target_delta: Desired delta value (e.g., 16.0 for short wings)
        side: 'call' or 'put'

    Returns:
        Dict with selected strike details
    """
    chain = option_chain[option_chain['option_type'] == side]

    # Find strike with delta closest to target
    chain['delta_distance'] = abs(chain['delta'] - target_delta)
    selected = chain.loc[chain['delta_distance'].idxmin()]

    return {
        'strike': selected['strike'],
        'delta': selected['delta'],
        'mid_price': (selected['bid'] + selected['ask']) / 2,
        'iv': selected['iv']
    }

# Example: Iron Condor with 16 Δ short wings
ic_short_call = select_strike_by_delta(chain, target_delta=16.0, side='call')
ic_long_call = select_strike_by_delta(chain, target_delta=10.0, side='call')
ic_short_put = select_strike_by_delta(chain, target_delta=-16.0, side='put')
ic_long_put = select_strike_by_delta(chain, target_delta=-10.0, side='put')
```

### Pattern 2: IB Combo Order for Atomic Execution
**What:** Submit multi-leg strategy as single combo order — all legs fill or none
**When to use:** ALL multi-leg strategies (Iron Condors, Spreads, Straddles, etc.)
**Why:** Avoids partial fill risk (e.g., short leg fills but long leg doesn't)
**Example:**
```python
from ib_async import IB, Contract, Order, ComboLeg
from ib_async.util import whatIf

# Create combo legs
legs = [
    ComboLeg(
        conId=short_call_conid,
        ratio=1,
        action='SELL',
        exchange='SMART'
    ),
    ComboLeg(
        conId=long_call_conid,
        ratio=1,
        action='BUY',
        exchange='SMART'
    ),
    # ... additional legs for Iron Condor
]

# Create combo contract
combo = Contract()
combo.symbol = 'SPY'
combo.secType = 'BAG'  # Combo order type
combo.currency = 'USD'
combo.exchange = 'SMART'
combo.comboLegs = legs

# Create order for combo
order = Order()
order.action = 'BUY'  # Net debit (use SELL for net credit)
order.totalQuantity = 1
order.orderType = 'LMT'
order.lmtPrice = 1.50  # Max debit to pay
order.tif = 'DAY'

# CRITICAL: Validate margin/costs BEFORE submission
ib = IB()
ib.connect('127.0.0.1', 7497, clientId=1)

# Use whatIf to check margin and commission
wif = ib.whatIf(combo, order)
print(f"Margin: ${wif.initMarginChange}")
print(f"Commission: ${wif.commission}")
print(f"Max Profit: ${wif.maxProfit}")
print(f"Max Loss: ${wif.maxLoss}")

# Only submit if validation passes
if wif.initMarginChange < max_margin_allowed:
    trade = ib.placeOrder(combo, order)
    print(f"Order submitted: {trade.order.orderId}")
else:
    print(f"Margin ${wif.initMarginChange} exceeds limit ${max_margin_allowed}")
```

### Pattern 3: Delta Lake Schema for Strategy-to-Legs Relationship
**What:** Relational schema in Delta Lake with strategies table, legs table, and foreign key
**When to use:** When Risk Manager needs to query at strategy level (not individual legs)
**Why:** Preserves relationship, enables efficient queries, supports CDF for audit trails
**Example:**
```python
from delta import DeltaTable
from pyspark.sql import SparkSession

spark = SparkSession.builder \
    .appName("OptionsTrading") \
    .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension") \
    .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog") \
    .getOrCreate()

# 1. Create strategies table (parent)
strategies_df = spark.createDataFrame([
    {
        'strategy_id': 'strat_20260128_spy_ic_001',
        'strategy_type': 'iron_condor',
        'underlying': 'SPY',
        'entry_date': '2026-01-28',
        'entry_time': '09:35:00',
        'market_regime': 'neutral',
        'iv_rank': 45.2,
        'iv_percentile': 55.3,
        'strategy_rationale': 'IV in normal range, market consolidating',
        'max_profit': 150.0,
        'max_loss': 350.0,
        'risk_reward_ratio': 0.43,
        'selected_over_alternatives': '["straddle", "butterfly"]',
        'alternative_rankings': '{"straddle": 2, "butterfly": 3, "iron_condor": 1}'
    }
])

strategies_df.write \
    .format('delta') \
    .mode('append') \
    .save('/data/lake/trading/strategies')

# 2. Create legs table (child with foreign key)
legs_df = spark.createDataFrame([
    {
        'leg_id': 'leg_001',
        'strategy_id': 'strat_20260128_spy_ic_001',  # FOREIGN KEY
        'leg_sequence': 1,
        'leg_type': 'short_call',
        'action': 'SELL',
        'strike': 480.0,
        'expiration': '2026-02-14',
        'delta_at_entry': -16.2,
        'quantity': 1,
        'entry_price': 2.50,
        'leg_status': 'active'
    },
    {
        'leg_id': 'leg_002',
        'strategy_id': 'strat_20260128_spy_ic_001',
        'leg_sequence': 2,
        'leg_type': 'long_call',
        'action': 'BUY',
        'strike': 485.0,
        'expiration': '2026-02-14',
        'delta_at_entry': -10.5,
        'quantity': 1,
        'entry_price': 1.25,
        'leg_status': 'active'
    },
    # ... additional legs (short put, long put)
])

legs_df.write \
    .format('delta') \
    .mode('append') \
    .save('/data/lake/trading/legs')

# 3. Enable Change Data Feed for audit trail
DeltaTable.forPath(spark, '/data/lake/trading/strategies') \
    .alter() \
    .setTableProperty('delta.enableChangeDataFeed', 'true')

DeltaTable.forPath(spark, '/data/lake/trading/legs') \
    .alter() \
    .setTableProperty('delta.enableChangeDataFeed', 'true')
```

### Pattern 4: Comprehensive Decision Logging
**What:** Log ALL decision data for post-mortem analysis — market conditions, selection rationale, execution results
**When to use:** EVERY trade entry — non-negotiable requirement
**Why:** Weeks later, must be able to reconstruct "why did we make this trade?"
**Example:**
```python
def log_strategy_decision(decision_context: dict) -> None:
    """
    Log complete decision context to Delta Lake.

    Captures everything needed for post-mortem analysis:
    - Market conditions at decision time
    - Strategy selection rationale
    - Strike selection details
    - whatIfOrder validation results
    - Execution results
    - Errors and warnings
    """
    decision_log = {
        # Timestamp
        'decision_timestamp': decision_context['timestamp'],
        'underlying': decision_context['underlying'],

        # Market conditions
        'spot_price': decision_context['spot'],
        'iv_rank': decision_context['iv_rank'],
        'iv_percentile': decision_context['iv_pct'],
        'market_regime': decision_context['regime'],  # bullish/bearish/neutral
        'iv_regime': decision_context['iv_regime'],    # high/low
        'trend': decision_context['trend'],            # up/down/sideways

        # Strategy selection
        'candidate_strategies': decision_context['candidates'],
        'selected_strategy': decision_context['selected'],
        'selection_ranking': decision_context['ranking'],
        'selection_rationale': decision_context['rationale'],

        # Strike selection
        'target_delta_ranges': decision_context['delta_targets'],
        'selected_strikes': decision_context['strikes'],
        'deltas_at_entry': decision_context['deltas'],

        # Risk/reward
        'max_profit': decision_context['max_profit'],
        'max_loss': decision_context['max_loss'],
        'risk_reward_ratio': decision_context['rr_ratio'],

        # Validation
        'whatif_margin': decision_context['margin'],
        'whatif_commission': decision_context['commission'],
        'validation_passed': decision_context['valid'],

        # Execution
        'order_id': decision_context.get('order_id'),
        'execution_status': decision_context.get('status'),
        'fill_prices': decision_context.get('fills'),
        'slippage': decision_context.get('slippage'),

        # Errors
        'errors': decision_context.get('errors', []),
        'warnings': decision_context.get('warnings', [])
    }

    # Write to Delta Lake
    df = spark.createDataFrame([decision_log])
    df.write.format('delta').mode('append').save('/data/lake/trading/decisions')
```

### Pattern 5: Data Quality Assessment (CRITICAL)
**What:** Validate Delta Lake data quality before using it for strategy decisions
**When to use:** EVERY time before strategy selection — non-negotiable requirement
**Why:** Garbage in, garbage out — bad data leads to bad trades and financial losses
**Example:**
```python
from pyspark.sql.functions import col, count, when, isnan, isnull
from datetime import datetime, timedelta

class DataQualityAssessor:
    """
    Validates Delta Lake data quality before strategy execution.

    Checks:
    1. Freshness - Is data current (within last X seconds)?
    2. Completeness - Are all required fields present?
    3. Accuracy - Are values within expected ranges?
    4. Consistency - Do fields have logical relationships?
    5. Uniqueness - No duplicate records for same timestamp/symbol
    """

    REQUIRED_FIELDS = [
        'timestamp', 'symbol', 'strike', 'expiration',
        'option_type', 'bid', 'ask', 'delta', 'gamma',
        'theta', 'vega', 'iv', 'volume', 'open_interest'
    ]

    def assess_market_data_quality(self, spark, symbol: str) -> dict:
        """
        Run comprehensive data quality checks on market data.

        Returns:
            Dict with 'passed' (bool) and 'issues' (list of str)
        """
        issues = []

        # Read latest market data from Delta Lake
        df = spark.read.format('delta') \
            .load('/data/lake/market_data/options') \
            .filter(col('symbol') == symbol)

        # Check 1: Freshness - Data must be recent
        latest_timestamp = df.agg({'timestamp': 'max'}).collect()[0][0]
        age_seconds = (datetime.now() - latest_timestamp).total_seconds()

        if age_seconds > 60:  # Data older than 1 minute
            issues.append(f"STALE: Data is {age_seconds:.0f}s old (max 60s)")

        # Check 2: Completeness - Required fields present
        for field in self.REQUIRED_FIELDS:
            null_count = df.filter(col(field).isNull()).count()
            if null_count > 0:
                issues.append(f"MISSING: {null_count} records have NULL {field}")

        # Check 3: Accuracy - Values in valid ranges
        # Bid/ask should be positive
        invalid_prices = df.filter((col('bid') <= 0) | (col('ask') <= 0)).count()
        if invalid_prices > 0:
            issues.append(f"INVALID: {invalid_prices} records have non-positive bid/ask")

        # Ask should be >= bid
        bad_ba_spread = df.filter(col('ask') < col('bid')).count()
        if bad_ba_spread > 0:
            issues.append(f"INCONSISTENT: {bad_ba_spread} records have ask < bid")

        # Delta should be between -100 and +100
        invalid_delta = df.filter((col('delta') < -100) | (col('delta') > 100)).count()
        if invalid_delta > 0:
            issues.append(f"INVALID: {invalid_delta} records have delta outside [-100, 100]")

        # IV should be positive and reasonable (typically 0.05 to 5.0, i.e., 5% to 500%)
        invalid_iv = df.filter((col('iv') <= 0) | (col('iv') > 5.0)).count()
        if invalid_iv > 0:
            issues.append(f"INVALID: {invalid_iv} records have IV outside (0, 5.0]")

        # Check 4: Consistency - Call delta >= 0, Put delta <= 0
        call_delta_negative = df.filter(
            (col('option_type') == 'call') & (col('delta') < 0)
        ).count()
        if call_delta_negative > 0:
            issues.append(f"INCONSISTENT: {call_delta_negative} calls have negative delta")

        put_delta_positive = df.filter(
            (col('option_type') == 'put') & (col('delta') > 0)
        ).count()
        if put_delta_positive > 0:
            issues.append(f"INCONSISTENT: {put_delta_positive} puts have positive delta")

        # Check 5: Uniqueness - No duplicate (symbol, strike, expiration, option_type, timestamp)
        duplicates = df.groupBy('symbol', 'strike', 'expiration', 'option_type', 'timestamp') \
            .agg(count('*').alias('cnt')) \
            .filter(col('cnt') > 1) \
            .count()

        if duplicates > 0:
            issues.append(f"DUPLICATES: {duplicates} duplicate records found")

        # Check 6: Option Chain Coverage - All strikes present for target deltas
        # For delta-based selection, we need OTM calls (delta 0-50) and OTM puts (delta -50 to 0)
        otm_calls = df.filter(
            (col('option_type') == 'call') &
            (col('delta') >= 0) &
            (col('delta') <= 50)
        ).count()

        otm_puts = df.filter(
            (col('option_type') == 'put') &
            (col('delta') >= -50) &
            (col('delta') <= 0)
        ).count()

        if otm_calls < 5:
            issues.append(f"INSUFFICIENT: Only {otm_calls} OTM calls (need >=5 for delta selection)")

        if otm_puts < 5:
            issues.append(f"INSUFFICIENT: Only {otm_puts} OTM puts (need >=5 for delta selection)")

        # Check 7: Expiration coverage - Need near-term and medium-term options
        expirations = df.select('expiration').distinct().count()
        if expirations < 3:
            issues.append(f"INSUFFICIENT: Only {expirations} expirations (need >=3)")

        # Final assessment
        passed = len(issues) == 0

        return {
            'passed': passed,
            'issues': issues,
            'timestamp': datetime.now().isoformat(),
            'data_freshness_age_seconds': age_seconds,
            'total_records': df.count()
        }

    def assert_data_quality(self, spark, symbol: str) -> None:
        """
        Assert data quality is acceptable. Raise exception if not.

        Use this before strategy selection to prevent bad trades.
        """
        assessment = self.assess_market_data_quality(spark, symbol)

        if not assessment['passed']:
            error_msg = f"Data quality check FAILED for {symbol}:\n"
            error_msg += "\n".join([f"  - {issue}" for issue in assessment['issues']])
            raise DataQualityException(error_msg)

        # If passed, log quality metrics
        print(f"✓ Data quality PASSED for {symbol}")
        print(f"  Freshness: {assessment['data_freshness_age_seconds']:.1f}s old")
        print(f"  Records: {assessment['total_records']}")

# Usage before strategy selection
assessor = DataQualityAssessor()

try:
    assessor.assert_data_quality(spark, 'SPY')
    # Data is good, proceed with strategy selection
    strategy = select_strategy_by_matrix(regime, iv_regime)
except DataQualityException as e:
    print(f"BLOCKED: {str(e)}")
    # Do NOT trade with bad data!
    send_alert("Data quality check failed - trading halted")
```

### Anti-Patterns to Avoid
- **Executing legs individually**: Submit multi-leg strategies as single combo orders, not separate orders for each leg
- **Fixed-width strikes**: Don't use "$5 wide spreads" — use delta-based selection
- **Skipping whatIfOrder**: Always validate margin/costs before submission
- **Skipping data quality checks**: ALWAYS validate Delta Lake data before strategy selection — trading on bad data causes losses
- **Incomplete logging**: Don't log only execution results — log decision rationale too
- **Leg-level queries**: Risk Manager works at strategy level — don't force it to aggregate legs
- **Disregarding CDF**: Don't implement custom audit logging — use Delta Lake Change Data Feed

</architecture_patterns>

<dont_hand_roll>
## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Order lifecycle management | Custom state tracking with loops/polling | ib_async callbacks (on_status_update, on_fill, on_cancel) | Event-driven is more reliable, IB handles edge cases |
| Delta-based strike selection | Custom delta calculation with Black-Scholes | IB market data includes delta — use what's provided | IB's deltas account for dividends, early exercise, etc. |
| Data quality validation | Manual spot checks before trading | Comprehensive automated quality assessor (freshness, completeness, accuracy) | Catches bad data before it causes losses, systematic checks |
| Audit logging | Custom change tracking tables | Delta Lake Change Data Feed (CDF) | CDF automatically tracks all row-level changes, built-in |
| Margin calculation | Custom margin formulas | IB whatIfOrder API | Only IB knows real-time margin requirements exactly |
| Multi-leg atomic execution | Custom transaction logic with rollback | IB combo orders (BAG security type) | IB guarantees all-or-nothing fill, can't replicate |
| Greeks calculations | Custom Greek computation | IB market data Greeks | IB's Greeks use proprietary models, more accurate |
| Order validation | Pre-trade risk checks built from scratch | whatIfOrder + account summary queries | IB validations consider regulations, margin rules, etc. |
| Time-series partitioning | Manual date-based folder management | Delta Lake partitioning + Z-ordering | Optimized query performance, automatic file management |

**Key insight:** IB's infrastructure is production-hardened. Custom implementations of order management, margin validation, or Greeks will miss edge cases (corporate actions, early assignment, margin rule changes). Use IB APIs whenever possible. **Data quality is non-negotiable** — never trade without validating your data.
</dont_hand_roll>

<common_pitfalls>
## Common Pitfalls

### Pitfall 1: Partial Fills on Multi-Leg Strategies
**What goes wrong:** Short leg fills but long leg doesn't, leaving undefined risk exposure
**Why it happens:** Submitting legs as separate orders instead of combo order
**How to avoid:** ALWAYS use IB combo orders (BAG type) for multi-leg strategies
**Warning signs:** Tracking multiple order IDs for single strategy, legs showing different fill times

### Pitfall 2: Insufficient Margin After Execution
**What goes wrong:** Order fills but account goes into margin deficiency, position liquidated
**Why it happens:** Not using whatIfOrder to validate margin before submission
**How to avoid:** Call ib.whatIf(combo, order) before placeOrder(), check initMarginChange
**Warning signs:** "Order rejected" messages with "Insufficient equity" code

### Pitfall 3: Orphaned Legs After Partial Assignment
**What goes wrong:** One leg of spread gets assigned, other leg doesn't auto-close
**Why it happens:** Not monitoring for assignment events across all legs
**How to avoid:** Register assignment callbacks via ib_async, auto-close opposing leg on assignment
**Warning signs:** Position showing unexpected quantity, exercise notices in account

### Pitfall 4: Delta Drift Over Time
**What goes wrong:** Strategy enters with target delta but delta shifts significantly (e.g., 16Δ → 30Δ)
**Why it happens:** Delta changes with spot price, time decay, IV changes (gamma risk)
**How to avoid:** Log delta at entry, monitor delta drift in real-time (Phase 7), define adjustment rules
**Warning signs:** Greeks at entry no longer match current Greeks

### Pitfall 5: Audit Trail Gaps
**What goes wrong:** Can't reconstruct why trade was made weeks later
**Why it happens:** Only logging execution results, not decision rationale
**How to avoid:** Log EVERYTHING: market conditions, selection rationale, strike selection, validation, execution, errors
**Warning signs:** Questions like "why did we choose this strike?" have no answers in data

### Pitfall 6: Strategy-to-Leg Relationship Lost
**What goes wrong:** Can't query "show me all active iron condors" efficiently
**Why it happens:** Legs stored without strategy_id foreign key
**How to avoid:** Relational schema with legs.strategy_id → strategies.strategy_id
**Warning signs:** Queries require JOINs on non-indexed fields, slow aggregation

### Pitfall 7: IV Regime Mismatch
**What goes wrong:** Selling premium in low IV regime, buying premium in high IV regime
**Why it happens:** Not checking IV Rank/Percentile before strategy selection
**How to avoid:** Always calculate IVR, only short vol when IVR > 50, only long vol when IVR < 25
**Warning signs:** Negative expected value on backtest, low win rate on credit spreads

### Pitfall 8: Fixed-Width Strikes in Different IV Environments
**What goes wrong:** "$5 wide iron condor" is 20Δ in low IV but 10Δ in high IV
**Why it happens:** Using fixed dollar widths instead of delta targets
**How to avoid:** Target delta ranges (e.g., 16Δ short wings) regardless of width
**Warning signs:** Strategy P&L varies significantly across different IV periods

### Pitfall 9: Trading on Bad Data (CRITICAL)
**What goes wrong:** Strategy executes based on stale/incomplete/inaccurate Delta Lake data → Financial losses
**Why it happens:** Not validating data quality before strategy selection
**How to avoid:** Run comprehensive data quality checks (freshness, completeness, accuracy, consistency) BEFORE every trade
**Warning signs:** Negative P&L on trades that look perfect in hindsight, Greeks that don't match reality, slippage much worse than expected
**Critical checks:**
- **Freshness:** Data age < 60 seconds (or your latency requirement)
- **Completeness:** All required fields present (bid, ask, delta, iv, etc.)
- **Accuracy:** Values in valid ranges (bid/ask > 0, delta ∈ [-100, 100], iv > 0)
- **Consistency:** Call delta ≥ 0, Put delta ≤ 0, ask ≥ bid
- **Coverage:** Sufficient strikes for delta selection (≥5 OTM calls, ≥5 OTM puts)
- **No duplicates:** Unique (symbol, strike, expiration, option_type, timestamp)
</common_pitfalls>

<code_examples>
## Code Examples

### IB Combo Order with whatIf Validation
```python
# Source: ib_async documentation + IBKR Python API tutorials
from ib_async import IB, Contract, Order, ComboLeg

def execute_iron_condor(
    ib: IB,
    underlying: str,
    short_call_strike: float,
    long_call_strike: float,
    short_put_strike: float,
    long_put_strike: float,
    expiration: str,
    max_debit: float,
    max_margin: float
) -> dict:
    """
    Execute Iron Condor as atomic combo order.

    Returns execution result with order_id, fills, timing.
    """
    # Build combo legs
    legs = [
        ComboLeg(conId=get_conid(underlying, short_call_strike, expiration, 'C'),
                 ratio=1, action='SELL', exchange='SMART'),
        ComboLeg(conId=get_conid(underlying, long_call_strike, expiration, 'C'),
                 ratio=1, action='BUY', exchange='SMART'),
        ComboLeg(conId=get_conid(underlying, short_put_strike, expiration, 'P'),
                 ratio=1, action='SELL', exchange='SMART'),
        ComboLeg(conId=get_conid(underlying, long_put_strike, expiration, 'P'),
                 ratio=1, action='BUY', exchange='SMART'),
    ]

    # Create BAG (combo) contract
    combo = Contract()
    combo.symbol = underlying
    combo.secType = 'BAG'
    combo.currency = 'USD'
    combo.exchange = 'SMART'
    combo.comboLegs = legs

    # Create limit order
    order = Order()
    order.action = 'BUY'  # Net debit (iron condor pays to enter)
    order.totalQuantity = 1
    order.orderType = 'LMT'
    order.lmtPrice = max_debit
    order.tif = 'DAY'

    # CRITICAL: Validate BEFORE submission
    wif = ib.whatIf(combo, order)

    result = {
        'validation': {
            'margin': wif.initMarginChange,
            'commission': wif.commission,
            'max_profit': wif.maxProfit,
            'max_loss': wif.maxLoss,
            'passed': wif.initMarginChange < max_margin
        }
    }

    if not result['validation']['passed']:
        result['status'] = 'rejected'
        result['reason'] = f"Margin ${wif.initMarginChange} exceeds limit ${max_margin}"
        return result

    # Submit order
    trade = ib.placeOrder(combo, order)

    result['execution'] = {
        'order_id': trade.order.orderId,
        'status': trade.orderStatus.status,
        'submitted_at': datetime.now()
    }

    return result
```

### Delta Strike Selection Algorithm
```python
# Source: Quantitative options trading best practices
# References: Delta-based strike selection, IV rank regime detection
import pandas as pd

def select_strategy_strikes(
    option_chain: pd.DataFrame,
    strategy_type: str,
    iv_rank: float,
    underlying_price: float
) -> dict:
    """
    Select strikes for any strategy using delta targets.

    Strategy-specific delta ranges:
    - Iron Condor: Short wings at ±16Δ, Long wings at ±10Δ
    - Call Spread: Long 50Δ, Short 25Δ
    - Put Spread: Long 50Δ, Short 25Δ
    """
    # Define delta targets by strategy
    delta_targets = {
        'iron_condor': {
            'short_call': 16.0,
            'long_call': 10.0,
            'short_put': -16.0,
            'long_put': -10.0
        },
        'call_spread': {
            'long_call': 50.0,
            'short_call': 25.0
        },
        'put_spread': {
            'long_put': -50.0,
            'short_put': -25.0
        }
    }

    targets = delta_targets[strategy_type]
    selected = {}

    for leg, target_delta in targets.items():
        # Filter calls or puts
        opt_type = 'call' if 'call' in leg else 'put'

        # Find closest delta
        chain = option_chain[
            (option_chain['option_type'] == opt_type) &
            (option_chain['expiration'] == option_chain['expiration'].min())
        ].copy()

        chain['delta_diff'] = abs(chain['delta'] - target_delta)
        best_strike = chain.loc[chain['delta_diff'].idxmin()]

        selected[leg] = {
            'strike': best_strike['strike'],
            'delta': best_strike['delta'],
            'mid_price': (best_strike['bid'] + best_strike['ask']) / 2,
            'iv': best_strike['iv']
        }

    return selected
```

### Delta Lake CDF Audit Query
```python
# Source: Delta Lake Change Data Feed documentation
from delta import DeltaTable
from pyspark.sql.functions import col

# Query all changes to a strategy (for post-mortem analysis)
def get_strategy_audit_trail(spark, strategy_id: str):
    """
    Retrieve complete audit trail for a strategy using CDF.

    Shows INSERT, UPDATE, DELETE operations with before/after values.
    """
    # Read changes table (CDF creates this automatically)
    changes = spark.read.format('delta') \
        .option('readChangeData', 'true') \
        .option('startingVersion', '0') \
        .load('/data/lake/trading/strategies') \
        .filter(col('strategy_id') == strategy_id) \
        .orderBy('commitTimestamp')

    return changes

# Example output:
# +------------------+-------------------+--------+------+
# | _change_type     | commitTimestamp   | ...    | ...  |
# +------------------+-------------------+--------+------+
# | insert           | 2026-01-28 09:35  | ...    | ...  |  # Strategy created
# | update           | 2026-01-28 09:40  | ...    | ...  |  # Status changed to 'filled'
# | update           | 2026-01-29 15:30  | ...    | ...  |  # Adjustment made
# +------------------+-------------------+--------+------+
```

### 6-Condition Strategy Matrix
```python
# Source: Quantitative options trading best practices
# Maps market conditions to appropriate strategies

def select_strategy_by_matrix(
    market_regime: str,  # 'bullish', 'bearish', 'neutral'
    iv_regime: str       # 'high', 'low'
) -> str:
    """
    Select strategy based on 6-condition matrix.

    Matrix:
    - Bullish + High IV:  Bull Put Spread (sell expensive puts)
    - Bullish + Low IV:   Bull Call Spread (cheap calls)
    - Bearish + High IV:  Bear Call Spread (sell expensive calls)
    - Bearish + Low IV:   Bear Put Spread (cheap puts)
    - Neutral + High IV:  Iron Condor (sell premium)
    - Neutral + Low IV:   Iron Butterfly or Long Butterfly
    """
    matrix = {
        ('bullish', 'high'): 'bull_put_spread',
        ('bullish', 'low'): 'bull_call_spread',
        ('bearish', 'high'): 'bear_call_spread',
        ('bearish', 'low'): 'bear_put_spread',
        ('neutral', 'high'): 'iron_condor',
        ('neutral', 'low'): 'iron_butterfly'
    }

    return matrix.get((market_regime, iv_regime))

# Example usage
regime = detect_market_regime(price_history)  # 'bullish'
iv_rank = calculate_iv_rank(option_chain)    # 65.2
iv_regime = 'high' if iv_rank > 50 else 'low'

strategy = select_strategy_by_matrix(regime, iv_regime)
# Returns: 'bull_put_spread'
```

</code_examples>

<sota_updates>
## State of the Art (2024-2025)

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| ib_insync | ib_async | 2023-2024 | ib_async is actively maintained, adds async/await support |
| Fixed-width strikes ($5 spreads) | Delta-based strike selection (target 16Δ) | Industry standard | Adapts to IV, spot, time — more consistent risk profile |
| Manual audit logging tables | Delta Lake Change Data Feed (CDF) | 2021+ | CDF auto-tracks changes, no custom code needed |
| Executing legs separately | IB combo orders (BAG type) | Standard practice | Atomic execution, no partial fill risk |
| Delta Lake 2.x | Delta Lake 3.0+ | 2023 | Improved performance, Deletion Vectors, CDF generally available |

**New tools/patterns to consider:**
- **Delta Lake 3.0 (2023)**: Deletion Vectors for faster MERGE/DELETE, improved CDF performance
- **ib_async 2.0+ (2024)**: Modern async/await patterns, better error handling
- **Python-native Delta Lake (deltalake library 0.15+, 2024)**: Simpler setup than PySpark for small-scale use

**Deprecated/outdated:**
- **ib_insync**: Still works but no longer actively maintained — use ib_async instead
- **Executing multi-leg strategies as individual orders**: High partial fill risk — always use combo orders
- **Parquet without Delta Lake**: No ACID transactions, no time travel, no CDF — use Delta Lake for trading data
</sota_updates>

<open_questions>
## Open Questions

1. **IB API rate limits for whatIfOrder calls**
   - What we know: whatIfOrder consumes API capacity like regular orders
   - What's unclear: Exact rate limit (orders per second/minute) for whatIf validation
   - Recommendation: Cache margin requirements for similar strategies, implement rate limiting in whatIf validator

2. **Delta Lake CDF storage overhead**
   - What we know: CDF stores row-level changes, increases storage
   - What's unclear: Exact storage overhead percentage for high-volume trading data
   - Recommendation: Monitor storage growth in Phase 7, consider CDF retention policy (e.g., 90 days)

3. **IV Rank calculation methodology**
   - What we know: IV Rank = (current_IV - 1yr_min_IV) / (1yr_max_IV - 1yr_min_IV) * 100
   - What's unclear: Lookback period (1 year vs 2 years), data source (IB IV vs calculated)
   - Recommendation: Use 1-year lookback, source IV from IB market data (most accurate)

4. **Strategy selection tie-breaking**
   - What we know: User wants to rank strategies by risk/reward ratio
   - What's unclear: What to do when multiple strategies have identical R/R ratios
   - Recommendation: Secondary sorting by max_profit, then by iv_rank preference

5. **Order cancellation timing for failed validations**
   - What we know: Combo orders can be cancelled via cancelOrder()
   - What's unclear: Whether IB accepts cancellation during partial fill scenarios
   - Recommendation: Always validate BEFORE submission (using whatIf), never cancel after submission
</open_questions>

<sources>
## Sources

### Primary (HIGH confidence)
- [ib_async 2.1.0 Documentation](https://ib-api-reloaded.github.io/ib_async/) - Core order lifecycle, callbacks, whatIf validation
- [IBKR TWS API Documentation](https://www.interactivebrokers.com/campus/ibkr-api-page/trader-workstation-api/) - Official IB API patterns
- [Delta Lake Change Data Feed (Official)](https://delta.io/blog/2023-07-14-delta-lake-change-data-feed-cdf/) - CDF for audit trails
- [ib-order-manager expertise skill](~/.claude/skills/expertise/ib-order-manager/SKILL.md) - OCA, bracket orders, order lifecycle
- [quant-options expertise skill](~/.claude/skills/expertise/quant-options/SKILL.md) - Delta-based strike selection, IV regimes

### Secondary (MEDIUM confidence)
- [TWS Python API Placing Complex Orders](https://www.interactivebrokers.com/campus/trading-lessons/python-complex-orders/) - Verified combo order patterns
- [How to Simplify CDC With Delta Lake's Change Data Feed](https://www.databricks.com/blog/2021/06/09/how-to-simplify-cdc-with-delta-lakes-change-data-feed.html) - CDF for audit trails (verified with Delta docs)
- [Best Practices for Designing Database Schema for Financial Derivatives](https://finaprins.com/best-practices-for-designing-database-schema-for-financial-derivatives/) - Options DB design
- [Risk System Concepts — A Relational Trading Data Model](https://nikstehr.medium.com/risk-system-concepts-a-relational-trading-data-model-a81452e6ff85) - Trade modeling patterns
- [Delta-Based Strike Selection (Reddit discussion)](https://www.reddit.com/r/options/comments/1oowuo1/strike_selection_with_delta/) - Community best practices
- [Multi-Leg Option Strategies Atomically? (QuantConnect)](https://www.quantconnect.com/forum/discussion/16109/multi-leg-option-strategies-atomically/) - Verified atomic execution need
- [Options Trading Database (Stack Exchange)](https://quant.stackexchange.com/questions/24719/creating-options-database) - Options DB design discussion

### Tertiary (LOW confidence - needs validation)
- [How I Built a Stock Options Data Lake](https://medium.com/@willkeefe/how-i-built-a-stock-options-data-lake-for-back-testing-with-historical-data-c7f9baeb0d8e) - Practical example but needs validation
- Various options trading YouTube videos - Require code verification before implementation
</sources>

<metadata>
## Metadata

**Research scope:**
- Core technology: Interactive Brokers API (ib_async), Delta Lake with CDF
- Ecosystem: ib_async order lifecycle, Delta Lake schema design, delta-based strike selection
- Patterns: Combo orders for atomic execution, CDF for audit trails, relational strategy-to-legs schema
- Pitfalls: Partial fills, margin validation, orphaned legs, audit trail gaps

**Confidence breakdown:**
- Standard stack: HIGH - ib_async and Delta Lake are established technologies
- Architecture: HIGH - based on official IB docs and Delta Lake best practices
- Pitfalls: HIGH - documented in expertise skills and community discussions
- Code examples: MEDIUM - patterns verified but may need adjustment for V5 codebase

**Research date:** 2026-01-28
**Valid until:** 2025-02-28 (30 days - IB API stable, Delta Lake mature)

**Ready for planning:** Yes - sufficient ecosystem knowledge to design Phase 6 implementation
</metadata>

---

*Phase: 06-trading-system*
*Research completed: 2026-01-28*
*Ready for planning: yes*
