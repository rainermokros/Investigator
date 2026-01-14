# Phase 8 Discovery: KPI Dashboard with Streamlit

**Date:** 2026-01-14
**Phase:** 8 - KPI Dashboard
**Depth:** Level 1 (Quick Verification - confirm data structure, existing patterns)

---

## Purpose

Verify available data views and structure for Streamlit KPI dashboard implementation.

---

## Discovery Questions

### 1. What data views exist for monitoring?

**Findings:**

**Database Tables and Views:**
- `last_updates` - View showing last update timestamp per symbol/data type
  ```sql
  CREATE VIEW last_updates AS
      SELECT
          symbol,
          what_to_show,
          sec_type,
          SUBSTRING(MAX(date),1,19) as last_update
      FROM market_data
      GROUP BY symbol, what_to_show, sec_type
  ```

- `daily_predictions` - ML predictions with probabilities
  - Fields: id, date, model_id, symbol, probabilities (JSON array), predicted_class, confidence
  - Contains: SPY, QQQ, IWM predictions with UP/DOWN probabilities

- `strategy_executions` - Strategy execution records
  - Fields: id, execution_date, symbol, ml_probability, strategy_type, oca_group, total_premium, status
  - Strategy types: CALL_SPREAD, PUT_SPREAD, IRON_CONDOR (implied)
  - Status values: OPEN, CLOSED

- `option_legs` - Individual option legs
  - Fields: id, strategy_execution_id, leg_number, action, right, strike, expiration, dte_entry, entry_price, premium, quantity, exit_price, exit_date, exit_reason, profit_loss, delta, vega, theta, gamma, status, order_id
  - Status values: OPEN, CLOSED
  - Greeks tracked: delta, vega, theta, gamma
  - P&L tracking: profit_loss field
  - Exit reasons: TP (take profit), SL_PREMIUM, SL_DELTA, DTE

### 2. What KPIs does the user want?

**User Requirements:**

1. **Last Updates Review**
   - Show "last_updates" view to verify data collection health
   - Display last update timestamp per symbol/data type
   - Purpose: Ensure all 20 views are being populated correctly

2. **ML Probabilities per Asset**
   - Show actual probability for each asset (SPY, QQQ, IWM)
   - Display: symbol, UP probability, DOWN probability, predicted_class, confidence
   - Source: `daily_predictions` table
   - Most recent prediction per symbol

3. **Planned Orders and Margin Impact**
   - Display what orders are planned based on ML predictions
   - Show margin requirement calculation
   - This requires understanding strategy execution logic from:
     - `v4/scripts/execute_ml_strategies.py`
     - `v4/strategies/strategy_router.py`
     - Strategy types: Iron Condor, Call Spread, Put Spread

4. **Open Strategies Summary**
   - Group by date and strategy name
   - For each group, show:
     - Summed Delta (net delta exposure)
     - Unrealized P&L (UP&L)
     - Take Profit status
     - Stop Loss status
   - Strategy types: Iron Condor, Call Spread, Put Spread

### 3. What technology stack?

**Existing:**
- Python 3.11+
- SQLite database (`db/sentiment_data.db`)
- Pytest (testing framework)
- Existing v4 project structure

**Need to Add:**
- Streamlit (dashboard framework)
- Plotly or Altair (charting library - Streamlit compatible)

**Decision:** Use Streamlit + Plotly Express
- Streamlit: Fast dashboard development, Python-native, good for data apps
- Plotly Express: Simple charts, Streamlit integration, good for KPIs

### 4. What file structure?

**Proposed:**
```
v4/dashboard/
├── __init__.py
├── app.py                 # Main Streamlit app
├── pages/
│   ├── 1_overview.py      # Last updates + ML predictions
│   ├── 2_planned_orders.py # Planned orders with margin
│   └── 3_open_strategies.py # Open strategies with Greeks/P&L
├── components/
│   ├── __init__.py
│   ├── kpi_calculator.py  # KPI calculation logic
│   ├── data_loader.py     # Database query functions
│   └── charts.py          # Plotly chart helpers
└── tests/
    ├── test_app.py
    └── test_kpi_calculator.py
```

**Rationale:** Multi-page Streamlit app for clear separation of concerns

### 5. Are there any existing dashboard patterns?

**Found:**
- `v4/ml/monitoring_dashboard.py` - Console-based monitoring (not UI dashboard)
- `v4/scripts/monitor_positions.py` - Position monitoring script
- `v4/scripts/strategy_tracker.py` - Strategy tracking

**No existing UI dashboard** - This is new development

---

## Data Schema Summary

### Key Tables for Dashboard

**1. last_updates (view)**
```sql
symbol          | TEXT    -- SPY, QQQ, IWM
what_to_show     | TEXT    -- Data type (trades, bid, ask, iv, etc.)
sec_type         | TEXT    -- Security type
last_update      | TEXT    -- Timestamp of last data update
```

**2. daily_predictions**
```sql
id               | INTEGER
date             | TEXT     -- YYYY-MM-DD
model_id         | INTEGER
symbol           | TEXT     -- SPY, QQQ, IWM
probabilities    | TEXT     -- JSON array: [prob_DOWN, prob_UP]
predicted_class  | INTEGER  -- 0 (DOWN) or 1 (UP)
confidence       | REAL     -- Probability of predicted_class
```

