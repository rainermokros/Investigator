# Task 3: V4 Execution Layer and IB Integration

## Execution Layer Architecture

The V4 execution layer manages all interactions with Interactive Brokers (IB), providing:
- Connection lifecycle management with auto-reconnect
- Atomic multi-leg order execution (OCA groups and ComboLegs)
- Position monitoring with auto-close on TP/SL conditions
- Order placement, modification, and cancellation
- Rate limiting and error recovery

## Key Components

### 1. IB Connection Management
**File:** `v4/execution/ib_connection.py`

**Responsibilities:**
- Connection lifecycle (connect, disconnect, reconnect)
- Health monitoring and error handling
- Rate limiting and throttling
- Event handler setup (disconnect, error, order status, execution details)

**Connection States:**
```python
ConnectionState.DISCONNECTED  # No connection
ConnectionState.CONNECTING    # Connection in progress
ConnectionState.CONNECTED     # Connected and healthy
ConnectionState.RECONNECTING  # Auto-reconnecting
ConnectionState.FAILED        # Connection failed
```

**Key Features:**
- Auto-reconnect with exponential backoff (5s → 300s max)
- Health monitoring via periodic position queries
- Rate limiting (configurable requests/second)
- Event-driven callbacks for order status and fills

**Connection Constants:**
- DEFAULT_HOST: "127.0.0.1"
- PAPER_PORT: 4002 (paper trading)
- LIVE_PORT: 7497 (live trading)
- CONNECT_TIMEOUT: 30 seconds
- RECONNECT_DELAY: 5 seconds (initial)
- MAX_RECONNECT_ATTEMPTS: 3

**Event Handlers:**
- `disconnectedEvent` - Triggers auto-reconnect
- `errorEvent` - Handles connection and rate limit errors
- `orderStatusEvent` - Tracks order status changes (CRITICAL for fills)
- `execDetailsEvent` - Provides detailed fill information

**Rate Limiting:**
- Configurable: requests per second + burst capacity
- Auto-adjust on rate limit errors (codes 321, 162, 200)
- Reduces rate by 50% when limit hit (minimum 1 req/s)
- Health checks exempt from rate limiting

**Margin Querying:**
```python
await ib_conn.get_margin_requirement(symbol, legs)
```
- Uses IB's whatIfOrder API with ComboLegs (single call for all legs)
- Queries actual margin impact from IB (not estimated)
- Fallback calculation: wing_width × 100 (if IB unavailable)

### 2. Connection Pool
**File:** `v4/execution/connection_pool.py`

**Purpose:** Multiple IB connections for parallel data fetching

**Features:**
- Multiple connections with sequential client_ids
- Acquire/release pattern for connection reuse
- Semaphore enforces max concurrent operations
- Parallel task execution across pool

**Pool Size:** Default 4 connections (configurable)

**Usage:**
```python
pool = ConnectionPool(config, pool_size=4)
await pool.connect_all()
results = await pool.execute_parallel(tasks)
await pool.close_all()
```

**Benefits:**
- Reduces collection time from minutes to seconds
- Single connection: ~1 request/second bottleneck
- Pool of 4: ~4 requests/second (4x throughput)

### 3. Strategy Executor
**File:** `v4/execution/strategy_executor.py`

**Purpose:** Converts strategy signals to executable trades

**Workflow:**
1. Convert Signal with TradeSignal → List[TradeParams]
2. Validate all legs (margin, positions, option chain)
3. Get real margin from IB's whatIfOrder API
4. Execute via TransactionalExecutor
5. Log to database with OCA group and order IDs

**Output: ExecutionResult**
```python
ExecutionResult(
    success: bool,
    strategy_execution_id: int,
    oca_group: str,
    order_ids: List[str],
    error: Optional[str]
)
```

**Key Integration:**
- Uses OrderValidator for pre-execution checks
- Calls IBConnection.get_margin_for_combo_legs() for real margin
- Delegates to TransactionalExecutor for order placement
- Logs via StrategyLogger to database

**Dry Run Mode:**
- Skip actual execution but validate everything
- Logs strategy to database without OCA group
- Useful for testing without trading

### 4. Transactional Executor
**File:** `v4/execution/transactional_executor.py`

**Purpose:** Atomic multi-leg order execution

**Execution Methods:**

**a) OCA Groups (Original):**
```python
await executor.execute_multi_leg_trade(legs, timeout=30)
```
- Places all legs simultaneously with same OCA group
- When one leg fills, IB auto-cancels all other legs
- Monitors fills for timeout period
- Verifies atomicity (0 or 1 leg filled)

