-- Selected Features Table
-- Purpose: Store top N features per asset selected by XGBoost feature importance
-- Usage: Feature selection results for model training

CREATE TABLE IF NOT EXISTS selected_features (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    feature_name TEXT NOT NULL,
    importance REAL NOT NULL,
    rank INTEGER NOT NULL,
    selected_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(symbol, feature_name)
);

-- Indexes for efficient queries
CREATE INDEX IF NOT EXISTS idx_selected_features_symbol ON selected_features(symbol);
CREATE INDEX IF NOT EXISTS idx_selected_features_rank ON selected_features(symbol, rank);
CREATE INDEX IF NOT EXISTS idx_selected_features_feature ON selected_features(feature_name);
