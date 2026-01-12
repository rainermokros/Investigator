# V4 Architecture Documentation

**Detailed System Design and Implementation Guide**

---

## Table of Contents

- [Design Principles](#design-principles)
- [Layer Architecture](#layer-architecture)
- [Module Details](#module-details)
- [Data Flow](#data-flow)
- [Dependencies](#dependencies)
- [Design Decisions](#design-decisions)
- [Extension Points](#extension-points)

---

## Design Principles

V4 follows clean architecture principles:

1. **Separation of Concerns**: Each layer has a single, well-defined responsibility
2. **Dependency Inversion**: High-level modules don't depend on low-level modules
3. **Dependency Injection**: Components accept dependencies, not create them
4. **Interface Segregation**: Small, focused interfaces
5. **Single Responsibility**: Each class has one reason to change
6. **Open/Closed**: Open for extension, closed for modification

### Key Patterns

- **Repository Pattern**: Data access abstraction
- **Strategy Pattern**: Pluggable trading algorithms
- **Factory Pattern**: Strategy instantiation
- **Observer Pattern**: Connection event handling
- **Data Class Pattern**: Structured data containers

---

## Layer Architecture

### Layer Responsibilities

```
┌─────────────────────────────────────────────────────────┐
│ Strategies (Business Logic)                             │
│ Responsibility: Generate signals from market data       │
│ Dependencies: Config, Utils                              │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ Execution (Trade Management)                            │
│ Responsibility: Execute trades with risk checks         │
│ Dependencies: Config, Utils, IB API                     │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ Data (Information Access)                               │
│ Responsibility: Fetch and store data                    │
│ Dependencies: Config, Utils, External APIs              │
└─────────────────────────────────────────────────────────┘
                          ↑
┌─────────────────────────────────────────────────────────┐
│ Utils (Cross-cutting Concerns)                         │
│ Responsibility: Shared utilities                        │
│ Dependencies: None (pure functions)                     │
└─────────────────────────────────────────────────────────┘
                          ↑
┌─────────────────────────────────────────────────────────┐
│ Config (Configuration)                                  │
│ Responsibility: Provide parameters                     │
│ Dependencies: None                                     │
└─────────────────────────────────────────────────────────┘
```

### Layer Rules

1. **Strategies** can depend on: Config, Utils
2. **Execution** can depend on: Config, Utils, Strategies (signals)
3. **Data** can depend on: Config, Utils
4. **Utils** cannot depend on: Anything (pure functions only)
5. **Config** cannot depend on: Anything

**Prohibited:**
- Strategies cannot directly access IB API
- Execution cannot contain business logic
- Data cannot execute trades
- Utils cannot have side effects

---

## Module Details

### Config Layer

**Purpose**: Centralized configuration management

**Modules**:
- `constants.py`: All hardcoded values
- `loader.py`: Config loading with precedence (defaults → YAML → env)

**Key Classes**:
```python
@dataclass
class IBConnection:
    host: str = "127.0.0.1"
    port: int = 4002
    client_id: int = 1

@dataclass
class TradingConfig:
    max_positions: int = 3
    capital_per_trade: float = 1000

@dataclass
class Config:
    ib: IBConnection
    trading: TradingConfig
    # ... other configs
```

**Design Decision**: Why dataclasses?
- Immutable (frozen=True)
- Type-safe
- Easy to serialize
- Support for defaults and validation

---

### Utils Layer

**Purpose**: Shared utilities with no side effects

**Modules**:
- `errors.py`: Custom exception hierarchy
- `logging_setup.py`: Structured logging
- `validators.py`: Input validation (20+ functions)
- `calculations.py`: Math & Greeks calculations
- `formatters.py`: Display formatting

**Key Design**: All validators return `(is_valid, error_message)` tuples

```python
def validate_strike(strike: float) -> Tuple[bool, Optional[str]]:
    """Validate strike price."""
    if strike <= 0:
        return False, "Strike must be positive"
    if strike > 10000:
        return False, "Strike unreasonably high"
    return True, None
```

**Why Pure Functions?**
- Predictable (same input → same output)
- Easy to test (no mocking)
- Thread-safe
- Cacheable

---

### Data Layer

**Purpose**: Data fetching, caching, and persistence

**Modules**:
- `market_data.py`: Market data with TTL caching
- `option_chain.py`: Option chain management
- `portfolio.py`: Position tracking
- `storage.py`: Database repositories

**Key Classes**:

```python
class MarketDataHandler:
    """Fetch and cache market data."""
    async def get_quote(symbol: str) -> Optional[float]
    async def get_historical_data(symbol: str, days: int) -> List[Dict]

class OptionChain:
    """Manage option chains."""
    def load_chain(symbol: str, expiration: str) -> List[OptionContract]
    def find_strike_by_delta(target_delta: float) -> OptionContract

class PositionTracker:
    """Track trading positions."""
    def add_position(...) -> Position
    def close_position(position_id: str) -> Position
    def calculate_portfolio_state() -> PortfolioState

class TradeRepository:
    """Trade CRUD operations."""
    def save_trade(trade: Dict) -> str
    def get_open_trades() -> List[Dict]
```

**Repository Pattern Benefits**:
- Single source of truth for data
- Easy to swap implementations (SQLite → PostgreSQL)
- Centralized query logic
- Testable with mocks

---

### Execution Layer

**Purpose**: Trade execution with risk management

**Modules**:
- `ib_connection.py`: IB connection lifecycle
- `order_manager.py`: Order placement
- `risk_manager.py`: Pre-trade risk checks
- `executor.py`: Trade coordination

**Key Classes**:

```python
class IBConnection:
    """Manage IB connection with auto-reconnect."""
    async def connect() -> bool
    async def disconnect() -> None
    async def check_connection() -> bool

class OrderManager:
    """Place and manage orders."""
    async def place_market_order(contract, action, quantity) -> OrderInfo
    async def place_limit_order(contract, action, quantity, price) -> OrderInfo
    async def cancel_order(order_id: int) -> bool

class RiskManager:
    """Pre-trade risk validation."""
    async def validate_trade(...) -> Tuple[bool, List[str]]
    async def validate_position_size(...) -> Tuple[bool, int, str]

class TradeExecutor:
    """Coordinate trade execution."""
    async def execute_trade(params: TradeParams) -> TradeResult
```

**Dependency Injection**:
```python
# Bad: Creates its own connection
class OrderManager:
    def __init__(self):
        self.ib = IB()  # Tight coupling!

# Good: Accepts connection
class OrderManager:
    def __init__(self, ib_conn: IBConnection):
        self.ib_conn = ib_conn  # Loose coupling
```

**Why Dependency Injection?**
- Testable (can inject mocks)
- Flexible (can swap implementations)
- Explicit dependencies
- Follows dependency inversion

---

### Strategies Layer

**Purpose**: Generate trading signals from market data

**Modules**:
- `base_strategy.py`: Abstract base class
- `wheel_strategy.py`: Cash-secured puts
- `binary_prediction_strategy.py`: ML-based signals
- `cluster_strategy.py`: Regime-based signals
- `strategy_factory.py`: Factory pattern

**Key Classes**:

```python
class AbstractStrategy(ABC):
    """Base class for all strategies."""
    @abstractmethod
    def analyze(market_data: Dict, positions: List) -> List[Signal]:
        """Generate signals from market data."""

class WheelStrategy(AbstractStrategy):
    """Classic wheel strategy."""
    def analyze(...) -> List[Signal]:
        # Analyze market conditions
        # Generate entry/exit signals
        return signals

class BinaryPredictionStrategy(AbstractStrategy):
    """ML-based predictions."""
    def analyze(...) -> List[Signal]:
        # Load model
        # Make prediction
        # Map probability to zone
        # Generate signals
        return signals
```

**Signal-Based Architecture**:
```python
# Strategies RETURN signals, don't execute trades
signals = strategy.analyze(market_data)

# Execution layer handles trading
for signal in signals:
    if signal.trade_signal:
        await executor.execute_trade(signal.trade_signal)
```

**Benefits**:
- Clean separation (logic vs execution)
- Easy to test strategies
- Can execute signals in different ways (paper, live, backtest)
- Signals can be logged, analyzed, delayed

---

## Data Flow

### Signal Generation Flow

```
1. Market Data Collection
   ├─ Fetch current price
   ├─ Load option chain
   ├─ Get features (for ML)
   └─ Calculate indicators

2. Strategy Analysis
   ├─ Call strategy.analyze(market_data)
   ├─ Apply strategy logic
   └─ Return Signal objects

3. Signal Validation
   ├─ Validate signal fields
   ├─ Check confidence threshold
   └─ Filter by criteria

4. Risk Validation
   ├─ Check position limits
   ├─ Validate capital requirements
   ├─ Check probability threshold
   └─ Validate portfolio Greeks

5. Trade Execution
   ├─ Create order
   ├─ Place via IB API
   ├─ Track order status
   └─ Save to database
```

### Example: Binary Prediction Strategy

```python
# 1. Market Data
market_data = {
    'symbol': 'QQQ',
    'price': 450.0,
    'features': {'rsi': 55, 'ma_ratio': 1.02, ...},
    'option_chain': {...}
}

# 2. Strategy Analysis
strategy = BinaryPredictionStrategy(config, model_path='model.pkl')
signals = strategy.analyze(market_data)

# 3. Signal Validation
for signal in signals:
    valid, errors = strategy.validate_signal(signal)
    if not valid:
        continue

    # 4. Risk Validation
    is_safe, risk_errors = await risk_mgr.validate_trade(
        symbol=signal.symbol,
        action=signal.trade_signal.action,
        ...
    )

    if not is_safe:
        continue

    # 5. Trade Execution
    result = await executor.execute_trade(signal.trade_signal)
```

---

## Dependencies

### Module Dependency Graph

```
Config (no dependencies)
  ↑
Utils (no dependencies)
  ↑
Data (depends on: Config, Utils)
  ↑
Execution (depends on: Config, Utils)
  ↑
Strategies (depends on: Config, Utils)
```

### External Dependencies

**Core**:
- `ib-async`: IB API (used in execution layer only)
- `pandas`, `numpy`: Data structures
- `scipy`: Statistical functions

**ML**:
- `scikit-learn`: ML utilities
- `xgboost`: Gradient boosting
- `hdbscan`: Clustering
- `joblib`: Model serialization

**Database**:
- `sqlalchemy`: ORM (for future use)
- `sqlite3`: Built-in Python

**Development**:
- `pytest`: Testing
- `black`: Formatting
- `mypy`: Type checking

---

## Design Decisions

### 1. Why Signal-Based Architecture?

**Problem**: V3 had trading logic mixed with business logic

**Solution**: Strategies return signals, execution handles trading

**Benefits**:
- Test strategies without IB connection
- Log and audit signals
- Execute signals in different modes (paper, live, backtest)
- Delay or batch signal execution

### 2. Why Repository Pattern?

**Problem**: V3 had duplicated DB code in 15 files

**Solution**: Centralize in repository classes

**Benefits**:
- Single source of truth
- Easy to swap database (SQLite → PostgreSQL)
- Centralized query optimization
- Easier testing with mocks

### 3. Why Dependency Injection?

**Problem**: V3 had tight coupling to ib_async

**Solution**: Pass dependencies via constructor

**Benefits**:
- Testable (inject mocks)
- Flexible (swap implementations)
- Explicit dependencies
- Follows dependency inversion principle

### 4. Why Pure Functions in Utils?

**Problem**: V3 had mixed concerns and side effects

**Solution**: All utils are pure functions

**Benefits**:
- Predictable behavior
- Easy to test
- Thread-safe
- Cacheable

### 5. Why Custom Exceptions?

**Problem**: V3 used generic exceptions

**Solution**: Hierarchical custom exceptions

**Benefits**:
- Specific error handling
- Better error messages
- Easier debugging
- Can catch at different levels

---

## Extension Points

### Adding a New Strategy

```python
from v4.strategies.base_strategy import AbstractStrategy

class MyStrategy(AbstractStrategy):
    """Custom strategy."""

    def __init__(self, config, **kwargs):
        super().__init__(config)
        self.name = "MyStrategy"
        # Add your parameters

    def analyze(self, market_data, positions=None):
        signals = []
        # Your logic here
        return signals
```

### Adding a New Validator

```python
# In utils/validators.py
def validate_my_param(value: float) -> Tuple[bool, Optional[str]]:
    """Validate my parameter."""
    if value < 0:
        return False, "Must be positive"
    return True, None
```

### Adding a New Risk Check

```python
# In execution/risk_manager.py
async def _check_my_risk_factor(self) -> List[str]:
    """Check my custom risk factor."""
    errors = []
    # Your logic here
    return errors
```

---

## Performance Considerations

### Caching Strategy

**Market Data**: TTL cache (default 60 seconds)
- Reduces IB API calls
- Ensures data freshness
- Thread-safe implementation

**Feature Calculation**: Cache expensive calculations
- Greeks calculations
- Technical indicators
- Feature engineering

### Async Design

**IB Operations**: All async to avoid blocking
- Connection: `await ib_conn.connect()`
- Orders: `await order_mgr.place_order()`
- Data: `await market_data.get_quote()`

**Benefits**:
- Non-blocking I/O
- Better concurrency
- Responsive UI

---

## Testing Strategy

### Unit Tests

Test individual components in isolation:

```python
def test_wheel_strategy_signal_generation():
    config = load_config()
    strategy = WheelStrategy(config)

    market_data = {
        'symbol': 'QQQ',
        'price': 450.0,
        'quality_score': 85,
        'option_chain': {...}
    }

    signals = strategy.analyze(market_data)

    assert len(signals) > 0
    assert signals[0].symbol == 'QQQ'
```

### Integration Tests

Test component interactions:

```python
async def test_trade_execution_flow():
    ib_conn = IBConnection(config)
    await ib_conn.connect()

    executor = TradeExecutor(ib_conn, config)
    strategy = WheelStrategy(config)

    signals = strategy.analyze(market_data)

    for signal in signals:
        result = await executor.execute_trade(signal.trade_signal)
        assert result.success
```

### Import Tests

Verify all modules import correctly:

```bash
python3 v4/tests/test_imports.py
```

---

## Security Considerations

### IB Connection Security

- Use paper trading for testing
- Never log credentials
- Validate all order parameters
- Implement position limits

### Risk Management

- Pre-trade risk checks on every trade
- Maximum position limits
- Capital allocation limits
- Portfolio Greeks limits

### Data Security

- Encrypt sensitive data at rest
- Use environment variables for secrets
- Never commit .env files
- Validate all user inputs

---

**Last Updated:** 2026-01-11
**Version:** 4.0.0
