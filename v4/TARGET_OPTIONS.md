# V4 Target Variable Options

## Current Status
✓ **X (Features)**: 305 normalized features from database views
- 44 trades indicators
- 40 bid indicators
- 40 ask indicators
- 52 IV indicators (but has NaN issues)
- ~6,474 samples per symbol (SPY, QQQ, IWM)
- Date range: 2019-12-05 to 2025-12-04
- Normalization: 20-day rolling z-score

## ❓ Next Step: Decide on y (Target Variable)

### Option 1: Forward Price Return (Binary)
```python
# Predict if price goes UP or DOWN over N days
df['Target'] = (df['close'].shift(-forward_days) / df['close'] - 1 > threshold).astype(int)

# Example:
forward_days = 5
threshold = 0.0  # 0% = simple up/down
# Target = 1 if price goes up in 5 days
# Target = 0 if price goes down or stays flat
```

**Pros:**
- Simple and intuitive
- Directly relates to direction trading
- Easy to interpret

**Cons:**
- Doesn't account for option-specific factors
- Ignores volatility changes
- May not predict option profitability well

---

### Option 2: Option Return (Binary)
```python
# Predict if selling option would be profitable
# Based on actual option performance metrics

def calculate_option_return(current_price, strike, days_to_expiry, premium, is_put):
    """Calculate actual option P&L at expiry."""
    if is_put:
        intrinsic_value = max(strike - final_price, 0)
    else:
        intrinsic_value = max(final_price - strike, 0)

    # Return = premium received - intrinsic value at expiry
    return premium - intrinsic_value

df['Target'] = (option_return > 0).astype(int)
```

**Pros:**
- Directly measures trading profitability
- Accounts for option mechanics
- More aligned with actual trading

**Cons:**
- Requires option price data
- More complex to calculate
- Need to select specific strikes/DTE

---

### Option 3: Volatility Direction (Binary)
```python
# Predict if volatility will increase or decrease
df['Volatility_Change'] = df['RV_20'].shift(-forward_days) - df['RV_20']
df['Target'] = (df['Volatility_Change'] > 0).astype(int)

# Target = 1: Volatility increases (good for long options)
# Target = 0: Volatility decreases (good for short options)
```

**Pros:**
- Important for options pricing
- Can predict option premium decay
- Useful for volatility strategies

**Cons:**
- Harder to predict than price direction
- Less direct for simple wheel strategy

---

### Option 4: Regime Classification (Multi-class)
```python
# Classify market regime
df['Return'] = df['close'].pct_change(forward_days)
df['Volatility'] = df['Returns'].rolling(20).std()

conditions = [
    (df['Return'] > 0.02) & (df['Volatility'] < 0.01),  # Bullish calm
    (df['Return'] > 0.02) & (df['Volatility'] >= 0.01),  # Bullish volatile
    (df['Return'] < -0.02) & (df['Volatility'] < 0.01),  # Bearish calm
    (df['Return'] < -0.02) & (df['Volatility'] >= 0.01), # Bearish volatile
]
choices = [0, 1, 2, 3]
df['Regime'] = np.select(conditions, choices, default=4)  # Neutral
```

**Pros:**
- More nuanced market understanding
- Can adapt strategy to regime
- Better risk management

**Cons:**
- More complex (4-5 classes)
- Harder to train with less data per class
- Overkill for simple wheel strategy

---

### Option 5: Combined Probability Score (Regression)
```python
# Predict probability of profitable wheel trade
# Combines multiple factors into single score

features_for_score = [
    'price_direction_confidence',
    'volatility_risk',
    'trend_strength',
    'support_resistance_distance'
]

df['Wheel_Score'] = calculate_combined_score(features_for_score)

# Then binarize:
df['Target'] = (df['Wheel_Score'] > 0.7).astype(int)
```

**Pros:**
- Most comprehensive
- Can tune to specific strategy
- Flexible threshold

**Cons:**
- Most complex
- Requires feature engineering
- Hard to validate

---

## 🎯 Recommendation

For **Wheel Strategy** (selling cash-secured puts), I recommend:

### **Option 1: Forward Price Return (Binary)**

```python
forward_days = 5  # Predict 5 days ahead
return_threshold = 0.005  # 0.5% threshold

df['Target'] = (
    df['close'].shift(-forward_days) / df['close'] - 1 > return_threshold
).astype(int)
```

**Why:**
1. Simple and interpretable
2. Directly maps to wheel strategy (we want price to go up or stay flat)
3. Easy to train and validate
4. Matches existing V3 approach

**Trading Logic:**
- If P(UP) ≥ 70% → SELL PUT (confidence price won't drop)
- If P(UP) ≤ 30% → WAIT or HEDGE
- If 30% < P(UP) < 70% → NO TRADE

---

## 🤔 Questions for You

1. **Which target variable do you prefer?** (Option 1-5 above)

2. **Forward prediction horizon?**
   - 5 days (weekly options)
   - 10 days (2-week options)
   - 20-30 days (monthly options)

3. **Return threshold?**
   - 0% (simple up/down)
   - 0.5% (slight upward bias)
   - 1%+ (strong upward move)

4. **Include IV indicators?**
   - Yes: Fix NaN issues and use all 305 features
   - No: Use only 153 features (trades + bid + ask)

5. **Train separate models or combined?**
   - Separate: 1 model per symbol (SPY, QQQ, IWM)
   - Combined: 1 model for all symbols with symbol as feature

---

Once you decide on y, I'll create the proper training script using the database features!
