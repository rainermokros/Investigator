# Project: V4 Trading Bot

## Vision

Build a robust automated options trading system for ETFs using machine learning predictions, with IB API integration that respects rate limits and executes trades transactionally.

## Scope

**In Scope:**
- IB API interface using `ib_async` with global connection manager and rate limit awareness
- Three core strategies: Iron Condor, Call Spread, Put Spread
- ML models for entry/exit signals with position sizing, stop loss, take profit, trailing stop
- Data collection system for 70+ ETFs with market data (price, bid, ask, volume, IV, Greeks)
- Central SQLite database (`db/sentiment_data.db`) for all data persistence
- Transactional trade execution (all-or-nothing, no partial fills)

**Out of Scope:**
- Stocks (only ETFs)
- Real-time UI/dashboard (phase 2)
- Backtesting engine (phase 2)
- Multi-account support

## Core Value

> **Automated options trading with ML-driven signals and robust risk management**

## Stack

**Backend:**
- Python 3.10+
- ib_async (IB API library)
- asyncio (async I/O)
- XGBoost (ML models)

**Data:**
- SQLite (central database at `db/sentiment_data.db`)
- pandas (data manipulation)
- numpy (numerical computing)

**Strategies:**
- Iron Condor (sideways market)
- Call Spread (bearish)
- Put Spread (bullish)

## Architecture

```
v4/
├── execution/
│   ├── ib_connection.py      # Global connection manager (rate-limited)
│   ├── order_manager.py       # Transactional order execution
│   └── risk_manager.py        # Position-level risk checks
├── strategies/
│   ├── iron_condor_strategy.py
│   ├── call_spread_strategy.py
│   ├── put_spread_strategy.py
│   └── strategy_manager.py    # Orchestrates all strategies
├── ml/
│   ├── feature_collector.py   # Collect 24 legs of daily data
│   ├── data_recollector.py    # Recollect 10-min data
│   ├── prediction_engine.py   # ML inference for entry/exit
│   └── position_sizer.py      # ML-based position sizing
├── data/
│   ├── etf_universe.py        # Manage 70+ ETF list
│   ├── market_data_collector.py # IB data fetching
│   └── storage.py             # Central SQLite DB operations
└── config/
    └── rate_limits.py         # IB API rate limit configuration
```

## Key Decisions

| Decision | Rationale | Date |
|----------|-----------|------|
| Central SQLite DB | Single source of truth, easier to manage than multiple DBs | 2025-01-13 |
| All-or-nothing execution | Avoids partial fill risk, ensures strategy integrity | 2025-01-13 |
| 24-leg daily data collection | Captures full option chain for ML features | 2025-01-13 |
| 10-minute recollection | Tracks intraday changes for dynamic adjustments | 2025-01-13 |
| Pre-market data collection | Avoids trading delays, ensures fresh predictions | 2025-01-13 |

## IB API Rate Limits

**Critical Error Codes:**
- Error 321: "Request pacing violation"
- Error 162: "Historical Market Data Service error message: Too many requests"
- Error 200: "No security definition found" (excessive symbol requests)

**Best Practices:**
- Add delays between rapid requests (`time.sleep(0.1)`)
- Reuse connections (don't reconnect repeatedly)
- Batch requests where possible
- Monitor errors in `error()` callback
- Use paper trading for testing

## Requirements

### 1. IB API Interface (Phase 1)
- Global connection manager with connection pooling
- Rate limiter to prevent errors 321, 162, 200
- Transactional order execution (atomic operations)
- Error recovery and automatic reconnection
- Request queue with pacing delays

### 2. Strategy System (Phase 2)
- Iron Condor strategy implementation
- Call Spread strategy implementation
- Put Spread strategy implementation
- Strategy selection based on ML signals
- Strike price selection (delta-based)
- Entry/exit price management
- DTE (Days to Expiration) management
- Position size calculation
- Margin requirement tracking

### 3. ML System (Phase 3)
- Collect 24 legs of option chain data daily
- Recollect 10-minute data (price, bid, ask, volume, IV, Greeks)
- Entry signal generation
- Exit signal generation
- Position size prediction
- Stop loss calculation
- Take profit calculation
- Trailing stop adjustment

### 4. Data Collection (Phase 4)
- 70+ ETF universe management
- Pre-market data collection (before market open)
- Feature engineering for ML
- Data validation and quality checks
- Historical data storage

### 5. Central Database (Phase 5)
- Single SQLite database at `db/sentiment_data.db`
- Trades table
- Positions table
- Market data table
- ML features table
- Predictions table
- ETF universe table

## Constraints

- Must respect IB API rate limits
- Must use paper trading for initial testing
- All trades must be transactional (no partial fills)
- Data collection must complete before market open
- Database must support concurrent reads

## Success Criteria

- System runs daily without manual intervention
- Zero IB API rate limit errors
- All trades execute atomically (no partial fills)
- ML models generate signals for all 70+ ETFs
- Database maintains data integrity
- System recovers from connection failures

## Non-Goals

- Real-time dashboard (deferred to future milestone)
- Backtesting engine (deferred to future milestone)
- Multi-account support (not in scope)
- Options other than Iron Condor, Call Spread, Put Spread

## Open Questions

1. **ML Model Training**: Where will the ML models be trained? (separate training pipeline?)
2. **70+ ETF List**: Do we have a definitive list, or should we discover dynamically?
3. **Position Sizing Logic**: What's the formula for ML-based position sizing?
4. **Stop Loss/Take Profit**: Are these ML-predicted or rule-based?
