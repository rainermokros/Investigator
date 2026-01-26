# Task 2: V4 ML Pipeline Components and Data Flow

## Pipeline Overview

The V4 ML pipeline follows a complete workflow from raw data to predictions:

```
Raw Data (20 views) → Feature Engineering → WoE Transformation → Model Training → Predictions → SQLite
                                            ↑
                                     Pre-fitted transformers
```

## Key Components

### 1. Production Pipeline Orchestrator
**File:** `v4/ml/run_production_pipeline.py`

**Purpose:** Main entry point for production ML predictions

**Orchestration Steps:**
1. Data collection validation (ensure latest data exists)
2. WoE transformation validation (using pre-fitted transformers)
3. Model availability validation (active models exist)
4. Inference execution (load model → transform features → predict)
5. Prediction storage (daily_predictions table)

**Validation Functions:**
- `validate_data_collection()` - Check freshness (≤ 1 day old)
- `validate_model_availability()` - Check active model exists
- `validate_woe_transformers()` - Check WoE bins exist

**Usage:**
```bash
python v4/ml/run_production_pipeline.py --symbols SPY,QQQ
python v4/ml/run_production_pipeline.py --dry-run  # Validate only
```

### 2. Model Training Pipeline
**File:** `v4/ml/train_production_models.py`

**Purpose:** Train XGBoost models with Bayesian optimization

**Training Workflow:**
1. `load_training_data()` - Load features and targets, merge on date
2. `split_features_targets()` - Extract X, y, feature_names
3. `optimize_hyperparameters()` - Bayesian optimization (50 evaluations)
4. `train_final_model()` - Train with best params, evaluate on test set
5. `save_model_to_db()` - Store model, imputer, metadata in database
6. `save_feature_importance()` - Rank and store feature importance

**Data Pipeline Details:**
- Time-based merge with date normalization
- Inner join: only days with both features AND targets
- Sort by date ascending for time-series split
- 80/20 train/test split (time-based)

**Bayesian Optimization:**
- Algorithm: TPE (Tree-structured Parzen Estimator)
- Evaluations: 50 (configurable)
- CV: TimeSeriesSplit (5-fold)
- Objective: Maximize F1 macro score
- NaN handling: Fit imputer on TRAIN fold only, transform both

**Hyperparameter Space:**
```python
SPACE = {
    'max_depth': 3-8,
    'learning_rate': 0.01-0.2,
    'n_estimators': 50-300,
    'subsample': 0.7-1.0,
    'colsample_bytree': 0.7-1.0,
    'min_child_weight': 1-10,
    'gamma': 0-0.5,
    'reg_alpha': 0-1.0,
    'reg_lambda': 0.5-2.0,
}
```

**Metrics Tracked:**
- F1 (macro, binary)
- Precision, Recall
- AUC-ROC
- Log Loss
- Confusion Matrix

**Success Criteria:** F1 macro > 0.55

### 3. Production Inference
**File:** `v4/ml/production_inference.py`

**Purpose:** Generate predictions using trained models

**Inference Workflow:**
1. `load_active_model()` - Load model, imputer, feature_names from database
2. `load_woe_transformers()` - Load OptBinning transformers
3. `collect_current_features()` - Get latest features from views
4. `apply_woe_transformation()` - Transform features using WoE
5. `generate_prediction()` - Predict class and probability
6. `save_prediction()` - Store in daily_predictions table

**Model Storage Format:**
- Table: `hybrid_models` or `production_models`
- Columns: model_blob (pickle), imputer_blob (pickle), feature_names (JSON), woe_bin_ids (JSON)
- Active flag: Only one model per symbol is active

**Prediction Storage Format:**
- Table: `daily_predictions`
- Columns: date, model_id, symbol, probabilities (JSON), predicted_class, confidence, created_at
- Probabilities: `[P(class 0), P(class 1)]` array

### 4. Feature Engineering & Loading
**File:** `v4/ml/load_production_features.py`