**b) ComboLegs (Preferred):**
```python
await executor.execute_combo_legs(legs, stop_loss, take_profit, trailing_percent)
```
- Single multi-leg order (atomic by nature)
- All legs fill together or none
- More compact than OCA
- Supports bracket orders (built-in SL/TP)
- Supports trailing stop (dynamic SL)

**c) Bracket Orders:**
```python
await executor.execute_with_bracket(
    legs,
    stop_loss_percent=2.0,    # 2x premium max loss
    take_profit_percent=0.80  # 80% profit target
)
```
- SL: 2x net premium (max loss = 2x credit received)
- TP: 80% of net premium (close at 80% profit)

**d) Trailing Stop:**
```python
await executor.execute_with_trailing_stop(
    legs,
    trailing_percent=0.5  # 0.5% trailing stop
)
```
- Moves favorably as price moves in your direction
- Locks in profits while limiting downside

**Atomicity Guarantees:**
- OCA: Verified by checking filled/cancelled counts
- ComboLegs: Atomic by design (single order)

**Output: TransactionResult**
```python
TransactionResult(
    success: bool,
    oca_group: str,
    order_results: List[OrderInfo],
    filled_legs: int,
    cancelled_legs: int,
    atomic: bool,
    message: str,
    errors: List[str]
)
```

### 5. Position Monitor
**File:** `v4/execution/position_monitor.py`

**Purpose:** Monitor open positions and auto-close on TP/SL conditions

**Exit Conditions:**
- **TP (Take Profit):** current_premium ≤ entry_premium × 0.20 (80% profit)
- **SL (Stop Loss):** current_premium ≥ entry_premium × 2.0 (2x loss)
- **DTE (Time Exit):** DTE ≤ 21 days

**Note:** Delta is tracked but does NOT trigger auto-close (informational only)

**Monitoring Workflow:**
1. Query database for all open positions (status='OPEN')
2. Get current premium from IB (mock: 5% decay/day)
3. Check exit conditions
4. If condition met: close position, log to database
5. Update current_premium in database for dashboard

**Database Retry Logic:**
```python
@retry_db_lock(max_retries=5, initial_delay=0.5, backoff_factor=2.0)
```
- Handles "database is locked" errors
- Exponential backoff: 0.5s → 1s → 2s → 4s → 8s
- Critical for concurrent access (position_monitor + dashboard)

**Runs:** Monday-Friday during market hours (9:30 AM - 4:00 PM ET)

### 6. Order Manager
**File:** `v4/execution/order_manager.py`

**Purpose:** Order placement, modification, cancellation, and status tracking

**Order Types:**
```python
OrderType.MARKET      # Immediate execution
OrderType.LIMIT      # Price limit
OrderType.STOP        # Stop loss
OrderType.STOP_LIMIT  # Stop + limit
```

**Order Status:**
```python
OrderStatus.PENDING         # Not yet submitted
OrderStatus.SUBMITTED       # Submitted to IB
OrderStatus.FILLED          # Fully filled
OrderStatus.PARTIAL         # Partially filled
OrderStatus.CANCELLED       # Cancelled
OrderStatus.REJECTED       # Rejected by IB
```

**Key Methods:**
- `place_market_order(contract, action, quantity)` - Place market order
- `place_limit_order(contract, action, quantity, limit_price)` - Place limit order
- `place_stop_order(contract, action, quantity, stop_price)` - Place stop order
- `cancel_order(order_id)` - Cancel active order
- `modify_order(order_id, new_quantity, new_limit_price, new_stop_price)` - Modify order
- `await_fill(order_id, timeout, check_interval)` - Wait for fill
- `place_order_with_retry(...)` - Place with automatic retry on transient failures

**Retry Pattern:**
- AsyncRetryExecutor for automatic retries
- Configurable: max_retries (default: 3)
- Exponential backoff: base_delay × 2^(attempt-1)
- Retryable exceptions: ConnectionError, TimeoutError

**Order Tracking:**
- `active_orders` - Orders still pending
- `completed_orders` - Orders filled/cancelled (moved from active)
- `update_order_status()` - Called by IB callback on status change

**OrderInfo Container:**
```python
OrderInfo(
    order_id: int,              # IB order ID
    client_id: int,             # Client ID
    perm_id: int,               # Permanent order ID
    action: str,                # BUY or SELL
    order_type: str,            # MARKET, LIMIT, STOP
    total_quantity: int,         # Total quantity
    filled_quantity: int,        # Quantity filled
    avg_fill_price: float,      # Average fill price
    status: OrderStatus,         # Order status
    submit_time: datetime,       # When submitted
    fill_time: datetime,         # When filled
    contract: Contract,          # IB contract object
    limit_price: float,          # Limit price (if LIMIT)
    stop_price: float           # Stop price (if STOP)
)
```

## IB Integration Patterns

