# Wheel Strategy Trading System

A quantitative **Wheel Strategy** trading system with four specialized agents that work together to identify, filter, and size options trades.

## Overview

The Wheel Strategy is an options selling strategy that:
- Sells cash-secured puts on quality stocks
- Collects premium income
- Gets assigned on stocks you want to own anyway
- Sells covered calls to generate more income

This system automates the Wheel Strategy using institutional-grade techniques:
- **Quality filtering** (QMJ - Quality Minus Junk)
- **VRP harvesting** (Volatility Risk Premium)
- **Kelly Criterion** position sizing
- **VIX-aware** regime detection

---

## Architecture

```
Input: Market (All tradeable stocks with options)
    │
    ▼
┌───────────────────────────────────────────────────────────────┐
│  STEP 0: UNIVERSE CONSTRUCTOR (Agent 0)                      │
│  - IB Scanner API for server-side filtering                   │
│  - Filters: Liquidity, IV range, market cap                   │
│  Output: ~100-200 quality candidates                          │
└───────────────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────────────┐
│  STEP 1: SELECTION ENGINE (Agent 1)                          │
│  - QMJ scoring (Profitability + Safety + Growth)              │
│  - Momentum filter (price > 200MA, ROC > 0)                   │
│  Output: Top 20-50 qualified stocks                           │
└───────────────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────────────┐
│  STEP 2: VOLATILITY DESK (Agent 2)                           │
│  - Calculate VRP (IV - RV)                                   │
│  - VIX Rank for regime detection                             │
│  - Delta optimization (0.15-0.30)                            │
│  Output: Trade candidates with strikes/expiries              │
└───────────────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────────────┐
│  STEP 3: MATH CORE (Agent 3)                                 │
│  - Kelly Criterion position sizing                           │
│  - Fractional Kelly (0.25) for negative skew                 │
│  - VIX-based scaling                                          │
│  - Correlation monitoring                                     │
│  Output: Final positions with sizes                           │
└───────────────────────────────────────────────────────────────┘
    │
    ▼
┌───────────────────────────────────────────────────────────────┐
│  STEP 4: EXECUTION                                            │
│  - Submit sell-to-open put orders via IB API                 │
│  - Monitor positions for assignment or expiry                │
└───────────────────────────────────────────────────────────────┘
```

---

## Files

### Core Agents

| File | Agent | Purpose |
|------|-------|---------|
| `universe_constructor.py` | Agent 0 | Asset selection using IB Scanner API |
| `selection_engine.py` | Agent 1 | QMJ scoring + momentum filtering |
| `volatility_desk.py` | Agent 2 | VRP calculation + delta optimization |
| `math_core.py` | Agent 3 | Kelly Criterion position sizing |
| `wheel_strategy.py` | Orchestrator | Complete pipeline integration |

### Support Modules

| File | Purpose |
|------|---------|
| `tws_data_fetcher.py` | IB data fetching (extended for options & fundamentals) |
| `vrp_analyzer.py` | VRP calculation, VIX Rank |
| `qmj_scorer.py` | Quality Minus Junk scoring |
| `wheel_universe.py` | Universe construction |

---

## Quick Start

### 1. Run Complete Pipeline

```python
from wheel_strategy import WheelStrategy

# Initialize with your portfolio value
strategy = WheelStrategy(
    portfolio_value=100_000,  # $100,000
    tws_port=7496
)

# Run complete pipeline
positions = strategy.run_pipeline()

# Execute trades (dry run by default)
strategy.execute_trades(positions, dry_run=True)
```

### 2. Run Individual Agents

```python
from ib_async import IB
from universe_constructor import UniverseConstructor
from selection_engine import SelectionEngine
from volatility_desk import VolatilityDesk
from math_core import MathCore

# Connect to IB
ib = IB()
ib.connect('127.0.0.1', 7496, clientId=1)

# Build universe
constructor = UniverseConstructor(ib)
universe = constructor.build_universe()

# Screen stocks
engine = SelectionEngine()
qualified = engine.screen_universe(universe['individual_stocks'], top_n=20)

# Analyze VRP
desk = VolatilityDesk()
candidates = desk.analyze_trade_candidates(qualified['symbol'].tolist())

# Size positions
math_core = MathCore(portfolio_value=100_000)
positions = math_core.calculate_position_sizes(candidates)
```

---

## Key Features

### Agent 0: Universe Constructor
- **IB Scanner API**: Server-side filtering (fast, stable)
- **Filters**:
  - Options volume > 1,000
  - Open interest > 1,000
  - Price ≥ $50
  - IV 15% - 60%
  - Market cap ≥ $2B
- **Result**: ~100-200 quality candidates (not ULTY!)

### Agent 1: Selection Engine
- **QMJ Scoring**: Profitability + Safety + Growth
- **Momentum Filter**: Price > 200MA AND 12-month ROC > 0
- **Risk Classification**: Index vs. Individual stock
- **Result**: Top 20-50 qualified stocks

### Agent 2: Volatility Desk
- **VRP Calculation**: IV - RV (edge identification)
- **VIX Rank**: 0-100 scale (regime detection)
- **Delta Optimization**:
  - Low VIX: 0.15 delta (conservative)
  - Med VIX: 0.20 delta (balanced)
  - High VIX: 0.25 delta (aggressive)
- **DTE Selection**:
  - High VIX: 30 days (capture inflated premiums)
  - Low VIX: 45 days (standard)

### Agent 3: Math Core
- **Kelly Criterion**: Growth-optimal position sizing
- **Fractional Kelly**: 0.25x (conservative for options)
- **VIX Scaling**:
  - VIX Rank > 80: 1.5x position size
  - VIX Rank 50-80: 1.0x position size
  - VIX Rank < 50: 0.5x position size
