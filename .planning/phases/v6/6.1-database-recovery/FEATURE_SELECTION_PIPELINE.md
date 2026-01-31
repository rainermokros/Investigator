# V4 Feature Selection Pipeline - Complete Guide

## Overview

After WoE fitting completes, this pipeline will:
1. **Select top 400 features by IV** per target symbol
2. **Fit continuous WoE** (max_bins=8, 5% min bin size)
3. **Run XGBoost** to find top 100 most important features
4. **PAUSE** for user approval with detailed report

---

## Pipeline Steps

### Prerequisites

✅ **WoE Fitting Complete** (27,156 transformers)
- Script: `v4/scripts/fit_woe_all_features.py`
- Status: Currently running (PID: 29009)
- Features: 124 per symbol (30 trades + 47 IV + 47 HV)
- Targets: 3 (SPY, QQQ, IWM)
- Sources: 73 symbols
- Total: 3 × 73 × 124 = 27,156

✅ **Install Dependencies**
```bash
pip install xgboost scikit-learn optbinning pandas numpy
```

---

### Step 1: Select Top 400 Features by IV

**Script**: `v4/scripts/step1_select_top_400_features.py`

**Process**:
- Loads all 27,156 WoE transformers from `woe_bins`
- For each target symbol (SPY, QQQ, IWM):
  - Rank all features by Information Value (IV)
  - Select top 400 features
  - Save to `selected_features` table
  - Export to `v4/data/top_400_features_by_iv.csv`

**Output**:
- `selected_features` table: 1,200 rows (400 × 3 targets)
- Columns: symbol, feature_name, rank, iv
- CSV export for reference

**Run manually**:
```bash
python3 v4/scripts/step1_select_top_400_features.py
```

---

### Step 2: Fit Continuous WoE for Selected Features

**Script**: `v4/scripts/step2_fit_continuous_woe.py`

**Process**:
- Loads the 400 selected features per target
- Fits NEW OptBinning transformers with:
  - **max_n_bins = 8** (more granular than before)
  - **min_bin_size = 0.05** (5% per bin)
- Saves to `woe_bins_continuous` table

**Why Two WoE Tables?**
1. `woe_bins` (max_bins=5): Used for IV-based feature selection
2. `woe_bins_continuous` (max_bins=8): Final WoE for model training

**Output**:
- `woe_bins_continuous` table: 1,200 transformers (400 × 3)
- Columns: symbol, feature_name, binning_transformer, n_bins, splits, iv, woe_stats

**Run manually**:
```bash
python3 v4/scripts/step2_fit_continuous_woe.py
```

---

### Step 3: XGBoost Feature Selection

**Script**: `v4/scripts/step3_xgboost_feature_selection.py`

**Process**:
- For each target symbol:
  - Loads 400 WoE-transformed features + 40 new features = 440 total
  - Runs XGBoost with 5-fold time-series cross-validation
  - Calculates feature importance scores
  - Selects top 100 features by importance
  - Saves to `feature_importance` and `top_features` tables
- Generates detailed report for user approval

**Output**:
- `feature_importance` table: All features with importance scores
- `top_features` table: Top 100 features per target
- `v4/data/feature_importance_report.txt`: Detailed report

**Run manually**:
```bash
python3 v4/scripts/step3_xgboost_feature_selection.py
```

---

### Master Pipeline Script

**Script**: `v4/scripts/run_feature_selection_pipeline.py`

Runs all 3 steps in sequence with proper error handling:

```bash
python3 v4/scripts/run_feature_selection_pipeline.py
```

This will:
1. Ask for confirmation
2. Run Step 1 → Step 2 → Step 3
3. Generate feature importance report
4. **PAUSE** for your review and approval

---

## Expected Output

### After Step 1: Top 400 Features by IV

```
SPY Top 400 Features (sample):
  1. SPY-IVMomentum_SPY              IV=0.1534
  2. SPY-FearGauge_VIX               IV=0.1421
  3. SPY-VolumeConcentration_QQQ      IV=0.1389
  ...
400. SPY-HVVolatility_SPY            IV=0.0201
```

### After Step 2: Continuous WoE Transformers

```
woe_bins_continuous table:
- 1,200 transformers total
- 8 bins max (vs 5 bins before)
- More granular WoE transformation
```

