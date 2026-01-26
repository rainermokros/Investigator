# Phase 1 Plan 2: Document Proven Patterns Summary

**Battle-tested patterns from V4 extracted for V5 preservation: IB integration, data access, strategy composition, and cross-cutting concerns.**

## Accomplishments

- **IB integration patterns**: Connection lifecycle, rate limiting, error handling, async patterns documented
- **Data access patterns**: Repository pattern, retry logic, transaction management, SQLite schema cataloged
- **Strategy patterns**: Signal-based design, composition, risk management, decision logic documented
- **Cross-cutting concerns**: Logging, validation, error handling patterns cataloged
- **Anti-patterns identified**: What to avoid in V5 (tight coupling, global state, silent failures)

## IB Integration Patterns

### 1. Connection Lifecycle Management

**Pattern**: Stateful connection with auto-reconnect

**Implementation**:
- States: DISCONNECTED → CONNECTING → CONNECTED → RECONNECTING → FAILED
- Auto-reconnect with exponential backoff: delay = reconnect_delay * (2 ^ (attempt - 1))
- Max delay capped at 300 seconds (5 minutes)
- Max reconnect attempts: 3 (configurable via config.ib.max_reconnect_attempts)
- Health monitoring: Periodic position queries to detect connection issues
- Observer pattern: Event-driven callbacks for connection state changes

**Code structure**:
```python
class IBConnection:
    def __init__(self, config):
        self.state = ConnectionState.DISCONNECTED
        self.reconnect_attempts = 0
        self.reconnect_delay = 5  # seconds, exponential backoff
        self.observers = []  # callbacks for state changes

    async def connect(self):
        while self.state != CONNECTED and self.reconnect_attempts < max_attempts:
            try:
                await self._connect_impl()
                self.state = CONNECTED
                self._notify_observers("on_connect")
            except Exception as e:
                self.reconnect_attempts += 1
                delay = min(self.reconnect_delay * (2 ** (self.reconnect_attempts - 1)), 300)
                await asyncio.sleep(delay)
                await self._handle_connection_error(e)
```

**When to use**: Any persistent IB connection in V5

**V5 improvements**: Add circuit breaker (fail fast after N consecutive failures)

---

### 2. Rate Limiting

**Pattern**: Token bucket algorithm with burst capacity and auto-adjust on errors

**Implementation**:
- Rate limit: Configurable requests per second (default: 5 for IB historical data)
- Burst capacity: Allow short bursts up to burst_capacity tokens
- Token replenishment: tokens = min(capacity, old_tokens + elapsed_time * rate)
- Blocking wait when tokens exhausted
- Auto-reduce rate by 50% on IB error codes 321, 162, 200
- Minimum rate: 1 req/sec floor
- Health checks exempt from rate limiting

**Code structure**:
```python
class RateLimiter:
    def __init__(self, requests_per_second=5.0, burst_capacity=10):
        self.rate = requests_per_second
        self.burst = burst_capacity
        self.tokens = float(burst_capacity)
        self.last_refill = time.time()

    async def acquire(self, requests=1):
        async with self.lock:
            now = time.time()
            elapsed = now - self.last_refill
            self.tokens = min(self.burst, self.tokens + elapsed * self.rate)
            self.last_refill = now

            if self.tokens >= requests:
                self.tokens -= requests
                return

            wait_time = (requests - self.tokens) / self.rate
            await asyncio.sleep(wait_time)
            self.tokens = 0
```

**When to use**: All IB API requests in V5

**V5 improvements**: Distributed rate limiting if multiple workers (Redis-backed token bucket)

---

### 3. Error Handling with Retry

**Pattern**: Retry with exponential backoff for transient errors

**Implementation**:
- Retryable errors: Timeout, ConnectionResetError, "database is locked"
- Fatal errors: Auth failure, invalid order, insufficient funds
- Max retries:
  - IB operations: 3 retries
  - Database operations: 5-10 retries (SQLite locks)
  - Rate limit errors: auto-reduce rate (implicit retry)
- Backoff strategy: Exponential (1s, 2s, 4s, 8s...)
- Max backoff: 300 seconds for reconnection

**Code structure**:
```python
async def retry_ib_operation(operation, max_retries=3):
    for attempt in range(max_retries):
        try:
            return await operation()
        except (TimeoutError, ConnectionResetError) as e:
            if attempt == max_retries - 1:
                raise
            wait_time = 2 ** attempt
            logger.warning({"attempt": attempt, "wait": wait_time}, "Retryable error")
            await asyncio.sleep(wait_time)
```

