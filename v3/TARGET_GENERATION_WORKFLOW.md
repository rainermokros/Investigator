# V3 Target Generation & Model Training - Complete Workflow

## Overview

Based on the V3 spec PDF, we need to:
1. **Generate 3 targets** for each asset (SPY, QQQ, IWM)
2. **Update final_features_all_targets.parquet** with these targets
3. **Select top 200 features** using XGBoost
4. **Train binary classifier** for each asset (UP vs DOWN only)

---

## The 3 Targets (from V3 spec PDF)

### 1. REGIME_TARGET (Monthly Regime - 24-Day Rolling Window)

**Classification Rules:**
- **Neutral (0)**: Price within ±1.0 Z-Score of 6-month mean → **Iron Condor target**
- **Bullish (1)**: Price > 1.0 Z-Score AND 24-day SMA slope positive → **Put Spread target**
- **Bearish (-1)**: Price < -1.0 Z-Score AND 24-day SMA slope negative → **Call Spread target**

**Formulas:**
```python
# 6-Month Z-Score
z_score = (price_current - μ_126d) / σ_126d

# 24-Day Slope
slope = linear_regression_slope(close_price, window=24)

# Regime Target
if z_score > 1.0 and slope > 0:
    regime_target = 1  # Bullish
elif z_score < -1.0 and slope < 0:
    regime_target = -1  # Bearish
else:
    regime_target = 0  # Neutral
```

### 2. MACRO_FILTER (6-Month Z-Score)

**Categories:**
- **Extreme Overbought**: Z > 2.0
- **Fair Value**: -2.0 ≤ Z ≤ 2.0
- **Extreme Oversold**: Z < -2.0

**Formula:**
```python
z_score = (price_current - μ_126d) / σ_126d

if z_score > 2.0:
    macro_filter = 'EXTREME_OVERBOUGHT'
elif z_score < -2.0:
    macro_filter = 'EXTREME_OVERSOLD'
else:
    macro_filter = 'FAIR_VALUE'
```

**Note**: Macro filter can override regime signal (extreme readings).

### 3. SHORT_DELTA_TARGET (5-Day Forward Signal)

**Classification Rules:**
- **Bullish (1)**: Price at t+5 > +0.5% AND (Zt > 1.0 OR slope positive)
- **Bearish (-1)**: Price at t+5 > -0.5% AND (Zt < -1.0 OR slope negative)
- **Neutral (0)**: Price at t+5 within ±0.5% OR |Zt| ≤ 1.0

**Formulas:**
```python
# Future return
future_return = (price[t+5] - price[t]) / price[t]

# Short Delta Target
if future_return > 0.005 and (z_score > 1.0 or slope > 0):
    short_delta_target = 1  # Bullish
elif future_return < -0.005 and (z_score < -1.0 or slope < 0):
    short_delta_target = -1  # Bearish
else:
    short_delta_target = 0  # Neutral
```

---

## Complete Workflow

### Step 1: Generate V3 Targets

For each asset (SPY, QQQ, IWM):

```bash
# Generate targets for QQQ
python3 v3/src/generate_v3_targets.py --asset QQQ

# Generate targets for SPY
python3 v3/src/generate_v3_targets.py --asset SPY

# Generate targets for IWM
python3 v3/src/generate_v3_targets.py --asset IWM
```

**What this does:**
1. Loads price data from `db/sentiment_data.db`
2. Calculates Z-Score (126-day rolling)
3. Calculates slope (24-day rolling)
4. Calculates future return (5-day forward)
5. Generates 3 targets for each day
6. Merges with `final_features_all_targets.parquet`

**Output:**
- `final_features_all_targets.parquet` (UPDATED with 3 targets per asset)
  - `{ASSET}_regime_target`
  - `{ASSET}_macro_filter`
  - `{ASSET}_short_delta_target`

### Step 2: Train V3 Models

For each asset (SPY, QQQ, IWM):

