# V5 Caretaker Bot - API Documentation

Complete API reference for V5 Caretaker Bot components.

## Table of Contents

1. [Caretaker Bot](#caretaker-bot)
2. [Decision Engine](#decision-engine)
3. [Execution Engine](#execution-engine)
4. [Data Repository](#data-repository)
5. [IB Connection](#ib-connection)
6. [Utilities](#utilities)
   - [Circuit Breaker](#circuit-breaker)
   - [Trading Calendar](#trading-calendar)
   - [Retry Logic](#retry-logic)
   - [Query Cache](#query-cache)
   - [Delta Optimizer](#delta-optimizer)

---

## Caretaker Bot

### `CaretakerBot`

Main bot class for position monitoring and management.

**Module:** `v5.caretaker.caretaker_bot`

```python
from v5.caretaker.caretaker_bot import CaretakerBot
from v5.config.caretaker_config import CARETAKER_CONFIG

bot = CaretakerBot(config=CARETAKER_CONFIG, dry_run=False)
await bot.start()
```

#### Constructor

```python
CaretakerBot(
    config: dict = CARETAKER_CONFIG,
    dry_run: bool = False,
    enable_rl_logger: bool = True
)
```

**Parameters:**
- `config` (dict): Caretaker configuration from `caretaker_config.py`
- `dry_run` (bool): If True, simulate execution without placing orders
- `enable_rl_logger` (bool): Enable Delta Lake RL logger

**Methods:**

##### `start()`
Main bot lifecycle - monitors positions until market close.

```python
await bot.start()
```

**Returns:** None

**Raises:**
- `ConnectionError`: If IB connection fails
- `ValueError`: If configuration is invalid

##### `calculate_confidence(snapshot, decision)`
Calculate confidence score for a decision (0.0 to 1.0).

```python
confidence = bot._calculate_confidence(snapshot, decision)
```

**Parameters:**
- `snapshot` (PositionSnapshot): Position snapshot
- `decision` (Decision): Caretaker decision

**Returns:** `float` - Confidence score between 0.0 and 1.0

---

## Decision Engine

### `DecisionEngine`

Evaluates position snapshots and makes caretaking decisions.

**Module:** `v5.caretaker.decision_engine`

```python
from v5.caretaker.decision_engine import DecisionEngine
from v5.config.caretaker_config import CARETAKER_CONFIG

engine = DecisionEngine(CARETAKER_CONFIG)
decision = engine.evaluate(snapshot)
```

#### Constructor

```python
DecisionEngine(config: dict)
```

**Parameters:**
- `config` (dict): Caretaker configuration dictionary

#### Methods

##### `evaluate(snapshot)`
Evaluate position snapshot and return decision.

```python
decision = engine.evaluate(snapshot)
```

**Parameters:**
- `snapshot` (PositionSnapshot): Position snapshot with Greeks and UPL

**Returns:** `Decision` or `None` - Caretaker decision or None if no action needed

**Decision Rules (Priority Order):**
1. **Catastrophe Protection** - Market crash or IV explosion
2. **Take Profit** - UPL ≥ 80% (or 50% → close 50%)
3. **Stop Loss** - UPL ≤ -200% (or -50% if DTE < 7)
4. **Delta Risk** - |net_delta| > 0.30 (IC) or > 0.40 (spread)
5. **IV Crush** - IV drop > 30% AND profit > 20%
6. **DTE Roll** - 7-10 DTE (roll) or ≤ 5 DTE (force)
7. **Gamma Risk** - |gamma| > 0.10 AND DTE < 14
8. **Time Exit** - DTE ≤ 1

---

## Execution Engine

### `ExecutionEngine`

Execute close and roll decisions through IB API.

**Module:** `v5.caretaker.execution_engine`

```python
from v5.caretaker.execution_engine import ExecutionEngine
from v5.utils.ib_connection import IBConnectionManager
from v5.data.strategy_repository import StrategyRepository

engine = ExecutionEngine(
    ib_conn=ib_conn,
    strategy_repo=strategy_repo,
    dry_run=False
)
result = await engine.execute(snapshot, decision, current_price)
```

#### Constructor

```python
ExecutionEngine(
    ib_conn: IBConnectionManager,
    strategy_repo: StrategyRepository,
    roll_builder: RollBuilder = None,
    dry_run: bool = False
)
```

**Parameters:**
- `ib_conn` (IBConnectionManager): IB connection manager
- `strategy_repo` (StrategyRepository): Delta Lake repository
- `roll_builder` (RollBuilder, optional): Roll builder for rolls
- `dry_run` (bool): If True, simulate execution

#### Methods

##### `execute(snapshot, decision, current_underlying_price=None)`
Execute a decision (CLOSE, ROLL, HOLD).

```python
result = await engine.execute(
    snapshot=snapshot,
    decision=decision,
    current_underlying_price=455.0
)
```

**Parameters:**
- `snapshot` (PositionSnapshot): Position snapshot
- `decision` (Decision): Caretaker decision
- `current_underlying_price` (float, optional): Current underlying price (for rolls)

**Returns:** `ExecutionResult` - Execution result with order IDs

##### `_verify_fill(trade, order_id, timeout=30.0)`
Wait for order to fill and return fill price.

```python
fill_price = await engine._verify_fill(trade, order_id="12345", timeout=30.0)
```

**Parameters:**
- `trade` (ib_async.trade.Trade): IB trade object
- `order_id` (str): Order ID for logging
- `timeout` (float): Maximum seconds to wait (default: 30)

**Returns:** `float` or `None` - Fill price if filled, None if timeout

---

## Data Repository

### `StrategyRepository`

Delta Lake-based repository for trading strategies.

**Module:** `v5.data.strategy_repository`

```python
from v5.data.strategy_repository import StrategyRepository

repo = StrategyRepository()
open_positions = repo.get_open_positions(symbol="SPY")
```

#### Constructor

```python
StrategyRepository(lake_dir: Optional[Path] = None)
```

**Parameters:**
- `lake_dir` (Path, optional): Path to Delta Lake directory

#### Methods

##### `get_open_positions(symbol=None)`
Retrieve all open strategy executions.

```python
positions = repo.get_open_positions(symbol="SPY")
```

**Parameters:**
- `symbol` (str, optional): Filter by symbol (SPY, QQQ, IWM)

**Returns:** `List[Dict]` - List of position dictionaries

**Raises:**
- `ValueError`: If symbol is not in TARGET_SYMBOLS whitelist

##### `get_legs_by_execution(strategy_execution_id)`
Retrieve all legs for a strategy execution.

```python
legs = repo.get_legs_by_execution(strategy_execution_id=123)
```

**Parameters:**
- `strategy_execution_id` (int): Strategy execution ID

**Returns:** `List[Dict]` - List of leg dictionaries

##### `update_leg_exit(leg_id, exit_price, exit_date, exit_reason)`
Update leg when closed (ATOMIC using Delta Lake merge).

```python
success = repo.update_leg_exit(
    leg_id=1,
    exit_price=0.50,
    exit_date="2024-01-20",
    exit_reason="take_profit_80pct"
)
```

**Parameters:**
- `leg_id` (int): Leg ID to update
- `exit_price` (float): Filled exit price
- `exit_date` (str): Exit date (YYYY-MM-DD)
- `exit_reason` (str): Reason for exit (TP, SL, DTE, DELTA, MANUAL)

**Returns:** `bool` - True if successful

##### `update_strategy_status(strategy_id, status, close_reason=None)`
Update strategy execution status (ATOMIC using Delta Lake merge).

```python
success = repo.update_strategy_status(
    strategy_id=123,
    status='CLOSED',
    close_reason='take_profit_80pct'
)
```

**Parameters:**
- `strategy_id` (int): Strategy execution ID
- `status` (str): New status (OPEN, CLOSED)
- `close_reason` (str, optional): Close reason

**Returns:** `bool` - True if successful

---

## IB Connection

### `IBConnectionManager`

Manages IB Gateway connection with auto-reconnect and health monitoring.

**Module:** `v5.utils.ib_connection`

```python
from v5.utils.ib_connection import IBConnectionManager

ib_conn = IBConnectionManager()
await ib_conn.connect()
```

#### Constructor

```python
IBConnectionManager(
    host: str = IB_HOST,
    port: int = IB_PORT,
    client_id: Optional[int] = None,
    max_retries: int = IB_MAX_RETRIES,
    retry_delay: float = IB_RETRY_DELAY_INITIAL,
)
```

**Parameters:**
- `host` (str): IB Gateway host (default: from constants)
- `port` (int): IB Gateway port (default: 4002)
- `client_id` (int, optional): Client ID (random if None)
- `max_retries` (int): Maximum connection retry attempts
- `retry_delay` (float): Initial retry delay in seconds

#### Attributes

- `ib` (IB): IB connection instance
- `_lock` (asyncio.Lock): Connection state lock
- `_is_connected` (bool): Connection state flag

#### Methods

##### `connect()`
Connect to IB Gateway with exponential backoff retry and circuit breaker.

```python
success = await ib_conn.connect()
```

**Returns:** `bool` - True if connection successful

##### `disconnect()`
Disconnect from IB Gateway and cleanup resources.

```python
await ib_conn.disconnect()
```

**Returns:** None

##### `health_check()`
Check if connection is healthy.

```python
is_healthy = await ib_conn.health_check()
```

**Returns:** `bool` - True if connection healthy

---

## Utilities

### Circuit Breaker

### `CircuitBreaker`

Prevents cascading failures by temporarily disabling failing operations.

**Module:** `v5.utils.circuit_breaker`

```python
from v5.utils.circuit_breaker import CircuitBreaker

breaker = CircuitBreaker(
    name="ib_api",
    failure_threshold=5,
    timeout=60.0
)

async with breaker:
    result = await risky_operation()
```

#### States

- **CLOSED**: Normal operation (requests pass through)
- **OPEN**: Circuit tripped (rejecting requests)
- **HALF_OPEN**: Testing if service recovered

#### Methods

##### `get_stats()`
Get circuit breaker statistics.

```python
stats = breaker.get_stats()
```

**Returns:** `dict` - Statistics including state, failure count, last failure time

---

### Trading Calendar

### Functions

Market calendar validation for NYSE trading days.

**Module:** `v5.utils.trading_calendar`

```python
from v5.utils.trading_calendar import (
    is_trading_day,
    is_market_open,
    get_next_trading_day
)

# Check if today is a trading day
if is_trading_day():
    if is_market_open():
        # Safe to trade
        pass
```

#### Functions

##### `is_trading_day(check_date=None)`
Check if a given date is a valid NYSE trading day.

```python
is_trading = is_trading_day(date(2024, 1, 15))
```

**Parameters:**
- `check_date` (date, optional): Date to check (default: today)

**Returns:** `bool` - True if trading day

##### `is_market_open(check_time=None, allow_pre_market=False, allow_after_hours=False)`
Check if market is currently open.

```python
is_open = is_market_open()
```

**Parameters:**
- `check_time` (datetime, optional): Time to check (default: now)
- `allow_pre_market` (bool): Allow pre-market (4:00 AM - 9:30 AM ET)
- `allow_after_hours` (bool): Allow after-hours (4:00 PM - 8:00 PM ET)

**Returns:** `bool` - True if market is open

##### `get_next_trading_day(check_date=None)`
Get the next trading day after a given date.

```python
next_day = get_next_trading_day()
```

**Parameters:**
- `check_date` (date, optional): Starting date (default: today)

**Returns:** `date` - Next trading day

---

### Retry Logic

### `async_retry`

Decorator for async functions with exponential backoff retry.

**Module:** `v5.utils.retry`

```python
from v5.utils.retry import async_retry

@async_retry(max_retries=3, base_delay=1.0)
async def fetch_data():
    return await ib.reqTickersAsync(...)

result = await fetch_data()
```

#### Parameters

- `max_retries` (int): Maximum retry attempts (default: 3)
- `base_delay` (float): Initial delay in seconds (default: 1.0)
- `max_delay` (float): Maximum delay between retries (default: 60.0)
- `exponential_base` (float): Base for exponential backoff (default: 2.0)
- `jitter` (bool): Add random jitter to prevent thundering herd (default: True)
- `exception_types` (tuple): Exception types to catch and retry

#### Example

```python
@async_retry(max_retries=5, base_delay=2.0, exception_types=(ConnectionError,))
async def connect_to_ib():
    return await ib.connectAsync(...)
```

---

### Query Cache

### `QueryCache`

LRU cache for Delta Lake query results.

**Module:** `v5.utils.query_cache`

```python
from v5.utils.query_cache import QueryCache, cached_query

cache = QueryCache(max_size=100, ttl_seconds=300)

# Option 1: Direct usage
result = cache.get("open_positions", fetch_function)

# Option 2: Decorator
@cached_query(cache, ttl=600)
def get_positions():
    return repo.get_open_positions()
```

#### Methods

##### `get(key, fetch_function=None, ttl_override=None)`
Get value from cache, or fetch and cache if not present.

```python
result = cache.get("key", lambda: expensive_query())
```

**Parameters:**
- `key` (str): Cache key
- `fetch_function` (callable, optional): Function to call if cache miss
- `ttl_override` (int, optional): Override default TTL

**Returns:** Cached value or result of fetch_function

##### `get_stats()`
Get cache statistics.

```python
stats = cache.get_stats()
# Returns: {
#     "hits": 150,
#     "misses": 10,
#     "hit_rate": 0.9375,
#     "current_size": 95
# }
```

**Returns:** `dict` - Cache statistics

---

### Delta Optimizer

### Functions

Optimize Delta Lake tables for better query performance.

**Module:** `v5.utils.delta_optimizer`

```python
from v5.utils.delta_optimizer import optimize_table

optimize_table(
    table_path="lake/strategy_executions",
    z_order_columns=["symbol", "status", "execution_date"],
    vacuum=True,
    retention_hours=168
)
```

#### Functions

##### `optimize_table(table_path, z_order_columns=None, vacuum=True, ...)`
Optimize a Delta Lake table.

```python
stats = optimize_table(
    table_path="lake/strategy_executions",
    z_order_columns=["symbol", "status"]
)
```

**Parameters:**
- `table_path` (str): Path to Delta Lake table
- `z_order_columns` (list, optional): Columns to z-order
- `vacuum` (bool): Remove old files (default: True)
- `retention_hours` (int, optional): Hours to retain (default: 168)
- `compact` (bool): Compact small files (default: True)
- `target_file_size` (int, optional): Target file size in bytes

**Returns:** `dict` - Optimization statistics

---

## Data Models

### `Decision`

Caretaker decision for a position.

**Module:** `v5.caretaker.models`

```python
from v5.caretaker.models import Decision, DecisionAction, Urgency

decision = Decision(
    action=DecisionAction.CLOSE,
    reason="Take profit at 80%",
    rule="take_profit_80pct",
    urgency=Urgency.NORMAL
)
```

**Fields:**
- `action` (DecisionAction): CLOSE, ROLL, or HOLD
- `reason` (str): Human-readable reason
- `rule` (str): Rule name that triggered
- `urgency` (Urgency): IMMEDIATE, HIGH, or NORMAL
- `triggered_at` (datetime): Timestamp when decision was made
- `metadata` (dict): Additional context

### `PositionSnapshot`

Position state at a point in time.

**Module:** `v5.caretaker.models`

```python
from v5.caretaker.models import PositionSnapshot, LegData

snapshot = PositionSnapshot(
    strategy_execution_id=123,
    symbol="SPY",
    strategy_type="IRON_CONDOR",
    entry_date="2024-01-15",
    total_premium_entry=2.50,
    dte_current=8,
    current_premium_net=1.80,
    upl=70.0,
    upl_percent=28.0,
    net_delta=0.15,
    net_gamma=0.05,
    net_theta=5.0,
    net_vega=-0.50,
    iv_avg=0.18,
    iv_entry=0.20,
    legs=[...]
)
```

**Fields:**
- `strategy_execution_id` (int): Parent strategy ID
- `symbol` (str): Underlying symbol (SPY, QQQ, IWM)
- `strategy_type` (str): Strategy type
- `entry_date` (str): Strategy entry date (YYYY-MM-DD)
- `dte_current` (int): Current days to expiration
- `upl` (float): Unrealized P&L ($)
- `upl_percent` (float): UPL as percentage of entry premium
- `net_delta` (float): Net delta across all legs
- `net_gamma` (float): Net gamma
- `net_theta` (float): Net theta ($/day)
- `net_vega` (float): Net vega
- `iv_avg` (float): Average implied volatility
- `iv_entry` (float): Entry IV (for IV crush detection)
- `legs` (list): List of LegData objects

### `ExecutionResult`

Result of order execution.

**Module:** `v5.caretaker.models`

```python
result = ExecutionResult(
    success=True,
    action_taken="CLOSED_MARKET",
    order_ids=["12345", "12346"]
)
```

**Fields:**
- `success` (bool): Whether execution was successful
- `action_taken` (str): Action performed
- `order_ids` (list): List of IB order IDs
- `new_strategy_id` (int, optional): New strategy ID (for rolls)
- `error_message` (str, optional): Error message if failed
- `execution_timestamp` (datetime): Timestamp of execution

---

## Configuration

### Caretaker Configuration

**Module:** `v5.config.caretaker_config`

```python
from v5.config.caretaker_config import CARETAKER_CONFIG

# Access configuration
take_profit_threshold = CARETAKER_CONFIG["rules"]["take_profit"]["target_percent"]
delta_limit_ic = CARETAKER_CONFIG["risk_limits"]["iron_condor_delta_limit"]
```

**Configuration Sections:**

- `rules`: Decision rule thresholds
  - `catastrophe_protection`
  - `take_profit`
  - `stop_loss`
  - `delta_risk`
  - `iv_crush`
  - `dte_roll`
  - `gamma_risk`
  - `time_exit`

- `roll`: Roll parameters
  - `preserve_strategy`
  - `target_dte`
  - `roll_credit_target`
  - `max_roll_debit`

- `risk_limits`: Portfolio-level risk limits
  - `max_positions`
  - `max_total_delta`
  - `max_total_gamma`

---

## Error Handling

### Custom Exceptions

```python
from v5.utils.trading_calendar import MarketValidationError
from v5.utils.circuit_breaker import CircuitBreakerError

# Market validation error
try:
    validate_market_open("Trade execution")
except MarketValidationError as e:
    print(f"Cannot trade: {e}")

# Circuit breaker error
try:
    async with breaker:
        await operation()
except CircuitBreakerError as e:
    print(f"Circuit breaker is OPEN: {e}")
```

---

## Examples

### Example 1: Monitor and Close Position

```python
from v5.caretaker.caretaker_bot import CaretakerBot
from v5.config.caretaker_config import CARETAKER_CONFIG

# Initialize bot
bot = CaretakerBot(CARETAKER_CONFIG, dry_run=False)

# Start monitoring (runs until market close)
await bot.start()
```

### Example 2: Check Market Status

```python
from v5.utils.trading_calendar import is_trading_day, is_market_open, get_market_status

# Check if today is a trading day
if is_trading_day():
    print("Today is a trading day")

    # Check if market is open
    if is_market_open():
        print("Market is open")
    else:
        print("Market is closed (pre/after hours)")

# Get full market status
status = get_market_status()
print(status)
```

### Example 3: Cache Expensive Queries

```python
from v5.utils.query_cache import cached_query

@cached_query(ttl=600)  # 10 minute cache
def get_open_positions():
    return repo.get_open_positions()

# First call - fetches from database
positions1 = get_open_positions()

# Second call - returns cached result (much faster)
positions2 = get_open_positions()
```

---

## Testing

### Running Tests

```bash
# Run all integration tests
pytest v5/tests/test_integration.py -v

# Run specific test class
pytest v5/tests/test_integration.py::TestCircuitBreaker -v

# Run specific test
pytest v5/tests/test_integration.py::TestCircuitBreaker::test_circuit_breaker_trip_on_threshold -v

# Run with coverage
pytest v5/tests/ --cov=v5 --cov-report=html
```

---

## Performance Optimization

### Feature Engineering (Vectorized)

```python
from v5.pipelines.phase2_feature_engineering import FeatureEngineeringPipeline

pipeline = FeatureEngineeringPipeline()

# All features calculated in vectorized manner (5-10x faster)
df = pipeline.calculate_all_features(df)
```

### Delta Lake Optimization

```bash
# Optimize all tables
python v5/utils/delta_optimizer.py --optimize

# Optimize single table
python -c "
from v5.utils.delta_optimizer import optimize_table
optimize_table('data/lake/strategy_executions', z_order_columns=['symbol', 'status'])
"
```

---

## Deployment

### Environment Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Set environment variables
cp v5/.env.example v5/.env
# Edit v5/.env with your settings

# Initialize Delta Lake tables
python v5/scripts/initialize_lake.py
```

### Crontab Setup

```bash
# Edit crontab
crontab -e

# Add caretaker (DST-aware)
0 7 * * 1-5 /home/bigballs/miniconda3/envs/ib/bin/python -u /home/bigballs/project/bot/v5/scripts/run_at_et.py 7:0 /home/bigballs/project/bot/v5/scripts/run_caretaker.py
```

---

## Support

For issues or questions:
1. Check logs: `v5/logs/caretaker.log`
2. Validate config: `python -c "from v5.config.caretaker_config import validate_config; validate_config()"`
3. Test connection: `python v5/utils/ib_connection.py`

---

**Last Updated:** 2026-01-19
**Version:** 5.0.0