**When to use**: All IB operations and database writes in V5

**V5 improvements**: Add circuit breaker, dead letter queue for persistent failures

---

### 4. Async Patterns

**Pattern**: Event-driven architecture with callbacks and observers

**Implementation**:
- ib_async library provides async API
- Use `await` for blocking operations (connect, placeOrder, qualifyContractsAsync)
- Use callbacks for streaming data (tick updates, order status, execution details)
- Observer pattern for state change notifications
- Order status tracked via IB callbacks (orderStatusEvent, execDetailsEvent)
- Connection events: disconnectedEvent, errorEvent

**Code structure**:
```python
# Async blocking operations
await ib_connection.connect()
order = await ib_connection.place_order(contract, order)

# Event-driven streaming (IB callbacks)
@ib_connection.ib.orderStatusEvent
def on_order_status(trade, order, status, filled_quantity, ...):
    # Handle order status updates
    order_manager.update_order_status(order.orderId, status, filled_quantity)

# Observer pattern
ib_connection.register_observer("on_connect", my_callback)
```

**When to use**: All async I/O in V5

**V5 improvements**: Fully async pipeline (no blocking operations except IB API calls)

---

### 5. Connection Pooling

**Pattern**: Multiple IB connections for parallel data fetching

**Implementation**:
- Pool of 4 connections with sequential client_ids (1, 2, 3, 4)
- Acquire/release pattern for connection reuse
- Semaphore enforces max concurrent operations
- Parallel execution across pool (4x throughput vs single connection)
- Reduces collection time from minutes to seconds

**Code structure**:
```python
class ConnectionPool:
    def __init__(self, config, pool_size=4):
        self.connections = [IBConnection(config, client_id=config.client_id + i)
                           for i in range(pool_size)]
        self.available = asyncio.Queue()
        self.semaphore = asyncio.Semaphore(pool_size)

    async def execute_parallel(self, tasks):
        async def run_task(task):
            async with self.semaphore:
                conn = await self.acquire()
                try:
                    return await task(conn)
                finally:
                    await self.release(conn)

        return await asyncio.gather(*[run_task(t) for t in tasks])
```

**When to use**: Data collection, batch operations in V5

**V5 improvements**: Dynamic pool sizing based on workload

---

## Data Access Patterns

### 1. Repository Pattern

**Pattern**: Abstract data access behind clean interface

**Implementation**:
- Repository classes for each domain (StrategyRepository, MarketDataRepository)
- Methods for CRUD operations (save, find, update, delete)
- Database-specific logic hidden from business logic
- Retry logic at repository boundary
- Row factory for column access by name

**Code structure**:
```python
class StrategyRepository:
    def __init__(self, db_path):
        self.db_path = db_path

    def save_signal(self, signal: TradeSignal):
        def operation():
            with sqlite3.connect(self.db_path, timeout=30.0) as conn:
                conn.row_factory = sqlite3.Row
                conn.execute(
                    "INSERT INTO signals (...) VALUES (...)",
                    (signal.strategy, signal.symbol, ...)
                )
        execute_with_retry(operation)  # retry on "database is locked"
```

**When to use**: All data access in V5 (migrate to Delta Lake)

**V5 improvements**: Use Delta Lake API instead of SQL, Parquet files for storage

---

### 2. Transaction Management

**Pattern**: Explicit BEGIN/COMMIT/ROLLBACK for atomicity

**Implementation**:
- Wrap multi-step operations in transactions
- COMMIT only if all steps succeed
- ROLLBACK on any error
- Connection timeout: 30 seconds (extended from default 5)
- Commit with retry logic for concurrent writes

**Code structure**:
```python
def execute_trade_atomically(ib_conn, trade_signals):
    """Place all-or-nothing orders - rollback on failure."""
    placed_orders = []
    try:
        with ib_conn.transaction():
            for signal in trade_signals:
                order = place_order(signal)
                placed_orders.append(order)
        commit_with_retry(conn)
        return placed_orders
    except Exception as e:
        logger.error({"error": str(e)}, "Trade failed, rolled back")
        raise
```

**When to use**: Multi-leg orders, batch operations in V5

**V5 improvements**: Leverage Delta Lake ACID transactions for data operations

---

### 3. Retry Logic for Concurrency

**Pattern**: Exponential backoff for SQLite "database is locked"

