-- ============================================================================
-- OptBinning WoE Tables
-- ============================================================================
-- Tables for storing OptBinning transformers, Information Values,
-- and hybrid models (Logistic Regression + XGBoost)
-- ============================================================================

-- Table 1: Store OptBinning transformers (binning boundaries, WoE values)
CREATE TABLE IF NOT EXISTS woe_bins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    feature_name TEXT NOT NULL,
    binning_transformer BLOB NOT NULL,
    n_bins INTEGER NOT NULL,
    splits TEXT,
    iv REAL NOT NULL,
    woe_stats TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(symbol, feature_name)
);

CREATE INDEX IF NOT EXISTS idx_woe_bins_symbol ON woe_bins(symbol);
CREATE INDEX IF NOT EXISTS idx_woe_bins_iv ON woe_bins(iv);

-- Table 2: Store Information Values for feature selection
CREATE TABLE IF NOT EXISTS feature_information_value (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    feature_name TEXT NOT NULL,
    information_value REAL NOT NULL,
    strength TEXT NOT NULL,
    rank INTEGER,
    selected INTEGER DEFAULT 0,
    calculated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(symbol, feature_name)
);

CREATE INDEX IF NOT EXISTS idx_feat_iv_symbol ON feature_information_value(symbol);
CREATE INDEX IF NOT EXISTS idx_feat_iv_selected ON feature_information_value(selected);

-- Table 3: Store both LR and XGBoost models with performance comparison
CREATE TABLE IF NOT EXISTS hybrid_models (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_name TEXT NOT NULL,
    model_type TEXT NOT NULL,
    model_blob BLOB NOT NULL,
    feature_names TEXT NOT NULL,
    hyperparameters TEXT NOT NULL,
    metrics TEXT NOT NULL,
    trained_at TEXT NOT NULL,
    is_active BOOLEAN DEFAULT 0,
    training_samples INTEGER NOT NULL,
    feature_count INTEGER NOT NULL,
    imputer_blob BLOB,
    woe_bin_ids TEXT,
    UNIQUE(model_name, model_type, trained_at)
);

CREATE INDEX IF NOT EXISTS idx_hybrid_models_active ON hybrid_models(is_active);

-- Add columns to existing selected_features table
-- These columns add Information Value and selection method tracking
ALTER TABLE selected_features ADD COLUMN information_value REAL;
ALTER TABLE selected_features ADD COLUMN selection_method TEXT DEFAULT 'xgboost';

-- Update existing records to mark them as XGBoost-based
UPDATE selected_features SET selection_method = 'xgboost' WHERE selection_method IS NULL;