### Async vs Sync Patterns

**ib_async Library (Primary):**
- Async-first design but supports sync operations
- Most operations: `await ib.someOperation()`
- Place order: `trade = await ib.placeOrder(contract, order)` (sync, fast)
- Qualify contracts: `await ib.qualifyContractsAsync([contract])` (async)
- Query positions: `ib.positions()` (sync, returns list)

**Pattern:**
- Use async for multiple operations in parallel
- Use sync for single fast operations (like placeOrder)

### Request/Response Handling

**Place Order Flow:**
1. Create order object (LimitOrder, MarketOrder, StopOrder)
2. Call `await ib.placeOrder(contract, order)` → Trade object
3. Trade has attributes: trade.order, trade.contract, trade.orderStatus, etc.
4. Extract order_id from trade.order.orderId
5. Order status updates come via `orderStatusEvent` callback

**Monitor Fills:**
- Event-driven: `orderStatusEvent` callback fires on status change
- Polling: Check `order_mgr.get_order_status(order_id)` (sync)
- Async wrapper: `await order_mgr.await_fill(order_id, timeout=30)`

**Error Handling:**
- `errorEvent` callback fires on IB errors
- Connection errors (reqId=-1): Reconnect required
- Rate limit errors (codes 321, 162, 200): Auto-reduce rate
- Order errors (reqId>0): Log, don't reconnect

### Error Handling and Recovery

**Retry Logic:**

**Database Operations:**
```python
@retry_db_lock(max_retries=5, initial_delay=0.5, backoff_factor=2.0)
def _get_open_positions():
    # Query database
    # Handle "database is locked" errors
```

**IB Operations:**
```python
AsyncRetryExecutor(
    max_retries=3,
    base_delay=1.0,
    max_delay=10.0
)
await order_mgr.place_order_with_retry(...)
```

**Reconnection:**
```python
async def reconnect():
    # Exponential backoff
    delay = reconnect_delay * (2 ** (reconnect_attempts - 1))
    delay = min(delay, 300)  # Cap at 5 minutes
    await asyncio.sleep(delay)
    await self.connect()
```

**Circuit Breaker Pattern (Implicit):**
- Max reconnect attempts: 3 (configurable)
- After 3 failed attempts: state = ConnectionState.FAILED
- Stop trying to reconnect

### Health Monitoring

**Periodic Health Checks:**
```python
async def _monitor_connection():
    while is_connected:
        await asyncio.sleep(update_timeout)
        is_healthy = await _check_health()
        if not is_healthy:
            await reconnect()
```

**Health Check Method:**
```python
async def _check_health() -> bool:
    try:
        positions = self.ib.positions()  # Fails if connection dead
        self._last_health_check = datetime.now()
        return True
    except Exception:
        return False
```

**Public Check:**
```python
is_healthy = await ib_conn.check_connection()
```

## Proven Patterns to Preserve

### 1. Signal-Based Strategy Pattern
**Pattern:** Strategies analyze and return signals, don't execute directly

**Benefits:**
- Clean separation of concerns
- Strategies testable without IB connection
- Execution logic centralized

**Implementation:**
- AbstractStrategy.analyze() → List[Signal]
- Signal contains TradeSignal with legs metadata
- Executor converts Signal → TradeParams → IB orders

### 2. Repository Pattern for Data Access
**Pattern:** Data access abstracted behind clean interface

**Benefits:**
- Database operations centralized
- Easy to mock for testing
- Connection pooling and retry logic built-in

**Implementation:**
- StrategyLogger for strategy execution logging
- Direct SQLite access with retry decorator
- Async wrapper for concurrent access

### 3. Observer Pattern for IB Events
**Pattern:** IB callbacks drive state updates

**Benefits:**
- Real-time order status updates
- Automatic fill notifications
- Event-driven architecture

**Implementation:**
- `@ib.orderStatusEvent` → update_order_status()
- `@ib.disconnectedEvent` → trigger reconnect
- `@ib.errorEvent` → handle errors

### 4. Retry Logic at Boundaries
**Pattern:** Comprehensive error recovery at integration points

**Benefits:**
- Resilient to transient failures
- Automatic recovery from network issues
- Database lock handling

**Implementation:**
- Database: @retry_db_lock decorator
- IB orders: AsyncRetryExecutor
- Connection: Auto-reconnect with backoff

### 5. Rate Limiting for IB API Protection
**Pattern:** Built-in rate limiting protects from pacing violations

**Benefits:**
- Prevents IB pacing violations
- Auto-adjusts when limit detected
- Health checks exempt for fast detection

**Implementation:**
- RateLimiter class (requests/second + burst capacity)
- Applied before each IB request
- Auto-reduces rate on error codes 321, 162, 200

