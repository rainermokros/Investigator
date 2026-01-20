#!/usr/bin/env python3
"""
V4 PIPELINE DOCUMENTATION - COMPLETE OVERVIEW

This document provides a comprehensive overview of the entire V4 pipeline
from raw data ingestion to model predictions and monitoring.

============================================================================
PIPELINE ARCHITECTURE
============================================================================

The V4 pipeline processes 70+ ETF symbols to predict market direction
for 3 target symbols (SPY, QQQ, IWM) using machine learning.

DATA FLOW:
───────────

1. RAW DATA (70+ symbols)
   ↓
2. MARKET_DATA_DAILY (deduplicated daily bars)
   ↓
3. FEATURE TABLES (124 features per symbol)
   ├── trades_features_daily (30 features)
   ├── iv_features_daily (47 features)
   └── hv_features_daily (47 features)
   ↓
4. NEW_FEATURES_DAILY (40 features per target)
   └── momentum, trend, alpha, volume (4 × 10)
   ↓
5. MODEL_TARGETS (binary targets for SPY/QQQ/IWM)
   ↓
6. WOE_BINS (27,156 WoE transformers)
   ├── 8,580 for SPY
   ├── 8,580 for QQQ
   └── 8,580 for IWM
   ↓
7. SELECTED_FEATURES (top 400 per target by IV)
   ↓
8. WOE_BINS_CONTINUOUS (1,200 continuous WoE, max_bins=8)
   ↓
9. TOP_FEATURES (top 100 per target by XGBoost)
   ↓
10. TRAINING_DATASETS (WoE-transformed features)
    ↓
11. DEPLOYED_MODELS (3 production models)
    ↓
12. PREDICTIONS (daily forecasts)

============================================================================
DETAILED STAGE DESCRIPTIONS
============================================================================

STAGE 1: DATA INGESTION
────────────────────────

Purpose:
  Load raw market data from 70+ ETF symbols into database

Input:
  - Raw market data files (CSV/API)

Process:
  1. Import OHLCV data into market_data table
  2. Deduplicate to daily unique bars using ROW_NUMBER()
  3. Separate by what_to_show:
     - 'ASK' for ask indicators (IV features)
     - 'BID' for bid indicators
     - 'HISTORICAL_VOLATILITY' for HV features

Output:
  Table: market_data_daily
  - Columns: symbol, date, open, high, low, close, volume, what_to_show
  - Rows: ~537,728 deduplicated daily bars
  - Coverage: 2019-12-02 to 2026-01-14

Script:
  python3 v4/scripts/ingest_market_data.py

Key Metrics:
  - Symbols: 73 ETFs
  - Dates: 1,809 unique dates
  - Deduplication: Removed intraday duplicates

============================================================================

STAGE 2: FEATURE ENGINEERING
────────────────────────────

Purpose:
  Calculate predictive features from OHLCV data

2A. TRADES FEATURES (30 per symbol)
───────────────────────────────────

Input:
  - market_data_daily (what_to_show = 'ASK')

Features:
  1. IntraBaStrength - Intra-bar strength (close vs open)
  2. WickBodyRatio - Wick to body ratio
  3. UpperWick - Upper wick size
  4. LowerWick - Lower wick size
  5. PriceEfficiencyRatio - Price movement efficiency
  6. AverageDeviation - Average deviation from mean
  7. VolumeConcentration - Volume concentration pattern
  8. AvgPositionStrength - Average position strength
  9. TradeSize - Trade size indicator
  10. TradeImpact - Trade impact on price
  11. AvgDevNorm - Normalized average deviation
  12. CloseVsAvg - Close vs average price
  13. OpenEfficiency - Open price efficiency
  14. MidpointBias - Midpoint bias
  15. ClosePosition - Close position in range
  16. OpenPosition - Open position in range
  17. BodyMidpoint - Body midpoint
  18. VolumePerPrice - Volume per price unit
  19. TradeVelocity - Trade velocity
  20. VolumeIntensity - Volume intensity
  21. BarCountEfficiency - Bar count efficiency
  22. VolumeRangePressure - Volume range pressure
  23. TotalWickRatio - Total wick ratio
  24. WickImbalance - Wick imbalance
  25. BodySymmetry - Body symmetry
  26. TradeDensity - Trade density
  27. AverageReversion - Average reversion
  28. RangeUtilization - Range utilization
  29. VolumeAverageGap - Volume average gap
  30. BodyPosition - Body position

Output:
  Table: trades_features_daily
  - Rows: 110,722
  - Columns: 39 (5 OHLCV + 30 features + 4 metadata)

2B. IV FEATURES (47 per symbol)
──────────────────────────────

Input:
  - market_data_daily (what_to_show = 'ASK')

Features:
  1. IVPremiumShift - IV premium shift
  2. IVExpectationRange - IV expectation range
  3. IVRichness - IV richness indicator
  4. IVCheapness - IV cheapness indicator
  5. IVMomentum - IV momentum
  6. IVSkewDirection - IV skew direction
  7. OptionDemandPressure - Option demand pressure
  8. IVBuyingInterest - IV buying interest
  9. IVSellingPressure - IV selling pressure
  10. IVAccumulation - IV accumulation
  11. IVDistribution - IV distribution
  12. IVAbsorption - IV absorption
  13. FearGaugeShift - Fear gauge shift
  14. ComplacencyGauge - Complacency gauge
  15. IVPanicRatio - IV panic ratio
  16. IVStressTest - IV stress test
  17. MarketAnxiety - Market anxiety
  18. IVRelaxation - IV relaxation
  19. IVEfficiency - IV efficiency
  20. IVMeanReversion - IV mean reversion
  21. IVOscillation - IV oscillation
  22. IVStabilization - IV stabilization
  23. IVConvergence - IV convergence
  24. IVRegimeLevel - IV regime level
  25. IVTrendStrength - IV trend strength
  26. IVBodyRatio - IV body ratio
  27. IVWickRatio - IV wick ratio
  28. IVUpperRejection - IV upper rejection
  29. IVLowerSupport - IV lower support
  30. IVCrushPotential - IV crush potential
  31. IVExpansionRoom - IV expansion room
  32. IVAsymmetry - IV asymmetry
  33. PremiumExhaustion - Premium exhaustion
  34. IVRecoveryStrength - IV recovery strength
  35. IVPeakDecay - IV peak decay
  36. IVVolatility - IV volatility
  37. IVMidpointCross - IV midpoint cross
  38. IVBodyPosition - IV body position
  39. IVCenterGravity - IV center of gravity
  40. IVPremiumGradient - IV premium gradient
  41. VolSellSignal - Volatility sell signal
  42. VolBuySignal - Volatility buy signal
  43. IVRankIntrabar - IV rank intrabar
  44. PremiumDecayRate - Premium decay rate
  45. IVSpikeMagnitude - IV spike magnitude

Output:
  Table: iv_features_daily
  - Rows: 100,056
  - Columns: 51 (5 OHLCV + 47 features - 1)

2C. HV FEATURES (47 per symbol)
──────────────────────────────

Input:
  - market_data_daily (what_to_show = 'HISTORICAL_VOLATILITY')

Features:
  (Same structure as IV features but for historical volatility)
  1. HVPremiumShift through 47. HVSpikeMagnitude

Output:
  Table: hv_features_daily
  - Rows: 108,464
  - Columns: 51 (5 OHLCV + 46 features)

2D. NEW FEATURES (40 per target symbol)
──────────────────────────────────────

Input:
  - market_data_daily for SPY, QQQ, IWM

Features:
  Momentum (10):
    - momentum_1d through momentum_10d
      Price change over N days

  Trend (10):
    - trend_z_10 through trend_z_100
      Z-score of price over N-day window

  Alpha (10):
    - alpha_1d through alpha_10d
      Relative strength vs equal-weighted benchmark

  Volume (10):
    - volume_ratio_1d through volume_ratio_10d
      Volume ratio vs N-day average

Output:
  Table: new_features_daily
  - Rows: 100,024
  - Columns: 42 (date + 40 features + symbol)

2E. Z-SCORE NORMALIZATION
───────────────────────────

Purpose:
  Normalize features using 126-day rolling z-score per symbol

Process:
  For each feature:
    z_score = (value - rolling_mean_126) / rolling_std_126

Applied to:
  - trades_features_daily (30 features)
  - iv_features_daily (47 features)
  - hv_features_daily (47 features)

Output:
  Overwrites feature tables with normalized values

============================================================================

STAGE 3: TARGET CALCULATION
────────────────────────────

Purpose:
  Calculate binary classification targets for SPY, QQQ, IWM

Target Definition:
  target_value = 1 if price goes up in next 3 days
  target_value = 0 otherwise

Calculation:
  1. For each date, look forward 3 days
  2. Check if max(close in next 3 days) > close today
  3. Set target to 1 if true, else 0

Output:
  Table: model_targets
  - Rows: 2,403 (764 SPY + 822 QQQ + 822 IWM)
  - Columns: symbol, date, target_value

Distribution:
  SPY: 397 zeros, 367 ones (52%/48%)
  QQQ: 426 zeros, 396 ones (52%/48%)
  IWM: 426 zeros, 396 ones (52%/48%)

Script:
  python3 v4/scripts/calculate_targets.py

============================================================================

STAGE 4: WOE TRANSFORMATION & FEATURE SELECTION
────────────────────────────────────────────────

Purpose:
  Transform features using Weight of Evidence (WoE) and select best features

4A. INITIAL WOE FITTING (max_bins=5)
───────────────────────────────────

Input:
  - All features from 73 symbols (124 per symbol)
  - Targets for SPY, QQQ, IWM

Process:
  For each target symbol (SPY, QQQ, IWM):
    For each feature from all 73 symbols:
      1. Fit OptBinning transformer
         - max_n_bins = 5
         - min_bin_size = 0.05 (5%)
         - monotonic_trend = 'auto'
      2. Calculate Information Value (IV)
      3. Save transformer to database

Output:
  Table: woe_bins
  - Rows: 25,740 (8,580 × 3 targets)
  - Columns: symbol, feature_name, binning_transformer,
              n_bins, splits, iv, woe_stats

IV Statistics:
  - Min: 0.0000
  - Max: 0.5573
  - Average: 0.0177

Script:
  python3 v4/scripts/fit_woe_all_features.py

4B. SELECT TOP 400 BY IV
──────────────────────────

Purpose:
  Select top 400 features per target by Information Value

Process:
  For each target symbol:
    1. Rank all features by IV (descending)
    2. Select top 400
    3. Save to selected_features table

Output:
  Table: selected_features
  - Rows: 1,200 (400 × 3 targets)
  - Columns: symbol, feature_name, rank, iv

Script:
  python3 v4/scripts/step1_select_top_400_features.py

Top Features by IV:
  SPY: GRW_VolumeIntensity (0.55), GRW_TradeSize (0.48)
  QQQ: PALL_IVCenterGravity (0.56), PALL_IVPremiumShift (0.48)
  IWM: PALL_MarketAnxiety (0.30), VPL_TradeDensity (0.25)

4C. CONTINUOUS WOE FITTING (max_bins=8)
────────────────────────────────────────

Purpose:
  Fit more granular WoE for selected features

Process:
  For each target symbol:
    For each of 400 selected features:
      1. Fit OptBinning transformer
         - max_n_bins = 8 (more granular)
         - min_bin_size = 0.05 (5%)
         - monotonic_trend = 'auto'
      2. Save to woe_bins_continuous table

Output:
  Table: woe_bins_continuous
  - Rows: 1,200 (400 × 3 targets)
  - Columns: symbol, feature_name, binning_transformer,
              n_bins, splits, iv, woe_stats

Script:
  python3 v4/scripts/step2_fit_continuous_woe.py

4D. XGBOOST FEATURE SELECTION
──────────────────────────────

Purpose:
  Use XGBoost to find top 100 features per target

Process:
  For each target symbol:
    1. Load 400 WoE-transformed features + 40 new features = 440
    2. Run XGBoost with 5-fold time-series cross-validation
    3. Calculate average feature importance across folds
    4. Select top 100 by importance
    5. Save to feature_importance and top_features tables

XGBoost Parameters:
  - n_estimators: 100
  - max_depth: 6
  - learning_rate: 0.1
  - subsample: 0.8
  - colsample_bytree: 0.8
  - CV: 5-fold time-series

Output:
  Tables:
    - feature_importance: All 440 features with importance scores
    - top_features: Top 100 features per target

Script:
  python3 v4/scripts/step3_xgboost_feature_selection.py

Top Features by XGBoost:
  SPY: trend_z_100 (0.014), momentum_10d (0.011)
  QQQ: RSP_TradeDensity (0.009), ARKF_AverageDeviation (0.008)
  IWM: PEJ_VolumeRangePressure (0.010), FINX_IVMeanReversion (0.010)

4E. SAVE APPROVED FEATURES
───────────────────────────

Purpose:
  Save approved feature names for daily drift monitoring

Process:
  1. Load top 100 features per target
  2. Save to multiple formats:
     - CSV files for review
     - JSON for programmatic access
     - SQL view for queries
  3. Create baseline snapshot in feature_importance_snapshots

Output:
  Files:
    - v4/data/approved_features/SPY_top_100_features.csv
    - v4/data/approved_features/QQQ_top_100_features.csv
    - v4/data/approved_features/IWM_top_100_features.csv
    - v4/data/approved_features/all_targets_top_100_features.csv
    - v4/data/approved_features/approved_features.json

  Database:
    - v_approved_features (SQL view)
    - feature_importance_snapshots (baseline)

Script:
  python3 v4/scripts/save_approved_features.py

Monitoring Workflow:
  1. Run XGBoost feature importance on latest data
  2. Compare with baseline (2026-01-15)
  3. Detect drift: features dropping in rank or importance
  4. Alert if drift > 20%

============================================================================

STAGE 5: MODEL TRAINING
────────────────────────

Purpose:
  Train and deploy machine learning models

5A. CREATE TRAINING DATASETS
─────────────────────────────

Purpose:
  Create WoE-transformed training datasets

Process:
  For each target symbol:
    1. Load approved top 100 features
    2. Load raw features (trades, IV, HV)
    3. Load new features (40 features)
    4. Apply WoE transformation using woe_bins_continuous
    5. Merge with targets
    6. Handle missing values (fill with 0)
    7. Save to training_datasets table

Output:
  Table: training_datasets
  - Rows: 2,403 (764 SPY + 822 QQQ + 822 IWM)
  - Columns: symbol, date, features (JSON), target_value

Features per target:
  - SPY: 121 features
  - QQQ: 118 features
  - IWM: 122 features

Script:
  python3 v4/scripts/create_training_datasets.py

5B. TRAIN MODELS
────────────────

Purpose:
  Train Logistic Regression and XGBoost models

Process:
  For each target symbol:
    1. Load training dataset
    2. Run 5-fold time-series cross-validation:
       - Fold 1: Train on 2020-2021, Test on 2021-2022
       - Fold 2: Train on 2020-2022, Test on 2022-2023
       - Fold 3: Train on 2020-2023, Test on 2023-2024
       - Fold 4: Train on 2020-2024, Test on 2024-2024
       - Fold 5: Train on 2020-2024, Test on 2024-2026
    3. Calculate metrics: Accuracy, Precision, Recall, F1, AUC
    4. Train final models on all data
    5. Save to trained_models table

Models:
  - Logistic Regression:
    - max_iter: 1000
    - class_weight: balanced
    - random_state: 42

  - XGBoost:
    - n_estimators: 100
    - max_depth: 6
    - learning_rate: 0.1
    - subsample: 0.8
    - colsample_bytree: 0.8
    - random_state: 42

Output:
  Table: trained_models
  - Rows: 6 (2 models × 3 targets)
  - Columns: symbol, model_type, model_data (pickle), metrics (JSON)

Script:
  python3 v4/scripts/train_models.py

Cross-Validation Results:
  SPY:
    Logistic Regression: Acc=76.5%, F1=0.79, AUC=0.85
    XGBoost:             Acc=64.7%, F1=0.67, AUC=0.72

  QQQ:
    Logistic Regression: Acc=72.8%, F1=0.74, AUC=0.83
    XGBoost:             Acc=63.8%, F1=0.62, AUC=0.71

  IWM:
    Logistic Regression: Acc=75.3%, F1=0.77, AUC=0.83
    XGBoost:             Acc=63.4%, F1=0.64, AUC=0.70

5C. DEPLOY BEST MODELS
──────────────────────

Purpose:
  Select best models and deploy to production

Process:
  For each target symbol:
    1. Compare Logistic Regression vs XGBoost
    2. Select model with highest AUC
    3. Deploy to deployed_models table

Selection:
  SPY: Logistic Regression (AUC=0.8485)
  QQQ: Logistic Regression (AUC=0.8250)
  IWM: Logistic Regression (AUC=0.8341)

Result:
  Logistic Regression outperformed XGBoost for all targets,
  indicating WoE transformation successfully linearized relationships.

Output:
  Table: deployed_models
  - Rows: 3 (1 model per target)
  - Columns: symbol, model_type, model_data, metrics, deployed_at

Script:
  python3 v4/scripts/deploy_models.py

Deployment Report:
  v4/data/deployment_report.txt

============================================================================

STAGE 6: MODEL PREDICTION
──────────────────────────

Purpose:
  Generate daily predictions using deployed models

Process:
  For each target symbol (SPY, QQQ, IWM):
    1. Load latest data for all 73 symbols
    2. Calculate features (trades, IV, HV, new)
    3. Normalize features using z-score
    4. Apply WoE transformation for top 100 features
    5. Load deployed model
    6. Generate prediction (probability)
    7. Convert to binary (1 if probability > 0.5)
    8. Save to predictions table

Output:
  Table: predictions
  - Columns: symbol, date, prediction, probability, model_type

Script:
  python3 v4/scripts/daily_inference.py

Frequency:
  Run daily after market close

============================================================================

STAGE 7: MONITORING
────────────────────

7A. FEATURE DRIFT MONITORING
─────────────────────────────

Purpose:
  Detect model drift by tracking feature importance changes

Process:
  1. Run XGBoost feature importance on latest data
  2. Compare with baseline (2026-01-15)
  3. Calculate drift metrics:
     - Rank change: difference in feature ranking
     - Importance change: difference in importance score
  4. Alert if drift > 20%

Alerts:
  - Feature dropped out of top 100
  - Feature importance decreased > 20%
  - Feature ranking changed > 20 positions

Script:
  python3 v4/scripts/check_feature_drift.py

7B. MODEL PERFORMANCE MONITORING
─────────────────────────────────

Purpose:
  Track model performance on new data

Process:
  1. Compare predictions with actual outcomes
  2. Calculate metrics: Accuracy, Precision, Recall, F1, AUC
  3. Track over time (rolling 30-day window)
  4. Alert if performance degrades > 5%

Script:
  python3 v4/scripts/monitor_model_performance.py

============================================================================

DATABASE SCHEMA SUMMARY
========================================================================

Core Tables:
  1. market_data_daily - Raw OHLCV (deduplicated)
  2. trades_features_daily - 30 trades features
  3. iv_features_daily - 47 IV features
  4. hv_features_daily - 47 HV features
  5. new_features_daily - 40 new features
  6. model_targets - Binary targets

Feature Engineering:
  7. woe_bins - WoE transformers (max_bins=5)
  8. woe_bins_continuous - Continuous WoE (max_bins=8)
  9. selected_features - Top 400 by IV
  10. feature_importance - All features with XGBoost scores
  11. top_features - Top 100 by XGBoost (approved)

Models:
  12. training_datasets - WoE-transformed training data
  13. trained_models - All trained models
  14. deployed_models - Production models

Monitoring:
  15. predictions - Daily predictions
  16. feature_importance_snapshots - Drift monitoring baseline

Views:
  - v_approved_features - Approved feature list

============================================================================

SCRIPT SUMMARY
========================================================================

Pipeline Scripts:
  1. v4/scripts/V4_PIPELINE_MASTER.py - Master orchestrator
  2. v4/scripts/ingest_market_data.py - Data ingestion
  3. v4/scripts/calculate_all_features.py - Feature engineering
  4. v4/scripts/calculate_targets.py - Target calculation
  5. v4/scripts/fit_woe_all_features.py - Initial WoE fitting
  6. v4/scripts/step1_select_top_400_features.py - IV selection
  7. v4/scripts/step2_fit_continuous_woe.py - Continuous WoE
  8. v4/scripts/step3_xgboost_feature_selection.py - XGBoost selection
  9. v4/scripts/save_approved_features.py - Save approved features
  10. v4/scripts/create_training_datasets.py - Create training data
  11. v4/scripts/train_models.py - Train models
  12. v4/scripts/deploy_models.py - Deploy models
  13. v4/scripts/daily_inference.py - Generate predictions
  14. v4/scripts/check_feature_drift.py - Monitor drift
  15. v4/scripts/monitor_model_performance.py - Monitor performance

Master Pipelines:
  - v4/scripts/run_feature_selection_pipeline.py (Steps 1-3)
  - v4/scripts/run_model_training_pipeline.py (Steps 4-6)

============================================================================

QUICK START
========================================================================

1. Check pipeline status:
   python3 v4/scripts/V4_PIPELINE_MASTER.py --status

2. Run feature selection:
   python3 v4/scripts/run_feature_selection_pipeline.py

3. Run model training:
   python3 v4/scripts/run_model_training_pipeline.py

4. Generate daily predictions:
   python3 v4/scripts/daily_inference.py

5. Check feature drift:
   python3 v4/scripts/check_feature_drift.py

============================================================================
END OF DOCUMENTATION
============================================================================
"""

if __name__ == '__main__':
    print(__doc__)
