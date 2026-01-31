# Phase 5: ML Prediction Engine - Context

## User Vision

Build production ML models that:
- Use XGBoost + Bayesian Optimization (hyperopt)
- Careful about overfitting (noisy finance data)
- Save models to database (not external files)
- Output probability for each class
- Backtesting on newest data (F1, confusion matrix)
- Track model drift weekly

## Key Specifications

### 1. Model Architecture

**Algorithm:** XGBoost Binary Classifier

**Hyperparameter Tuning:** Bayesian Optimization (hyperopt)

**Parameter Space:**
```python
space = {
    'max_depth': hp.quniform('max_depth', 3, 8, 1),  # Shallow trees prevent overfitting
    'learning_rate': hp.uniform('learning_rate', 0.01, 0.2),  # Conservative
    'n_estimators': hp.quniform('n_estimators', 50, 300, 50),  # Fewer trees
    'subsample': hp.uniform('subsample', 0.7, 1.0),  # Row sampling
    'colsample_bytree': hp.uniform('colsample_bytree', 0.7, 1.0),  # Column sampling
    'min_child_weight': hp.quniform('min_child_weight', 1, 10, 1),
    'gamma': hp.uniform('gamma', 0, 0.5),  # Regularization
    'reg_alpha': hp.uniform('reg_alpha', 0, 1.0),  # L1 regularization
    'reg_lambda': hp.uniform('reg_lambda', 0.5, 2.0),  # L2 regularization
}
```

**Optimization:**
- Max evaluations: 50 (balance between thoroughness and speed)
- Cross-validation: TimeSeriesSplit (5 folds)
- Early stopping: 20 rounds
- Scoring metric: F1 macro (balanced for imbalanced classes)

### 2. Overfitting Prevention

**Finance Data is Noisy:**
- High variance, low signal-to-noise ratio
- Non-stationary (market regime changes)
- Look-ahead bias risk

**Strategies:**

**a) Time-Series Cross-Validation**
```python
from sklearn.model_selection import TimeSeriesSplit

tscv = TimeSeriesSplit(n_splits=5)
# Not random K-fold (prevents data leakage)
```

**b) Walk-Forward Validation**
```python
# Train on past, test on future
# Month 1-5 → Train, Month 6 → Test
# Month 1-6 → Train, Month 7 → Test
# etc.
```

**c) Regularization**
- L1 (reg_alpha): Feature selection
- L2 (reg_lambda): Weight shrinkage
- Gamma: Minimum loss reduction
- Max depth: 3-8 (shallow trees)

**d) Feature Selection**
- Top 100 features (already selected)
- Remove correlated features (>0.9 correlation)
- Remove low-importance features (<0.001 importance)

**e) Out-of-Sample Testing**
- Holdout set: Most recent 20% of data
- Never use in training or validation
- Test on newest data (real-world performance)

**f) Simplicity Principle**
- Fewer trees (50-300)
- Shallower depth (3-8)
- Higher learning rate (0.01-0.2)
- More regularization than default

### 3. Models to Train

**Separate Models:**
1. SPY_binary_model
2. QQQ_binary_model
3. IWM_binary_model

**Each Model:**
- Top 100 features (asset-specific)
- Dynamic threshold (top 1/3 returns)
- Optimized hyperparameters
- Performance metrics

### 4. Performance Metrics

**Primary: F1 Score (macro)**
- Balanced for binary classes (50% UP, 50% DOWN after dropping middle)
- Harmonic mean of precision and recall
- Better than accuracy for balanced but noisy data

**Secondary:**
- Confusion matrix (TP, TN, FP, FN)
- Precision (UP class)
- Recall (UP class)
- AUC-ROC
- Log loss (probability calibration)

**Backtesting:**
- Test set: Most recent 20% of data
- Walk-forward validation
- Report: Best, worst, average F1 score

---

## Database Tables to Create

### 2. production_models

**Purpose:** Store trained models and metadata

```sql
CREATE TABLE production_models (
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

CREATE INDEX idx_production_models_active ON production_models(is_active);
```

**Example Data:**
| id | model_name | feature_names | hyperparameters | metrics | trained_at | is_active |
|----|------------|---------------|-----------------|---------|------------|-----------|
| 1 | SPY_binary_model | ["VGK_ask_BuyerConviction", ...] | {"max_depth": 5, "learning_rate": 0.05, ...} | {"f1": 0.62, "auc": 0.65, ...} | 2025-01-13 | 1 |

### 3. feature_importance

**Purpose:** Track feature importance for model drift analysis

```sql
CREATE TABLE feature_importance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id INTEGER NOT NULL,
    feature_name TEXT NOT NULL,
    importance REAL NOT NULL,
    rank INTEGER NOT NULL,  -- 1-100
    recorded_at TEXT NOT NULL,
    FOREIGN KEY (model_id) REFERENCES production_models(id)
);

CREATE INDEX idx_feature_importance_model ON feature_importance(model_id);
CREATE INDEX idx_feature_importance_date ON feature_importance(recorded_at);
```

**Example Data:**
| model_id | feature_name | importance | rank | recorded_at |
|----------|--------------|------------|------|-------------|
| 1 | VGK_ask_BuyerConviction | 0.0147 | 1 | 2025-01-13 |
| 1 | PEJ_trades_VolumeConcentration | 0.0146 | 2 | 2025-01-13 |
| ... | ... | ... | ... | ... |

