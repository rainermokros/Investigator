-- Migration: Add order_id column to option_legs table
-- Phase 7-01: Strategy-to-Execution Integration
-- Purpose: Track IB order IDs for each option leg after execution

-- Add order_id column to option_legs table
ALTER TABLE option_legs ADD COLUMN order_id TEXT;

-- Create index on order_id for faster lookups
CREATE INDEX IF NOT EXISTS idx_option_legs_order_id ON option_legs(order_id);

-- Verify column added
PRAGMA table_info(option_legs);