**Implementation**:
- SQLite locks database on writes
- Multiple cron jobs can conflict
- Retry with increasing backoff (1s, 2s, 4s, 8s...)
- Max 3-10 retries before giving up
- Connection timeout: 30 seconds
- Commit with retry

**Code structure**:
```python
def execute_with_retry(conn, query, params=(), max_retries=3):
    for attempt in range(max_retries):
        try:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return cursor
        except sqlite3.OperationalError as e:
            if "database is locked" not in str(e):
                raise
            if attempt == max_retries - 1:
                raise
            time.sleep(1.0 * (attempt + 1))  # Exponential backoff
```

**When to use**: All database writes in V5

**V5 improvements**: Delta Lake handles concurrency better, but keep retry for fault tolerance

---

### 4. Job Coordination Pattern

**Pattern**: Job status table prevents race conditions between ETL scripts

**Implementation**:
- job_status table: job_name, completion_date, completed_at, record_count, status
- mark_job_complete(): INSERT OR REPLACE on completion
- is_job_complete(): Check with freshness (max_age_minutes=30)
- Prevents duplicate data collection from concurrent scripts

**Code structure**:
```python
def mark_job_complete(job_name, completion_date, record_count=0):
    conn.execute("""
        INSERT OR REPLACE INTO job_status (job_name, completion_date, completed_at, record_count, status)
        VALUES (?, ?, ?, ?, 'success')
    """, (job_name, completion_date, datetime.now().isoformat(), record_count))

def is_job_complete(job_name, completion_date, max_age_minutes=30):
    # Check if job completed recently (not stale)
    age_minutes = (datetime.now() - completed_at).total_seconds() / 60
    return age_minutes <= max_age_minutes
```

**When to use**: ETL jobs, data collection scripts in V5

**V5 improvements**: Use Delta Lake's ACID transactions for job coordination

---

### 5. SQLite Schema (V4)

**Tables**:
- `option_snapshots` - Daily option chain data (strike, expiry, Greeks, IV)
- `strategy_executions` - Strategy metadata (symbol, oca_group, status)
- `option_legs` - Individual legs (strike, expiration, entry_price, delta, status)
- `job_status` - ETL job coordination (job_name, completion_date, status)
- `model_targets`, `trades_indicators`, `woe_bins`, `production_models`, `daily_predictions` - ML pipeline tables

**Indexes**:
- option_snapshots: (symbol, date, expiry)
- strategy_logs: (strategy, date)
- positions: (symbol, status)

**Migration to V5**: Replace with Delta Lake tables in Parquet format with partitioning by date

---

## Strategy Patterns

### 1. Signal-Based Strategy Pattern

**Pattern**: Strategies analyze data and return signals, don't execute trades directly

**Purpose**: Separation of concerns - strategies are testable, reusable, composable

**Implementation**:
- AbstractStrategy base class with `analyze()` method
- Signal dataclass (signal_type, symbol, confidence, reason, trade_signal)
- TradeSignal dataclass (action, strike, expiration, dte, premium, quantity)
- Strategy executor handles IB interaction
- Strategies know nothing about IB API

**Code structure**:
```python
class AbstractStrategy(ABC):
    @abstractmethod
    def analyze(self, market_data: Dict[str, Any], positions: List[Dict] = None) -> List[Signal]:
        """Generate trading signal from data."""
        pass

class IronCondorStrategy(AbstractStrategy):
    def analyze(self, market_data, positions):
        # Complex analysis logic here
        return Signal(
            signal_type=SignalType.ENTRY,
            symbol=market_data['symbol'],
            confidence=0.8,
            reason="IV rank high, sideways expected",
            trade_signal=TradeSignal(action=TradeAction.IRON_CONDOR, ...)
        )

# Usage
signals = strategy.analyze(market_data, positions)
executor.execute(signals)  # executor handles IB
```

**When to use**: All V5 strategies - preserve this pattern

**V5 improvements**: Add async support, integrate with Delta Lake for historical analysis

---

### 2. Strategy Factory Pattern

**Pattern**: Registration-based strategy instantiation

**Implementation**:
- StrategyFactory with register(name, strategy_class) method
- Builtin strategies auto-registered on import
- create(name, **kwargs) for instantiation
- Alias support (e.g., 'wheel' maps to WheelStrategy)
- Strategy parameter validation via StrategyParameters class

