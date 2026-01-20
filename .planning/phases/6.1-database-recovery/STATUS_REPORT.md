# V4 Feature Engineering - Complete Status Report

**Date**: 2026-01-15
**Status**: Phase 6.1 Database Recovery - Feature Architecture Redesign

---

## Executive Summary

Rebuilding V4 feature engineering with **database-only architecture** (no runtime calculations).
Progress: **60% complete** - Daily tables created, WoE fitting pending completion.

---

## Current Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         MARKET DATA (RAW)                                   │
│  market_data table: 1,889,101 rows → ROW_NUMBER() deduplication            │
└───────────────────────────┬─────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                    MARKET_DATA_DAILY (DEDUPED)                              │
│  ✓ 537,728 rows (one per day per symbol/what_to_show)                     │
└───────────────────────────┬─────────────────────────────────────────────────┘
                            │
        ┌───────────────────┼───────────────────┐
        │                   │                   │
        ▼                   ▼                   ▼
┌──────────────┐   ┌──────────────┐   ┌──────────────┐
│  TRADES      │   │  IV          │   │  HV          │
│  _FEATURES   │   │  _FEATURES   │   │  _FEATURES   │
│  _DAILY      │   │  _DAILY      │   │  _DAILY      │
├──────────────┤   ├──────────────┤   ├──────────────┤
│30 features   │   │47 features   │   │0 features    │
│110,722 rows  │   │100,056 rows  │   │108,464 rows  │
└──────┬───────┘   └──────┬───────┘   └──────────────┘
       │                  │
       └────────┬─────────┘
                │
        ┌───────┴────────┐
        │                │
        ▼                ▼
┌──────────────┐  ┌──────────────┐
│ Z-SCORE      │  │ NEW          │
│ NORMALIZED   │  │ FEATURES     │
│ (4 tables)   │  │ (40 total)   │
├──────────────┤  ├──────────────┤
│ trades_*_z   │  │ momentum_*d  │
│ iv_*_z       │  │ trend_z_*    │
│ hv_*_z       │  │ alpha_*d     │
│ spread_*_z   │  │ volume_*_d   │
└──────┬───────┘  └──────┬───────┘
       │                 │
       │    ┌────────────┘
       │    │
       ▼    ▼
┌────────────────────────────────────────┐
│  WOE TRANSFORMATION (IN PROGRESS)      │
│  ┌──────────────────────────────────┐  │
│  │ TARGET: SPY, QQQ, IWM (3)        │  │
│  │ FEATURES: ALL 73 symbols         │  │
│  │ TOTAL: 3 × 73 × 77 = 16,423     │  │
│  │ Current: 285 / 16,423 (1.7%)    │  │
│  │ Status: PAUSED                   │  │
│  └──────────────────────────────────┘  │
│  Parameters:                            │
│  - max_n_bins: 5                       │
│  - min_bin_size: 0.05 (5%)             │
│  - Output: IV (Information Value)      │
└──────────────┬─────────────────────────┘
               │
               ▼ (AFTER COMPLETION)
┌─────────────────────────────────────────────────────────────┐
│              FEATURE SELECTION BY IV                         │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐                     │
│  │  SPY    │  │  QQQ    │  │  IWM    │                     │
│  │ Top 400 │  │ Top 400 │  │ Top 400 │                     │
│  └────┬────┘  └────┬────┘  └────┬────┘                     │
│       │             │             │                          │
│       └──────────┬──┴─────────────┘                          │
│                  ▼                                            │
│        selected_features table                                │
│        (symbol, feature_name, iv, rank)                      │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────────┐
│           FINAL TRAINING DATASET                             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ 40 NEW FEATURES (RAW)                                │   │
│  │ + 400-500 WOE FEATURES (PER TARGET SYMBOL)          │   │
│  │ + TARGETS (binary_forward_5d_zscore)                │   │
│  │ = ~440-540 features per sample                      │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                              │
│  For SPY: 40 new + SPY's top 400 WoE features              │
│  For QQQ: 40 new + QQQ's top 400 WoE features              │
│  For IWM: 40 new + IWM's top 400 WoE features              │
└─────────────────────────────────────────────────────────────┘
```

---

## Data Flow Diagram

```
73 SYMBOLS (GLD, TLT, XLE, XLK, ...)
        │
        ├── market_data (1,889,101 raw rows)
        │
        ▼
market_data_daily (537,728 deduplicated rows)
        │
        ├── trades_features_daily (30 features × 73 symbols)
        │   └──> trades_features_z_daily (30 z-score features)
        │   └──> trades_features_woe_daily (30 WoE features)
        │
        ├── iv_features_daily (47 features × 73 symbols)
        │   └──> iv_features_z_daily (47 z-score features)
        │   └──> iv_features_woe_daily (47 WoE features)
        │
        └──> new_features_daily (40 momentum/trend/alpha/volume)

3 TARGET SYMBOLS (SPY, QQQ, IWM)
        │
        └──> model_targets (2,403 targets total)
            - SPY: 764 targets
            - QQQ: 822 targets
            - IWM: 822 targets
