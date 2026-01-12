# V3 to V4 Migration Guide

**Guide for migrating from V3 to V4 architecture**

---

## Table of Contents

- [Overview](#overview)
- [Key Changes](#key-changes)
- [Migration Steps](#migration-steps)
- [API Differences](#api-differences)
- [Breaking Changes](#breaking-changes)
- [Common Patterns](#common-patterns)
- [Troubleshooting](#troubleshooting)

---

## Overview

V4 is a complete architectural rewrite with clean separation of concerns. This guide helps you migrate code and configurations from V3 to V4.

### Migration Benefits

- ✅ **No duplicated code**: Repository pattern centralizes data access
- ✅ **Type safety**: Full type hints throughout
- ✅ **Testability**: Dependency injection enables easy mocking
- ✅ **Flexibility**: Signal-based architecture decouples logic from execution
- ✅ **Maintainability**: Clear module responsibilities

---

## Key Changes

### 1. Configuration

**V3**: Hardcoded values scattered throughout files

```python
# V3 - hardcoded in multiple files
IB_PORT = 4002
MAX_POSITIONS = 3
CAPITAL_PER_TRADE = 1000
```

**V4**: Centralized configuration

```python
# V4 - centralized config
from v4.config.loader import load_config

config = load_config()
print(config.ib.port)  # 4002
print(config.trading.max_positions)  # 3
```

**Migration Steps**:
1. Identify hardcoded values in V3 code
2. Add to `config/constants.py` if not present
3. Use `config.get()` to access values
4. Move custom values to `config.yaml` or environment variables

### 2. Data Access

**V3**: Duplicated DB code in 15 files

```python
# V3 - repeated everywhere
import sqlite3
conn = sqlite3.connect('db/ib_ulty.db')
cursor = conn.cursor()
cursor.execute("SELECT * FROM trades WHERE status='open'")
```

**V4**: Repository pattern

```python
# V4 - repository pattern
from v4.data.storage import TradeRepository

trade_repo = TradeRepository(db_path)
open_trades = trade_repo.get_open_trades()
```

**Migration Steps**:
1. Replace raw SQL with repository methods
2. Use `TradeRepository` for trade operations
3. Use `PositionRepository` for position operations
4. Update imports from `v3` to `v4.data.storage`

### 3. Strategies

**V3**: Monolithic files with trading logic mixed in

```python
# V3 - strategy directly executes trades
class WheelStrategy:
    def execute_trade(self, symbol, strike):
        # Direct IB API call
        contract = Option(symbol, 'P', strike, ...)
        order = MarketOrder('SELL', 1)
        self.ib.placeOrder(contract, order)
```

**V4**: Signal-based architecture

```python
# V4 - strategy only generates signals
from v4.strategies.base_strategy import AbstractStrategy, Signal, TradeSignal

class WheelStrategy(AbstractStrategy):
    def analyze(self, market_data, positions=None):
        # Analyze market conditions
        # Return signals (no trading)
        return signals

# Execution layer handles trading
from v4.execution import TradeExecutor

executor = TradeExecutor(ib_conn, config)
for signal in signals:
    await executor.execute_trade(signal.trade_signal)
```

**Migration Steps**:
1. Create strategy class inheriting from `AbstractStrategy`
2. Move business logic to `analyze()` method
3. Return `Signal` objects instead of executing trades
4. Remove direct IB API calls from strategy
5. Use `TradeExecutor` for execution

### 4. Execution

**V3**: IB calls scattered throughout codebase

```python
# V3 - direct IB usage everywhere
from ib_async import IB, MarketOrder

self.ib = IB()
self.ib.connect(...)
trade = self.ib.placeOrder(contract, order)
```

**V4**: Centralized execution layer

```python
# V4 - execution layer
from v4.execution import IBConnection, TradeExecutor, TradeParams

# Connect
ib_conn = IBConnection(config)
await ib_conn.connect()

# Execute
executor = TradeExecutor(ib_conn, config)
params = TradeParams(symbol='QQQ', action='SELL_PUT', ...)
result = await executor.execute_trade(params)
```

**Migration Steps**:
1. Replace `IB()` with `IBConnection`
2. Use `TradeExecutor` instead of direct `placeOrder()`
3. Use `TradeParams` dataclass for trade parameters
4. Move order management to `OrderManager`

---

## Migration Steps

### Step 1: Review V3 Code

Identify all V3 files and their purposes:

```bash
# List V3 Python files
find v3 -name "*.py" -type f

# Identify hardcoded values
grep -r "PORT\|MAX_\|CAPITAL" v3/

# Find IB API usage
grep -r "from ib_async" v3/
grep -r "ib.placeOrder" v3/
```

### Step 2: Set Up V4 Environment

```bash
# Create virtual environment
cd v4
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
pip install -e .

# Copy environment template
cp .env.example .env
# Edit .env with your values
```

### Step 3: Migrate Configuration

**V3 Configuration Example**:
```python
# v3/trading_config.py
IB_PORT = 4002
MAX_POSITIONS = 3
CAPITAL_PER_TRADE = 1000
```

**V4 Migration**:
```python
# Create config.yaml
ib:
  port: 4002

trading:
  max_positions: 3
  capital_per_trade: 1000

# Or use environment variables in .env
IB_PORT=4002
MAX_POSITIONS=3
CAPITAL_PER_TRADE=1000

# Load in code
from v4.config.loader import load_config
config = load_config()
```

### Step 4: Migrate Data Access

**V3 Data Access**:
```python
# v3/some_module.py
import sqlite3

def get_open_trades():
    conn = sqlite3.connect('db/ib_ulty.db')
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM trades WHERE status='open'")
    return cursor.fetchall()
```

**V4 Migration**:
```python
# v4/some_module.py
from v4.data.storage import TradeRepository

def get_open_trades():
    trade_repo = TradeRepository('data/trading.db')
    return trade_repo.get_open_trades()
```

### Step 5: Migrate Strategies

**V3 Strategy**:
```python
# v3/wheel_strategy.py
class WheelStrategy:
    def __init__(self):
        self.ib = IB()
        self.ib.connect(...)

    def execute_trade(self, symbol, strike, premium):
        contract = Option(symbol, 'P', strike, '20250228')
        order = MarketOrder('SELL', 1)
        self.ib.placeOrder(contract, order)
```

**V4 Migration**:
```python
# v4/strategies/my_wheel_strategy.py
from v4.strategies.base_strategy import AbstractStrategy, Signal, TradeSignal, TradeAction

class MyWheelStrategy(AbstractStrategy):
    def __init__(self, config, **kwargs):
        super().__init__(config)
        self.name = "MyWheelStrategy"
        # Add your parameters

    def analyze(self, market_data, positions=None):
        signals = []

        # Analyze market data
        symbol = market_data['symbol']
        price = market_data['price']

        # Generate signal
        trade_signal = TradeSignal(
            symbol=symbol,
            action=TradeAction.SELL_PUT,
            strike=price * 0.95,
            expiration='20250228',
            dte=45,
            premium=1.50,
            quantity=1
        )

        signal = Signal(
            signal_type=SignalType.ENTRY,
            symbol=symbol,
            confidence=0.8,
            reason="Wheel put signal",
            trade_signal=trade_signal
        )

        signals.append(signal)
        return signals

# Execution
from v4.execution import TradeExecutor

executor = TradeExecutor(ib_conn, config)
strategy = MyWheelStrategy(config)
signals = strategy.analyze(market_data)

for signal in signals:
    await executor.execute_trade(signal.trade_signal)
```

### Step 6: Migrate Execution Layer

**V3 Execution**:
```python
# v3/executor.py
from ib_async import IB, MarketOrder, LimitOrder

class Executor:
    def place_order(self, symbol, action, strike):
        self.ib = IB()
        self.ib.connect(...)
        contract = Option(symbol, 'P', strike, '20250228')
        order = MarketOrder(action, 1)
        return self.ib.placeOrder(contract, order)
```

**V4 Migration**:
```python
# v4/execution/ib_connection.py
from v4.execution import IBConnection, TradeExecutor, TradeParams

# Connect
ib_conn = IBConnection(config)
await ib_conn.connect()

# Execute
executor = TradeExecutor(ib_conn, config)

# Create trade parameters
params = TradeParams(
    symbol='QQQ',
    action='SELL_PUT',
    strike=440,
    expiration='20250228',
    dte=45,
    premium=1.50,
    quantity=1,
    order_type='LIMIT',
    limit_price=1.50
)

# Execute
result = await executor.execute_trade(params)

if result.success:
    print(f"Trade executed: {result.trade_id}")
else:
    print(f"Trade failed: {result.message}")
```

---

## API Differences

### Imports

**V3**:
```python
from v3.src.paper_trader import PaperTrader
from v3.src.predict_binary_optimized import predict
```

**V4**:
```python
from v4.strategies import WheelStrategy, create_strategy
from v4.execution import TradeExecutor, IBConnection
from v4.data.storage import TradeRepository
from v4.config.loader import load_config
```

### Configuration

**V3**:
```python
import trading_config
port = trading_config.IB_PORT
```

**V4**:
```python
from v4.config.loader import load_config
config = load_config()
port = config.ib.port
```

### Data Access

**V3**:
```python
import sqlite3
conn = sqlite3.connect('db/ib_ulty.db')
```

**V4**:
```python
from v4.data.storage import get_db_connection, TradeRepository

# Use context manager
with get_db_connection('data/trading.db') as conn:
    result = conn.execute("SELECT * FROM trades")

# Or use repository
trade_repo = TradeRepository('data/trading.db')
trades = trade_repo.get_open_trades()
```

### Trading

**V3**:
```python
from ib_async import IB, MarketOrder
ib = IB()
ib.connect(...)
trade = ib.placeOrder(contract, MarketOrder('SELL', 1))
```

**V4**:
```python
from v4.execution import IBConnection, TradeExecutor, TradeParams

ib_conn = IBConnection(config)
await ib_conn.connect()

executor = TradeExecutor(ib_conn, config)
params = TradeParams(symbol='QQQ', action='SELL_PUT', ...)
result = await executor.execute_trade(params)
```

---

## Breaking Changes

### 1. Synchronous → Asynchronous

**V3**: Synchronous IB operations
```python
ib.connect(...)
result = ib.placeOrder(contract, order)
```

**V4**: Asynchronous operations
```python
await ib_conn.connect()
result = await executor.execute_trade(params)
```

**Migration**: Use `async/await` for all execution operations

### 2. Direct Execution → Signal-Based

**V3**: Strategies execute trades directly
```python
strategy.execute_trade(symbol, strike, premium)
```

**V4**: Strategies return signals
```python
signals = strategy.analyze(market_data)
for signal in signals:
    await executor.execute_trade(signal.trade_signal)
```

**Migration**: Separate signal generation from execution

### 3. Hardcoded → Configuration

**V3**: Values in code
```python
if dte < 5:  # hardcoded
    close_position()
```

**V4**: Values from config
```python
if dte < config.strategy.dte_exit:
    close_position()
```

**Migration**: Move all magic numbers to config

### 4. Class-Based → Dataclass-Based

**V3**: Regular classes for data
```python
class Trade:
    def __init__(self, symbol, action, strike):
        self.symbol = symbol
        self.action = action
        self.strike = strike
```

**V4**: Dataclasses
```python
@dataclass
class TradeParams:
    symbol: str
    action: str
    strike: float
```

**Migration**: Use dataclasses for structured data

---

## Common Patterns

### Pattern 1: Loading Configuration

```python
# V4 standard pattern
from v4.config.loader import load_config

config = load_config()  # Loads: defaults → YAML → env vars

# Access configuration
ib_port = config.ib.port
max_positions = config.trading.max_positions
```

### Pattern 2: Creating Strategies

```python
# V4 standard pattern
from v4.strategies import create_strategy, StrategyFactory

# Using convenience function
strategy = create_strategy('wheel_strategy', config, target_delta=-0.30)

# Using factory
factory = StrategyFactory(config)
strategy = factory.create('wheel_strategy', target_delta=-0.30)

# Generate signals
signals = strategy.analyze(market_data)
```

### Pattern 3: Executing Trades

```python
# V4 standard pattern
from v4.execution import IBConnection, TradeExecutor, TradeParams

# Connect
ib_conn = IBConnection(config)
await ib_conn.connect()

# Create executor
executor = TradeExecutor(ib_conn, config)

# Execute trade
params = TradeParams(
    symbol='QQQ',
    action='SELL_PUT',
    strike=440,
    expiration='20250228',
    dte=45,
    premium=1.50
)

result = await executor.execute_trade(params)
```

### Pattern 4: Accessing Data

```python
# V4 standard pattern
from v4.data.storage import TradeRepository, PositionRepository

# Create repositories
trade_repo = TradeRepository('data/trading.db')
position_repo = PositionRepository('data/trading.db')

# Use repositories
trades = trade_repo.get_open_trades()
position = position_repo.get_position(position_id)
```

---

## Troubleshooting

### Issue: Import Errors

**Problem**:
```
ImportError: No module named 'v4.strategies'
```

**Solution**:
```bash
# Install in development mode
cd v4
pip install -e .

# Or add to PYTHONPATH
export PYTHONPATH=/path/to/v4:$PYTHONPATH
```

### Issue: Configuration Not Loading

**Problem**: Config returns default values instead of custom values

**Solution**:
```bash
# Check .env file exists
ls -la .env

# Check YAML syntax (if using config.yaml)
python -c "import yaml; yaml.safe_load(open('config.yaml'))"

# Verify environment variables are set
env | grep IB_PORT
```

### Issue: IB Connection Fails

**Problem**: `await ib_conn.connect()` times out

**Solution**:
1. Verify IB Gateway/TWS is running
2. Check port is correct (4002 for paper, 7497 for live)
3. Check firewall settings
4. Verify IB API is enabled in TWS settings

### Issue: Strategy Not Generating Signals

**Problem**: `strategy.analyze(market_data)` returns empty list

**Solution**:
```python
# Check market_data format
print(market_data)

# Verify required fields are present
required_fields = ['symbol', 'price', 'option_chain']
missing = [f for f in required_fields if f not in market_data]

# Check strategy parameters
print(strategy.get_info())

# Enable debug logging
import logging
logging.basicConfig(level=logging.DEBUG)
```

### Issue: Type Errors

**Problem**: `TypeError: 'str' object is not callable`

**Solution**:
```bash
# Run type checker
mypy v4/

# Fix type hints
# Before: def func(data):
# After:  def func(data: Dict[str, Any]) -> List[Signal]:
```

---

## Validation Checklist

After migration, verify:

- [ ] All imports resolve correctly
- [ ] Configuration loads from YAML/env
- [ ] Strategies generate signals
- [ ] Risk validation works
- [ ] Orders can be placed (paper trading first)
- [ ] Data persistence works
- [ ] No circular dependencies
- [ ] Tests pass
- [ ] Type checking passes
- [ ] Code formatting follows standards

---

## Rollback Plan

If migration fails:

1. **Keep V3 Running**: Don't delete V3 code
2. **Staged Migration**: Migrate one module at a time
3. **Parallel Operation**: Run V3 and V4 in parallel
4. **Gradual Cutover**: Switch to V4 module by module

### Emergency Rollback

```bash
# Switch back to V3
cd /path/to/v3
git checkout main_branch

# Update any symlinks or configurations
ln -sf /path/to/v3 /path/to/production

# Restart services
systemctl restart trading-bot
```

---

## Getting Help

1. **Documentation**: Read README.md, ARCHITECTURE.md
2. **Examples**: Check test files for usage patterns
3. **V3 Reference**: Compare V3 implementation with V4
4. **Import Test**: Run `python3 v4/tests/test_imports.py`

---

**Last Updated:** 2026-01-11
**Version:** 4.0.0