**Purpose:** Load top 100 features for model training/inference

**Feature Sources:**
- Core indicator views: ask_indicators, bid_indicators, iv_indicators, trades_indicators
- Spread views: ask_spy_vix_ask_strength_spread, iv_spy_vix_premium_shift_spread, etc.

**Feature Selection:**
- Reads from `selected_features` table
- Top 100 features per symbol by Information Value
- Symbol-prefixed feature names (e.g., "SPY-rsi", "QQQ-IVMeanReversion")

**Deduplication:**
- Keeps latest record per day
- Handles mixed date formats (with/without timezone)
- Sort by date descending, drop_duplicates, sort ascending for output

**Output Format:**
- DataFrame with columns: date, symbol, feature1, feature2, ...
- One row per date-symbol combination
- Symbol-prefixed feature names

### 5. WoE Transformation & Feature Selection
**File:** `v4/ml/optbinning_features.py`

**Purpose:** Apply OptBinning WoE transformation and select features by IV

**Processing Workflow:**
1. Load view data (with or without symbol column)
2. Deduplicate (latest per day)
3. Merge with targets (on date + symbol)
4. Apply OptBinning to each feature
5. Save WoE bins and IV scores to database
6. Select top N features per symbol

**All Views Processed (20 total):**
```
Core:
- ask_indicators, bid_indicators, iv_indicators, trades_indicators

Spread Views:
- ask_spy_vix_ask_strength_spread
- bid_spy_vix_bid_strength_spread
- iv_spy_gld_premium_shift_spread
- iv_spy_tlt_momentum_spread
- iv_spy_tlt_premium_shift_spread
- iv_spy_vix_efficiency_spread
- iv_spy_vix_momentum_spread
- iv_spy_vix_premium_shift_spread
- v_ask_spy_vix_strength, v_bid_spy_vix_strength
- v_spy_gld_ps, v_spy_tlt_mom, v_spy_tlt_ps
- v_spy_vix_eff, v_spy_vix_mom, v_spy_vix_ps
```

**OptBinning Configuration:**
```python
OPTBINNING_PARAMS = {
    'max_n_bins': 10,          # Balance granularity vs overfitting
    'min_bin_size': 0.05,      # Minimum 5% per bin
    'solver': 'cp',            # Constraint programming (optimal)
    'prebinning_method': 'quantile',
    'cat_unknown': 0.0         # WoE=0 for unknown/new values
}
```

**IV Thresholds:**
- not_useful: < 0.02 (exclude)
- weak: 0.02 - 0.1
- medium: 0.1 - 0.3
- strong: > 0.3

**Feature Selection:**
- Select top N features per symbol (default: 100)
- Filter by IV > 0.02 (useful)
- Set `selected=1` flag and rank in feature_information_value table

**Output Tables:**
- `woe_bins` - OptBinning transformer objects (pickle)
- `feature_information_value` - IV scores, strength, selected flag, rank

### 6. WoE Feature Loading for Training
**File:** `v4/ml/load_production_features.py`

**Function:** `load_woe_features(symbol, conn, feature_names=None)`

**Workflow:**
1. Load top 100 feature names from feature_information_value table
2. Load raw features (symbol-prefixed)
3. Load targets from model_targets table
4. Merge on normalized date (YYYY-MM-DD)
5. Load WoE binning transformers from woe_bins table
6. Apply WoE transformation to each feature
7. Return X_woe (DataFrame), y (array), feature_names, woe_bin_ids

**Handling Missing Features:**
- Tries feature with and without symbol prefix
- Logs warning if not found
- Continues with available features

## Data Flow Diagrams

