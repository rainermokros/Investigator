-- ML Pipeline Database Tables
-- Phase 4: Target Generation
-- Phase 5: Model Training and Predictions

-- Drop existing tables (for clean setup)
-- Comment out if you want to preserve existing data
-- DROP TABLE IF EXISTS daily_predictions;
-- DROP TABLE IF EXISTS feature_importance;
-- DROP TABLE IF EXISTS production_models;
-- DROP TABLE IF EXISTS model_targets;

-- ============================================================================
-- Table 1: model_targets
-- Purpose: Store daily target values for each asset
-- ============================================================================
CREATE TABLE IF NOT EXISTS model_targets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    target_type TEXT NOT NULL,  -- 'binary_forward_5d_zscore'
    target_value INTEGER NOT NULL,  -- 0 (DOWN) or 1 (UP)
    future_return REAL NOT NULL,  -- Actual 5-day return
    z_score REAL NOT NULL,  -- Normalized score (z-score)
    rolling_mean REAL NOT NULL,  -- 6-month rolling mean
    rolling_std REAL NOT NULL,  -- 6-month rolling std dev
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(date, symbol, target_type)
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_model_targets_date ON model_targets(date);
CREATE INDEX IF NOT EXISTS idx_model_targets_symbol ON model_targets(symbol);
CREATE INDEX IF NOT EXISTS idx_model_targets_type ON model_targets(target_type);

-- ============================================================================
-- Table 2: production_models
-- Purpose: Store trained models and metadata
-- ============================================================================
CREATE TABLE IF NOT EXISTS production_models (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_name TEXT NOT NULL,  -- 'SPY_binary_model', 'QQQ_binary_model', 'IWM_binary_model'
    model_blob BLOB NOT NULL,  -- Serialized model (pickle)
    feature_names TEXT NOT NULL,  -- JSON array of top 100 features
    hyperparameters TEXT NOT NULL,  -- JSON of optimized hyperparameters
    metrics TEXT NOT NULL,  -- JSON (F1, confusion matrix, AUC, etc.)
    trained_at TEXT NOT NULL,
    is_active BOOLEAN DEFAULT 1,
    training_samples INTEGER NOT NULL,
    feature_count INTEGER NOT NULL,  -- Should be 100
    UNIQUE(model_name, trained_at)
);

-- Index for active models
CREATE INDEX IF NOT EXISTS idx_production_models_active ON production_models(is_active);

-- ============================================================================
-- Table 3: feature_importance
-- Purpose: Track feature importance for model drift analysis
-- ============================================================================
CREATE TABLE IF NOT EXISTS feature_importance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id INTEGER NOT NULL,
    feature_name TEXT NOT NULL,
    importance REAL NOT NULL,
    rank INTEGER NOT NULL,  -- 1-100
    recorded_at TEXT NOT NULL,
    FOREIGN KEY (model_id) REFERENCES production_models(id)
);

-- Indexes for drift analysis queries
CREATE INDEX IF NOT EXISTS idx_feature_importance_model ON feature_importance(model_id);
CREATE INDEX IF NOT EXISTS idx_feature_importance_date ON feature_importance(recorded_at);

-- ============================================================================
-- Table 4: daily_predictions
-- Purpose: Store daily predictions for review and backtesting
-- ============================================================================
CREATE TABLE IF NOT EXISTS daily_predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    model_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    probabilities TEXT NOT NULL,  -- JSON: [prob_down, prob_up]
    predicted_class INTEGER NOT NULL,  -- 0 or 1
    confidence REAL NOT NULL,  -- Max(prob_down, prob_up)
    actual_class INTEGER,  -- Filled later (after 5 days)
    correct INTEGER,  -- Filled later: 1 if correct, 0 if wrong
    created_at TEXT NOT NULL,
    FOREIGN KEY (model_id) REFERENCES production_models(id)
);

-- Indexes for prediction queries
CREATE INDEX IF NOT EXISTS idx_daily_predictions_date ON daily_predictions(date);
CREATE INDEX IF NOT EXISTS idx_daily_predictions_symbol ON daily_predictions(symbol);
CREATE INDEX IF NOT EXISTS idx_daily_predictions_model ON daily_predictions(model_id);

-- ============================================================================
-- Views for common queries
-- ============================================================================

-- View: Latest targets by symbol
CREATE VIEW IF NOT EXISTS latest_targets AS
SELECT
    symbol,
    date,
    target_value,
    future_return,
    z_score,
    rolling_mean,
    rolling_std
FROM model_targets
WHERE (symbol, date) IN (
    SELECT symbol, MAX(date)
    FROM model_targets
    GROUP BY symbol
);

-- View: Active models
CREATE VIEW IF NOT EXISTS active_models AS
SELECT
    id,
    model_name,
    trained_at,
    training_samples,
    feature_count,
    json_extract(hyperparameters, '$.max_depth') as max_depth,
    json_extract(hyperparameters, '$.learning_rate') as learning_rate,
    json_extract(metrics, '$.f1') as f1_score,
    json_extract(metrics, '$.auc') as auc_score
FROM production_models
WHERE is_active = 1
ORDER BY trained_at DESC;

-- View: Recent predictions
CREATE VIEW IF NOT EXISTS recent_predictions AS
SELECT
    dp.date,
    dp.symbol,
    pm.model_name,
    dp.predicted_class,
    dp.confidence,
    dp.actual_class,
    dp.correct,
    json_extract(dp.probabilities, '$[0]') as prob_down,
    json_extract(dp.probabilities, '$[1]') as prob_up
FROM daily_predictions dp
JOIN production_models pm ON dp.model_id = pm.id
ORDER BY dp.date DESC
LIMIT 100;
