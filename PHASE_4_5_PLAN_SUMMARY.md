# Phase 4 & 5: ML Pipeline - Complete Plan Summary

## User Specifications

1. **Target:** V4 Forward Price Return (Binary)
2. **Features:** Top 100
3. **Horizon:** 5 days
4. **Threshold:** Dynamic (top 1/3 per asset)
5. **Models:** Separate (SPY, QQQ, IWM)
6. **IV Indicators:** Yes (fix NaN)

## Phase 4: ML Feature Engineering (2 Plans)

### 04-01: Target Generation ✅ PLAN CREATED
**Objective:** Generate daily binary targets with dynamic thresholds

**Tasks:**
1. Create generate_targets.py
2. Create database tables (4 tables)
3. Run initial generation and verify

**Output:** model_targets table with daily targets

### 04-02: Feature Selection (PLAN NEEDED)
**Objective:** Select top 100 features per asset and fix IV NaN issues

**Tasks:**
1. Create feature_loader.py (load from views → pandas)
2. Fix IV NaN issues (forward-fill or default)
3. Create feature_selector.py (XGBoost importance)
4. Select top 100 features per asset
5. Save feature lists to database

**Output:** Top 100 features per symbol

## Phase 5: ML Prediction Engine (3 Plans)

### 05-01: Model Training (PLAN NEEDED)
**Objective:** Train XGBoost models with Bayesian Optimization

**Tasks:**
1. Create train_model.py (XGBoost + hyperopt)
2. Implement time-series cross-validation
3. Bayesian optimization (50 evaluations)
4. Regularization (prevent overfitting)
5. Save models to production_models table
6. Save feature importance to feature_importance table
7. Backtesting on newest data (F1, confusion matrix)

**Output:** 3 trained models (SPY, QQQ, IWM)

### 05-02: Production Features (PLAN NEEDED)
**Objective:** Create production features view (streamlined)

**Tasks:**
1. Create production_features_SPY view (top 100 features)
2. Create production_features_QQQ view
3. Create production_features_IWM view
4. Document feature lists
5. Create query script for production

**Output:** 3 database views (production features)

### 05-03: Prediction & Drift Tracking (PLAN NEEDED)
**Objective:** Daily predictions and weekly drift analysis

**Tasks:**
1. Create predict.py (daily predictions)
2. Save to daily_predictions table
3. Update actual_class after 5 days
4. Create drift_analysis.py (weekly)
5. Compare feature importance week-over-week
6. Alert on drift (correlation < 0.7)

**Output:** Daily predictions + drift reports

## Database Schema

### Tables
1. **model_targets** - Daily targets (04-01)
2. **production_models** - Trained models (05-01)
3. **feature_importance** - Feature tracking (05-01, 05-03)
4. **daily_predictions** - Predictions (05-03)

### Views
1. **production_features_SPY** - Top 100 SPY features (05-02)
2. **production_features_QQQ** - Top 100 QQQ features (05-02)
3. **production_features_IWM** - Top 100 IWM features (05-02)

## Execution Order

Phase 4 → Phase 5 (must be sequential)

Within Phase 4:
- 04-01 → 04-02 (sequential)

Within Phase 5:
- 05-01 → 05-02 → 05-03 (sequential)

## Success Criteria

### Phase 4
- ✅ Targets generated daily
- ✅ Top 100 features selected per asset
- ✅ IV NaN issues fixed
- ✅ Feature lists saved to database

### Phase 5
- ✅ 3 models trained (SPY, QQQ, IWM)
- ✅ XGBoost + Bayesian Optimization
- ✅ Overfitting prevented
- ✅ F1 score > 0.55
- ✅ Production features views created
- ✅ Daily predictions saved
- ✅ Drift tracking working

## Next Steps

1. Execute 04-01 (Target Generation)
2. Execute 04-02 (Feature Selection)
3. Execute 05-01 (Model Training)
4. Execute 05-02 (Production Features)
5. Execute 05-03 (Prediction & Drift)

**All data in database, no external files!**