**Code structure**:
```python
class StrategyFactory:
    def __init__(self, config):
        self._strategies = {}
        self._register_builtin_strategies()

    def register(self, name, strategy_class):
        if not issubclass(strategy_class, AbstractStrategy):
            raise StrategyError("Must inherit from AbstractStrategy")
        self._strategies[name] = strategy_class

    def create(self, strategy_name, **kwargs):
        strategy_class = self._strategies[strategy_name]
        return strategy_class(config, **kwargs)

# Usage
factory = StrategyFactory(config)
strategy = factory.create('wheel_strategy', target_delta=-0.30)
```

**When to use**: Strategy creation in V5

**V5 improvements**: Make strategy composition data-driven (config-based)

---

### 3. Strategy Composition

**Pattern**: Build complex strategies from simple, reusable components

**Implementation**:
- Strategy builder combines multiple strategies
- Router pattern for strategy selection based on ML predictions
- Strategies can be chained (output of one → input of another)
- Signal-based design enables composition

**Code structure**:
```python
class StrategyRouter:
    def route(self, probability, market_conditions):
        """Select best strategy for current conditions."""
        if 0.0 <= probability < 0.33:
            return PutSpreadStrategy()  # Bearish
        elif 0.33 <= probability < 0.66:
            return IronCondorStrategy()  # Sideways
        else:
            return CallSpreadStrategy()  # Bullish
```

**When to use**: Complex multi-leg strategies in V5

**V5 improvements**: Make strategy composition data-driven (config-based)

---

### 4. Risk Management Patterns

**Pattern**: Multi-level risk checks (strategy-level, portfolio-level, account-level)

**Implementation**:
- Position sizing: 1-2% of portfolio per trade (configurable)
- Greeks limits: Delta ±100, Theta -50 max (configurable)
- Stop loss: 50% credit lost, or -100% P&L
- Take profit: 50% profit earned, or 21 DTE reached
- Portfolio concentration: Max 3 positions per symbol, 10 total (configurable)
- Margin checks via IB's whatIfOrder API

**Code structure**:
```python
def check_risk_limits(signal: TradeSignal, portfolio: Portfolio) -> bool:
    # Strategy-level checks
    if signal.quantity > portfolio.value * 0.02:  # max 2% per trade
        return False

    # Portfolio-level checks
    if portfolio.delta + signal.delta > 100:
        return False

    # Account-level checks
    if portfolio.total_exposure + signal.exposure > account.buying_power:
        return False

    return True
```

**When to use**: All risk management in V5 - preserve with Delta Lake integration

**V5 improvements**: Real-time risk monitoring with Delta Lake time-travel queries

---

### 5. Entry/Exit Decision Patterns

**Pattern**: Multi-factor decision combining market conditions, ML signals, Greeks

**Entry decisions**:
- Market conditions: IV rank > 30, trend not extreme, liquidity sufficient
- ML signal: Probability > 60%, confidence high
- Greeks: Delta neutral, Theta positive, Vega manageable
- Portfolio: Within risk limits, no correlated positions

**Exit decisions** (roll/close):
- DTE < 21 DTE: Roll to next expiry
- P&L > 50% profit: Take profit, close position
- P&L < -100% loss: Stop loss, close position
- Greeks exceed limits: Delta ±100, Theta -50
- Assignment risk: ITM close to expiry, monitor for assignment

**Code structure**:
```python
def should_roll_position(position, current_date):
    """Decide whether to roll position to next expiry."""
    dte = (position.expiry - current_date).days
    pnl_percent = position.unrealized_pnl / position.credit * 100

    if dte < 21:
        return True, "DTE < 21, roll to next expiry"
    if pnl_percent > 50:
        return True, "50% profit reached, take gain"
    if pnl_percent < -100:
        return True, "Stop loss hit, close position"
    if abs(position.delta) > 100:
        return True, f"Delta {position.delta} exceeds limit"

    return False, "Hold position"
```

**When to use**: V5 caretaker and position manager - enhance with Delta Lake analytics

**V5 improvements**: Use ML to predict optimal roll/close timing, backtest with Delta Lake historical data

---

## Cross-Cutting Concerns

### 1. Logging Patterns

**Pattern**: Structured logging with context and multiple handlers

**Implementation**:
- Log levels: DEBUG (details), INFO (normal operation), WARNING (recoverable issues), ERROR (failures)
- Structured logging: Context dict with key-value pairs
- Log at service boundaries, not in utils
- File handlers: General log file + error-only log file
- Console handler: Optional for development
- Format: Timestamp, level, module, message
- Timestamped log files: trading_bot_YYYYMMDD.log

