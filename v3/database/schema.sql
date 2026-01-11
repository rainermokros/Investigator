-- V3 Tasty Strategy Paper Trading Database Schema
-- SQLite database for paper trading with Tasty Strategy

-- Enable foreign keys
PRAGMA foreign_keys = ON;

-- ============================================================================
-- TABLE: trades
-- All paper trade records (closed and open)
-- ============================================================================
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Entry Information
    entry_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    dte_entry INTEGER NOT NULL,  -- DTE at entry (40-50 range)
    strike REAL NOT NULL,
    action TEXT NOT NULL,  -- SELL_PUT, SELL_CALL, IRON_CONDOR
    premium REAL NOT NULL,  -- Credit received
    entry_price REAL NOT NULL,  -- Mid price at entry

    -- Exit Information
    exit_date TIMESTAMP,
    dte_exit INTEGER,  -- DTE at exit
    exit_price REAL,  -- Mid price at exit
    exit_reason TEXT,  -- TP, SL, Delta, DTE_21, Expiry

    -- Trade Results
    profit_loss REAL,  -- Final P/L in dollars
    win_loss TEXT,  -- WIN, LOSS, BREAKEVEN

    -- Prediction Information
    prediction TEXT NOT NULL,  -- UP, DOWN, SIDEWAYS
    probability REAL NOT NULL,  -- Model probability (0.0-1.0)
    zone TEXT NOT NULL,  -- STRONG_UP, WEAK_UP, SIDEWAYS, WEAK_DOWN, STRONG_DOWN

    -- Risk Management
    take_profit REAL NOT NULL,  -- TP price (85% of premium)
    stop_loss REAL NOT NULL,  -- SL price (1.8x premium)

    -- Greeks and Market Data
    delta REAL,  -- Delta at entry
    vix_entry REAL,  -- VIX at entry
    spy_price_at_entry REAL,  -- SPY price at entry

    -- Status
    status TEXT NOT NULL DEFAULT 'OPEN',  -- OPEN, CLOSED

    -- Additional Notes
    notes TEXT,

    -- Timestamps
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- TABLE: positions
-- Current open positions (updated daily during monitoring)
-- ============================================================================
CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Reference to trade
    trade_id INTEGER NOT NULL,
    FOREIGN KEY (trade_id) REFERENCES trades(id) ON DELETE CASCADE,

    -- Current Position Data
    current_price REAL,  -- Current mid price
    current_delta REAL,  -- Current delta
    current_dte INTEGER,  -- Current DTE

    -- Unrealized P/L
    unrealized_pnl REAL,  -- Current unrealized P/L in dollars
    unrealized_pnl_percent REAL,  -- Current unrealized P/L as % of premium

    -- Market Data
    current_spy_price REAL,  -- Current SPY price
    current_vix REAL,  -- Current VIX

    -- Status
    status TEXT NOT NULL DEFAULT 'OPEN',  -- OPEN, CLOSED

    -- Timestamps
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    -- Unique constraint: one position record per trade
    UNIQUE(trade_id)
);

