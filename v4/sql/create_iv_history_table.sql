-- IV History View for IV Rank Calculation
-- Purpose: Provide deduplicated IV data for IV rank calculations
--
-- Instead of maintaining a separate table, this VIEW queries market_data directly.
-- This is simpler, always up-to-date, and requires no maintenance.
--
-- Usage:
--   -- Get current IV for SPY
--   SELECT iv FROM iv_history WHERE symbol = 'SPY' ORDER BY date DESC LIMIT 1
--
--   -- Get 252-day IV history for IV rank
--   SELECT iv FROM iv_history
--   WHERE symbol = 'SPY' AND date >= date('now', '-252 days')
--   ORDER BY date DESC

CREATE VIEW IF NOT EXISTS iv_history AS
SELECT
    strftime('%Y-%m-%d', date) as date,
    symbol,
    close as iv
FROM (
    SELECT
        date,
        symbol,
        close,
        ROW_NUMBER() OVER (
            PARTITION BY symbol, strftime('%Y-%m-%d', date)
            ORDER BY date DESC
        ) AS rn
    FROM market_data
    WHERE what_to_show = 'OPTION_IMPLIED_VOLATILITY'
)
WHERE rn = 1;

-- Create indexes on market_data to optimize the VIEW
CREATE INDEX IF NOT EXISTS idx_market_data_symbol_date ON market_data(symbol, date DESC);
CREATE INDEX IF NOT EXISTS idx_market_data_symbol_type ON market_data(symbol, what_to_show, date DESC);

-- Example queries:
--
-- Get latest IV for all symbols:
--   SELECT symbol, iv, date FROM iv_history WHERE date = (SELECT MAX(date) FROM iv_history);
--
-- Get IV rank calculation data:
--   SELECT
--     (SELECT iv FROM iv_history WHERE symbol = 'SPY' ORDER BY date DESC LIMIT 1) as current_iv,
--     MIN(iv) as min_iv,
--     MAX(iv) as max_iv
--   FROM iv_history
--   WHERE symbol = 'SPY' AND date >= date('now', '-252 days');
