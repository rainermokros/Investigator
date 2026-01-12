# V4 Hierarchical Prediction System - Daily Usage Guide

## Overview

The V4 Hierarchical Prediction System generates daily probability scores for options trading strategies (PUT Spreads, CALL Spreads, Iron Condors) to avoid "catching falling knives" and provide entry/exit signals.

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│ TIER 1: Market Regime (6-month history)                     │
│ → 6 regime probabilities (Bull/Bear/Range × Calm/Volatile)  │
└─────────────────┬───────────────────────────────────────────┘
                  │
                  ▼ (used as features)
┌─────────────────────────────────────────────────────────────┐
│ TIER 2: Strategy Prediction (5-day horizon)                 │
│ → 4 strategy probabilities (PUT/CALL/Iron Condor/Wait)      │
└─────────────────────────────────────────────────────────────┘
```

## Daily Workflow

### STEP 1: Refresh Data (8:30 AM ET)

Update the database with latest market data from IB Gateway.

```bash
cd /home/bigballs/project/bot

# Option A: Full refresh (update DB + regenerate features)
python3 v4/scripts/refresh_market_data.py --update-db

# Option B: Quick refresh (regenerate features only)
python3 v4/scripts/refresh_market_data.py
```

**What happens:**
- Runs V3 data pipeline (tws_data_fetcher → fgh.py → PCA)
- Updates db/sentiment_data.db with latest data
- Generates feature files

**Expected output:**
```
✓ All symbols refreshed successfully
```

---

### STEP 2: Rebuild Features (Weekly or when needed)

The hierarchical features are expensive to rebuild. Do this:
- **Weekly** (before market opens on Monday)
- **After adding new data** (if you ran refresh_market_data.py)

```bash
# Build hierarchical features for all symbols
python3 v4/scripts/build_hierarchical_features.py
```

**What happens:**
- Extracts 6-month windows → regime features (555 features)
- Extracts 5-day windows → short-term features (333 features)
- Creates targets (regime class + strategy class)
- Saves to v4/data/hierarchical/*.parquet

**Expected output:**
```
SPY: 5,383 samples with 888 features
QQQ: ~5,200 samples with 888 features
IWM: ~5,100 samples with 888 features
```

**Time:** ~5-10 minutes per symbol

---

### STEP 3: Generate Predictions (9:30 AM ET)

Run the hierarchical prediction system to get daily signals.

```bash
# Generate predictions for all symbols
python3 v4/scripts/run_hierarchical_predictions.py

# Or specific symbols
python3 v4/scripts/run_hierarchical_predictions.py --symbols SPY QQQ
```

**What happens:**
- Loads latest 6 months of data for each symbol
- Calculates regime features (aggregated statistics)
- Predicts regime (6 classes)
- Calculates short-term features (latest + momentum)
- Uses regime probs + short-term → predicts strategy (4 classes)
- Saves to v4/data/predictions/predictions_YYYYMMDD_HHMMSS.json

**Expected output:**
```
SPY:
  Regime Probabilities:
    Bull Calm        51.0%  █████████████████████████
    Bull Volatile    14.7%  ███████
    Bear Volatile     0.3%
    Range Volatile   34.0%  █████████████████

  Strategy Probabilities:
    PUT Spread        3.3%  █
    CALL Spread       7.4%  ███
    Iron Condor      68.4%  ██████████████████████████████████
    Wait             20.9%  ██████████

Top Recommendations:
  SPY: Iron Condor (68.4%)
  QQQ: Wait (52.7%)
  IWM: Wait (38.2%)
```

---

## Interpreting Results

### Regime Probabilities

**6 Regime Classes:**

| Regime | Description | Trading Implication |
|--------|-------------|---------------------|
| Bull Calm | Up trend, low volatility | CALL Spreads, buy-write |
| Bull Volatile | Up trend, high volatility | Iron Condors, covered calls |
| Bear Calm | Down trend, low volatility | PUT Spreads |
| Bear Volatile | Down trend, high volatility | ⚠️ **AVOID** (falling knife!) |
| Range Calm | Sideways, low volatility | Iron Condors |
| Range Volatile | Sideways, high volatility | Wide Iron Condors or Wait |

**Key Indicators:**
- **Bear Volatile > 30%**: DANGER - Market crashing, avoid entry
- **Bull Volatile > 50%**: Good for premium collection
- **Range Volatile > 40%**: Consider Iron Condors

### Strategy Probabilities

**4 Strategy Classes:**

| Strategy | When to Use | DTE Target |
|----------|-------------|------------|
| PUT Spread | Bearish bias, moderate downside | 21-45 DTE |
| CALL Spread | Bullish bias, moderate upside | 21-45 DTE |
| Iron Condor | Range-bound, low volatility expected | 21-45 DTE |
| Wait | Weak signals, unclear direction | Stay in cash |

**Decision Rules:**

```
IF P(strategy) ≥ 70%:
    → ENTER TRADE (high confidence)
ELIF 50% ≤ P(strategy) < 70%:
    → CONSIDER (moderate confidence)
ELSE:
    → WAIT (low confidence)