### Complete ML Pipeline
```
┌─────────────────────────────────────────────────────────────────┐
│                    RAW DATA COLLECTION                          │
│  20 views: ask/bid/iv/trades indicators + spread views          │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                  FEATURE ENGINEERING                             │
│  - Load raw features from views                                 │
│  - Deduplicate (latest per day)                                 │
│  - Merge with targets (on date)                                 │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                WOE TRANSFORMATION (OptBinning)                   │
│  - Fit OptBinning on each feature                               │
│  - Calculate Information Value (IV)                             │
│  - Save transformers and IV to database                         │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│               FEATURE SELECTION (by IV)                         │
│  - Select top 100 features per symbol                           │
│  - Filter IV > 0.02 (useful)                                    │
│  - Set selected=1 flag and rank                                 │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                  MODEL TRAINING                                 │
│  - Load WoE-transformed features                                │
│  - Bayesian optimization (50 evals, TimeSeriesSplit CV)         │
│  - Train final model with best params                           │
│  - Evaluate on test set (80/20 split)                          │
│  - Save model, imputer, metadata to database                    │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                 PRODUCTION INFERENCE                             │
│  - Load active model and WoE transformers                       │
│  - Collect current features                                     │
│  - Apply WoE transformation                                     │
│  - Generate predictions                                         │
│  - Save to daily_predictions table                              │
└─────────────────────────────────────────────────────────────────┘
```

### Training Pipeline Detail
```
1. LOAD DATA
   ├─ load_production_features(symbol) → Raw features (symbol-prefixed)
   ├─ model_targets table → Binary targets (binary_forward_5d_zscore)
   └─ Merge on normalized date (YYYY-MM-DD)

2. PREPARE FEATURES
   ├─ Exclude columns: date, symbol, target_value
   ├─ X: Feature matrix (100 columns)
   └─ y: Target vector (binary)

3. BAYESIAN OPTIMIZATION
   ├─ TimeSeriesSplit (5-fold)
   ├─ For each fold:
   │   ├─ Fit SimpleImputer on TRAIN fold
   │   ├─ Transform TRAIN and TEST
   │   ├─ Train XGBoost with params
   │   └─ Calculate F1 macro
   ├─ Return mean F1 (negative for minimization)
   └─ Best params: Maximize F1

4. TRAIN FINAL MODEL
   ├─ 80/20 time-based split
   ├─ Impute NaN (fit on train only)
   ├─ Train with best params
   ├─ Evaluate on test set
   └─ Calculate metrics (F1, AUC, precision, recall, log loss)

5. SAVE TO DATABASE
   ├─ production_models table
   │   ├─ model_blob (pickle)
   │   ├─ imputer_blob (pickle)
   │   ├─ feature_names (JSON)
   │   ├─ hyperparameters (JSON)
   │   ├─ metrics (JSON)
   │   └─ is_active = 1 (deactivate old models)
   └─ feature_importance table
       ├─ model_id
       ├─ feature_name
       ├─ importance score
       └─ rank
```

### Inference Pipeline Detail
```
1. VALIDATE
   ├─ Data collection (freshness ≤ 1 day)
   ├─ Model availability (is_active = 1)
   └─ WoE transformers exist

2. LOAD ARTIFACTS
   ├─ Active model (pickle from hybrid_models)
   ├─ Imputer (pickle, XGBoost only)
   └─ Feature names (JSON)

3. LOAD WOE TRANSFORMERS
   └─ woe_bins table (pickle OptBinning objects)

4. COLLECT FEATURES
   └─ load_production_features(symbol) → Latest row

5. APPLY WOE TRANSFORMATION
   ├─ For each feature:
   │   ├─ Find transformer (with/without symbol prefix)
   │   └─ transformer.transform(feature_values)
   └─ X_woe: Transformed features

6. GENERATE PREDICTION
   ├─ Impute NaN (if XGBoost)
   ├─ model.predict(X_woe) → class (0 or 1)
   └─ model.predict_proba(X_woe) → [P(0), P(1)]

7. SAVE PREDICTION
   └─ daily_predictions table
       ├─ date, model_id, symbol
       ├─ probabilities (JSON array)
       ├─ predicted_class, confidence
       └─ created_at
```

## Feature Catalog

### Core Indicator Features

