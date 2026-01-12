# V3 → V4 Refactoring Plan

**Date:** 2026-01-11
**Status:** Planning Phase
**Goal:** Restructure V3 into clean, modular V4 architecture

---

## Executive Summary

V3 has **33 Python files** with mixed concerns, duplicated code, and unclear dependencies. V4 will reorganize these into **6 focused modules** with clear separation of concerns:

- **strategies/** - Option trading strategies (Tasty, Wheel, etc.)
- **execution/** - IB connection, order management, error handling
- **data/** - Market data, calculations, Greeks
- **config/** - Configuration management
- **utils/** - Shared utilities, helpers
- **tests/** - Unit tests

---

## 1. V3 File Catalog

### 1.1 Core Trading (9 files)

| File | Purpose | Dependencies | Lines |
|------|---------|--------------|-------|
| `src/paper_trader.py` | Paper trade execution | sqlite3, yaml, pandas | ~250 |
| `src/position_monitor.py` | Monitor open positions | sqlite3, paper_trader | ~170 |
| `src/scheduler.py` | Daily task orchestration | subprocess, daily_prediction | ~280 |
| `src/daily_prediction.py` | Generate model predictions | model_engine, sqlite3 | ~100 |
| `src/model_engine.py` | Load models, make predictions | joblib, pandas, pickle | ~150 |
| `src/strike_selector.py` | Calculate strike prices | json, price_fetcher | ~200 |
| `src/price_fetcher.py` | Fetch current prices | yfinance, IB TWS | ~80 |
| `src/dte_selector.py` | Select optimal DTE | pandas, numpy | ~180 |
| `mode_switcher.py` | Switch learning/validation modes | yaml | ~170 |

**Total:** ~1,780 lines

---

### 1.2 Risk Management (6 files)

| File | Purpose | Dependencies | Lines |
|------|---------|--------------|-------|
| `correlation_manager.py` | Portfolio correlation risk | numpy, sqlite3, json | ~280 |
| `portfolio_greeks.py` | Calculate portfolio Greeks | asyncio, ib_async, sqlite3 | ~300 |
| `assignment_risk_monitor.py` | Early assignment detection | asyncio, sqlite3, json | ~270 |
| `dynamic_position_sizing.py` | Adjust position sizes | numpy, sqlite3, json | ~280 |
| `trailing_stop_manager.py` | Update trailing stops | sqlite3, json | ~170 |
| `greeks_verifier.py` | Verify Greeks calculations | scipy, math | ~180 |

**Total:** ~1,480 lines

---

### 1.3 IB Connection & Execution (5 files)

| File | Purpose | Dependencies | Lines |
|------|---------|--------------|-------|
| `ib_connection_manager.py` | IB Gateway connection | ib_async, asyncio | ~300 |
| `ib_error_handler.py` | Handle IB errors | asyncio, json, enum | ~280 |
| `combo_executor.py` | Execute combo orders | asyncio, ib_async | ~300 |
| `limit_order_walker.py` | Walk limit orders | asyncio, ib_async, enum | ~300 |
| `src/v2_pipeline_integration.py` | V2 pipeline integration | subprocess, sqlite3 | ~120 |

**Total:** ~1,300 lines

---

### 1.4 Validation & Testing (6 files)

| File | Purpose | Dependencies | Lines |
|------|---------|--------------|-------|
| `backtester.py` | Backtest strategies | pandas, numpy, sqlite3 | ~300 |
| `paper_trading_validator.py` | Validate paper trading performance | numpy, sqlite3, json | ~300 |
| `walk_forward_validator.py` | Walk-forward validation | pandas, numpy, sqlite3 | ~320 |
| `probability_threshold_backtester.py` | Optimize probability thresholds | numpy, pandas, sqlite3 | ~280 |
| `model_health_monitor.py` | Monitor model performance | pickle, numpy, sqlite3 | ~300 |
| `feature_correlation_analyzer.py` | Analyze feature correlations | scipy, pandas, numpy | ~280 |

**Total:** ~1,780 lines

---

### 1.5 Model & Feature Management (3 files)

| File | Purpose | Dependencies | Lines |
|------|---------|--------------|-------|
| `src/train_v3_models.py` | Train XGBoost models | xgboost, sklearn, pandas | ~280 |
| `src/generate_v3_targets.py` | Generate prediction targets | pandas, numpy, sqlite3 | ~260 |
| `feature_versioning.py` | Track feature versions | pickle, json, pandas | ~300 |

**Total:** ~840 lines

---

### 1.6 Utilities & Tools (4 files)

| File | Purpose | Dependencies | Lines |
|------|---------|--------------|-------|
| `slippage_model.py` | Model slippage impact | numpy, sqlite3, enum | ~280 |
| `dashboard.py` | Streamlit dashboard | streamlit, plotly, sqlite3 | ~250 |
| `scripts/view_positions.py` | View current positions | sqlite3 | ~60 |
| `examples/auto_reconnect_example.py` | Auto-reconnect demo | ib_async, asyncio | ~100 |

**Total:** ~690 lines

---

## 2. Code Smells & Anti-Patterns

### 2.1 Duplicated Code

#### Database Queries
**Location:** Multiple files
**Issue:** Same SQLite connection patterns repeated

```python
# Duplicated in 15+ files:
conn = sqlite3.connect('v3/database/trading.db')
conn.row_factory = sqlite3.Row
cursor = conn.cursor()
# ... queries ...
conn.close()
```

**Files affected:**
- position_monitor.py
- portfolio_greeks.py
- assignment_risk_monitor.py
- correlation_manager.py
- dynamic_position_sizing.py
- trailing_stop_manager.py
- model_health_monitor.py
- feature_versioning.py
- paper_trading_validator.py
- walk_forward_validator.py
- backtester.py
- slippage_model.py
- probability_threshold_backtester.py
- daily_prediction.py
- generate_v3_targets.py

**Fix:** Create `data/database.py` with connection pooling/context manager

---

#### Config Loading
**Location:** Multiple files
**Issue:** Same YAML loading pattern

```python
# Duplicated in 5+ files:
import yaml
with open('v3/config/config.yaml') as f:
    config = yaml.safe_load(f)
trading_config = config.get('trading', {})
```

**Fix:** Create `config/config_manager.py` with singleton pattern

---

#### Model Loading
**Location:** model_engine.py, predict_binary_optimized.py
**Issue:** Similar model loading logic

```python
# Duplicated pattern:
model = joblib.load(f'v3/models/{asset}_regime_model.pkl')
features = get_latest_features()
prediction = model.predict_proba(features)
```

**Fix:** Create `models/model_manager.py` with caching

---

### 2.2 God Classes

#### PaperTrader (src/paper_trader.py)
**Issue:** 250+ lines, does too much:
- Database management
- Trade validation
- Order execution
- Position tracking
- P&L calculation

**Refactor:** Split into:
- `execution/paper_trader.py` - Core trading logic
- `execution/trade_validator.py` - Validation
- `data/position_manager.py` - Position tracking

---

#### IBConnectionManager
**Issue:** Mixes connection logic, error handling, price fetching

**Refactor:** Split into:
- `execution/ib_connection.py` - Connection only
- `execution/ib_reconnect.py` - Reconnection logic
- `execution/ib_price_fetcher.py` - Price fetching

---

### 2.3 Mixed Concerns

#### src/scheduler.py
**Issue:** Orchestrator + subprocess calls + logging

**Refactor:**
- Move subprocess calls to `utils/pipeline_runner.py`
- Keep orchestration in `execution/scheduler.py`

---

#### portfolio_greeks.py
**Issue:** Calculates Greeks + saves to DB + IB API calls

**Refactor:**
- Move calculation to `data/greeks_calculator.py`
- Move DB operations to `data/position_repository.py`
- Move IB calls to `execution/ib_greeks_fetcher.py`

---

### 2.4 Hardcoded Values

**Location:** Throughout codebase

| File | Hardcoded Value | Should Be |
|------|----------------|-----------|
| strike_selector.py | `target_dte = 45` | config.yaml |
| position_monitor.py | `tp_percent = 0.85` | config.yaml |
| paper_trader.py | `dte_min = 40` | config.yaml |
| portfolio_greeks.py | `max_delta = 50` | config.yaml |
| dynamic_position_sizing.py | `base_risk = 0.02` | config.yaml |
| backtester.py | `initial_capital = 100000` | config.yaml |

**Fix:** Centralize all constants in `config/`

---

### 2.5 Inconsistent Error Handling

**Pattern 1:** Return None on error
```python
# position_monitor.py, paper_trader.py, etc.
if error:
    logger.error("Error")
    return None
```

**Pattern 2:** Return tuple (bool, str)
```python
# paper_trader.py
return False, "Error message"
```

**Pattern 3:** Raise exceptions
```python
# Some files
raise ValueError("Error")
```

**Fix:** Standardize on Result type or custom exceptions

---

### 2.6 Missing Type Hints

**Issue:** Most functions lack type hints

**Files affected:** 28/33 files

**Examples:**
```python
# Without type hints (current)
def calculate_position_size(symbol, prediction, existing_positions):
    ...

# Should be:
def calculate_position_size(
    symbol: str,
    prediction: Dict,
    existing_positions: Optional[List[Dict]] = None
) -> float:
    ...
```

---

### 2.7 Tight Coupling

#### ib_async Usage
**Issue:** Direct ib_async imports everywhere

```python
# In 7+ files:
from ib_async import IB, Option, Order
```

**Fix:** Wrap in `execution/ib_client.py` interface

---

#### V2 Pipeline Coupling
**Issue:** Direct subprocess calls to V2 scripts

```python
# scheduler.py, v2_pipeline_integration.py
subprocess.run(["python3", "pipeline.py", ...])
```

**Fix:** Create `data/v2_interface.py` abstraction

---

## 3. ib_async Usage Patterns

### 3.1 Connection Patterns

```python
# Pattern 1: Direct connection (ib_connection_manager.py)
ib = IB()
await ib.connectAsync('127.0.0.1', 4002, clientId=1)

# Pattern 2: With error handling (ib_error_handler.py)
try:
    ib = IB()
    await ib.connectAsync(...)
except Exception as e:
    log_error(e)

# Pattern 3: With auto-reconnect (auto_reconnect_example.py)
ib = IB()
while not ib.isConnected():
    await ib.connectAsync(...)
    await asyncio.sleep(5)
```

**Standardize to:** `execution/ib_client.py`

---

### 3.2 Market Data Patterns

```python
# Pattern 1: Request snapshot (ib_connection_manager.py)
contract = Option('SPY', '20241220', 450, 'P', 'SMART')
ticker = ib.reqMktData(contract, '', False, False)
ib.sleep(2)  # Wait for data
price = ticker.marketPrice()

# Pattern 2: Request tickers (portfolio_greeks.py)
tickers = ib.reqTickers(*contracts)
ib.sleep(1)
```

**Standardize to:** `data/market_data_fetcher.py`

---

### 3.3 Order Patterns

```python
# Pattern 1: Single order (paper_trader.py via ib_async)
order = LimitOrder('SELL', 1, 2.50)
trade = ib.placeOrder(contract, order)

# Pattern 2: Combo order (combo_executor.py)
combo = ComboLeg(...)
order = Order(...)
trade = ib.placeOrder(combo_contract, order)

# Pattern 3: Walk order (limit_order_walker.py)
# Modify price, cancel, replace
```

**Standardize to:** `execution/order_manager.py`

---

## 4. Option Trading Strategies

### 4.1 Tasty Strategy (Primary)

**Files:**
- `src/strike_selector.py` - Calculate strikes
- `src/dte_selector.py` - Select DTE
- `src/paper_trader.py` - Execute trades
- `src/position_monitor.py` - Manage positions

**Strategy Logic:**
```python
# Entry:
if probability >= 0.70:
    action = SELL_PUT (bullish)
elif probability <= 0.30:
    action = SELL_CALL (bearish)
elif 0.40 <= probability <= 0.60:
    action = IRON_CONDOR (sideways)

# Exit:
if unrealized_pnl >= 0.85 * premium:
    close_position()  # Take profit
elif unrealized_pnl <= -1.8 * premium:
    close_position()  # Stop loss
elif abs(delta) >= 0.25:
    close_position()  # Delta stop
elif dte <= 21:
    close_position()  # Time exit
```

**Refactor to:** `strategies/tasty_strategy.py`

---

### 4.2 Wheel Strategy (V2)

**Files:**
- `src/train_v3_models.py` - Train models
- `src/predict_binary_optimized.py` - Make predictions

**Refactor to:** `strategies/wheel_strategy.py`

---

## 5. V4 Target Architecture

### 5.1 Directory Structure

```
v4/
├── strategies/
│   ├── __init__.py
│   ├── base_strategy.py          # Abstract base class
│   ├── tasty_strategy.py          # Tasty strategy implementation
│   └── wheel_strategy.py          # Wheel strategy (from V2)
│
├── execution/
│   ├── __init__.py
│   ├── ib_client.py               # IB connection wrapper
│   ├── ib_reconnect.py            # Auto-reconnection logic
│   ├── order_manager.py           # Order placement/cancellation
│   ├── combo_orders.py            # Combo/iron condor orders
│   ├── limit_walker.py            # Limit order walking
│   ├── paper_trader.py            # Paper trading execution
│   ├── trade_validator.py         # Pre-trade validation
│   └── scheduler.py               # Task orchestration
│
├── data/
│   ├── __init__.py
│   ├── database.py                # Database connection/context manager
│   ├── position_repository.py     # Position CRUD operations
│   ├── trade_repository.py        # Trade CRUD operations
│   ├── market_data_fetcher.py     # Fetch prices/data
│   ├── greeks_calculator.py       # Calculate option Greeks
│   ├── dte_selector.py            # DTE selection logic
│   ├── strike_selector.py         # Strike selection logic
│   └── v2_interface.py            # V2 pipeline abstraction
│
├── models/
│   ├── __init__.py
│   ├── model_manager.py           # Model loading/prediction
│   ├── feature_manager.py         # Feature versioning
│   └── model_health_monitor.py   # Track model performance
│
├── risk/
│   ├── __init__.py
│   ├── correlation_manager.py     # Portfolio correlation
│   ├── greeks_monitor.py          # Greeks exposure
│   ├── assignment_risk.py         # Early assignment detection
│   ├── position_sizing.py         # Dynamic sizing
│   └── trailing_stop.py           # Trailing stop logic
│
├── validation/
│   ├── __init__.py
│   ├── backtester.py              # Backtesting engine
│   ├── walk_forward.py            # Walk-forward validation
│   ├── threshold_optimizer.py     # Optimize parameters
│   └── paper_validator.py         # Paper trading validation
│
├── config/
│   ├── __init__.py
│   ├── config_manager.py          # Config loading/saving
│   ├── constants.py               # Trading constants
│   └── default_config.yaml         # Default configuration
│
├── utils/
│   ├── __init__.py
│   ├── logging.py                 # Logging setup
│   ├── errors.py                  # Custom exceptions
│   ├── helpers.py                 # Utility functions
│   └── slippage.py                # Slippage modeling
│
├── dashboard/
│   ├── __init__.py
│   └── dashboard.py               # Streamlit dashboard
│
├── tests/
│   ├── __init__.py
│   ├── test_imports.py            # Import validation
│   ├── test_database.py           # Database tests
│   ├── test_strategies.py         # Strategy tests
│   └── test_execution.py          # Execution tests
│
├── scripts/
│   ├── setup_v4.py                # Installation script
│   └── migrate_v3.py              # Migration script
│
├── requirements.txt
├── setup.py
└── README.md
```

---

### 5.2 Module Dependencies

```
                    ┌─────────────┐
                    │  config/    │
                    └──────┬──────┘
                           │
        ┌──────────────────┼──────────────────┐
        │                  │                  │
        ▼                  ▼                  ▼
┌───────────────┐  ┌──────────────┐  ┌──────────────┐
│    utils/     │  │    data/     │  │   models/    │
└───────┬───────┘  └──────┬───────┘  └──────┬───────┘
        │                 │                 │
        └─────────────────┼─────────────────┘
                          │
        ┌─────────────────┼─────────────────┐
        │                 │                 │
        ▼                 ▼                 ▼
┌───────────────┐  ┌──────────────┐  ┌──────────────┐
│ execution/    │  │   risk/      │  │  strategies/  │
└───────┬───────┘  └──────┬───────┘  └──────┬───────┘
        │                 │                 │
        └─────────────────┼─────────────────┘
                          │
                          ▼
                   ┌──────────────┐
                   │ validation/  │
                   └──────────────┘
```

**Dependency Rules:**
1. `config/` - No dependencies
2. `utils/` - Only depends on `config/`
3. `data/`, `models/` - Depend on `utils/`, `config/`
4. `risk/` - Depends on `data/`, `utils/`
5. `execution/` - Depends on `data/`, `risk/`, `strategies/`
6. `strategies/` - Depends on `data/`, `risk/`, `models/`
7. `validation/` - Depends on all

---

## 6. File Migration Mapping

### 6.1 Strategies Module

| V3 File | V4 Module | Notes |
|---------|-----------|-------|
| `src/strike_selector.py` | `data/strike_selector.py` | Move data logic |
| `src/dte_selector.py` | `data/dte_selector.py` | Move data logic |
| `src/paper_trader.py` | `execution/paper_trader.py` | Extract execution logic |
| `src/position_monitor.py` | `data/position_repository.py` | Extract DB logic |
| - | `strategies/base_strategy.py` | NEW: Abstract base |
| - | `strategies/tasty_strategy.py` | NEW: Tasty strategy |
| `src/predict_binary_optimized.py` | `strategies/wheel_strategy.py` | Refactor |
| `src/train_v3_models.py` | `models/model_manager.py` | Model management |

---

### 6.2 Execution Module

| V3 File | V4 Module | Notes |
|---------|-----------|-------|
| `ib_connection_manager.py` | `execution/ib_client.py` | Refactor |
| `ib_error_handler.py` | `execution/ib_client.py` | Merge error handling |
| `combo_executor.py` | `execution/combo_orders.py` | Keep |
| `limit_order_walker.py` | `execution/limit_walker.py` | Keep |
| `src/scheduler.py` | `execution/scheduler.py` | Simplify |
| `src/v2_pipeline_integration.py` | `data/v2_interface.py` | Move to data/ |

---

### 6.3 Data Module

| V3 File | V4 Module | Notes |
|---------|-----------|-------|
| `src/price_fetcher.py` | `data/market_data_fetcher.py` | Refactor |
| `src/daily_prediction.py` | `models/model_manager.py` | Model logic |
| `src/model_engine.py` | `models/model_manager.py` | Merge |
| `src/generate_v3_targets.py` | `models/feature_manager.py` | Move |
| Multiple files | `data/database.py` | NEW: DB abstraction |
| Multiple files | `data/position_repository.py` | NEW: Position CRUD |
| Multiple files | `data/trade_repository.py` | NEW: Trade CRUD |

---

### 6.4 Risk Module

| V3 File | V4 Module | Notes |
|---------|-----------|-------|
| `correlation_manager.py` | `risk/correlation_manager.py` | Keep |
| `portfolio_greeks.py` | `risk/greeks_monitor.py` | Simplify |
| `assignment_risk_monitor.py` | `risk/assignment_risk.py` | Rename |
| `dynamic_position_sizing.py` | `risk/position_sizing.py` | Rename |
| `trailing_stop_manager.py` | `risk/trailing_stop.py` | Rename |
| `greeks_verifier.py` | `data/greeks_calculator.py` | Move to data/ |

---

### 6.5 Validation Module

| V3 File | V4 Module | Notes |
|---------|-----------|-------|
| `backtester.py` | `validation/backtester.py` | Keep |
| `paper_trading_validator.py` | `validation/paper_validator.py` | Rename |
| `walk_forward_validator.py` | `validation/walk_forward.py` | Rename |
| `probability_threshold_backtester.py` | `validation/threshold_optimizer.py` | Rename |
| `model_health_monitor.py` | `models/model_health_monitor.py` | Move |

---

### 6.6 Config Module

| V3 File | V4 Module | Notes |
|---------|-----------|-------|
| `mode_switcher.py` | `config/config_manager.py` | Merge |
| `config/config.yaml` | `config/default_config.yaml` | Template |
| - | `config/constants.py` | NEW: Extract constants |
| - | `config/config_manager.py` | NEW: Config management |

---

### 6.7 Utils Module

| V3 File | V4 Module | Notes |
|---------|-----------|-------|
| Multiple files | `utils/errors.py` | NEW: Exceptions |
| Multiple files | `utils/logging.py` | NEW: Logging setup |
| Multiple files | `utils/helpers.py` | NEW: Utilities |
| `slippage_model.py` | `utils/slippage.py` | Move |
| `feature_versioning.py` | `models/feature_manager.py` | Move |
| `feature_correlation_analyzer.py` | `models/feature_manager.py` | Merge |

---

### 6.8 Dashboard & Tests

| V3 File | V4 Module | Notes |
|---------|-----------|-------|
| `dashboard.py` | `dashboard/dashboard.py` | Keep |
| `scripts/view_positions.py` | `scripts/view_positions.py` | Keep |
| `examples/auto_reconnect_example.py` | `tests/test_execution.py` | Convert to test |

---

## 7. Implementation Order (Bottom-Up)

### Phase 1: Foundation (Week 1)

**Priority:** Highest (no dependencies)

1. **config/constants.py** - Extract all hardcoded values
2. **config/config_manager.py** - Config loading/saving
3. **utils/errors.py** - Custom exception classes
4. **utils/logging.py** - Logging setup
5. **utils/helpers.py** - Shared utilities
6. **data/database.py** - Database connection/context manager

**Testing:**
```python
from v4.config import ConfigManager
from v4.utils import setup_logging
from v4.data import Database

# Test imports work
# Test config loads
# Test DB connects
```

---

### Phase 2: Data Layer (Week 2)

**Priority:** High (foundations)

7. **data/position_repository.py** - Position CRUD
8. **data/trade_repository.py** - Trade CRUD
9. **data/market_data_fetcher.py** - Price fetching
10. **data/greeks_calculator.py** - Greeks calculations
11. **data/strike_selector.py** - Strike selection
12. **data/dte_selector.py** - DTE selection
13. **data/v2_interface.py** - V2 pipeline abstraction

**Testing:**
```python
from v4.data import PositionRepository, MarketDataFetcher

# Test CRUD operations
# Test price fetching
# Test calculations
```

---

### Phase 3: Models (Week 2-3)

**Priority:** High (depends on data)

14. **models/model_manager.py** - Model loading/prediction
15. **models/feature_manager.py** - Feature versioning
16. **models/model_health_monitor.py** - Health tracking

**Testing:**
```python
from v4.models import ModelManager

# Test model loads
# Test predictions work
# Test health checks
```

---

### Phase 4: Risk (Week 3)

**Priority:** Medium (depends on data)

17. **risk/correlation_manager.py** - Portfolio correlation
18. **risk/greeks_monitor.py** - Greeks exposure
19. **risk/assignment_risk.py** - Assignment detection
20. **risk/position_sizing.py** - Position sizing
21. **risk/trailing_stop.py** - Trailing stops

**Testing:**
```python
from v4.risk import CorrelationManager, GreeksMonitor

# Test risk calculations
# Test limit checks
```

---

### Phase 5: Strategies (Week 4)

**Priority:** Medium (depends on data, risk, models)

22. **strategies/base_strategy.py** - Abstract base class
23. **strategies/tasty_strategy.py** - Tasty implementation
24. **strategies/wheel_strategy.py** - Wheel implementation

**Testing:**
```python
from v4.strategies import TastyStrategy

strategy = TastyStrategy()
signal = strategy.generate_signal(prediction)
trade = strategy.create_trade(signal)
```

---

### Phase 6: Execution (Week 5)

**Priority:** Medium (depends on strategies)

25. **execution/ib_client.py** - IB connection wrapper
26. **execution/ib_reconnect.py** - Auto-reconnection
27. **execution/order_manager.py** - Order placement
28. **execution/combo_orders.py** - Combo orders
29. **execution/limit_walker.py** - Order walking
30. **execution/paper_trader.py** - Paper trading
31. **execution/trade_validator.py** - Trade validation
32. **execution/scheduler.py** - Task orchestration

**Testing:**
```python
from v4.execution import IBClient, OrderManager

# Test connection
# Test order placement (paper)
# Test scheduler
```

---

### Phase 7: Validation (Week 6)

**Priority:** Low (depends on everything)

33. **validation/backtester.py** - Backtesting
34. **validation/walk_forward.py** - Walk-forward
35. **validation/threshold_optimizer.py** - Optimization
36. **validation/paper_validator.py** - Validation

**Testing:**
```python
from v4.validation import Backtester

# Test backtest runs
# Compare with V3 results
```

---

### Phase 8: Migration & Testing (Week 7-8)

**Priority:** Final

37. **scripts/migrate_v3.py** - Migration script
38. **scripts/setup_v4.py** - Installation script
39. **tests/test_imports.py** - Import validation
40. **tests/test_database.py** - DB tests
41. **tests/test_strategies.py** - Strategy tests
42. **tests/test_execution.py** - Execution tests
43. **dashboard/dashboard.py** - Update imports

**Testing:**
- Full integration test
- Compare V3 vs V4 results
- Paper trading validation

---

## 8. Detailed Migration Steps

### 8.1 Pre-Migration Checklist

- [ ] Run full V3 test suite
- [ ] Document V3 behavior
- [ ] Back up V3 database
- [ ] Create V4 branch
- [ ] Set up V4 directory structure

---

### 8.2 Migration Script Template

```python
# scripts/migrate_v3.py

def migrate_database():
    """Migrate V3 database to V4 schema."""
    # 1. Backup V3 database
    # 2. Create V4 database
    # 3. Migrate tables
    # 4. Validate migration
    pass

def migrate_config():
    """Migrate V3 config to V4 format."""
    # 1. Load V3 config
    # 2. Transform to V4 format
    # 3. Save V4 config
    # 4. Validate
    pass

def migrate_models():
    """Migrate V3 models to V4 structure."""
    # 1. Copy models to V4
    # 2. Update model metadata
    # 3. Test model loading
    pass

def run_migration():
    """Run full migration."""
    print("Migrating V3 to V4...")
    migrate_database()
    migrate_config()
    migrate_models()
    print("Migration complete!")
```

---

### 8.3 Validation Criteria

**After each phase, verify:**

1. ✅ All imports work
2. ✅ No circular dependencies
3. ✅ Config loads correctly
4. ✅ Database operations work
5. ✅ Models make predictions
6. ✅ Strategies generate signals
7. ✅ IB connection works
8. ✅ Orders execute (paper)
9. ✅ Risk checks work
10. ✅ Validation tests pass

---

## 9. Benefits of Refactoring

### 9.1 Maintainability

- **Clear module boundaries** - Easy to find code
- **Single responsibility** - Each file has one purpose
- **Type hints** - Better IDE support
- **Consistent patterns** - Easier to understand

### 9.2 Testability

- **Dependency injection** - Easy to mock
- **Small modules** - Easy to unit test
- **No god classes** - Testable components
- **Clear interfaces** - Known contracts

### 9.3 Extensibility

- **Strategy pattern** - Easy to add strategies
- **Plugin architecture** - Add modules without changing core
- **Abstract bases** - Clear extension points
- **Loose coupling** - Change one module without affecting others

### 9.4 Performance

- **Connection pooling** - Reuse DB connections
- **Model caching** - Don't reload models
- **Lazy loading** - Load only what's needed
- **Async where needed** - IB operations

---

## 10. Risks & Mitigation

### Risk 1: Breaking Changes

**Mitigation:**
- Keep V3 working during V4 development
- Run V3 and V4 in parallel
- Compare results before switching

### Risk 2: Data Loss

**Mitigation:**
- Backup V3 database before migration
- Test migration on copy
- Validate all data migrated

### Risk 3: Regression Bugs

**Mitigation:**
- Comprehensive test suite
- Compare V3 vs V4 outputs
- Paper trading before live

### Risk 4: Longer Development

**Mitigation:**
- Phased approach (8 weeks)
- Reuse tested V3 code
- Stop at any phase if needed

---

## 11. Success Criteria

V4 is successful when:

- [ ] All V3 features work in V4
- [ ] Code coverage > 80%
- [ ] No circular dependencies
- [ ] All modules have type hints
- [ ] All constants in config
- [ ] No duplicated code
- [ ] Integration tests pass
- [ ] Paper trading matches V3 results
- [ ] Easy to add new strategies
- [ ] Documentation complete

---

## 12. Next Steps

1. **Review this plan** - Get feedback
2. **Create V4 branch** - Start fresh
3. **Set up structure** - Create directories
4. **Implement Phase 1** - Foundations
5. **Test imports** - Verify structure
6. **Continue phases** - Bottom-up implementation
7. **Migrate & test** - Full validation
8. **Deploy V4** - Replace V3

---

**Status:** ✅ Plan Complete
**Next:** Create V4 directory structure
**Timeline:** 8 weeks (with testing)
**Priority:** High - V3 technical debt accumulation