```

**Specific Examples:**

1. **Iron Condor ≥ 70%**:
   - Enter Iron Condor position
   - Use 45-21 DTE
   - Collect premium, expect range-bound

2. **PUT Spread ≥ 70%**:
   - Enter PUT Spread (bearish)
   - Target delta: -0.30 to -0.20
   - Maximum profit if price stays flat or goes up

3. **CALL Spread ≥ 70%**:
   - Enter CALL Spread (bullish)
   - Target delta: +0.30 to +0.20
   - Maximum profit if price stays flat or goes up

4. **Wait ≥ 50%**:
   - Stay in cash
   - Wait for clearer signals
   - Avoid forcing trades

## Exit Triggers (During 24-Day Position Life)

The strategy probability score is your **exit signal**. Re-run predictions daily during the position:

**For Iron Condor:**
```
Initial entry: P(Iron Condor) = 75% ✓ Enter

Day 5:  P(Iron Condor) = 68%  → Hold
Day 10: P(Iron Condor) = 55%  → Consider closing
Day 15: P(Iron Condor) = 40%  → EXIT (signal degraded)
```

**For PUT/CALL Spreads:**
```
Initial entry: P(PUT Spread) = 72% ✓ Enter

Day 3:  P(PUT Spread) = 70%   → Hold
Day 7:  P(PUT Spread) = 45%   → EXIT (no longer bearish)
Day 12: P(CALL Spread) = 65%  → Consider reversing (trend changed)
```

## File Structure

```
v4/
├── scripts/
│   ├── build_hierarchical_features.py    # Build feature datasets
│   ├── train_hierarchical_models.py     # Train regime + strategy models
│   └── run_hierarchical_predictions.py  # Daily inference
├── data/
│   ├── hierarchical/                     # Feature datasets
│   │   ├── spy_hierarchical_features.parquet
│   │   ├── qqq_hierarchical_features.parquet
│   │   └── iwm_hierarchical_features.parquet
│   └── predictions/                      # Daily predictions
│       └── predictions_20260111_152800.json
└── models/
    ├── spy_regime_model.pkl              # Regime classifier
    ├── spy_strategy_model.pkl            # Strategy predictor
    ├── qqq_regime_model.pkl
    ├── qqq_strategy_model.pkl
    ├── iwm_regime_model.pkl
    └── iwm_strategy_model.pkl
```

## JSON Output Format

```json
{
  "timestamp": "2026-01-11 15:28:00",
  "predictions": {
    "SPY": {
      "symbol": "SPY",
      "timestamp": "2026-01-08 07:00:00",
      "regime": {
        "Bull Calm": 0.510,
        "Bull Volatile": 0.147,
        "Bear Calm": 0.000,
        "Bear Volatile": 0.003,
        "Range Calm": 0.000,
        "Range Volatile": 0.340
      },
      "strategy": {
        "PUT Spread": 0.033,
        "CALL Spread": 0.074,
        "Iron Condor": 0.684,
        "Wait": 0.209
      }
    }
  }
}
```

## Quick One-Liner Summary

```bash
# Complete morning workflow
cd /home/bigballs/project/bot && \
python3 v4/scripts/run_hierarchical_predictions.py && \
cat v4/data/predictions/predictions_*.json | grep -A 20 "Top Recommendations"
```

## Troubleshooting

### "Model not found" Error

**Problem:** `✗ Model not found: v4/models/spy_regime_model.pkl`

**Solution:** Train models first
```bash
python3 v4/scripts/train_hierarchical_models.py
```

### "Insufficient data" Error

**Problem:** `✗ Insufficient data: 500 < 1080` (need more history)

**Solution:** Refresh database first
```bash
python3 v4/scripts/refresh_market_data.py --update-db
```

### "Feature file not found" Error

**Problem:** `✗ Feature file not found: v4/data/hierarchical/spy_hierarchical_features.parquet`

**Solution:** Build features first
```bash
python3 v4/scripts/build_hierarchical_features.py
```

## Model Performance

**Regime Classification (SPY):**
- Accuracy: 93.0% (vs 16.7% random)
- Classes: 4 present (Bull Calm, Bull Volatile, Bear Volatile, Range Volatile)

**Strategy Prediction (SPY):**
- Accuracy: 76.7% (vs 25.0% random)
- Classes: All 4 present (PUT, CALL, Iron Condor, Wait)

## Advanced Usage

### Customizing Decision Thresholds

Edit the threshold in your strategy logic (not in the model):

```python
# More conservative (only high-confidence trades)
if p_strategy >= 0.80:  # 80% threshold
    enter_trade()

# More aggressive (more opportunities)
if p_strategy >= 0.60:  # 60% threshold
    enter_trade()
```

### Combining with V3 Signals

You can use V3 predictions as a confirmation:

```python
# V4 hierarchical prediction
p_v4 = v4_strategy_probs['Iron Condor']

# V3 binary prediction (if available)
p_v3 = v3_binary_prediction['UP']

# Combined signal
if p_v4 > 0.70 and p_v3 > 0.70:
    enter_iron_condor()
```

## Next Steps

1. **This Week**: Run the system daily and track predictions vs actual outcomes
2. **Paper Trade**: Test the signals with paper trading account
3. **Backtest**: Run historical backtest to validate performance
4. **Refine**: Adjust thresholds based on your risk tolerance

---

**That's it! You're ready to run the V4 Hierarchical Prediction System daily.** 🚀