-- ============================================================================
-- TABLE: daily_summaries
-- Daily trading logs and predictions
-- ============================================================================
CREATE TABLE IF NOT EXISTS daily_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Date
    date DATE NOT NULL UNIQUE,

    -- Prediction Information
    zone TEXT,  -- Today's prediction zone
    probability REAL,  -- Today's prediction probability
    action TEXT,  -- Action taken (SELL_PUT, SELL_CALL, IRON_CONDOR, NO_TRADE)
    confidence REAL,  -- Model confidence (0.0-1.0)

    -- Trading Activity
    trades_opened INTEGER DEFAULT 0,  -- Number of trades opened today
    trades_closed INTEGER DEFAULT 0,  -- Number of trades closed today
    open_positions INTEGER DEFAULT 0,  -- Number of positions currently open

    -- P/L Data
    daily_pnl REAL DEFAULT 0,  -- Today's realized P/L
    total_pnl REAL DEFAULT 0,  -- Total P/L to date
    daily_win_rate REAL,  -- Win rate for today

    -- System Status
    data_update_status TEXT,  -- SUCCESS, FAILED, SKIPPED
    prediction_status TEXT,  -- SUCCESS, FAILED, SKIPPED
    trading_status TEXT,  -- SUCCESS, FAILED, SKIPPED
    monitoring_status TEXT,  -- SUCCESS, FAILED, SKIPPED

    -- Notes
    notes TEXT,

    -- Timestamps
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- TABLE: system_health
-- Health check logs
-- ============================================================================
CREATE TABLE IF NOT EXISTS system_health (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Timestamp
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    -- Health Checks
    database_healthy TEXT DEFAULT 'UNKNOWN',  -- TRUE, FALSE, UNKNOWN
    models_healthy TEXT DEFAULT 'UNKNOWN',  -- TRUE, FALSE, UNKNOWN
    disk_space_healthy TEXT DEFAULT 'UNKNOWN',  -- TRUE, FALSE, UNKNOWN
    data_fresh TEXT DEFAULT 'UNKNOWN',  -- TRUE, FALSE, UNKNOWN
    cron_jobs_running TEXT DEFAULT 'UNKNOWN',  -- TRUE, FALSE, UNKNOWN
    positions_integrity TEXT DEFAULT 'UNKNOWN',  -- TRUE, FALSE, UNKNOWN

    -- Overall Health
    overall_healthy TEXT DEFAULT 'UNKNOWN',  -- TRUE, FALSE, UNKNOWN

    -- Error Details (JSON format)
    error_details TEXT,  -- JSON string with error details

    -- Notes
    notes TEXT
);

-- ============================================================================
-- TABLE: data_updates
-- Data pipeline update logs
-- ============================================================================
CREATE TABLE IF NOT EXISTS data_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Timestamp
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    -- Update Information
    status TEXT NOT NULL,  -- SUCCESS, FAILED, SKIPPED
    duration_seconds REAL,  -- Time taken for update

    -- Data Information
    data_date DATE,  -- Date of data updated
    features_count INTEGER,  -- Number of features updated
    rows_updated INTEGER,  -- Number of rows updated

    -- Error Information
    error_message TEXT,
    attempt_number INTEGER DEFAULT 1,  -- Retry attempt number

    -- Notes
    notes TEXT
);

-- ============================================================================
-- TABLE: model_predictions
-- Model inference history
-- ============================================================================
CREATE TABLE IF NOT EXISTS model_predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Timestamp
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    -- Prediction Information
    date DATE NOT NULL UNIQUE,  -- Prediction date

    -- Ensemble Results
    primary_model_prediction TEXT,  -- Prediction from primary model
    fallback_model_prediction TEXT,  -- Prediction from fallback model
    validation_model_prediction TEXT,  -- Prediction from validation model

    -- Final Prediction
    final_prediction TEXT NOT NULL,  -- UP, DOWN, SIDEWAYS
    zone TEXT NOT NULL,  -- STRONG_UP, WEAK_UP, SIDEWAYS, WEAK_DOWN, STRONG_DOWN
    probability REAL NOT NULL,  -- Probability (0.0-1.0)
    confidence REAL NOT NULL,  -- Model agreement confidence (0.0-1.0)

    -- Trading Action
    action TEXT,  -- SELL_PUT, SELL_CALL, IRON_CONDOR, NO_TRADE

    -- Model Performance
    primary_model_used TEXT DEFAULT 'TRUE',  -- Whether primary model was used
    fallback_used TEXT DEFAULT 'FALSE',  -- Whether fallback was used
    validation_used TEXT DEFAULT 'FALSE',  -- Whether validation model was used

    -- Error Information
    error_message TEXT,

    -- Notes
    notes TEXT
);

-- ============================================================================
-- INDEXES
-- Improve query performance
-- ============================================================================

-- Trades indexes
CREATE INDEX IF NOT EXISTS idx_trades_entry_date ON trades(entry_date);
CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status);
CREATE INDEX IF NOT EXISTS idx_trades_zone ON trades(zone);
CREATE INDEX IF NOT EXISTS idx_trades_dte_entry ON trades(dte_entry);

-- Positions indexes
CREATE INDEX IF NOT EXISTS idx_positions_status ON positions(status);
CREATE INDEX IF NOT EXISTS idx_positions_trade_id ON positions(trade_id);

-- Daily summaries indexes
CREATE INDEX IF NOT EXISTS idx_daily_summaries_date ON daily_summaries(date);

-- System health indexes
CREATE INDEX IF NOT EXISTS idx_system_health_timestamp ON system_health(timestamp);

