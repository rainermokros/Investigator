# Market Regime Project - Complete Roadmap

## Project Overview

**Goal:** Build a complete market regime detection and trading system using ML predictions.

**Current Status (What We ACTUALLY Have):**
- ✅ **Phase 1: Raw Data Collected** - Parquet files in `market_regime/data/raw/`
  - SPY_daily.parquet (2,515 rows, 2017-2025)
  - QQQ_daily.parquet
  - IWM_daily.parquet
  - VIX_daily.parquet
  - GLD_daily.parquet

**What We Need:**
- **Phase 2:** Convert Raw Data → Features + Targets (calculate indicators + regime labels)
- **Phase 3:** ML Model Training (XGBoost, LightGBM, Random Forest)
- Phase 4: Model Evaluation & Backtesting
- Phase 5: Strategy Implementation
- Phase 6: Production Deployment

---

## Phase 1: Data Collection ✅ COMPLETE

**Status:** Done
**Duration:** Completed
**Last Step:** Collected raw daily data

**Delivered:**
- `market_regime/data/raw/SPY_daily.parquet` - SPY price data (2017-2025)
- `market_regime/data/raw/QQQ_daily.parquet` - QQQ price data
- `market_regime/data/raw/IWM_daily.parquet` - IWM price data
- `market_regime/data/raw/VIX_daily.parquet` - VIX volatility index
- `market_regime/data/raw/GLD_daily.parquet` - Gold ETF

**Data Schema:**
```
Each parquet file:
- Columns: [index, date, open, high, low, close, volume, average, barCount]
- Rows: ~2,500 (2017-2025 daily data)
- Size: ~130KB per file
- Total: 660KB across all files
```

---

## Phase 2: Raw Data → Features + Targets 🚧 NEXT

**Goal:** Convert raw parquet data to features and targets for ML modeling

**This phase does BOTH:**
1. **Feature Engineering:** Calculate 50+ technical indicators
2. **Target Generation:** Create regime labels (bullish/bearish/neutral)

**Output:** Dataset with 50+ feature columns + 1 target column (regime_class)

### Plan 2.1: Create Feature Engineering Module

**File to create:** `market_regime/ml/feature_engineering.py`

**Features to Calculate:**

**Price Features (20+):**
- Returns: 1d, 5d, 10d, 20d
- Moving averages: 5d, 10d, 20d, 50d, 200d
- MA crossovers: (5-20), (20-50), (50-200)
- RSI(14): Relative Strength Index
- MACD: Moving Average Convergence Divergence
- Bollinger Bands: upper, lower, bandwidth, %B
- ATR(14): Average True Range
- 52-week high/low and % from high/low

**Volume Features (5+):**
- Volume SMA: 20d, 50d
- Volume ratio: current / 20d average
- On-balance volume (OBV)
- Volume trend

**Volatility Features (10+):**
- Historical volatility: 10d, 20d, 30d, 60d
- Realized volatility
- VIX: from VIX_daily.parquet
- Volatility trend: rising/falling/stable

**Time Features (5+):**
- Day of week
- Month of year
- Day in month
- Quarter of year

**Derived Features (from raw data):**
- IV rank (from VIX)
- Trend strength (price change over period)
- Put/call ratio (if options data available)

**Command:**
```bash
cd market_regime
python -m ml.feature_engineering \
    --data-dir data/raw/ \
    --output-dir data/processed/ \
    --symbols SPY QQQ IWM VIX
```

**Output:**
- `market_regime/data/processed/SPY_features.parquet` - With 50+ features
- `market_regime/data/processed/QQQ_features.parquet`
- `market_regime/data/processed/IWM_features.parquet`
- `market_regime/data/processed/VIX_features.parquet`

---

## Phase 3: Regime Labeling 📋 FUTURE

**Goal:** Label historical data with market regimes (bullish/bearish/neutral)

### Plan 3.1: Create Regime Labeling Module

**File to create:** `market_regime/ml/label_regimes.py`

**Approach:**
1. Calculate regime rules for each day:
   - Bullish: Price > 20d MA and positive momentum
   - Bearish: Price < 20d MA and negative momentum
   - Neutral: Otherwise

2. Label each row with regime_class:
   - 0 = Bullish
   - 1 = Bearish
   - 2 = Neutral

**Command:**
```bash
cd market_regime
python -m ml.label_regimes \
    --input-dir data/processed/ \
    --output-dir data/labeled/
```

**Output:**
- `market_regime/data/labeled/SPY_labeled.parquet` - Features + regime labels
- `market_regime/data/labeled/QQQ_labeled.parquet`
- `market_regime/data/labeled/IWM_labeled.parquet`

