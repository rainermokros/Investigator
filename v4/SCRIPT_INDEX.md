# V4 Pipeline - Complete Script Index

## Master Scripts

| Script | Purpose | Usage |
|--------|---------|-------|
| `V4_PIPELINE_MASTER.py` | Orchestrate entire pipeline | `python3 v4/scripts/V4_PIPELINE_MASTER.py --status` |
| `V4_PIPELINE_DOCUMENTATION.py` | Show full documentation | `python3 v4/scripts/V4_PIPELINE_DOCUMENTATION.py` |

## Stage 1: Data Ingestion

| Script | Purpose | Input | Output |
|--------|---------|-------|--------|
| `ingest_market_data.py` | Ingest and deduplicate market data | Raw OHLCV files | `market_data_daily` |

## Stage 2: Feature Engineering

| Script | Purpose | Input | Output |
|--------|---------|-------|--------|
| `normalize_features_zscore.py` | 126-day rolling z-score normalization | Feature tables | Normalized features |
| `calculate_new_features.py` | Calculate 40 new features | OHLCV data | `new_features_daily` |

**Feature Tables Created:**
- `trades_features_daily` - 30 features per symbol
- `iv_features_daily` - 47 features per symbol
- `hv_features_daily` - 47 features per symbol
- `new_features_daily` - 40 features per target

## Stage 3: Target Calculation

| Script | Purpose | Input | Output |
|--------|---------|-------|--------|
| `calculate_targets.py` | Calculate binary targets | OHLCV for SPY/QQQ/IWM | `model_targets` |

## Stage 4: WoE Transformation & Feature Selection

| Script | Purpose | Input | Output | Transformers |
|--------|---------|-------|--------|-------------|
| `fit_woe_all_features.py` | Fit initial WoE | All features + targets | `woe_bins` | 25,740 (max_bins=5) |
| `step1_select_top_400_features.py` | Select by IV | `woe_bins` | `selected_features` | 1,200 (400×3) |
| `step2_fit_continuous_woe.py` | Fit continuous WoE | `selected_features` | `woe_bins_continuous` | 1,200 (max_bins=8) |
| `step3_xgboost_feature_selection.py` | XGBoost selection | WoE + new features | `top_features` | 300 (100×3) |
| `save_approved_features.py` | Save for monitoring | `top_features` | CSV + snapshot | Baseline |

**Master Pipeline:**
- `run_feature_selection_pipeline.py` - Runs steps 1-3 above

## Stage 5: Model Training

| Script | Purpose | Input | Output |
|--------|---------|-------|--------|
| `create_training_datasets.py` | Create WoE-transformed datasets | Approved features + WoE | `training_datasets` |
| `train_models.py` | Train LR + XGBoost | `training_datasets` | `trained_models` |
| `deploy_models.py` | Deploy best models | `trained_models` | `deployed_models` |

**Master Pipeline:**
- `run_model_training_pipeline.py` - Runs all 3 steps above

## Stage 6: Prediction & Monitoring

| Script | Purpose | Input | Output | Frequency |
|--------|---------|-------|--------|-----------|
| `daily_inference.py` | Generate predictions | Latest data + models | `predictions` | Daily |
| `check_feature_drift.py` | Monitor feature drift | New feature importance | Alert | Weekly |
| `monitor_model_performance.py` | Track model metrics | Predictions vs actual | Report | Weekly |

## Utility Scripts

| Script | Purpose |
|--------|---------|
| `debug_woe_fitting.py` | Debug WoE fitting issues |
| `test_optbinning_api.py` | Test OptBinning library |

## Quick Reference

### Run Complete Pipeline
```bash
# Feature selection
python3 v4/scripts/run_feature_selection_pipeline.py

# Model training
python3 v4/scripts/run_model_training_pipeline.py

# Check status
python3 v4/scripts/V4_PIPELINE_MASTER.py --status
```

### Daily Operations
```bash
# Update data
python3 v4/scripts/ingest_market_data.py
python3 v4/scripts/calculate_all_features.py

# Generate predictions
python3 v4/scripts/daily_inference.py

# Monitor drift
python3 v4/scripts/check_feature_drift.py
```

## Script Dependencies

```
Data Ingestion
    ↓
Feature Engineering
    ↓
Target Calculation
    ↓
WoE Fitting
    ↓
Feature Selection → Save Approved Features
    ↓
Model Training
    ↓
Deployment → Daily Predictions
    ↓
Monitoring
```

## File Locations

### Scripts
- `/home/bigballs/project/bot/v4/scripts/` - All pipeline scripts

### Data
- `/home/bigballs/project/bot/v4/data/` - Generated data files
- `/home/bigballs/project/bot/v4/data/approved_features/` - Approved feature lists

### Database
- `/home/bigballs/project/bot/db/sentiment_data.db` - Main database

## Table Summary

### Input Tables
- `market_data_daily` - Raw OHLCV

### Feature Tables
- `trades_features_daily` - 30 features
- `iv_features_daily` - 47 features
- `hv_features_daily` - 47 features
- `new_features_daily` - 40 features

### Target Table
- `model_targets` - Binary targets for SPY/QQQ/IWM

### WoE Tables
- `woe_bins` - Initial WoE (max_bins=5)
- `woe_bins_continuous` - Continuous WoE (max_bins=8)

### Selection Tables
- `selected_features` - Top 400 by IV
- `feature_importance` - All features with XGBoost scores
- `top_features` - Top 100 by XGBoost (approved)

### Model Tables
- `training_datasets` - WoE-transformed training data
- `trained_models` - All trained models
- `deployed_models` - Production models

### Monitoring Tables
- `predictions` - Daily predictions
- `feature_importance_snapshots` - Drift monitoring baseline

## Performance Metrics

### Model Performance (Test Set)
- SPY: 76.5% accuracy, 0.85 AUC
- QQQ: 72.8% accuracy, 0.83 AUC
- IWM: 75.3% accuracy, 0.83 AUC

### Training Time
- WoE Fitting: ~3 minutes
- Feature Selection: ~1 hour
- Model Training: ~1 minute

### Data Volume
- Raw Data: 537k rows
- Features: ~320k rows (4 tables)
- WoE Transformers: 26.9k rows
- Training Data: 2.4k rows

## Maintenance Schedule

### Daily
- Ingest latest data
- Calculate features
- Generate predictions

### Weekly
- Check feature drift
- Monitor model performance

### Quarterly
- Re-run feature selection
- Retrain models if drift > 20%

## Troubleshooting

### Pipeline Issues
```bash
# Check status
python3 v4/scripts/V4_PIPELINE_MASTER.py --status

# View database
sqlite3 db/sentiment_data.db "SELECT COUNT(*) FROM table_name"

# Check logs
tail -100 v4/data/deployment_report.txt
```

### Common Issues

**Issue**: WoE fitting fails
**Fix**: Check data quality, ensure targets exist

**Issue**: Model performance degrades
**Fix**: Check feature drift, retrain if needed

**Issue**: Missing predictions
**Fix**: Ensure latest data is ingested and features calculated

## Support

For detailed documentation:
```bash
python3 v4/scripts/V4_PIPELINE_DOCUMENTATION.py
```

For pipeline status:
```bash
python3 v4/scripts/V4_PIPELINE_MASTER.py --status
```
