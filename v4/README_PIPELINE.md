# V4 Pipeline - Complete Overview

## Executive Summary

The V4 pipeline processes **70+ ETF symbols** to predict market direction for **3 target symbols** (SPY, QQQ, IWM) using machine learning. It achieves **76-84% AUC** with Logistic Regression models trained on **100 carefully selected features** per target.

## Quick Reference

### Pipeline Status
```bash
python3 v4/scripts/V4_PIPELINE_MASTER.py --status
```

### Key Numbers
- **Symbols Processed**: 73 ETFs
- **Features per Symbol**: 124 (30 trades + 47 IV + 47 HV)
- **New Features**: 40 per target (4 × 10 vectors)
- **WoE Transformers**: 25,740 (initial) → 1,200 (continuous)
- **Selected Features**: 300 (100 per target)
- **Training Samples**: 2,403
- **Model AUC**: 0.825 - 0.849
- **Model Accuracy**: 73 - 77%

## Pipeline Stages

### 1. Data Ingestion
- **Input**: Raw OHLCV data for 70+ ETFs
- **Process**: Deduplicate to daily unique bars
- **Output**: `market_data_daily` table
- **Script**: `python3 v4/scripts/ingest_market_data.py`

### 2. Feature Engineering
- **Trades Features**: 30 per symbol (price patterns, volume analysis)
- **IV Features**: 47 per symbol (implied volatility indicators)
- **HV Features**: 47 per symbol (historical volatility indicators)
- **New Features**: 40 per target (momentum, trend, alpha, volume)
- **Normalization**: 126-day rolling z-score
- **Output**: 4 feature tables with ~110k rows each
- **Script**: `python3 v4/scripts/calculate_all_features.py`

### 3. Target Calculation
- **Targets**: SPY, QQQ, IWM
- **Definition**: Binary - 1 if price goes up in next 3 days
- **Output**: `model_targets` table (2,403 targets)
- **Script**: `python3 v4/scripts/calculate_targets.py`

### 4. WoE Transformation & Feature Selection

#### 4a. Initial WoE Fitting
- **Transformers**: 25,740 (8,580 × 3 targets)
- **Parameters**: max_bins=5, min_bin_size=0.05
- **Output**: `woe_bins` table
- **Script**: `python3 v4/scripts/fit_woe_all_features.py`

#### 4b. Select Top 400 by IV
- **Method**: Rank by Information Value (IV)
- **Output**: `selected_features` table (1,200 rows)
- **Script**: `python3 v4/scripts/step1_select_top_400_features.py`

#### 4c. Continuous WoE Fitting
- **Transformers**: 1,200 (400 × 3 targets)
- **Parameters**: max_bins=8, min_bin_size=0.05
- **Output**: `woe_bins_continuous` table
- **Script**: `python3 v4/scripts/step2_fit_continuous_woe.py`

#### 4d. XGBoost Feature Selection
- **Method**: XGBoost with 5-fold time-series CV
- **Output**: `top_features` table (300 rows)
- **Script**: `python3 v4/scripts/step3_xgboost_feature_selection.py`

#### 4e. Save Approved Features
- **Purpose**: Save feature names for drift monitoring
- **Output**: CSV files + baseline snapshot
- **Script**: `python3 v4/scripts/save_approved_features.py`

### 5. Model Training

#### 5a. Create Training Datasets
- **Process**: Apply WoE to approved features
- **Output**: `training_datasets` table (2,403 rows)
- **Script**: `python3 v4/scripts/create_training_datasets.py`

#### 5b. Train Models
- **Models**: Logistic Regression, XGBoost
- **Validation**: 5-fold time-series CV
- **Output**: `trained_models` table (6 models)
- **Script**: `python3 v4/scripts/train_models.py`

#### 5c. Deploy Best Models
- **Selection**: Highest AUC (Logistic Regression won)
- **Output**: `deployed_models` table (3 models)
- **Script**: `python3 v4/scripts/deploy_models.py`

### 6. Model Prediction
- **Process**: Daily inference using deployed models
- **Output**: `predictions` table
- **Script**: `python3 v4/scripts/daily_inference.py`

### 7. Monitoring
- **Feature Drift**: Track importance changes
- **Performance**: Track model metrics
- **Scripts**:
  - `python3 v4/scripts/check_feature_drift.py`
  - `python3 v4/scripts/monitor_model_performance.py`

## Database Schema

### Core Tables
| Table | Rows | Description |
|-------|------|-------------|
| `market_data_daily` | 537k | Raw OHLCV (deduplicated) |
| `trades_features_daily` | 110k | 30 trades features |
| `iv_features_daily` | 100k | 47 IV features |
| `hv_features_daily` | 108k | 47 HV features |
| `new_features_daily` | 100k | 40 new features |
| `model_targets` | 2.4k | Binary targets |

### Feature Selection
| Table | Rows | Description |
|-------|------|-------------|
| `woe_bins` | 25.7k | WoE transformers (max_bins=5) |
| `woe_bins_continuous` | 1.2k | Continuous WoE (max_bins=8) |
| `selected_features` | 1.2k | Top 400 by IV |
| `feature_importance` | 1.3k | All features with XGBoost scores |
| `top_features` | 300 | Top 100 by XGBoost (approved) |

