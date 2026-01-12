# V4 Trading Bot System

**Clean Architecture Options Trading Bot**

A modular, extensible options trading system with machine learning predictions, clean separation of concerns, and comprehensive risk management.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Features](#features)
- [Installation](#installation)
- [Configuration](#configuration)
- [Quick Start](#quick-start)
- [Strategies](#strategies)
- [Development](#development)
- [Testing](#testing)
- [Migration from V3](#migration-from-v3)
- [Contributing](#contributing)

---

## Overview

V4 is a complete rewrite of the trading bot with clean architecture principles:

- **Modular Design**: Each layer is independent and testable
- **Dependency Injection**: All components accept dependencies, not create them
- **Type Safety**: Full type hints throughout the codebase
- **Signal-Based**: Strategies return signals, not execute trades
- **Multi-Strategy**: Support for wheel, binary prediction, and cluster strategies

### Key Improvements Over V3

| V3 Issue | V4 Solution |
|----------|-------------|
| Duplicated code in 15 files | Repository pattern in `data/storage.py` |
| Hardcoded values everywhere | Centralized config in `config/` |
| God classes (250+ lines) | Single responsibility per module |
| No type hints | 100% type coverage |
| Tight coupling to ib_async | Dependency injection with mocks |
| Mixed concerns | Clear layer separation |

---

## Architecture

### System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Trading Bot V4                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                    Strategies Layer                      │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │  │
│  │  │   Wheel      │  │    Binary    │  │   Cluster    │  │  │
│  │  │   Strategy   │  │  Prediction  │  │   Strategy   │  │  │
│  │  └──────────────┘  └──────────────┘  └──────────────┘  │  │
│  │                                                           │  │
│  │  analyze() → signals (no trading logic)                   │  │
│  └──────────────────────────────────────────────────────────┘  │
│                              ↓                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                    Execution Layer                       │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │  │
│  │  │    Trade     │  │    Order     │  │     Risk     │  │  │
│  │  │   Executor   │  │   Manager    │  │   Manager    │  │  │
│  │  └──────────────┘  └──────────────┘  └──────────────┘  │  │
│  │  ┌──────────────┐                                        │  │
│  │  │   IB Conn    │                                        │  │
│  │  │   Manager    │                                        │  │
│  │  └──────────────┘                                        │  │
│  └──────────────────────────────────────────────────────────┘  │
│                              ↓                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                      Data Layer                          │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │  │
│  │  │  Market      │  │   Option     │  │  Position    │  │  │
│  │  │    Data      │  │    Chain     │  │   Tracker    │  │  │
│  │  └──────────────┘  └──────────────┘  └──────────────┘  │  │
│  │  ┌──────────────┐  ┌──────────────┐                     │  │
│  │  │    Trade     │  │   Position   │                     │  │
│  │  │ Repository   │  │  Repository  │                     │  │
│  │  └──────────────┘  └──────────────┘                     │  │
│  └──────────────────────────────────────────────────────────┘  │
│                              ↑                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                     Utils Layer                          │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │  │
│  │  │  Validators  │  │ Calculations │  │  Formatters  │  │  │
│  │  └──────────────┘  └──────────────┘  └──────────────┘  │  │
│  │  ┌──────────────┐  ┌──────────────┐                     │  │
│  │  │  Errors      │  │   Logging    │                     │  │
│  │  └──────────────┘  └──────────────┘                     │  │
│  └──────────────────────────────────────────────────────────┘  │
│                              ↑                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                     Config Layer                         │  │
│  │  ┌──────────────┐  ┌──────────────┐                     │  │
│  │  │   Constants  │  │    Config    │                     │  │
│  │  │              │  │    Loader    │                     │  │
│  │  └──────────────┘  └──────────────┘                     │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### Module Structure

```
v4/
├── config/              # Configuration management
│   ├── constants.py     # All hardcoded values
│   └── loader.py        # Config loading with YAML/env support
│
├── utils/               # Shared utilities
│   ├── errors.py        # Custom exception hierarchy
│   ├── logging_setup.py # Structured logging
│   ├── validators.py    # Input validation
│   ├── calculations.py  # Math & Greeks
│   └── formatters.py    # Display formatting
│
├── data/                # Data handling
│   ├── market_data.py   # Market data caching & fetching
│   ├── option_chain.py  # Option chain management
│   ├── portfolio.py     # Position tracking
│   └── storage.py       # Database repositories
│
├── execution/           # Trade execution
│   ├── ib_connection.py # IB connection lifecycle
│   ├── order_manager.py # Order placement
│   ├── risk_manager.py  # Pre-trade risk checks
│   └── executor.py      # Trade coordination
│
├── strategies/          # Trading strategies
│   ├── base_strategy.py # Abstract base class
│   ├── wheel_strategy.py # Cash-secured puts
│   ├── binary_prediction_strategy.py # ML-based
│   ├── cluster_strategy.py # Regime detection
│   └── strategy_factory.py # Factory pattern
│
├── tests/               # Validation & tests
│   └── test_imports.py  # Import validation
│
└── scripts/             # Setup & migration
```

---

## Features

### Implemented

- ✅ **Configuration System**: YAML, environment variables, defaults
- ✅ **Utilities Layer**: Validators, calculations, formatters, errors
- ✅ **Data Layer**: Market data, option chains, position tracking, storage
- ✅ **Execution Layer**: IB connection, order management, risk checks
- ✅ **Strategy Layer**: Base class + 3 production strategies
- ✅ **Strategy Factory**: Easy strategy instantiation

### Planned (See REFACTOR_PLAN.md)

- ⏳ **Models Layer**: ML model management
- ⏳ **Risk Layer**: Advanced risk monitoring
- ⏳ **Validation Layer**: Backtesting & optimization
- ⏳ **Dashboard**: Streamlit UI

---

## Installation

### Prerequisites

- Python 3.9+
- Interactive Brokers account (for live trading)
- IB Gateway or TWS installed

### Install from Source

```bash
# Clone repository
cd /home/bigballs/project/bot/v4

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install in development mode
pip install -e .
```

### Dependencies

**Core Dependencies:**
- `ib-async` - Interactive Brokers API
- `pandas` - Data manipulation
- `numpy` - Numerical computing
- `scipy` - Statistical functions
- `pyyaml` - Configuration files

**ML Dependencies:**
- `scikit-learn` - Machine learning
- `xgboost` - Gradient boosting
- `joblib` - Model serialization
- `hdbscan` - Clustering algorithm

**Database:**
- `sqlalchemy` - Database ORM

**Development (requirements-dev.txt):**
- `pytest` - Testing framework
- `pytest-asyncio` - Async test support
- `pytest-cov` - Coverage reporting
- `black` - Code formatting
- `isort` - Import sorting
- `mypy` - Type checking
- `flake8` - Linting

---

## Configuration

### Environment Variables

Create a `.env` file in the project root (see `.env.example`):

```bash
# IB Connection
IB_HOST=127.0.0.1
IB_PORT=4002  # 4002 for paper, 7497 for live
IB_CLIENT_ID=1
IB_CONNECT_TIMEOUT=30

# Database
DB_PATH=./data/trading.db

# Logging
LOG_LEVEL=INFO
LOG_DIR=./logs

# Trading Parameters
MAX_POSITIONS=3
CAPITAL_PER_TRADE=1000
MIN_PROBABILITY_THRESHOLD=0.70
```

### YAML Configuration (Optional)

Create `config.yaml`:

```yaml
ib:
  host: 127.0.0.1
  port: 4002
  client_id: 1
  connect_timeout: 30

trading:
  max_positions: 3
  capital_per_trade: 1000
  max_daily_trades: 10

strategy:
  dte_min: 30
  dte_max: 45
  dte_target: 45
  dte_exit: 5
  min_probability_threshold: 0.70

risk:
  max_total_delta: 100
  max_total_theta: -50
  max_correlated_positions: 2
  correlation_threshold: 0.7
```

### Loading Configuration

```python
from v4.config.loader import load_config

# Load with automatic precedence: defaults → YAML → env vars
config = load_config()

# Access parameters
print(config.ib.port)  # 4002
print(config.trading.max_positions)  # 3
print(config.strategy.min_probability_threshold)  # 0.70
```

---

## Quick Start

### Basic Strategy Usage

```python
from v4.config.loader import load_config
from v4.strategies import create_strategy

# Load configuration
config = load_config()

# Create strategy
strategy = create_strategy('wheel_strategy', config)

# Prepare market data
market_data = {
    'symbol': 'QQQ',
    'price': 450.0,
    'quality_score': 85,
    'option_chain': {
        'puts': [
            {'strike': 440, 'dte': 45, 'bid': 1.50, 'delta': -0.30}
        ]
    }
}

# Generate signals
signals = strategy.analyze(market_data)

# Process signals
for signal in signals:
    print(f"{signal.symbol}: {signal.reason}")
    if signal.trade_signal:
        trade = signal.trade_signal
        print(f"  Action: {trade.action.value}")
        print(f"  Strike: ${trade.strike}")
        print(f"  Premium: ${trade.premium:.2f}")
        print(f"  Quantity: {trade.quantity}")
```

### Using the Factory

```python
from v4.strategies import StrategyFactory

factory = StrategyFactory(config)

# List available strategies
print(factory.list_strategies())
# ['binary_prediction_strategy', 'cluster_strategy', 'wheel_strategy']

# Create with custom parameters
strategy = factory.create(
    'wheel_strategy',
    target_delta=-0.30,
    min_premium=0.50
)

# Get strategy info
info = factory.get_strategy_info('wheel_strategy')
print(info['description'])
```

### Execution Example

```python
from v4.execution import IBConnection, TradeExecutor, TradeParams

# Connect to IB
ib_conn = IBConnection(config)
await ib_conn.connect()

# Create executor
executor = TradeExecutor(ib_conn, config)

# Execute trade
trade_params = TradeParams(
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

result = await executor.execute_trade(trade_params)

if result.success:
    print(f"Trade executed: {result.trade_id}")
else:
    print(f"Trade failed: {result.message}")
```

---

## Strategies

### 1. Wheel Strategy

**Classic cash-secured put strategy**

Generates income by selling puts on quality underlyings.

**Parameters:**
- `target_delta`: Target delta for strike selection (default: -0.30)
- `min_premium`: Minimum premium to accept (default: $0.50)
- `max_dte`: Maximum DTE (default: 45 days)
- `min_dte`: Minimum DTE (default: 30 days)

**Entry Conditions:**
- Quality score ≥ 70
- Adequate premium available
- Strike OTM with target delta
- Sufficient DTE

**Usage:**

```python
from v4.strategies import WheelStrategy

strategy = WheelStrategy(
    config,
    target_delta=-0.30,
    min_premium=0.50,
    max_dte=45
)

signals = strategy.analyze(market_data)
```

### 2. Binary Prediction Strategy

**XGBoost binary classifier with probability zones**

Uses ML to predict market direction with probability zones.

**Probability Zones:**
- `P(UP) ≥ 0.70`: SELL_PUT (strong bullish)
- `P(UP) ≤ 0.30`: SELL_CALL (strong bearish)
- `0.40 ≤ P(UP) ≤ 0.60`: IRON_CONDOR (sideways, 72% accuracy!)
- Else: NO_TRADE (low confidence)

**Parameters:**
- `model_path`: Path to trained model (.pkl)
- `min_confidence`: Minimum probability (default: 0.70)
- `use_optimized_zones`: Use optimized zones (default: True)

**Usage:**

```python
from v4.strategies import BinaryPredictionStrategy

strategy = BinaryPredictionStrategy(
    config,
    model_path='models/binary_model.pkl',
    min_confidence=0.70
)

signals = strategy.analyze(market_data)
```

### 3. Cluster Strategy

**HDBSCAN clustering-based regime detection**

Identifies market regimes using clustering and trades based on historical outcomes.

**Parameters:**
- `rules_path`: Path to cluster rules JSON
- `cluster_model_path`: Path to HDBSCAN model (optional)
- `min_cluster_size`: Minimum samples for reliable cluster (default: 30)
- `min_relative_prob`: Minimum relative probability (default: 1.15)

**Usage:**

```python
from v4.strategies import ClusterStrategy

strategy = ClusterStrategy(
    config,
    rules_path='cluster_rules.json',
    min_relative_prob=1.15
)

signals = strategy.analyze(market_data)
```

---

## Development

### Setting Up Development Environment

```bash
# Install development dependencies
pip install -r requirements-dev.txt

# Install pre-commit hooks (optional)
pre-commit install

# Run type checking
mypy v4/

# Run linting
flake8 v4/

# Format code
black v4/
isort v4/
```

### Project Structure Guidelines

**Each module should:**
- Have a clear purpose (single responsibility)
- Use dependency injection (not create dependencies)
- Have full type hints
- Include comprehensive docstrings
- Be independently testable

**Adding a New Strategy:**

1. Inherit from `AbstractStrategy`
2. Implement `analyze()` method
3. Return `Signal` objects
4. Register in `strategy_factory.py`

Example:

```python
from v4.strategies.base_strategy import AbstractStrategy, Signal, TradeSignal, TradeAction

class MyStrategy(AbstractStrategy):
    """My custom strategy."""

    def __init__(self, config, **kwargs):
        super().__init__(config)
        self.name = "MyStrategy"
        self.description = "Custom trading logic"
        # Add your parameters

    def analyze(self, market_data, positions=None):
        # Generate signals based on market_data
        signals = []

        # Your logic here

        return signals
```

### Running Tests

```bash
# Import validation test
python3 v4/tests/test_imports.py

# Unit tests (when implemented)
pytest v4/tests/

# With coverage
pytest --cov=v4 --cov-report=html v4/tests/
```

---

## Testing

### Import Validation

Verify all modules can be imported:

```bash
python3 v4/tests/test_imports.py
```

Expected output:
```
✓ Directory structure valid
✓ X modules passing
✗ Y modules not yet implemented (expected during development)
```

### Test Coverage

When tests are implemented:

```bash
pytest --cov=v4 --cov-report=html
open htmlcov/index.html
```

---

## Migration from V3

See [MIGRATION.md](MIGRATION.md) for detailed migration guide.

### Key Changes

**Configuration:**
- V3: Hardcoded values scattered throughout
- V4: Centralized in `config/` with YAML support

**Strategies:**
- V3: Monolithic files with mixed concerns
- V4: Clean classes with signal-based architecture

**Execution:**
- V3: Direct IB calls in strategy code
- V4: Separate execution layer with risk checks

**Data Access:**
- V3: Duplicated DB code in 15 files
- V4: Repository pattern in `data/storage.py`

### Migration Steps

1. **Review architecture**: Read ARCHITECTURE.md
2. **Update configuration**: Migrate hardcoded values to config
3. **Refactor strategies**: Inherit from AbstractStrategy
4. **Update imports**: Change to v4 package structure
5. **Test thoroughly**: Run import tests and validate

---

## Contributing

### Code Style

- Use `black` for formatting
- Use `isort` for import sorting
- Follow PEP 8 guidelines
- Add type hints to all functions
- Write comprehensive docstrings

### Commit Messages

Use conventional commit format:

```
feat: add new cluster strategy
fix: resolve IB connection timeout
docs: update README with examples
test: add unit tests for validators
refactor: simplify config loading
```

### Pull Request Process

1. Create feature branch
2. Make changes with tests
3. Run tests and linting
4. Update documentation
5. Submit PR with description

---

## Documentation

- **README.md** (this file): Overview and quick start
- **ARCHITECTURE.md**: Detailed architecture and design
- **MIGRATION.md**: V3 to V4 migration guide
- **REFACTOR_PLAN.md**: Original refactoring plan

---

## Performance

### Current Import Test Results

```
Total modules: 42
Passed: 29 ✓ (69.0%)
Failed: 13 ✗ (not yet implemented)

Implemented:
- config: 3/3 modules
- utils: 6/6 modules
- data: 4/4 modules
- execution: 4/4 modules
- strategies: 5/5 modules
- validation: 1/5 modules
```

---

## License

Proprietary - Private trading system

---

## Support

For issues or questions:
1. Check documentation (README.md, ARCHITECTURE.md)
2. Review test files for examples
3. Check V3 implementation for reference

---

**Last Updated:** 2026-01-11
**Version:** 4.0.0
**Status:** Active Development