```bash
# Train QQQ model
python3 v3/src/train_v3_models.py --asset QQQ

# Train SPQ model
python3 v3/src/train_v3_models.py --asset SPY

# Train IWM model
python3 v3/src/train_v3_models.py --asset IWM

# Or train all at once
python3 v3/src/train_v3_models.py --all
```

**What this does:**
1. Loads `final_features_all_targets.parquet`
2. Extracts asset-specific features and targets
3. Selects top 200 features using XGBoost feature importance
4. Filters for binary targets (-1, 1 only) - removes neutral (0)
5. Converts to binary: -1 → 0 (DOWN), 1 → 1 (UP)
6. Trains XGBoost binary classifier
7. Evaluates with cross-validation
8. Saves model and metadata

**Output:**
- `v3/models/{ASSET}_regime_model.pkl` - Trained XGBoost model
- `v3/models/{ASSET}_feature_importance.csv` - Top 200 features
- `v3/models/{ASSET}_model_metadata.json` - Model metadata

### Step 3: Use Models for Trading

Once models are trained, V3 can use them:

```python
# Load model for QQQ
model_data = joblib.load('v3/models/QQQ_regime_model.pkl')
model = model_data['model']
feature_names = model_data['feature_names']

# Get prediction
probability_up = model.predict_proba(X)[1]

# Map to action (V2 zones)
if probability_up >= 0.7:
    action = 'SELL_PUT'  # Bullish
elif probability_up <= 0.3:
    action = 'SELL_CALL'  # Bearish
else:
    action = 'IRON_CONDOR'  # Neutral
```

---

## Strategy Mapping (from V3 spec PDF)

### Regime Target → Probability → Action

| Regime Target | Probability | Action | Structure |
|----------------|-------------|--------|-----------|
| **Neutral** | 0.4 < P < 0.6 | Iron Condor | 15-20 Delta (Call & Put) |
| **Bullish** | P > 0.6 | Put Spread | 30 Delta (Put) |
| **Bearish** | P < 0.4 | Call Spread | 30 Delta (Call) |
| **Macro Filter Conflict** | Opposite of Regime | NO TRADE | Wait for alignment |

### Trading Rules (Tasty Strategy)

**Iron Condor (Neutral):**
- Short Strikes: 15-20 Delta on both sides
- Width: 1% of stock price
- Credit: 1/3 of width
- Profit Target: 50% of max profit

**Put Spread (Bullish):**
- Short Put: 30 Delta (≈70% PoP)
- Long Put: 1% of stock price width
- Credit: 1/3 of width
- Profit Target: 50% of max profit

**Call Spread (Bearish):**
- Short Call: 30 Delta
- Long Call: 1% of stock price width
- Credit: 1/3 of width
- Profit Target: 50% of max profit

---

## Files Created

### Target Generation
- **`v3/src/generate_v3_targets.py`** - Generates 3 targets per asset
  - Reads from V2 database
  - Calculates Z-Score, slope, future returns
  - Creates 3 targets per spec
  - Merges with `final_features_all_targets.parquet`

### Model Training
- **`v3/src/train_v3_models.py`** - Trains model for each asset
  - Loads `final_features_all_targets.parquet`
  - Selects top 200 features
  - Trains binary classifier
  - Saves model and metadata

### Model Files (Output)
- **`v3/models/QQQ_regime_model.pkl`** - QQQ model
- **`v3/models/SPY_regime_model.pkl`** - SPY model
- **`v3/models/IWM_regime_model.pkl`** - IWM model
- **`v3/models/{ASSET}_feature_importance.csv`** - Top features
- **`v3/models/{ASSET}_model_metadata.json`** - Metadata

---

## Integration with V2

### V2 Data (Shared)
- `db/sentiment_data.db` - Market data
- `final_features_all_targets.parquet` - Base features (before V3 targets)
- `features_with_wheel_targets.parquet` - V2 wheel targets