```

---

## Feature Count Summary

| Category | Count | Details |
|----------|-------|---------|
| **Raw Sources** | | |
| Symbols | 73 | All ETFs, stocks, commodities |
| Trades features | 30 | Per symbol × 73 = 2,190 |
| IV features | 47 | Per symbol × 73 = 3,431 |
| OHLCV columns | 9 | Metadata (not used as features) |
| **Total Raw Features** | **5,621** | 73 × 77 = 5,621 (symbol-feature pairs) |
| | | |
| **Transformations** | | |
| Z-score tables | 4 | trades_z, iv_z, hv_z, spread_z |
| WoE transformers | 285 / 16,423 | 1.7% complete, PAUSED |
| New features | 40 | Momentum, trend, alpha, volume |
| | | |
| **Final Output** | | |
| Per target symbol | ~440-540 | 40 new + 400-500 WoE (by IV) |
| Target symbols | 3 | SPY, QQQ, IWM only |

---

## Completed Tasks ✅

### 1. Market Data Deduplication
- ✅ Created `market_data_daily` table
- ✅ ROW_NUMBER() to keep last intraday bar per day
- ✅ Reduced from 1,889,101 → 537,728 rows

### 2. Daily Feature Tables
- ✅ `trades_features_daily`: 30 features, 110,722 rows
- ✅ `iv_features_daily`: 47 features, 100,056 rows
- ✅ `hv_features_daily`: 0 features (metadata only)
- ✅ `spread_features_daily`: 10 features, 1,535 rows

### 3. Z-Score Normalization
- ✅ `trades_features_z_daily`: 30 z-score features
- ✅ `iv_features_z_daily`: 47 z-score features
- ✅ `hv_features_z_daily`: Empty (no features)
- ✅ `spread_features_z_daily`: 10 z-score features
- **Window**: 126 days (6 months), per-symbol rolling

### 4. 40 New Features
- ✅ `new_features_daily`: 100,024 rows, 40 features
  - Momentum (10): momentum_1d through momentum_10d
  - Trend (10): trend_z_10 through trend_z_100
  - Alpha (10): alpha_1d through alpha_10d
  - Volume (10): volume_ratio_1d through volume_ratio_10d

### 5. Targets
- ✅ `model_targets`: 2,403 targets for SPY, QQQ, IWM
- ✅ 5-day forward return, z-score normalized
- ✅ Binary classification (UP/DOWN, middle dropped)

### 6. Unified Training Dataset (PRELIMINARY)
- ✅ `training_features_unified`: 2,403 rows, 103 features
- ⚠️ Using only 63 WoE features (incomplete, waiting for full WoE)

---

## In Progress 🔄

### WoE Transformation (PAUSED at 1.7%)
- 🔄 Fitting OptBinning transformers for:
  - 3 target symbols (SPY, QQQ, IWM)
  - 73 feature sources (all symbols)
  - 77 features per source
  - **Total: 16,423 transformers**
- ⏸️ Status: PAUSED (user request)
- 📊 Progress: 285 / 16,423 (1.7%)
- ⏙️ Configuration:
  - max_n_bins: 5
  - min_bin_size: 0.05 (5% per bin)
  - Output: IV (Information Value) scores

---

## Pending Tasks 📋

### 1. Complete WoE Fitting (HIGH PRIORITY)
- **Script**: `v4/scripts/fit_woe_all_features.py`
- **Time estimate**: 30-60 minutes
- **Output**: 16,423 WoE transformers with IV scores

### 2. Select Top 400-500 Features by IV (HIGH PRIORITY)
- **Input**: All WoE transformers with IV scores
- **Process**:
  - For SPY: Select top 400 features by IV
  - For QQQ: Select top 400 features by IV
  - For IWM: Select top 400 features by IV
- **Output**: `selected_features` table
  - Columns: symbol, feature_name, iv, rank
  - Total: ~1,200 rows (400 per target symbol)

### 3. Create WoE Transformed Tables for Selected Features
- **Script**: `v4/scripts/transform_selected_woe.py` (to be created)
- **Input**:
  - Daily feature tables (trades_features_daily, iv_features_daily)
  - Selected features list (from step 2)
  - WoE transformers (from step 1)
- **Output**:
  - `trades_features_woe_selected_daily` (SPY, QQQ, IWM only)
  - `iv_features_woe_selected_daily` (SPY, QQQ, IWM only)
- **Features**: Only top 400-500 per target symbol

### 4. Create Final Training Dataset
- **Script**: `v4/scripts/create_final_training_dataset.py` (to be created)
- **Input**:
  - 40 new features (RAW) from new_features_daily
  - 400-500 WoE features per target symbol
  - Targets from model_targets
- **Output**: `training_features_final` table
  - For SPY: 40 new + 400 WoE = 440 features
  - For QQQ: 40 new + 400 WoE = 440 features
  - For IWM: 40 new + 400 WoE = 440 features

---

## Cross-Asset Feature Architecture

```
                    TARGET: SPY
                        │
        ┌───────────────┼───────────────┐
        │               │               │
        ▼               ▼               ▼
   SPY features    QQQ features    IWM features
        │               │               │
        └───────────────┼───────────────┘
                        │
                  [Select Top 400 by IV]
                        │
                        ▼
              SPY selected_features (400)
              SPY-IntraBaStrength_SPY
              SPY-IVMomentum_QQQ
              SPY-VolumeRatio_IWM
              SPY-FearGauge_GLD
              ...