## Technical Debt to Address in V5

### 1. SQLite → Delta Lake Migration
**Current:** SQLite with 30s timeout, locking issues
**Target:** Delta Lake with Parquet files
**Benefits:** Lakehouse benefits, better concurrent access, time travel

### 2. Monolithic Collectors
**Current:** Single-threaded data collection scripts
**Target:** Composable function-based collectors
**Benefits:** Parallel execution, better error isolation

### 3. Hardcoded Retry Logic
**Current:** Hardcoded retry counts and delays
**Target:** Advanced error recovery with circuit breakers
**Benefits:** Configurable retry policies, better failure detection

### 4. V4/V5 Code Duplication
**Current:** Files copied between v4/ and v5/
**Target:** Shared module for common code
**Benefits:** Single source of truth, easier maintenance

### 5. Root Directory Clutter (80+ scripts)
**Current:** Legacy scripts in project root
**Target:** Archive to `v4/scripts/archive/` or remove
**Benefits:** Cleaner project structure

### 6. Synchronous Operations
**Current:** Mix of async and sync (ib_async supports both)
**Target:** Fully async pipeline
**Benefits:** Better performance, cleaner code

### 7. Mock/Production Code Mixed
**Current:** Mock implementations scattered in production code
**Target:** Separate test doubles, dependency injection
**Benefits:** Clearer production code, better testing

### 8. Order Modification Complexity
**Current:** Order modification = cancel + replace
**Target:** Native IB modification support
**Benefits:** More efficient order adjustments

## Monitoring Logic

### Position Monitoring
**What's Monitored:**
- Greeks (delta, gamma, theta, vega) - informational only
- P&L (entry vs current premium)
- DTE (days to expiration)
- Premium decay

**How Alerts Generated:**
- TP/SL conditions met → Auto-close via PositionMonitor
- DTE ≤ 21 → Auto-close
- Alerts logged to database, visible in dashboard

**Roll/Close Decision Logic:**
- Currently: Simple TP/SL thresholds
- Manual intervention via dashboard
- TODO: Implement intelligent roll/close in Caretaker (v5)

### Order Monitoring
**What's Monitored:**
- Order status (PENDING → SUBMITTED → FILLED)
- Fill quantity and average price
- OCA group status (which legs filled/cancelled)
- Commission and fees

**How Alerts Generated:**
- Order fills via `orderStatusEvent` callback
- Execution details via `execDetailsEvent` callback
- Logs updated in OrderManager, visible in dashboard

## Data Flow Diagrams

**Trading Execution Flow:**
```
Strategies (signals) → StrategyExecutor → TransactionalExecutor → IB API → Orders
                           ↓
                     Position Monitor → Alerts → Caretaker decisions
```

**Order Lifecycle:**
```
1. Strategy generates Signal with TradeSignal (legs metadata)
2. StrategyExecutor validates signal and converts to TradeParams
3. TransactionalExecutor places orders (OCA or ComboLegs)
4. IB executes orders and fires callbacks
5. OrderManager updates order status via callbacks
6. PositionMonitor monitors positions and closes on TP/SL
7. All state logged to database
```

**Error Recovery Flow:**
```
Error occurs → Check error type
              ↓
    Connection error? → Yes → Auto-reconnect (3 attempts, exponential backoff)
              │              │
              No              No
              ↓              ↓
    Rate limit error? → Yes → Auto-reduce rate by 50%
              │              │
              No              No
              ↓              ↓
    Transient error? → Yes → Retry with exponential backoff
              │
              No
              ↓
    Log error → Rollback transaction (cancel OCA group)
```

## Key Files for V5 Reference

**IB Integration:**
- `v4/execution/ib_connection.py` - Connection lifecycle, rate limiting, event handlers
- `v4/execution/connection_pool.py` - Parallel data fetching pattern
- `v4/execution/transactional_executor.py` - Atomic multi-leg execution

**Order Management:**
- `v4/execution/order_manager.py` - Order placement, tracking, cancellation
- `v4/execution/strategy_executor.py` - Signal to order conversion

**Monitoring:**
- `v4/execution/position_monitor.py` - Position monitoring and auto-close logic
- `v4/execution/assignment_monitor.py` - Assignment monitoring (referenced but not analyzed)

**Validation:**
- `v4/execution/order_validator.py` - Pre-execution checks
- `v4/execution/retry_helper.py` - AsyncRetryExecutor pattern

**Data Types:**
- `v4/execution/types.py` - TradeParams and other data structures

**Error Handling:**
- `v4/utils/errors.py` - IBError, IBConnectionError, IBOrderError, TradeExecutionError
- `v4/utils/rate_limiter.py` - RateLimiter implementation