- **Correlation Check**: Rejects positions >70% correlated
- **Max Position**: 20% of portfolio

---

## Database Tables

```sql
-- Universe cache
CREATE TABLE wheel_universe (
    symbol TEXT PRIMARY KEY,
    category TEXT,  -- 'index', 'sector_etf', 'individual_stock'
    is_active BOOLEAN,
    last_updated DATETIME
);

-- QMJ scores
CREATE TABLE qmj_scores (
    symbol TEXT,
    qmj_score REAL,
    profitability REAL,
    safety REAL,
    growth REAL,
    timestamp DATETIME
);

-- VRP history
CREATE TABLE vrp_history (
    symbol TEXT,
    dte INTEGER,
    iv REAL,
    rv REAL,
    vrp REAL,
    vix_rank REAL,
    timestamp DATETIME
);

-- Trade candidates
CREATE TABLE trade_candidates (
    symbol TEXT,
    strike REAL,
    dte INTEGER,
    delta REAL,
    premium REAL,
    vrp REAL,
    expected_return REAL,
    risk_score REAL,
    timestamp DATETIME
);

-- Positions
CREATE TABLE wheel_positions (
    symbol TEXT,
    strike REAL,
    quantity INTEGER,
    position_size REAL,
    kelly_fraction REAL,
    premium_collected REAL,
    status TEXT,  -- 'pending', 'open', 'assigned', 'expired'
    entry_date DATETIME,
    exit_date DATETIME,
    outcome REAL
);
```

---

## Example Output

```
================================================================================
WHEEL STRATEGY PIPELINE - STARTING
================================================================================

🔍 Step 0: Universe Constructor - Building tradeable universe...
   ✅ IB Scanner returned 150 pre-filtered symbols
   ✅ Universe built: 150 symbols
      - Indices: 6
      - Sector ETFs: 9
      - Individual stocks: 135

🔄 Step 1: Selection Engine - Screening 150 symbols...
   Progress: 10/150 symbols analyzed
   Progress: 20/150 symbols analyzed
   ...
   ✅ Qualified 25 stocks from 150 candidates
      Avg QMJ score: 0.687
      All passed momentum filter: True

📊 Step 2: Volatility Desk - Analyzing VRP...
   VIX Rank: 65.0/100
   Regime: medium
   Target Delta: 0.20
   Target DTE: 45 days
   Progress: 5/25 symbols analyzed
   ...
   ✅ Found 18 trade candidates

================================================================================
VOLATILITY DESK - TOP TRADE CANDIDATES
================================================================================

Symbol    Strike    DTE  Delta Premium   VRP     IV     RV  ExpRet  Risk
------------------------------------------------------------------------------------------
AAPL       150.00    45   0.20    $2.75  5.25%  25.50%  20.25%   3.15%  0.45
MSFT       380.00    45   0.19    $3.20  4.80%  24.00%  19.20%   2.88%  0.42
SPY        450.00    45   0.21    $1.85  3.50%  18.50%  15.00%   2.10%  0.30
...

🧮 Step 3: Math Core - Calculating position sizes...
   Base Kelly: 4.50%
   Fractional Kelly: 1.12%
   VIX-Adjusted Kelly: 1.12%
   ✅ Sized 18 positions

📊 Portfolio Heat Analysis:
   Total exposure: $85,000.00 / $100,000.00 (85.0%)
   Total delta: -3.60
   ✅ Portfolio heat within acceptable range

================================================================================
MATH CORE - POSITION SIZES
================================================================================

Total Positions: 18
Total Capital Allocated: $85,000.00
Total Premium Collected: $4,250.00
Portfolio Utilization: 85.0%

Symbol    Strike    DTE  Qty    Position     Kelly    Premium   Delta  ExpRet
------------------------------------------------------------------------------------------
AAPL       150.00    45    2    $10,000.00   1.12%     $550.00   -0.40   3.15%
MSFT       380.00    45    1    $10,000.00   1.12%     $320.00   -0.19   2.88%
SPY        450.00    45    2    $10,000.00   1.12%     $370.00   -0.42   2.10%
...

================================================================================
WHEEL STRATEGY PIPELINE - COMPLETE
================================================================================

✅ Pipeline complete!
   Generated 18 trade(s)
   Total premium: $4,250.00
   Total capital: $85,000.00
```

---

## Configuration

### Thresholds

```python
# Universe Constructor
MIN_PRICE = 50
MIN_MARKET_CAP = 2_000_000_000  # $2B
MIN_IV = 0.15  # 15%
MAX_IV = 0.60  # 60%

# Selection Engine
QMJ_THRESHOLD_INDEX = 0.30
QMJ_THRESHOLD_STOCK = 0.50

# Volatility Desk
VRP_THRESHOLD = 0.02  # 2% minimum edge
DELTA_TARGETS = {'low': 0.15, 'medium': 0.20, 'high': 0.25}
DTE_TARGETS = {'low': 45, 'medium': 45, 'high': 30}

# Math Core
FRACTIONAL_KELLY = 0.25
MAX_POSITION_PCT = 0.20  # 20%
```

---

## Requirements

```
ib_async
numpy
pandas
```

---

## Next Steps

1. **Test Individual Agents**: Run each agent separately to verify functionality
2. **Backtesting**: Implement backtesting framework to validate edge
3. **Dashboard**: Add Flask dashboard views for monitoring
4. **Paper Trading**: Test with paper trading account before live
5. **Position Monitoring**: Add monitoring for assignment/exits

---

## Disclaimer

This system is for educational purposes. Options trading involves substantial risk of loss. Past performance is not indicative of future results. Always test thoroughly before trading with real money.
