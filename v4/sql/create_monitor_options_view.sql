-- View for options to monitor (21-45 DTE)
-- This view returns all options that should be tracked daily

CREATE VIEW IF NOT EXISTS monitor_options AS
SELECT
    symbol,
    expiration_date,
    dte,
    strike,
    right
FROM option_snapshots
WHERE dte BETWEEN 21 AND 45
GROUP BY symbol, expiration_date, strike, right
ORDER BY symbol, expiration_date, strike, right;