**3. strategy_executions**
```sql
id                | INTEGER
execution_date    | TEXT     -- YYYY-MM-DD
symbol            | TEXT     -- SPY, QQQ, IWM
ml_probability    | REAL     -- ML probability (0-1)
strategy_type     | TEXT     -- CALL_SPREAD, PUT_SPREAD, IRON_CONDOR
oca_group         | TEXT     -- OCA group ID
total_premium     | REAL     -- Total premium collected
status            | TEXT     -- OPEN, CLOSED
```

**4. option_legs**
```sql
id                  | INTEGER
strategy_execution_id | INTEGER  -- FK to strategy_executions
leg_number          | INTEGER  -- 1, 2, 3, 4 (for multi-leg)
action              | TEXT     -- BUY, SELL
right               | TEXT     -- CALL, PUT
strike              | REAL
expiration          | TEXT     -- YYYY-MM-DD
dte_entry           | INTEGER  -- Days to expiration at entry
entry_price         | REAL
premium             | REAL
quantity            | INTEGER
exit_price          | REAL     -- NULL if OPEN
exit_date           | TEXT     -- NULL if OPEN
exit_reason         | TEXT     -- TP, SL_PREMIUM, SL_DELTA, DTE, NULL if OPEN
profit_loss         | REAL     -- NULL if OPEN
delta               | REAL     -- Option delta
vega                | REAL     -- Option vega
theta               | REAL     -- Option theta
gamma               | REAL     -- Option gamma
status              | TEXT     -- OPEN, CLOSED
order_id            | TEXT     -- IB order ID
```

---

## Implementation Approach

### Dashboard Pages (Multi-Page Streamlit App)

**Page 1: Overview (Last Updates + ML Predictions)**
- Section: Data Collection Health
  - Display `last_updates` view as interactive table
  - Color-code by freshness (Green: < 24h, Yellow: < 48h, Red: > 48h)
  - Filter by symbol, data type

- Section: ML Predictions
  - Display latest predictions from `daily_predictions`
  - Show: Symbol, Probabilities, Predicted Class, Confidence
  - Visual: Probability bar chart (UP vs DOWN)
  - Filter by symbol, date range

**Page 2: Planned Orders (Strategy Execution Planning)**
- Input: Load today's ML predictions
- Logic: For each symbol, determine which strategies to execute
  - Based on predicted_class (UP/DOWN)
  - Based on confidence threshold
  - Reference `v4/scripts/execute_ml_strategies.py` for logic
- Display:
  - Table of planned orders (symbol, strategy_type, legs, margin)
  - Total margin requirement
  - Option to execute (if integrated with execution script)

**Page 3: Open Strategies (Greeks + P&L Monitoring)**
- Query: All strategy_executions with status='OPEN'
- Join: option_legs to get Greeks and P&L
- Group by: execution_date, strategy_type
- Display:
  - Summary table: Date, Strategy, Symbol, Count, Net Delta, Total UP&L, TP Status, SL Status
  - Detailed view: Expand to see individual legs
  - Charts:
    - Delta exposure by strategy
    - P&L by strategy over time
    - Greeks heatmap (delta, vega, theta, gamma)

### KPI Calculations

**Net Delta per Strategy Group:**
```python
SUM(delta * quantity) for all open legs in group
```

**Total UP&L per Strategy Group:**
```python
SUM(profit_loss) for all closed legs in group
+ SUM(current_premium - entry_premium) * quantity for open legs
```

**TP/SL Status:**
- TP triggered: Any leg has exit_reason = 'TP'
- SL triggered: Any leg has exit_reason LIKE 'SL_%'
- DTE triggered: Any leg has exit_reason = 'DTE'

---

## Dependencies

**Database:** All data exists in `db/sentiment_data.db`

**External Libraries to Install:**
- `streamlit` - Dashboard framework
- `plotly` - Charting library (Streamlit integration)
- `pandas` - Data manipulation (likely already installed)

**Internal Code to Reference:**
- `v4/config.py` - Database path configuration
- `v4/data/strategy_logger.py` - Database connection utilities
- `v4/scripts/execute_ml_strategies.py` - Strategy execution logic

---

## Success Criteria

Discovery is complete when:
- ✅ All required data views verified in database
- ✅ Dashboard page structure defined (3 pages)
- ✅ KPI calculation logic documented
- ✅ Technology stack selected (Streamlit + Plotly)
- ✅ File structure proposed
- ✅ Dependencies identified

---

## Next Steps

Proceed to phase planning with:
- 2-3 plans for implementation
- Plan 1: Setup + Data Collection Health page
- Plan 2: ML Predictions + Planned Orders page
- Plan 3: Open Strategies + Greeks/P&L page

OR combine into:
- Plan 1: Streamlit setup + data loading utilities
- Plan 2: Page 1 (Overview)
- Plan 3: Page 2 (Planned Orders)
- Plan 4: Page 3 (Open Strategies)

Recommendation: 3-4 plans, each focused on 1-2 pages or utilities