**Code structure**:
```python
def setup_logging(log_level='INFO', log_dir='v4/logs'):
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # File handler (all levels)
    file_handler = logging.FileHandler(log_path / f"trading_bot_{timestamp}.log")
    file_handler.setLevel(logging.DEBUG)

    # Error file handler (ERROR only)
    error_handler = logging.FileHandler(log_path / "errors.log")
    error_handler.setLevel(logging.ERROR)

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, log_level.upper()))

# Usage
logger.info({"symbol": "SPY", "action": "SELL_PUT"}, "Executing strategy")
```

**When to use**: All V5 logging - preserve this pattern

**V5 improvements**: Add centralized log aggregation (ELK, CloudWatch)

---

### 2. Validation Patterns

**Pattern**: Multi-layer validation (input, business logic, external API)

**Layers**:
1. Input validation: Type checks, range checks, required fields
2. Business logic validation: Risk limits, portfolio constraints
3. External API validation: IB requirements (order size, contract validity)

**Code structure**:
```python
def validate_signal(signal: Signal) -> Tuple[bool, List[str]]:
    """Multi-layer signal validation."""
    errors = []

    # Layer 1: Input validation
    if not signal.symbol or signal.confidence < 0 or signal.confidence > 1:
        errors.append("Invalid input")

    # Layer 2: Business logic validation
    if signal.trade_signal.quantity > MAX_POSITION_SIZE:
        errors.append("Position size exceeds limit")

    # Layer 3: IB API validation
    if not validate_ib_contract(signal.trade_signal):
        errors.append("Invalid IB contract")

    return (len(errors) == 0, errors)
```

**When to use**: All validation in V5 - preserve multi-layer approach

**V5 improvements**: Add schema validation (Pydantic), Delta Lake constraints

---

### 3. Error Handling Patterns

**Pattern**: Custom exception hierarchy with context preservation

**Implementation**:
- Base exceptions: TradingError, IBError, DataError, StrategyError
- Specific exceptions: IBConnectionError, IBTimeoutError, ValidationError, InvalidSignalError
- Error context: Preserve stack trace, parameters, timestamp
- Error recovery: Retry, fallback, fail-fast based on error type
- Structured error logging with context

**Code structure**:
```python
class TradingError(Exception):
    """Base exception for all trading errors."""
    def __init__(self, message, context=None):
        super().__init__(message)
        self.context = context or {}
        self.timestamp = datetime.now()

class IBConnectionError(TradingError):
    """IB connection failure."""
    pass

# Usage
try:
    await ib_conn.connect()
except IBConnectionError as e:
    logger.error({"context": e.context, "timestamp": e.timestamp}, "Connection failed")
```

**When to use**: All error handling in V5 - preserve exception hierarchy

**V5 improvements**: Add error categories (transient, permanent, degraded), dead letter queue

---

### 4. Configuration Management

**Pattern**: YAML config with environment override

**Implementation**:
- Default config in YAML files
- Environment-specific overrides (dev, paper, live)
- Constants in constants.py (immutable values)
- Runtime config in loader.py
- Type-safe config classes (dataclasses)

**Code structure**:
```yaml
# config/paper_trading.yaml
ib:
  host: "127.0.0.1"
  port: 7497  # paper trading port
  client_id: 1
  connect_timeout: 30

strategies:
  max_positions: 10
  risk_per_trade: 0.02  # 2% of portfolio

rate_limit:
  enabled: true
  requests_per_second: 5
  burst_capacity: 10
  auto_adjust: true
```

**When to use**: All V5 configuration - preserve YAML + env override

**V5 improvements**: Add config validation schema, secrets management (avoid .env in git)

---

### 5. Signal Validation and Filtering

**Pattern**: Validate and filter signals before execution

**Implementation**:
- validate_signal(): Type/range checks for all fields
- filter_signals(): Filter by confidence, limit count
- Sort by confidence (descending)
- Configurable thresholds (min_confidence, max_signals)

**Code structure**:
```python
class AbstractStrategy:
    def validate_signal(self, signal: Signal) -> Tuple[bool, List[str]]:
        errors = []
        if not signal.symbol:
            errors.append("Signal missing symbol")
        if signal.confidence < 0 or signal.confidence > 1:
            errors.append(f"Invalid confidence: {signal.confidence}")
        return (len(errors) == 0, errors)

    def filter_signals(self, signals: List[Signal], min_confidence=0.5, max_signals=None):
        filtered = [s for s in signals if s.confidence >= min_confidence]
        filtered.sort(key=lambda x: x.confidence, reverse=True)
        if max_signals and len(filtered) > max_signals:
            filtered = filtered[:max_signals]
        return filtered
```

