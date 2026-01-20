-- Daily option chain snapshots for strategy modeling
-- Stores option data for strikes +/- 3% from ATM
-- Run daily before market close (e.g., 3:50 PM ET)

CREATE TABLE IF NOT EXISTS option_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_date DATE NOT NULL,           -- When this snapshot was taken
    symbol VARCHAR(10) NOT NULL,            -- SPY, QQQ, IWM
    expiration_date DATE NOT NULL,          -- Option expiration
    dte INTEGER NOT NULL,                   -- Days to expiration
    strike REAL NOT NULL,                   -- Strike price
    right VARCHAR(4) NOT NULL,              -- CALL or PUT
    bid REAL,                               -- Bid price
    ask REAL,                               -- Ask price
    mid REAL,                               -- Mid price (bid+ask)/2
    delta REAL,                             -- Option delta
    gamma REAL,                             -- Option gamma
    theta REAL,                             -- Option theta
    vega REAL,                              -- Option vega
    implied_vol REAL,                       -- Implied volatility
    volume INTEGER,                         -- Volume
    open_int INTEGER,                       -- Open interest
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    -- Unique constraint to prevent duplicates
    UNIQUE(snapshot_date, symbol, expiration_date, strike, right)
);

-- Indexes for fast queries
CREATE INDEX IF NOT EXISTS idx_snapshots_date_symbol ON option_snapshots(snapshot_date, symbol);
CREATE INDEX IF NOT EXISTS idx_snapshots_expiration ON option_snapshots(expiration_date);
CREATE INDEX IF NOT EXISTS idx_snapshots_dte ON option_snapshots(dte);
CREATE INDEX IF NOT EXISTS idx_snapshots_delta ON option_snapshots(delta);

-- View for latest options per symbol
CREATE VIEW IF NOT EXISTS v_latest_options AS
SELECT
    symbol,
    expiration_date,
    dte,
    strike,
    right,
    bid,
    ask,
    mid,
    delta,
    gamma,
    theta,
    vega,
    implied_vol
FROM option_snapshots
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM option_snapshots)
ORDER BY symbol, expiration_date, strike, right;