### V3 Targets (New)
- Added to `final_features_all_targets.parquet`:
  - `QQQ_regime_target`, `QQQ_macro_filter`, `QQQ_short_delta_target`
  - `SPY_regime_target`, `SPY_macro_filter`, `SPY_short_delta_target`
  - `IWM_regime_target`, `IWM_macro_filter`, `IWM_short_delta_target`

### V3 Models (New)
- Separate model for each asset (SPY, QQQ, IWM)
- Binary classification (UP vs DOWN, no SIDEWAYS)
- Probability-based trading decisions

---

## Verification Steps

### 1. Check V2 Database
```bash
python3 -c "
import sqlite3
conn = sqlite3.connect('db/sentiment_data.db')
cursor = conn.cursor()
cursor.execute('SELECT name FROM sqlite_master WHERE type=\"table\"')
print('Tables:', [row[0] for row in cursor.fetchall()])
"
```

Expected output:
```
Tables: ['market_data', 'targets', 'trading', 'historical_data']
```

### 2. Check Target Generation
```bash
python3 v3/src/generate_v3_targets.py --asset QQQ
```

Expected output:
```
✓ Generated {n} target rows
  Date range: {date} to {date}
  Bullish (1): {n} ({p}%)
  Neutral (0): {n} ({p}%)
  Bearish (-1): {n} ({p}%)
```

### 3. Check Model Training
```bash
python3 v3/src/train_v3_models.py --asset QQQ
```

Expected output:
```
✓ Selected 200 features
✓ Binary samples: {n}
✓ Test accuracy: {acc}%
✓ CV accuracy: {acc}% (+/- {std}%)
✓ Saved model to v3/models/QQQ_regime_model.pkl
```

### 4. Verify Model Files
```bash
ls -lh v3/models/
```

Expected files:
```
QQQ_regime_model.pkl
QQQ_feature_importance.csv
QQQ_model_metadata.json
SPY_regime_model.pkl
SPY_feature_importance.csv
SPY_model_metadata.json
IWM_regime_model.pkl
IWM_feature_importance.csv
IWM_model_metadata.json
```

---

## Quick Start

### 1. Generate Targets for All Assets
```bash
for asset in SPY QQQ IWM; do
    python3 v3/src/generate_v3_targets.py --asset $asset
done
```

### 2. Train Models for All Assets
```bash
python3 v3/src/train_v3_models.py --all
```

### 3. Verify Models
```bash
ls -lh v3/models/*.pkl
```

### 4. Update V3 Config
Edit `v3/config/config.yaml`:
```yaml
models:
  # Use V3 models instead of V2
  primary: v3/models/QQQ_regime_model.pkl
  # Or load asset-specific model dynamically
```

---

## Troubleshooting

### "No {ASSET} columns found"
**Problem**: Target generation failed to find asset columns
**Solution**: Run V2 pipeline first to generate features:
```bash
python3 pipeline.py --skip-fetch
```

### "Target column not found"
**Problem**: Targets not generated yet
**Solution**: Run target generation first:
```bash
python3 v3/src/generate_v3_targets.py --asset {ASSET}
```

### "Not enough data"
**Problem**: Need at least 131 days (126 + 5) of data
**Solution**: Run V2 data fetcher:
```bash
python3 pipeline.py --update-db
```

### "Model training failed"
**Problem**: No binary targets found
**Solution**: Check if targets are generated:
```bash
python3 -c "
import pandas as pd
df = pd.read_parquet('final_features_all_targets.parquet')
print('QQQ_regime_target' in df.columns)
print(df['QQQ_regime_target'].value_counts())
"
```

---

## Summary

✅ **Step 1**: Generate 3 targets per asset (regime, macro, short_delta)
✅ **Step 2**: Select top 200 features using XGBoost
✅ **Step 3**: Train binary classifier for each asset (SPY, QQQ, IWM)
✅ **Step 4**: Use models for probability-based trading decisions

**Key Points**:
- V3 uses SEPARATE model for each asset
- Binary classification (UP vs DOWN) - no SIDEWAYS in model
- Probability maps to action via V2 zones
- Macro filter can override regime signal
- All data comes from V2 database