### After Step 3: Top 100 Features by XGBoost

```
SPY Top 100 Features (sample):
  1. momentum_5d                    Importance=0.0823
  2. SPY-IVMomentum_QQQ             Importance=0.0765
  3. trend_z_20                     Importance=0.0712
  ...
100. HVHVMeanReversion_TLT         Importance=0.0034

Feature Type Breakdown:
  Momentum: 15 features, avg_importance=0.0456
  Trend: 22 features, avg_importance=0.0412
  IV: 35 features, avg_importance=0.0389
  HV: 18 features, avg_importance=0.0298
  Trades: 10 features, avg_importance=0.0345
```

---

## Report Structure

The feature importance report will show:

### For EACH Target Symbol (SPY, QQQ, IWM):

1. **Top 100 Features** by XGBoost importance
   - Rank, Feature Name, Importance Score

2. **Feature Type Breakdown**
   - How many features from each type (Momentum, Trend, Alpha, Volume, IV, HV, Trades)
   - Average importance per type

3. **Approval Section**
   - Asks you to review and approve
   - Options: Approve, Modify, Re-run

---

## Decision Points

### At Report Review:

**Option 1: Approve**
- Use the top 100 features as-is
- Proceed to model training

**Option 2: Modify**
- Manually adjust feature list
- Add/remove specific features
- Re-run with custom list

**Option 3: Re-run**
- Change XGBoost parameters
- Use different cross-validation strategy
- Try different feature count (e.g., top 150)

---

## Database Tables Created

### Pipeline Tables:

1. **`selected_features`** (Step 1)
   - Top 400 features by IV
   - Used for continuous WoE fitting

2. **`woe_bins_continuous`** (Step 2)
   - Final WoE transformers (max_bins=8)
   - Ready for model training

3. **`feature_importance`** (Step 3)
   - All features with XGBoost importance scores
   - Full ranking

4. **`top_features`** (Step 3)
   - Top 100 features per target
   - Final selection for model training

---

## File Structure

```
v4/
├── scripts/
│   ├── step1_select_top_400_features.py       ✅ Created
│   ├── step2_fit_continuous_woe.py             ✅ Created
│   ├── step3_xgboost_feature_selection.py      ✅ Created
│   └── run_feature_selection_pipeline.py       ✅ Created
└── data/
    ├── top_400_features_by_iv.csv               📋 Generated by Step 1
    └── feature_importance_report.txt            📋 Generated by Step 3
```

---

## Timeline

### Current Status:
- ✅ WoE Fitting: Running (PID: 29009)
  - Progress: Loading data (9,000+ columns)
  - ETA: 1-2 hours

### After WoE Completes:
1. **Step 1**: ~5 minutes
2. **Step 2**: ~30-45 minutes (400 features × 3 targets)
3. **Step 3**: ~15-20 minutes (XGBoost training)
4. **Review**: Manual approval

**Total Pipeline Time**: ~1 hour (after WoE completes)

---

## Next Steps After Approval

Once you approve the top 100 features:

1. Create final WoE-transformed training datasets
2. Train models (Logistic Regression + XGBoost)
3. Evaluate with time-series cross-validation
4. Deploy best models

---

## Commands Reference

```bash
# Check WoE fitting progress
sqlite3 db/sentiment_data.db "SELECT COUNT(*) FROM woe_bins;"

# Run pipeline (after WoE completes)
python3 v4/scripts/run_feature_selection_pipeline.py

# Or run steps individually
python3 v4/scripts/step1_select_top_400_features.py
python3 v4/scripts/step2_fit_continuous_woe.py
python3 v4/scripts/step3_xgboost_feature_selection.py

# View report
cat v4/data/feature_importance_report.txt
```

---

## Status Summary

✅ **COMPLETE**:
- HV features added (47 per symbol)
- Scripts created for all pipeline steps
- Ready to run after WoE fitting completes

🔄 **IN PROGRESS**:
- WoE fitting (27,156 transformers)
- ETA: 1-2 hours

📋 **PENDING YOUR APPROVAL**:
- Top 100 features per target (after pipeline runs)
- Feature importance report review

---

**The pipeline is ready and will pause for your approval! 🎯**