---

## Phase 4: ML Model Training 📋 FUTURE

**Goal:** Train ML models to predict market regime

### Plan 4.1: Prepare Training Dataset

**File to create:** `market_regime/ml/prepare_training_data.py`

**Tasks:**
1. Load labeled features from Phase 3
2. Combine all symbols into one dataset
3. Split: Train (70%), Val (15%), Test (15%)
4. Save to parquet files

**Command:**
```bash
cd market_regime
python -m ml.prepare_training_data \
    --input-dir data/labeled/ \
    --output-dir data/training/
    --train-split 0.7 --val-split 0.15 --test-split 0.15
```

**Output:**
- `market_regime/data/training/train.parquet`
- `market_regime/data/training/val.parquet`
- `market_regime/data/training/test.parquet`

---

### Plan 4.2: Train Classification Models

**File to create:** `market_regime/ml/train_models.py`

**Models to Train:**
1. XGBoost Classifier
2. LightGBM Classifier
3. Random Forest Classifier

**Command:**
```bash
cd market_regime
python -m ml.train_models \
    --train-data data/training/train.parquet \
    --val-data data/training/val.parquet \
    --test-data data/training/test.parquet \
    --output-dir models/
```

**Output:**
- `market_regime/models/xgboost_regime_classifier.json`
- `market_regime/models/lightgbm_regime_classifier.json`
- `market_regime/models/random_forest_regime_classifier.joblib`

**Expected Performance:**
- Accuracy > 65% (baseline: 33% for 3-class random)

---

## Phase 5: Model Evaluation & Backtesting 📋 FUTURE

**Goal:** Evaluate models with backtesting

### Plan 5.1: Backtest Models

**File to create:** `market_regime/ml/backtest_models.py`

**Tasks:**
1. Load test dataset
2. Load trained model
3. Predict regime for each day
4. Calculate returns (simplified strategy)
5. Compare to buy-and-hold baseline

**Command:**
```bash
cd market_regime
python -m ml.backtest_models \
    --model models/xgboost_regime_classifier.json \
    --test-data data/training/test.parquet \
    --output reports/backtest_results_$(date +%Y%m%d).json
```

**Output:**
- Backtesting report with returns, Sharpe ratio, max drawdown
- Comparison with buy-and-hold baseline

---

## Architecture (Simple, Start from Raw Data)

```
Raw Data (Phase 1 ✅)
├── market_regime/data/raw/SPY_daily.parquet
├── market_regime/data/raw/QQQ_daily.parquet
├── market_regime/data/raw/IWM_daily.parquet
└── market_regime/data/raw/VIX_daily.parquet

Feature Engineering (Phase 2)
├── Load raw parquet files
├── Calculate 50+ technical indicators
└── Save to processed parquet files

Regime Labeling (Phase 3)
├── Load processed features
├── Apply regime rules (bullish/bearish/neutral)
└── Save to labeled parquet files

Model Training (Phase 4)
├── Load training data
├── Train XGBoost/LightGBM/Random Forest
└── Save models to JSON/joblib

Model Evaluation (Phase 5)
├── Load test data and model
├── Backtest predictions
└── Generate evaluation report
```

---

## Next Steps (Immediate)

### Phase 2.1: Create Feature Engineering Module

**What to do first:**

1. Create `market_regime/ml/` directory
2. Create `market_regime/ml/__init__.py`
3. Create `market_regime/ml/feature_engineering.py` with:
   - Function to load raw parquet files
   - Functions to calculate 50+ technical indicators
   - Function to save processed data

**First command:**
```bash
mkdir -p market_regime/ml
touch market_regime/ml/__init__.py
```

**This will:**
- Read SPY_daily.parquet, QQQ_daily.parquet, etc.
- Calculate RSI, MACD, Bollinger Bands, ATR, moving averages
- Add VIX data from VIX_daily.parquet
- Save to processed parquet files

**Output:** Processed parquet files with 50+ features ready for ML

---

## Questions to Answer

1. **Features:** Are the 50+ features in the plan sufficient? Any additional features needed?

2. **Labeling:** Use simple rule-based labeling (bullish/bearish/neutral) or enhance with more sophisticated logic?

3. **Models:** Start with just XGBoost or train all 3 models?

4. **Evaluation:** What evaluation metrics are most important? Accuracy? F1-score? Backtesting returns?

5. **Deployment:** After model training, how to integrate with existing V6 system?

---

**What should we tackle first? Phase 2 (Feature Engineering)?**