-- Data updates indexes
CREATE INDEX IF NOT EXISTS idx_data_updates_timestamp ON data_updates(timestamp);
CREATE INDEX IF NOT EXISTS idx_data_updates_status ON data_updates(status);

-- Model predictions indexes
CREATE INDEX IF NOT EXISTS idx_model_predictions_date ON model_predictions(date);

-- ============================================================================
-- VIEWS
-- Useful pre-computed queries
-- ============================================================================

-- View: Open positions with trade details
CREATE VIEW IF NOT EXISTS v_open_positions AS
SELECT
    t.id,
    t.entry_date,
    t.dte_entry,
    t.strike,
    t.action,
    t.premium,
    t.entry_price,
    t.zone,
    t.probability,
    t.take_profit,
    t.stop_loss,
    p.current_price,
    p.current_delta,
    p.current_dte,
    p.unrealized_pnl,
    p.unrealized_pnl_percent,
    p.last_updated
FROM trades t
LEFT JOIN positions p ON t.id = p.trade_id
WHERE t.status = 'OPEN';

-- View: Closed trades with results
CREATE VIEW IF NOT EXISTS v_closed_trades AS
SELECT
    id,
    entry_date,
    exit_date,
    dte_entry,
    dte_exit,
    strike,
    action,
    premium,
    entry_price,
    exit_price,
    profit_loss,
    win_loss,
    zone,
    probability,
    exit_reason,
    status
FROM trades
WHERE status = 'CLOSED';

-- View: Daily performance summary
CREATE VIEW IF NOT EXISTS v_daily_performance AS
SELECT
    date,
    zone,
    action,
    trades_opened,
    trades_closed,
    daily_pnl,
    total_pnl,
    daily_win_rate
FROM daily_summaries
ORDER BY date DESC;

-- View: Win rate by zone
CREATE VIEW IF NOT EXISTS v_zone_performance AS
SELECT
    zone,
    COUNT(*) as total_trades,
    SUM(CASE WHEN win_loss = 'WIN' THEN 1 ELSE 0 END) as wins,
    SUM(CASE WHEN win_loss = 'LOSS' THEN 1 ELSE 0 END) as losses,
    ROUND(SUM(CASE WHEN win_loss = 'WIN' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) as win_rate_pct,
    ROUND(AVG(profit_loss), 2) as avg_pnl,
    ROUND(SUM(profit_loss), 2) as total_pnl
FROM trades
WHERE status = 'CLOSED'
GROUP BY zone;

-- ============================================================================
-- TRIGGERS
-- Auto-update timestamps
-- ============================================================================

-- Trigger: Update trades.updated_at on update
CREATE TRIGGER IF NOT EXISTS update_trades_timestamp
AFTER UPDATE ON trades
BEGIN
    UPDATE trades SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

-- Trigger: Update positions.last_updated on update
CREATE TRIGGER IF NOT EXISTS update_positions_timestamp
AFTER UPDATE ON positions
BEGIN
    UPDATE positions SET last_updated = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

-- Add Greeks columns to positions table
ALTER TABLE positions ADD COLUMN theta REAL DEFAULT 0;
ALTER TABLE positions ADD COLUMN vega REAL DEFAULT 0;
ALTER TABLE positions ADD COLUMN gamma REAL DEFAULT 0;

-- ============================================================================
-- TABLE: portfolio_greeks_history
-- Historical portfolio Greeks for trend analysis
-- ============================================================================
CREATE TABLE IF NOT EXISTS portfolio_greeks_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Timestamp
    timestamp TIMESTAMP NOT NULL,

    -- Portfolio Greeks
    delta REAL NOT NULL,
    vega REAL NOT NULL,
    theta REAL NOT NULL,
    gamma REAL NOT NULL,

    -- Position Info
    position_count INTEGER NOT NULL,

    -- Warnings (JSON array)
    warnings TEXT,

    -- Status
    status TEXT NOT NULL  -- OK, WARNING, CRITICAL
);

-- Index for portfolio_greeks_history
CREATE INDEX IF NOT EXISTS idx_portfolio_greeks_timestamp ON portfolio_greeks_history(timestamp);
CREATE INDEX IF NOT EXISTS idx_portfolio_greeks_status ON portfolio_greeks_history(status);
