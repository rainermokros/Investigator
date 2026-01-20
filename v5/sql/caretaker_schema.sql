-- =============================================================================
-- V5 Caretaker Bot - Database Schema
-- =============================================================================
-- Location: db/sentiment_data.db (V4 SQLite database)
--
-- This schema adds new tables to V4 for caretaker monitoring:
-- - position_snapshots: Time-series monitoring data
-- - position_decisions: Decision audit trail
-- - adjustments_log: Position adjustments (rolls, hedges)
-- - kpi_summary: Daily KPIs for post-cycle analysis
--
-- These tables integrate with existing V4 tables:
-- - strategy_executions (parent)
-- - option_legs (children)
-- =============================================================================

-- =============================================================================
-- Table: position_snapshots
-- Purpose: Store time-series monitoring data for open positions
-- Frequency: Every 30 seconds during market hours
-- =============================================================================
CREATE TABLE IF NOT EXISTS position_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    snapshot_date DATE,  -- For partitioning queries

    -- Strategy reference
    strategy_execution_id INTEGER NOT NULL,  -- FK to strategy_executions

    -- Strategy info (denormalized for query performance)
    symbol TEXT,  -- SPY, QQQ, IWM
    strategy_type TEXT,  -- IRON_CONDOR, CALL_SPREAD, PUT_SPREAD
    entry_date DATE,
    total_premium_entry REAL,

    -- Current position state
    dte_current INTEGER,  -- Days to expiration
    current_premium_net REAL,  -- Net credit/debit at current time
    upl REAL,  -- Unrealized P&L ($)
    upl_percent REAL,  -- UPL as % of entry premium

    -- Greeks (aggregated across legs)
    net_delta REAL,
    net_gamma REAL,
    net_theta REAL,
    net_vega REAL,
    implied_volatility_avg REAL,

    -- Leg details (JSON for flexibility)
    legs_data TEXT,  -- JSON: [{"leg_id": 456, "delta": 0.25, "premium": 1.20, ...}, ...]

    -- Decision
    decision TEXT,  -- HOLD, CLOSE, ROLL
    decision_reason TEXT,
    triggered_rule TEXT,

    -- Metadata
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (strategy_execution_id) REFERENCES strategy_executions(id)
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_snapshots_date ON position_snapshots(snapshot_date);
CREATE INDEX IF NOT EXISTS idx_snapshots_strategy ON position_snapshots(strategy_execution_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_symbol ON position_snapshots(symbol);
CREATE INDEX IF NOT EXISTS idx_snapshots_timestamp ON position_snapshots(snapshot_timestamp);

-- =============================================================================
-- Table: position_decisions
-- Purpose: Decision audit trail for all caretaker decisions
-- Frequency: One record per non-HOLD decision
-- =============================================================================
CREATE TABLE IF NOT EXISTS position_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    decision_timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    decision_date DATE,  -- For partitioning queries

    -- Strategy reference
    strategy_execution_id INTEGER NOT NULL,  -- FK to strategy_executions

    -- Decision details
    decision TEXT NOT NULL,  -- CLOSE, ROLL, HOLD
    decision_reason TEXT,  -- TP_HIT, SL_HIT, DTE_ROLL, DELTA_RISK, etc.
    triggered_rule TEXT,  -- take_profit_80pct, stop_loss_2x, dte_roll_7days, etc.

    -- Position state at decision time
    symbol TEXT,
    strategy_type TEXT,
    dte_current INTEGER,
    upl_percent REAL,
    net_delta REAL,
    net_gamma REAL,
    iv_change_percent REAL,  -- IV change since entry

    -- Action taken
    action_taken TEXT,  -- CLOSED_MARKET, ROLLED, HEDGED, NO_ACTION
    ib_order_ids TEXT,  -- Comma-separated order IDs
    new_strategy_id INTEGER,  -- For rolls: new execution_id

    -- Outcome
    success BOOLEAN,
    error_message TEXT,

    -- Metadata
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (strategy_execution_id) REFERENCES strategy_executions(id)
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_decisions_date ON position_decisions(decision_date);
CREATE INDEX IF NOT EXISTS idx_decisions_strategy ON position_decisions(strategy_execution_id);
CREATE INDEX IF NOT EXISTS idx_decisions_action ON position_decisions(decision);
CREATE INDEX IF NOT EXISTS idx_decisions_timestamp ON position_decisions(decision_timestamp);

-- =============================================================================
-- Table: adjustments_log
-- Purpose: Track position adjustments (rolls, hedges, ratio spreads)
-- Frequency: One record per adjustment
-- =============================================================================
CREATE TABLE IF NOT EXISTS adjustments_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    adjustment_timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,

    -- Strategy reference
    strategy_execution_id INTEGER NOT NULL,  -- FK to strategy_executions

    -- Adjustment details
    adjustment_type TEXT,  -- ROLL_UNTESTED, DELTA_HEDGE, ROLL_OUT, RATIO_TRANSFORM
    reason TEXT,  -- DTE_ROLL, DELTA_RISK, etc.

    -- Before state
    old_legs TEXT,  -- JSON: legs before adjustment
    old_premium REAL,

    -- After state
    new_legs TEXT,  -- JSON: legs after adjustment (if roll)
    new_premium REAL,

    -- Execution
    ib_order_ids TEXT,  -- Comma-separated order IDs
    net_credit REAL,  -- Positive if collected credit, negative if debit

    -- Outcome (filled later)
    outcome TEXT,  -- SAVED, FAILED, BREAKEVEN, PENDING
    final_pnl REAL,

    -- Metadata
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (strategy_execution_id) REFERENCES strategy_executions(id)
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_adjustments_strategy ON adjustments_log(strategy_execution_id);
CREATE INDEX IF NOT EXISTS idx_adjustments_type ON adjustments_log(adjustment_type);
CREATE INDEX IF NOT EXISTS idx_adjustments_timestamp ON adjustments_log(adjustment_timestamp);

-- =============================================================================
-- Table: kpi_summary
-- Purpose: Daily KPIs for post-cycle analysis and strategy optimization
-- Frequency: One record per day (updated at market close)
-- =============================================================================
CREATE TABLE IF NOT EXISTS kpi_summary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    summary_date DATE UNIQUE,

    -- Risk-adjusted returns
    sharpe_ratio REAL,
    sortino_ratio REAL,
    profit_factor REAL,  -- Total profit / Total loss

    -- Operational metrics
    adjustment_success_rate REAL,  -- % of adjusted trades that were "saved"
    adherence_to_plan REAL,  -- % of trades following rules
    win_rate REAL,  -- % of profitable trades

    -- Trade metrics
    avg_win REAL,
    avg_loss REAL,
    avg_winner_holding_days REAL,
    avg_loser_holding_days REAL,

    -- Portfolio metrics
    max_drawdown REAL,
    net_liquidity REAL,
    avg_beta_weighted_delta REAL,

    -- Counts
    total_trades INTEGER,
    winning_trades INTEGER,
    losing_trades INTEGER,
    adjustments_count INTEGER,

    -- Metadata
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_kpi_date ON kpi_summary(summary_date);

-- =============================================================================
-- View: latest_position_status
-- Purpose: Get latest status of all open positions
-- =============================================================================
CREATE VIEW IF NOT EXISTS latest_position_status AS
SELECT
    strategy_execution_id,
    symbol,
    strategy_type,
    MAX(snapshot_timestamp) as latest_timestamp,
    dte_current,
    upl_percent,
    net_delta,
    net_gamma,
    decision,
    triggered_rule
FROM position_snapshots
GROUP BY strategy_execution_id;

-- =============================================================================
-- View: daily_decision_summary
-- Purpose: Summary of decisions by date
-- =============================================================================
CREATE VIEW IF NOT EXISTS daily_decision_summary AS
SELECT
    decision_date,
    decision,
    COUNT(*) as decision_count,
    COUNT(DISTINCT strategy_execution_id) as unique_positions
FROM position_decisions
GROUP BY decision_date, decision
ORDER BY decision_date DESC, decision_count DESC;

-- =============================================================================
-- Triggers: Update kpi_summary on position close
-- Purpose: Automatically update KPIs when positions are closed
-- =============================================================================
-- Note: Triggers are complex for KPI calculations. Use analyze_cycle.py instead.
-- This provides flexibility for custom KPI calculations.

-- =============================================================================
-- End of Schema
-- =============================================================================