**Use Case:** Weekly drift analysis
```python
# Compare feature importance Week 1 vs Week 2
# Detect: Top features dropping, new features emerging
# Alert: If correlation < 0.7 between weeks
```

### 4. daily_predictions

**Purpose:** Store daily predictions for review and backtesting

```sql
CREATE TABLE daily_predictions (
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

CREATE INDEX idx_daily_predictions_date ON daily_predictions(date);
CREATE INDEX idx_daily_predictions_symbol ON daily_predictions(symbol);
CREATE INDEX idx_daily_predictions_model ON daily_predictions(model_id);
```

**Example Data:**
| date | model_id | symbol | probabilities | predicted_class | confidence | actual_class | correct |
|------|----------|--------|---------------|----------------|------------|--------------|---------|
| 2025-01-13 | 1 | SPY | [0.35, 0.65] | 1 | 0.65 | NULL | NULL |
| 2025-01-13 | 2 | QQQ | [0.72, 0.28] | 0 | 0.72 | NULL | NULL |

**Update Frequency:** Daily (after prediction, fill actual_class after 5 days)

### 5. production_features (View)

**Purpose:** Streamlined feature pool for production (only top 100 features per model)

```sql
-- For SPY model
CREATE VIEW production_features_SPY AS
SELECT
    date,
    symbol,
    -- Top 100 features for SPY
    VGK_ask_BuyerConviction,
    PEJ_trades_VolumeConcentration,
    -- ... 98 more features
FROM (
    -- Join feature pool views
    SELECT date, symbol, feature_columns FROM trades_indicators
    UNION
    SELECT date, symbol, feature_columns FROM bid_indicators
    UNION
    SELECT date, symbol, feature_columns FROM ask_indicators
    UNION
    SELECT date, symbol, feature_columns FROM iv_indicators
);

-- Similar views for QQQ and IWM
```

**Benefits:**
- Faster queries (only 100 features vs 305)
- Cleaner interface
- Easier to maintain
- Clear separation: feature pool (305) vs production (100)

---

## Backtesting Workflow

### 1. Train Model

```python
# Load data
X = features  # Top 100 features
y = targets  # Binary (0/1)

# Time-series split
tscv = TimeSeriesSplit(n_splits=5)

# Bayesian optimization
best = fmin(
    fn=objective_function,
    space=parameter_space,
    algo=tpe.suggest,
    max_evals=50,
    trials=Trials()
)

# Train final model with best hyperparameters
model = XGBClassifier(**best)
model.fit(X_train, y_train)
```

### 2. Evaluate on Test Set

```python
# Most recent 20% of data (never seen during training)
X_test, y_test = test_data

# Predict
y_pred = model.predict(X_test)
y_proba = model.predict_proba(X_test)

# Metrics
f1 = f1_score(y_test, y_pred, average='macro')
confusion = confusion_matrix(y_test, y_pred)
auc = roc_auc_score(y_test, y_proba[:, 1])

print(f"F1 Score: {f1:.3f}")
print(f"AUC-ROC: {auc:.3f}")
print(f"Confusion Matrix:\n{confusion}")
```

### 3. Save to Database

```python
# Save model
model_blob = pickle.dumps(model)

# Save feature importance
importance = model.feature_importances_
for i, feature in enumerate(feature_names):
    save_feature_importance(model_id, feature, importance[i], i+1)

# Save metadata
save_model_metadata(
    model_name=model_name,
    model_blob=model_blob,
    feature_names=feature_names,
    hyperparameters=best,
    metrics={"f1": f1, "auc": auc, "confusion": confusion.tolist()}
)
```

### 4. Daily Predictions

```python
# Load today's features
X_today = load_production_features(symbol='SPY', date='2025-01-13')

# Predict
proba = model.predict_proba(X_today)
predicted_class = np.argmax(proba)
confidence = np.max(proba)

# Save prediction
save_daily_prediction(
    date='2025-01-13',
    model_id=model_id,
    symbol='SPY',
    probabilities=proba.tolist(),
    predicted_class=predicted_class,
    confidence=confidence
)

# Update actual_class after 5 days
update_actual_class(
    date='2025-01-13',
    actual_class=actual_return > threshold
)
```

---

## Model Drift Detection

### Weekly Analysis

```python
# Get feature importance from Week 1
fi_week1 = get_feature_importance(model_id, week=1)

# Get feature importance from Week 2
fi_week2 = get_feature_importance(model_id, week=2)

# Calculate correlation
correlation = fi_week1['importance'].corr(fi_week2['importance'])

# Alert if correlation < 0.7
if correlation < 0.7:
    send_alert(f"Model drift detected! Correlation: {correlation:.2f}")
    log_drift_report(fi_week1, fi_week2)
```

**Drift Indicators:**
- Top 10 features change significantly
- New features emerge in top 100
- Overall correlation drops < 0.7
- Model performance (F1) drops > 10%

**Action on Drift:**
- Log drift report to database
- Send alert (email/log)
- Consider retraining model
- Analyze market regime change

---

## Success Criteria

- ✅ 3 models trained (SPY, QQQ, IWM)
- ✅ XGBoost + Bayesian Optimization
- ✅ Top 100 features per model
- ✅ Overfitting prevented (regularization, time-series CV)
- ✅ F1 score > 0.55 (better than random)
- ✅ Confusion matrix shows balanced performance
- ✅ Models saved to database (not external files)
- ✅ Feature importance tracked (drift detection)
- ✅ Daily predictions saved (for backtesting)
- ✅ Production features view created (streamlined)

---

## Open Questions

None - all specifications finalized by user.
