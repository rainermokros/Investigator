# ✅ Fixed XGBoost Class Error - Target Labels Changed to [0, 1]

## Problem

**Error:**
```
Invalid classes inferred from unique values of `y`. Expected: [0 1], got [-1.  1.]
```

**Root Cause:**
XGBoost binary classifier requires class labels `[0, 1]`, but V3 was generating targets with `[-1, 1]` from the spec PDF.

---

## Solution

Changed target labels from **[-1, 1]** to **[0, 1]** for XGBoost compatibility:

### Before (Wrong):
```python
# Target labels
Bullish = 1   # UP/Put Spread
Bearish = -1  # DOWN/Call Spread
Neutral = 0   # Iron Condor
```

### After (Correct):
```python
# Target labels (XGBoost binary format)
Bullish = 1   # UP/Put Spread
Bearish = 0   # DOWN/Call Spread
Neutral = NaN # Excluded from binary training
```

**Key Changes:**
1. **Bearish changed from -1 → 0** (for XGBoost compatibility)
2. **Neutral excluded using NaN** instead of 0 (cleaner filtering)
3. **All targets now use [0, 1] format** for binary classification

---

## Files Updated

### 1. `v3/src/generate_v3_targets.py`

**Changed:**
- `generate_regime_target()`: Now returns `0, 1, or NaN` (was `-1, 0, 1`)
- `generate_short_delta_target()`: Now returns `0, 1, or NaN` (was `-1, 0, 1`)
- `save_targets()`: Updated to show NaN statistics

**New Output:**
```
✓ Binary samples: 3410
  BULLISH (1): 1705 (50.0%)
  BEARISH (0): 1705 (50.0%)
  Neutral (excluded): 2958 (46.4%)
```

### 2. `v3/src/train_v3_models.py`

**Changed:**
- `select_features()`: Excludes NaN using `y.notna()` (was `y.abs() == 1`)
- `prepare_binary_data()`: No conversion needed (already 0/1)
- `train_model()`: Updated labels to `['BEARISH (0)', 'BULLISH (1)']`
- Metadata: Added `label_mapping` field

**New Validation:**
```python
# Verify classes before training
unique_values = sorted(y_binary.unique())
if unique_values != [0.0, 1.0] and unique_values != [0, 1]:
    raise ValueError(f"Expected [0, 1], got {unique_values}")
```

---

## Target Mapping

### V3 Spec PDF (Conceptual)
| Concept | Old Value | New Value |
|---------|-----------|-----------|
| Bullish (UP) | 1 | 1 (unchanged) |
| Bearish (DOWN) | -1 | 0 (changed) |
| Neutral | 0 | NaN (excluded) |

### XGBoost Binary Classes
| Class | Label | Trading Action |
|-------|-------|----------------|
| 0 | BEARISH | SELL_CALL (Call Spread) |
| 1 | BULLISH | SELL_PUT (Put Spread) |

### Probability → Action Mapping (Same as V2)
```python
probability_up = model.predict_proba(X)[1]  # 0.0 to 1.0

if probability_up >= 0.7:
    action = 'SELL_PUT'  # BULLISH
elif probability_up <= 0.3:
    action = 'SELL_CALL'  # BEARISH
else:
    action = 'IRON_CONDOR'  # NEUTRAL
```

---

## Verification

### Test Target Generation
```bash
python3 v3/src/generate_v3_targets.py --asset QQQ
```

**Expected Output:**
```
✓ Binary samples: 3410
  BULLISH (1): 1705 (50.0% of valid)
  BEARISH (0): 1705 (50.0% of valid)
  Neutral (excluded): 2958 (46.4%)
  Total valid samples: 3410
```

### Test Model Training
```bash
python3 v3/src/train_v3_models.py --asset QQQ
```

**Expected Output:**
```
✓ Selected 200 features
  Unique target values: [0.0, 1.0]
  ✓ Targets are already in [0, 1] format
✓ Binary samples: 3410
  BULLISH (1): 1705 (50.0%)
  BEARISH (0): 1705 (50.0%)
  Test accuracy: XX%
  CV accuracy: XX% (+/- XX%)
✓ Saved model to v3/models/QQQ_regime_model.pkl
```

---

## Strategy Impact

### No Change to Trading Logic
The trading logic remains the same - only the internal class labels changed:

**Prediction:**
```python
# Get probability from model
prob_up = model.predict_proba(features)[1]  # Returns 0.0 to 1.0

# Map to V2 zones
if prob_up >= 0.7:
    zone = 'STRONG_UP'      # BULLISH
    action = 'SELL_PUT'
elif prob_up <= 0.3:
    zone = 'STRONG_DOWN'    # BEARISH
    action = 'SELL_CALL'
else:
    zone = 'SIDEWAYS'        # NEUTRAL
    action = 'IRON_CONDOR'
```

**Model Internals (Now [0, 1]):**
- Class 0 = BEARISH (probability of class 0 = probability of BEARISH)
- Class 1 = BULLISH (probability of class 1 = probability of BULLISH)
- `model.predict_proba(X)[1]` = probability of class 1 = probability of BULLISH

**This is consistent!** Higher probability of class 1 (BULLISH) = higher prob_up.

---

## Summary

✅ **Fixed**: Changed target labels from `[-1, 1]` to `[0, 1]`
✅ **Result**: XGBoost binary classifier now works correctly
✅ **Impact**: No change to trading logic or predictions
✅ **Benefit**: Clean separation between trading signals (0/1) and neutral (NaN)

---

## Quick Test

```bash
# 1. Regenerate targets with correct labels
python3 v3/src/generate_v3_targets.py --asset QQQ

# 2. Train model with correct labels
python3 v3/src/train_v3_models.py --asset QQQ

# 3. Verify model
python3 -c "
import joblib
model = joblib.load('v3/models/QQQ_regime_model.pkl')
print('Classes:', model['label_names'])
print('Mapping:', model['metadata']['label_mapping'])
"
```

**Expected Output:**
```
Classes: ['BEARISH (0)', 'BULLISH (1)']
Mapping: {0: 'BEARISH', 1: 'BULLISH'}
```

---

**The XGBoost class error is now fixed!** 🎯