### Models
| Table | Rows | Description |
|-------|------|-------------|
| `training_datasets` | 2.4k | WoE-transformed training data |
| `trained_models` | 6 | All trained models |
| `deployed_models` | 3 | Production models |

### Monitoring
| Table | Description |
|-------|-------------|
| `predictions` | Daily predictions |
| `feature_importance_snapshots` | Drift monitoring baseline |

## Model Performance

### Final Deployed Models (Logistic Regression)

| Target | AUC | Accuracy | F1 | Precision | Recall |
|--------|-----|----------|----|----|----|
| SPY | 0.8485 | 76.5% | 0.79 | 0.74 | 0.88 |
| QQQ | 0.8250 | 72.8% | 0.74 | 0.71 | 0.78 |
| IWM | 0.8341 | 75.3% | 0.77 | 0.70 | 0.87 |

### Cross-Validation Results
- **Method**: 5-fold time-series cross-validation
- **Training Period**: 2020-06 to 2024-12
- **Test Period**: 2021-09 to 2026-01
- **Folds**:
  - Fold 1: Train 2020-21, Test 2021-22
  - Fold 2: Train 2020-22, Test 2022-23
  - Fold 3: Train 2020-23, Test 2023-24
  - Fold 4: Train 2020-24, Test 2024-24
  - Fold 5: Train 2020-24, Test 2024-26

## Approved Features

### Top 10 Features Per Target

**SPY:**
1. trend_z_100 (importance: 0.0141)
2. momentum_10d (0.0108)
3. FINX_TradeSize (0.0105)
4. trend_z_90 (0.0105)
5. TLT_TradeSize (0.0089)

**QQQ:**
1. RSP_TradeDensity (0.0089)
2. ARKF_AverageDeviation (0.0080)
3. trend_z_100 (0.0078)
4. trend_z_90 (0.0076)
5. CIBR_VolumeIntensity (0.0069)

**IWM:**
1. PEJ_VolumeRangePressure (0.0100)
2. FINX_IVMeanReversion (0.0099)
3. alpha_10d (0.0097)
4. LIT_VolumeIntensity (0.0091)
5. PEJ_VolumeConcentration (0.0086)

### Feature Type Breakdown
- **Trend features**: 9-10 per target (highest importance)
- **Alpha features**: 4-6 per target
- **Momentum features**: 1-5 per target
- **Volume features**: 2-3 per target
- **Cross-asset features**: 70-80 per target (from other ETFs)

## Daily Workflow

### 1. Update Data
```bash
# Ingest latest market data
python3 v4/scripts/ingest_market_data.py

# Calculate features
python3 v4/scripts/calculate_all_features.py

# Update targets
python3 v4/scripts/calculate_targets.py
```

### 2. Generate Predictions
```bash
python3 v4/scripts/daily_inference.py
```

### 3. Monitor Drift
```bash
# Check feature importance drift
python3 v4/scripts/check_feature_drift.py

# Monitor model performance
python3 v4/scripts/monitor_model_performance.py
```

### 4. Retrain (if needed)
```bash
# Re-run feature selection quarterly
python3 v4/scripts/run_feature_selection_pipeline.py

# Retrain models
python3 v4/scripts/run_model_training_pipeline.py
```

## Key Files

### Scripts
- `v4/scripts/V4_PIPELINE_MASTER.py` - Master orchestrator
- `v4/scripts/V4_PIPELINE_DOCUMENTATION.py` - Full documentation
- `v4/scripts/run_feature_selection_pipeline.py` - Feature selection
- `v4/scripts/run_model_training_pipeline.py` - Model training

### Data
- `v4/data/approved_features/SPY_top_100_features.csv`
- `v4/data/approved_features/QQQ_top_100_features.csv`
- `v4/data/approved_features/IWM_top_100_features.csv`
- `v4/data/deployment_report.txt`
- `v4/data/feature_importance_report.txt`

## Troubleshooting

### Check Pipeline Status
```bash
python3 v4/scripts/V4_PIPELINE_MASTER.py --status
```

### View Logs
```bash
# Feature selection logs
tail -100 v4/data/feature_importance_report.txt

# Deployment report
cat v4/data/deployment_report.txt
```

### Database Queries
```sql
-- Check latest data
SELECT MAX(date) FROM market_data_daily;

-- Check model performance
SELECT * FROM deployed_models;

-- View predictions
SELECT * FROM predictions
WHERE date >= date('now', '-7 days')
ORDER BY date DESC;

-- Check feature drift
SELECT * FROM feature_importance_snapshots
WHERE snapshot_date = '2026-01-15';
```

## Retraining Schedule

### Quarterly (Every 3 Months)
1. Run feature selection pipeline
2. Compare new features with approved baseline
3. If drift > 20%, retrain models
4. Deploy new models

### When Performance Degrades
1. Monitor metrics: Accuracy, AUC, F1
2. If degradation > 5%, investigate
3. Check feature drift
4. Retrain if necessary

## Contact & Support

For issues or questions:
1. Check this README
2. Run `--status` to see pipeline state
3. Review logs in `v4/data/`
4. Check database tables

## Version History

- **v4.0** (2026-01-15): Initial release
  - Complete pipeline implementation
  - 27,156 WoE transformers fitted
  - 300 approved features
  - 3 production models deployed
  - Feature drift monitoring enabled