**ask_indicators:**
- AskOpenStrength, AskDefense, AskPressure, AskSizeImbalance
- (Additional technical indicators related to ask side of order book)

**bid_indicators:**
- BidOpenStrength, BidDefense, BidPressure, BidSizeImbalance
- (Additional technical indicators related to bid side of order book)

**iv_indicators:**
- IVMeanReversion, IVRichness, IVSkewDirection, IVExpansionRoom
- (Implied volatility technical indicators)

**trades_indicators:**
- midpoint, oc_mid, max_open_close, min_open_close
- high, low, close, open, average, volume
- (Price and volume indicators)

### Spread Features
Symbol vs. VIX/GLD/TLT spreads for:
- AskStrength, BidStrength
- IVPremiumShift, IVMomentum, IVEfficiency
- PriceEfficiencyRatio, IntraBaStrength
- (v_ prefix denotes velocity/acceleration indicators)

## Model Types & Algorithms

### XGBoost Classifier
**Primary model for binary prediction**

**Hyperparameters:**
- max_depth: 3-8 (tree depth)
- learning_rate: 0.01-0.2 (step size shrinkage)
- n_estimators: 50-300 (number of trees)
- subsample: 0.7-1.0 (row sampling)
- colsample_bytree: 0.7-1.0 (column sampling)
- min_child_weight: 1-10 (minimum sum of instance weight)
- gamma: 0-0.5 (minimum loss reduction)
- reg_alpha: 0-1.0 (L1 regularization)
- reg_lambda: 0.5-2.0 (L2 regularization)

**Advantages:**
- Handles missing values internally (via imputer)
- Fast training and prediction
- Good performance on tabular data
- Feature importance built-in

### OptBinning (WoE Transformation)
**Weight of Evidence binning for feature engineering**

**Configuration:**
- max_n_bins: 10 (balance granularity vs overfitting)
- min_bin_size: 0.05 (5% minimum per bin)
- solver: 'cp' (constraint programming - optimal)
- prebinning_method: 'quantile'
- cat_unknown: 0.0 (WoE=0 for unknown values)

**Benefits:**
- Handles non-linear relationships
- Monotonic transformation
- IV scores for feature selection
- Robust to outliers

## Cron Schedule

**Daily Training (scheduled manually, not automated):**
```bash
# Run when retraining needed (e.g., monthly)
python v4/ml/train_production_models.py --symbols SPY,QQQ,IWM --max-evals 50
```

**Daily Inference (automated via cron):**
```bash
# 9:00 AM ET - Before market open
python v4/ml/run_production_pipeline.py --symbols SPY,QQQ,IWM
```

**Feature Selection (run after feature engineering updates):**
```bash
# Run when new features added or data drift detected
python v4/ml/optbinning_features.py --symbols SPY,QQQ,IWM --top-n 100
```

## Database Tables

**Training Tables:**
- `model_targets` - Binary targets (binary_forward_5d_zscore)
- `trades_indicators` - Main feature table (all symbol-prefixed features)
- `woe_bins` - OptBinning transformers (pickle)
- `feature_information_value` - IV scores, strength, selected flag
- `production_models` - Trained models (pickle), imputer, metadata
- `feature_importance` - Feature ranking by importance

**Inference Tables:**
- `daily_predictions` - Prediction results (date, model_id, symbol, probabilities, class)

**View Tables (20 total):**
- Core: ask_indicators, bid_indicators, iv_indicators, trades_indicators
- Spreads: Various SPY-VIX, SPY-GLD, SPY-TLT spreads

## Integration Points

**With Strategies:**
- Strategies consume predictions from daily_predictions table
- ML probability (0.0-1.0) routed to appropriate strategy via StrategyRouter
- BinaryPredictionStrategy loads model directly for custom inference

**With Data Layer:**
- All features stored in SQLite database
- Views provide pre-computed indicators
- Raw data in trades_indicators table (symbol-prefixed)

**With Execution:**
- Predictions drive trade signals
- Signals executed via execution layer
- No direct IB interaction in ML pipeline
