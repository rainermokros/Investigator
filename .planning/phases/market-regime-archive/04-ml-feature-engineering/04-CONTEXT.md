# Phase 4: ML Feature Engineering - Context

## User Vision

Build a production ML pipeline that:
- Loads feature pool from database views → Pandas dataframes
- Generates daily targets for SPY, QQQ, IWM
- Selects top 100 features for each model
- Prepares for XGBoost + Bayesian Optimization

## Key Decisions

### 1. Target Definition: V4 Forward Price Return (3-Class with Middle Dropped, Z-Score Normalization)

**Chosen:** Z-Score Normalization with 6-month rolling window

**Formula:**
```python
forward_days = 5  # 5-day prediction horizon
window = 126  # 6 months (126 trading days)

# Calculate 5-day forward return
df['future_return'] = df['close'].shift(-5) / df['close'] - 1

# 6-month rolling statistics (per asset)
df['rolling_mean'] = df['future_return'].rolling(window).mean()
df['rolling_std'] = df['future_return'].rolling(window).std()

# Normalize to z-scores
df['z_score'] = (df['future_return'] - df['rolling_mean']) / df['rolling_std']

# Classify with fixed thresholds
conditions = [
    df['z_score'] <= -0.5,   # Lowest ~31% (bearish)
    df['z_score'] >= 0.5,    # Highest ~31% (bullish)
]
choices = [0, 1]  # 0 = DOWN, 1 = UP
df['Target'] = np.select(conditions, choices, default=np.nan)  # Middle → NaN (dropped)

# Drop middle 1/3
df = df.dropna(subset=['Target'])
```

**Why Z-Score with 6-Month Window:**
- **Adapts to volatility changes** - High vol periods require larger returns for same z-score
- **Regime adaptation** - 6-month window captures current market conditions
- **Standardized approach** - z-scores comparable across time
- **Fixed thresholds** - Interpretable (-0.5 = bearish, +0.5 = bullish)
- **Per-asset calculation** - Each asset has own volatility profile
- **Industry standard** - Used throughout finance (Black-Scholes, VaR, etc.)

**3-Class Segmentation (via Z-Score):**
- 0 = z ≤ -0.5 (bearish, clear down moves)
- **Dropped = -0.5 < z < 0.5 (neutral/sideways, ambiguous)**
- 1 = z ≥ 0.5 (bullish, clear up moves)

**Expected Class Balance (after dropping middle):**
- DOWN (0): ~31% of remaining samples
- UP (1): ~31% of remaining samples
- **Total samples: ~38% dropped (middle)**

### 2. Feature Selection: Top 100

**Start with:** ~305 features from database views
- trades_indicators: 44 features
- bid_indicators: 40 features
- ask_indicators: 40 features
- iv_indicators: 52 features (fix NaN issues)
- Spread views: 13 cross-asset features
- unified_spreads: consolidated spreads

**Select:** Top 100 using XGBoost feature importance

**Separate models:** One model per symbol (SPY, QQQ, IWM)
- Each asset gets its own top 100 features
- Features may differ between assets

### 3. Forward Prediction Horizon: 5 Days

**Why 5 days:**
- Matches weekly options cycle
- Balances signal strength vs noise
- Common in V3 (SHORT_DELTA_TARGET)
- Sufficient time for trade setup

### 4. Return Threshold: Dynamic (Top 1/3 per Asset)

**Implementation:**
```python
# For each asset (SPY, QQQ, IWM)
# Calculate 5-day forward return
df['future_return'] = df['close'].shift(-5) / df['close'] - 1

# Get 66.67th percentile (top 1/3)
threshold = df['future_return'].quantile(0.6667)

# Binary target
df['Target'] = (df['future_return'] > threshold).astype(int)
```

**Expected Class Balance (after dropping middle):**
- DOWN (0): ~31% of remaining samples (z ≤ -0.5)
- UP (1): ~31% of remaining samples (z ≥ 0.5)
- **Dropped: ~38% of total samples (-0.5 < z < 0.5)**

**Z-Score Interpretation:**
- z = -0.5: "0.5 std below 6-month mean" (clearly bearish)
- z = 0: "At 6-month mean" (neutral)
- z = +0.5: "0.5 std above 6-month mean" (clearly bullish)

**Asset-Specific Example (Current Market):**
- **SPY:** z = -0.5 ≈ return < -0.03%, z = +0.5 ≈ return > 0.04%
- **QQQ:** z = -0.5 ≈ return < -0.05%, z = +0.5 ≈ return > 0.06% (higher vol)
- **IWM:** z = -0.5 ≈ return < -0.01%, z = +0.5 ≈ return > 0.02% (lower vol)

*Note: These thresholds adapt automatically to changing volatility!*

### 5. Separate Models per Symbol

**Models to train:**
- SPY_binary_model
- QQQ_binary_model
- IWM_binary_model

**Each model has:**
- Own top 100 features (may differ)
- Own threshold (top 1/3 of its returns)
- Own hyperparameters (Bayesian Optimization)
- Own performance metrics

**Why Separate:**
- Different volatility regimes
- Different sector exposures
- Different liquidity profiles
- Better per-asset performance

### 6. Include IV Indicators: Yes

**IV Features:** 52 features from iv_indicators view
- IV rank
- IV buying interest
- IV accumulation
- IV momentum
- IV premium (vs historical)

**Action:** Fix NaN issues
- Forward-fill IV NaN (reasonable for same-day IV)
- Or use default IV value (e.g., 30-day average)
- Document NaN handling strategy
- **Critical:** Z-score normalization will also handle NaN gracefully (skip those rows)

**Total Features:** 305 (with IV) vs 253 (without IV)

---

## Database Tables to Create

### 1. model_targets

**Purpose:** Store daily target values for each asset

```sql
CREATE TABLE model_targets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    target_type TEXT NOT NULL,  -- 'binary_forward_5d'
    target_value INTEGER NOT NULL,  -- 0 or 1
    future_return REAL NOT NULL,  -- Actual 5-day return (for threshold calc)
    threshold_used REAL NOT NULL,  -- Dynamic threshold for this date
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(date, symbol, target_type)
);

CREATE INDEX idx_model_targets_date ON model_targets(date);
CREATE INDEX idx_model_targets_symbol ON model_targets(symbol);
```

**Example Data (Z-Score Based):**
| date | symbol | target_value | future_return | z_score | rolling_mean | rolling_std |
|------|--------|--------------|---------------|---------|--------------|-------------|
| 2025-01-10 | SPY | 1 | 0.0125 | 0.82 | 0.0030 | 0.0116 |
| 2025-01-10 | QQQ | 0 | -0.0020 | -0.65 | 0.0050 | 0.0108 |
| 2025-01-10 | IWM | NULL (dropped) | 0.0060 | 0.25 | 0.0040 | 0.0080 |

**Update Frequency:** Daily (after market close, once 5-day forward return is known)

---

## Success Criteria

- ✅ Daily targets generated for SPY, QQQ, IWM
- ✅ Dynamic thresholds calculated (top 1/3 per asset)
- ✅ IV indicators included (NaN issues fixed)
- ✅ Top 100 features selected per asset
- ✅ All data stored in database (no external files)
- ✅ Ready for Phase 5 (model training)

---

## Open Questions

None - all decisions finalized by user.
