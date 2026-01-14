-- Strategy Executions and Option Legs Database Schema
-- Phase 6 Plan 01: Iron Condor Strategy
-- Parent-child structure for tracking strategy executions and individual option legs

-- Strategy Executions (Parent Table)
-- Records the overall strategy execution with ML prediction linkage
CREATE TABLE IF NOT EXISTS strategy_executions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    execution_date TEXT NOT NULL,              -- YYYY-MM-DD format
    symbol TEXT NOT NULL,                      -- SPY, QQQ, IWM
    ml_probability REAL NOT NULL,              -- 0.0-1.0, links to daily_predictions
    strategy_type TEXT NOT NULL,               -- IRON_CONDOR, CALL_SPREAD, PUT_SPREAD
    oca_group TEXT,                            -- OCA group ID from Phase 2 execution
    total_premium REAL,                        -- Net credit received
    status TEXT NOT NULL,                      -- OPEN, CLOSED
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Option Legs (Child Table)
-- Records individual option legs with full lifecycle tracking
CREATE TABLE IF NOT EXISTS option_legs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    strategy_execution_id INTEGER NOT NULL,    -- FK to strategy_executions.id
    leg_number INTEGER NOT NULL,               -- 1, 2, 3, 4 for iron condor; 1, 2 for spreads
    action TEXT NOT NULL,                      -- BUY, SELL
    right TEXT NOT NULL,                       -- PUT, CALL
    strike REAL NOT NULL,
    expiration TEXT NOT NULL,                  -- YYYY-MM-DD
    dte_entry INTEGER NOT NULL,                -- Days to expiration at entry
    entry_price REAL NOT NULL,                 -- Price at entry
    premium REAL NOT NULL,                     -- Premium received/paid
    quantity INTEGER DEFAULT 1,                -- Number of contracts
    exit_price REAL,                           -- Filled on close
    exit_date TEXT,                            -- YYYY-MM-DD, filled on close
    exit_reason TEXT,                          -- TP, SL, DTE, DELTA, MANUAL
    profit_loss REAL,                          -- Filled on close
    delta REAL,                                -- Greeks at entry
    vega REAL,
    theta REAL,
    gamma REAL,
    status TEXT NOT NULL,                      -- OPEN, CLOSED
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (strategy_execution_id) REFERENCES strategy_executions(id)
);

-- Indexes for common queries
CREATE INDEX IF NOT EXISTS idx_strategy_executions_date_symbol
    ON strategy_executions(execution_date, symbol);

CREATE INDEX IF NOT EXISTS idx_strategy_executions_type_status
    ON strategy_executions(strategy_type, status);

CREATE INDEX IF NOT EXISTS idx_strategy_executions_status
    ON strategy_executions(status);

CREATE INDEX IF NOT EXISTS idx_option_legs_execution_id
    ON option_legs(strategy_execution_id);

CREATE INDEX IF NOT EXISTS idx_option_legs_status
    ON option_legs(status);