**When to use**: Signal validation in V5 strategies

**V5 improvements**: Add schema validation (Pydantic)

---

## Anti-Patterns to Avoid in V5

### 1. Tight Coupling

**Anti-pattern**: Direct IB API calls in strategy code

**Problem**: Strategies become untestable, hard to reuse

**Solution**: Signal-based pattern (strategies return signals, executor trades)

---

### 2. Global State

**Anti-pattern**: Global variables for connection, config, logger

**Problem**: Hard to test, race conditions, unpredictable behavior

**Solution**: Dependency injection, pass instances as parameters

---

### 3. God Classes

**Anti-pattern**: 2000-line classes with too many responsibilities

**Problem**: Hard to understand, maintain, test

**Solution**: Single responsibility principle, break into smaller classes

---

### 4. Silent Failures

**Anti-pattern**: Catch exceptions, log, continue without fixing

**Problem**: Errors accumulate, system degrades, hard to debug

**Solution**: Fail fast, propagate errors, fix root cause

---

### 5. Code Duplication

**Anti-pattern**: Copy-paste code between v4 and v5

**Problem**: Maintenance burden, inconsistencies, bugs

**Solution**: Shared modules, common package

---

### 6. Synchronous Operations in Async Context

**Anti-pattern**: Blocking calls in async functions

**Problem**: Defeats purpose of async, poor performance

**Solution**: Use async/await consistently, avoid blocking I/O

---

## V5 Design Guidelines

### Preserve from V4

1. **Signal-based strategies** - Keep separation of analysis and execution
2. **Repository pattern** - Abstract data access (migrate to Delta Lake)
3. **Retry logic** - Essential for fault tolerance (enhance with exponential backoff)
4. **Rate limiting** - Protect IB API (implement distributed limiting)
5. **Structured logging** - Essential for observability (add aggregation)
6. **Multi-layer validation** - Catch errors early (add schema validation)
7. **Connection pooling** - Parallel data fetching (dynamic pool sizing)
8. **Job coordination** - Prevent race conditions (use Delta Lake ACID)
9. **Factory pattern** - Strategy instantiation (data-driven composition)
10. **Error hierarchy** - Custom exceptions with context (add categories)

### Improve for V5

1. **SQLite → Delta Lake** - Lakehouse benefits (time-travel, schema evolution, scalability)
2. **Sync → Async** - Leverage ib_async fully, no blocking operations
3. **Monolithic → Composable** - Function-based collectors, not scripts
4. **Basic retry → Advanced error recovery** - Circuit breakers, dead letter queues
5. **Single-host → Distributed** - Support multiple workers, shared state in Delta Lake
6. **Ad-hoc monitoring → Structured observability** - Metrics, traces, alerts
7. **Static config → Dynamic config** - Runtime configuration changes
8. **Manual testing → Integration testing** - End-to-end tests, backtesting framework

### Add for V5

1. **Delta Lake integration** - Parquet files, ACID transactions, time-travel queries
2. **Custom collectors framework** - Function-based, composable, fault-tolerant
3. **Advanced fault tolerance** - Exponential backoff, circuit breakers, DLQ
4. **ML pipeline with Delta Lake** - Feature engineering, training, inference on lakehouse
5. **Real-time monitoring** - KPI dashboard, health checks, anomaly detection
6. **Integration testing** - End-to-end tests, backtesting framework
7. **Schema validation** - Pydantic models for all data structures
8. **Secrets management** - Environment-specific secrets (no .env in git)
9. **Distributed rate limiting** - Redis-backed token bucket for multi-worker setups
10. **Event sourcing** - Audit trail for all trading decisions

## Decisions Made

None yet (documentation phase).

## Issues Encountered

None (read-only analysis).

## Next Phase Readiness

**For 01-03 (Extract Strategy Logic and ML Models):**
- Patterns documented (strategy composition, risk management, decision logic)
- Ready to extract specific algorithms and ML model details
- Clear understanding of what to preserve in V5

**For Phase 2 (V5 Architecture Design):**
- Proven patterns cataloged with V5 recommendations
- Anti-patterns identified (what to avoid)
- Ready to design V5 architecture informed by V4 experience