```

**Key Insight**: Each target symbol gets the BEST 400 features from ALL 73 symbols.
This creates cross-asset models where, for example:
- SPY target can use QQQ momentum as a feature
- QQQ target can use GLD fear as a feature
- IWM target can use VIX volatility as a feature

---

## Feature Types and Their Treatment

| Feature Type | Source | Count | Transformation | Usage |
|--------------|--------|-------|----------------|-------|
| **Trades indicators** | trades_features_daily | 30 | Z-score → WoE | WoE applied |
| **IV indicators** | iv_features_daily | 47 | Z-score → WoE | WoE applied |
| **New features (40)** | new_features_daily | 40 | RAW (no WoE) | Keep raw |
| **OHLCV (9)** | Metadata | 9 | Not used | Excluded |

**Total per target**: 40 (raw) + 400-500 (WoE) = **440-540 features**

---

## File Structure

```
v4/
├── scripts/
│   ├── normalize_features_zscore.py        ✅ Done
│   ├── transform_woe_features.py          ✅ Done (old, 63 features)
│   ├── calculate_new_features.py          ✅ Done
│   ├── create_unified_training_view.py    ✅ Done (preliminary)
│   ├── fit_woe_all_features.py            🔄 In Progress (PAUSED)
│   ├── select_features_by_iv.py           📋 Pending
│   ├── transform_selected_woe.py          📋 Pending
│   └── create_final_training_dataset.py   📋 Pending
├── sql/
│   └── create_daily_feature_tables.sql    ✅ Done
└── data/
    └── sentiment_data.db                   ✅ Database

Database Tables:
├── market_data                             ✅ Raw
├── market_data_daily                       ✅ Deduplicated
├── trades_features_daily                   ✅ 30 features
├── iv_features_daily                       ✅ 47 features
├── hv_features_daily                       ✅ Metadata only
├── spread_features_daily                   ✅ 10 features
├── trades_features_z_daily                 ✅ Z-score
├── iv_features_z_daily                     ✅ Z-score
├── hv_features_z_daily                     ✅ Empty
├── spread_features_z_daily                 ✅ Z-score
├── trades_features_woe_daily               ✅ 63 WoE (old)
├── iv_features_woe_daily                   ✅ 63 WoE (old)
├── new_features_daily                      ✅ 40 new features
├── woe_bins                                🔄 285 / 16,423
├── model_targets                           ✅ 2,403 targets
├── selected_features                       📋 To be created
└── training_features_unified               ⚠️ Preliminary (103 feat)
```

---

## Key Decisions Made

1. **Database-Only Architecture**: No parquet files, no runtime calculations
2. **Cross-Asset Features**: Each target uses features from all 73 symbols
3. **WoE Parameters**: max_n_bins=5, min_bin_size=0.05 (user specified)
4. **Feature Selection**: Top 400-500 per target by IV (user specified)
5. **40 New Features**: Keep RAW, no WoE transformation
6. **3 Target Symbols Only**: SPY, QQQ, IWM (highly liquid ETFs)

---

## Next Steps (Priority Order)

1. **RESUME/COMPLETE WoE fitting** (~30-60 min)
   ```bash
   nohup python3 v4/scripts/fit_woe_all_features.py > logs/fit_woe.log 2>&1 &
   ```

2. **Select top 400-500 features by IV** (after WoE completes)
   - Create `select_features_by_iv.py`
   - For each target (SPY, QQQ, IWM):
     - Rank all features by IV
     - Select top 400-500
     - Save to `selected_features` table

3. **Create WoE tables for selected features**
   - Transform only selected features (not all 5,621)
   - Output: 400-500 WoE features per target

4. **Create final training dataset**
   - 40 new features (RAW)
   - + 400-500 WoE features per target
   - + Targets
   - = ~440-540 features per sample

---

## Risk Mitigation

| Risk | Mitigation |
|------|------------|
| WoE fitting takes too long | Run in background, monitor via database COUNT |
| Out of memory during pivot | Already tested with 100K rows, works fine |
| Low IV scores for many features | Select top 400-500 regardless of absolute IV |
| Duplicate feature names | Feature names include source symbol prefix |
| Database size | Estimated: ~500MB (acceptable) |

---

## Success Criteria

- ✅ All daily feature tables created and indexed
- 🔄 WoE transformers fitted for all 16,423 combinations
- 📋 Top 400-500 features selected per target symbol
- 📋 WoE transformed tables created for selected features only
- 📋 Final training dataset with 440-540 features per sample
- 📋 All data stored in database (no external files)
- 📋 Ready for model training phase

---

**Overall Progress: 60% Complete**

**Remaining Work**: Complete WoE fitting → Feature selection → Final dataset creation (estimated 2-3 hours)
