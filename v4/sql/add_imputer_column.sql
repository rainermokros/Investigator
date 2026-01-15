-- Migration: Add imputer_blob column to production_models table
-- Purpose: Store the imputer fitted on training data (needed for predictions)
-- Date: 2026-01-13

-- Add imputer_blob column
ALTER TABLE production_models ADD COLUMN imputer_blob BLOB;
