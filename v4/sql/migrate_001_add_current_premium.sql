-- Migration 001: Add current_premium column for real-time pricing
-- This separates the entry price from the current market price

-- Add current_premium column
ALTER TABLE option_legs ADD COLUMN current_premium REAL;

-- Initialize current_premium with entry_price for OPEN legs
-- (will be updated by monitoring script)
UPDATE option_legs SET current_premium = entry_price WHERE status = 'OPEN';

-- For CLOSED legs, set current_premium to exit_price
UPDATE option_legs SET current_premium = exit_price WHERE status = 'CLOSED';

-- Calculate profit_loss for CLOSED legs that don't have it
-- BUY legs: profit = (exit_price - entry_price) * quantity * 100
-- SELL legs: profit = (entry_price - exit_price) * quantity * 100
UPDATE option_legs
SET profit_loss = CASE
    WHEN action = 'BUY' THEN (exit_price - entry_price) * quantity * 100
    WHEN action = 'SELL' THEN (entry_price - exit_price) * quantity * 100
    ELSE 0
END
WHERE status = 'CLOSED' AND profit_loss IS NULL;

-- Create index on current_premium for faster queries
CREATE INDEX IF NOT EXISTS idx_option_legs_current_premium ON option_legs(current_premium);
