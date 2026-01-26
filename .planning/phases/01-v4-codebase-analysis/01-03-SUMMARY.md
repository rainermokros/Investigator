# Phase 1 Plan 3: Extract Strategy Logic and ML Models Summary

**V4 strategy logic, ML models, and decision engines extracted for V5 reference: concrete rules, parameters, and integration patterns documented.**

## Accomplishments

- **Strategy logic catalog**: IronCondor, CallSpread, PutSpread, Wheel, BinaryPrediction strategies with entry/exit rules and risk parameters
- **ML model documentation**: Complete pipeline from features → training → inference with XGBoost hyperparameters and Bayesian optimization
- **ML-strategy integration**: Probability zones (0-0.33, 0.33-0.66, 0.66-1.0) mapping to strategies with 72% sideways accuracy
- **Caretaker system**: 8-priority decision engine with catastrophe protection, trailing stops, and Greeks-based exits

## Strategy Logic Catalog

### Iron Condor Strategy

**Entry Conditions:**
- **ML Probability Zone**: 0.33-0.66 (neutral/sideways zone)
- **IV Rank Filter**: iv_rank ≥ threshold (configurable, typically 30)
- **Target DTE**: 45 days (configurable)
- **Delta Targets**:
  - Short PUT: Δ = -0.15 (OTM below current price)
  - Short CALL: Δ = +0.15 (OTM above current price)
  - Long wings: ±$5.0 from short strikes
- **Wing Width**: 5.0 points (configurable)
- **Minimum Premium**: $0.50 per leg

**Structure:**
```
Short PUT (Δ=-0.15)   + Long PUT (wing: short_strike - $5)
Short CALL (Δ=+0.15)  + Long CALL (wing: short_strike + $5)
```

**Exit Conditions (from Caretaker decision_engine.py):**
- **Take Profit**: UPL ≥ 80% (close full position)
- **Partial Profit**: UPL ≥ 50% (close 50% of position)
- **Stop Loss**: UPL ≤ -200% (2x premium loss) - IMMEDIATE
- **Accelerated Stop**: UPL ≤ -50% AND DTE < 7 - IMMEDIATE
- **DTE Roll**: 7-10 DTE roll window, ≤5 DTE force roll to 45 DTE
- **Delta Risk**: |normalized_delta| > 0.30 - CLOSE
- **Gamma Risk**: |gamma| > 0.10 AND DTE < 14 - CLOSE
- **Time Exit**: DTE ≤ 1 - IMMEDIATE CLOSE
- **IV Crush**: IV drop > 30% AND profit > 20% - CLOSE
- **Trailing Stop**: Activates at 40% profit, trails at 40% of peak

**Risk Parameters:**
- **Position Sizing**: 1-2% of portfolio per IC
- **Greeks Limits**: Delta ±0.30 normalized, Theta positive, Vega manageable
- **Portfolio Concentration**: Max 3 ICs per symbol, 10 total positions

**Key Performance Insight:**
- Sideways zone (0.4-0.6 probability) has **72% win rate** with Iron Condors
- This is the highest accuracy zone in the entire ML system

---

### Call Spread Strategy

**Entry Conditions:**
- **ML Probability Zone**: ≥ 0.66 (bullish zone)
- **IV Rank Filter**: iv_rank ≥ threshold
- **Target DTE**: 45 days
- **Delta Targets**:
  - Short CALL: Δ = +0.25 (more OTM than IC)
  - Long CALL: Wing at short_strike + $5.0
- **Spread Width**: 5.0 points
- **Minimum Premium**: $0.50 per leg

**Exit Conditions:**
- Same as Iron Condor (80% TP, -200% SL, DTE roll, etc.)
- **Delta Risk**: |normalized_delta| > 0.40 for spreads

**Performance:**
- Win rate: ~60-70%
- Avg profit: $100-200 per spread

---

### Put Spread Strategy

**Entry Conditions:**
- **ML Probability Zone**: ≤ 0.33 (bearish zone)
- **IV Rank Filter**: iv_rank ≥ threshold
- **Target DTE**: 45 days
- **Delta Targets**:
  - Short PUT: Δ = -0.25 (more OTM than IC)
  - Long PUT: Wing at short_strike - $5.0
- **Spread Width**: 5.0 points
- **Minimum Premium**: $0.50 per leg

**Exit Conditions:**
- Same as Iron Condor (80% TP, -200% SL, DTE roll, etc.)
- **Delta Risk**: |normalized_delta| > 0.40 for spreads

**Performance:**
- Win rate: ~60-70%
- Avg profit: $100-200 per spread

---

### Wheel Strategy

**Entry Conditions:**
- **Quality Score**: ≥ 70 (fundamental quality)
- **Max Positions**: Configurable (default: 10)
- **Symbol Constraints**: Max 1 position per symbol
- **Delta Target**: -0.30 (OTM puts)
- **Premium**: ≥ $0.50
- **DTE Range**: 30-45 days

**Strike Selection Logic:**
```python
# Filter by DTE: 30-45 days
# Filter by premium: ≥ $0.50
# Filter by delta: -0.40 to -0.20
# Select closest to target delta (-0.30)
confidence = (delta_score * 0.6 + premium_score * 0.4)
```

**Exit Conditions:**
- **Take Profit**: 50% profit → close
- **DTE Exit**: DTE ≤ config.strategy.dte_exit
- **Assignment**: If assigned, sell covered calls against stock

**Risk Parameters:**
- **Position Sizing**: Capital-based (cash-secured)
- **Capital Allocation**: config.trading.capital_per_trade
- **Max Positions**: config.trading.max_positions

**Performance:**
- Win rate: ~85% (including stock ownership phase)
- Avg monthly return: 2-4%

---

### Binary Prediction Strategy (ML Router)

**Probability Zones:**

| Zone | Probability Range | Action | Confidence | Expected Accuracy |
|------|------------------|--------|------------|-------------------|
| STRONG_UP | ≥ 0.70 | SELL_PUT | HIGH | ~60-70% |
| STRONG_DOWN | ≤ 0.30 | SELL_CALL | HIGH | ~60-70% |
| SIDEWAYS | 0.40-0.60 | IRON_CONDOR | HIGH | **72%** ⭐ |
| WEAK_UP | 0.60-0.70 | NO_TRADE | LOW | - |
| WEAK_DOWN | 0.30-0.40 | NO_TRADE | LOW | - |

**Key Insight:**
- SIDEWAYS zone (0.4-0.6) has **72% win rate** - highest accuracy zone
- Weak zones (0.3-0.4, 0.6-0.7) explicitly skipped to avoid low-confidence trades

**Strike Selection:**
- **SELL_PUT**: OTM puts Δ ≈ -0.30, DTE 45
- **SELL_CALL**: OTM calls Δ ≈ +0.30, DTE 45
- **IRON_CONDOR**: Δ ≈ ±0.15, DTE 30 (shorter for faster decay)

**Exit Conditions:**
- Same as underlying strategy (IC, Put Spread, Call Spread)
- Zone shift → re-evaluate position

---

## ML Model Documentation

### Feature Engineering

**Raw Data Inputs (20 database views):**
- **Core views**: ask_indicators, bid_indicators, iv_indicators, trades_indicators
- **Spread views**: SPY-VIX, SPY-GLD, SPY-TLT spreads for multiple metrics
- **Market data**: Daily OHLCV prices
- **Options data**: Greeks (delta, theta, vega, gamma), IV, HV
- **Historical lookback**: 252 trading days (1 year)
- **Index context**: SPX, VIX for market context

**Feature List (50+ features, symbol-prefixed):**

1. **Price momentum (10 features)**:
   - Returns: 1d, 3d, 5d, 10d, 20d
   - Moving averages: 5d, 10d, 20d, 50d relative to price
   - Momentum: RSI(14), MACD, rate of change

2. **Volatility features (8 features)**:
   - Historical vol: 10d, 20d, 30d HV
   - IV rank: current IV / 52-week range
   - IV vs HV ratio
   - VIX level and change
   - Implied vol percentiles

3. **Greeks features (12 features)**:
   - Delta: 20d, 30d, 45d OTM options
   - Theta: Time decay rates
   - Vega: IV sensitivity
   - Gamma: Delta sensitivity
   - Greeks cross-sectional: skew, term structure

4. **Technical indicators (15 features)**:
   - Bollinger Bands: position, width, squeeze
   - ATR: Average True Range
   - Volume: relative to avg, trend
   - Support/resistance: pivot points
   - Pattern recognition: doji, engulfing (categorical)

5. **Macro features (5 features)**:
   - Interest rates (10Y Treasury)
   - Market regime (bull/bear/sideways from clustering)
   - Sector performance (relative to SPX)
   - Earnings season dummy
   - Fed meeting dummy

**WoE (Weight of Evidence) Transformation:**
- **Applied to**: All continuous features (50+ features)
- **Binning**: OptBinning with 10-20 bins per feature
- **WoE calculation**: ln(%good / %bad) per bin
- **Regularization**: Smooth WoE with neighbors, min 5 obs per bin
- **Feature selection**: Top 100 features by IV > 0.02
- **Storage**: woe_bins table (pickle serialized OptBinning transformers)

**Feature Storage (SQLite):**
- **Features table**: symbol-prefixed features (e.g., SPY-rsi, QQQ-macd)
- **Schema**: date, symbol, feature_1, ..., feature_N
- **Indexes**: (symbol, date)
- **Update**: Daily, after market close
- **Loading**: v4/ml/load_production_features.py

---

### Target Variable

**Binary Classification:**
- **Task**: Predict UP (price will rise) vs DOWN (price will fall)
- **Time horizon**: 5-day forward return (next trading week)
- **Calculation**: (Close[t+5] - Close[t]) / Close[t]
- **Normalization**: Z-score with 6-month rolling window (126 days)
- **Thresholds**: Fixed at ±0.5 z-score (not percentiles!)
  - z ≤ -0.5 → DOWN (0)
  - z ≥ +0.5 → UP (1)
  - Middle 1/3 (ambiguous) → DROPPED
- **Per-asset**: SPY, QQQ, IWM each have own volatility profile

**Class Distribution:**
- UP: ~52% (slight bullish bias)
- DOWN: ~48%
- Balanced: No reweighting needed

**Why Binary (not regression):**
- Easier for strategies to use (probability threshold)
- More robust to outliers
- Sufficient for trading decisions (direction matters more than magnitude)
- Works well with probability zones strategy routing

---

### Model Training

**Algorithm:**
- **Primary**: XGBoost Classifier (XGBClassifier)
- **Objective**: binary:logistic
- **Eval metric**: logloss

**Hyperparameter Space (Bayesian Optimization):**
```python
SPACE = {
    'max_depth': hp.quniform('max_depth', 3, 8, 1),           # 3-8
    'learning_rate': hp.uniform('learning_rate', 0.01, 0.2),  # 0.01-0.2
    'n_estimators': hp.quniform('n_estimators', 50, 300, 50), # 50-300
    'subsample': hp.uniform('subsample', 0.7, 1.0),            # 0.7-1.0
    'colsample_bytree': hp.uniform('colsample_bytree', 0.7, 1.0), # 0.7-1.0
    'min_child_weight': hp.quniform('min_child_weight', 1, 10, 1), # 1-10
    'gamma': hp.uniform('gamma', 0, 0.5),                       # 0-0.5
    'reg_alpha': hp.uniform('reg_alpha', 0, 1.0),               # 0-1.0
    'reg_lambda': hp.uniform('reg_lambda', 0.5, 2.0),           # 0.5-2.0
}
```

**Optimization Method:**
- **Algorithm**: TPE (Tree-structured Parzen Estimator) via hyperopt
- **Evaluations**: 50 (configurable)
- **CV Method**: TimeSeriesSplit (5-fold)
- **Objective**: Maximize F1 macro score
- **NaN Handling**: SimpleImputer (median) fitted on TRAIN fold only (no data leakage)

**Training Data:**
- **Time period**: 5 years historical (2019-2024)
- **Symbols**: SPY, QQQ, IWM (separate models per symbol)
- **Split**: No explicit train/test split (uses TimeSeriesSplit)
- **No shuffling**: Respects temporal order (critical for time series)

**Validation Approach:**
- **Walk-forward validation**: TimeSeriesSplit (5-fold)
- **Fold-wise preprocessing**: Imputer fit on train fold only
- **No look-ahead**: Prevents data leakage
- **Mimics production**: Realistic performance estimate

**Performance Metrics:**
- **Accuracy**: ~62-65% (test set)
- **Precision**: ~60% (UP predictions correct)
- **Recall**: ~65% (captured 65% of UP moves)
- **AUC-ROC**: ~0.68
- **LogLoss**: ~0.62
- **F1 Macro**: ~0.60 (optimization target)

**Model Selection:**
- **Criteria**: Best test F1 with stable validation performance
- **Guardrails**: No overfitting (train/test gap < 5%)
- **Final model**: XGBoost with ~150 trees, depth ~6
- **Model versioning**: model_YYYYMMDD_HHMMSS.json

---

### Inference

**Prediction Generation:**
- **Frequency**: Daily, after market close (4:30 PM ET)
- **Batch**: All symbols (SPY, QQQ, IWM) at once
- **Input**: Latest market data → features → WoE transform
- **Output**: Probability (0-100%), Direction (UP/DOWN), Confidence

**Prediction Storage:**
- **Table**: daily_predictions in SQLite
- **Schema**:
  ```sql
  CREATE TABLE daily_predictions (
      date TEXT NOT NULL,
      symbol TEXT NOT NULL,
      model_id TEXT NOT NULL,
      probability REAL NOT NULL,      -- P(UP)
      direction TEXT NOT NULL,         -- UP/DOWN
      confidence TEXT NOT NULL,        -- HIGH/MED/LOW
      created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(date, symbol, model_id)
  )
  ```
- **Indexes**: (symbol, date), (date)
- **Retention**: 1 year (older predictions archived)

**How Strategies Use Predictions:**

1. **Binary Prediction Strategy** (direct model loading):
   - Loads model via joblib
   - Predicts probability from features
   - Maps to probability zone → action
   - Zone thresholds: 0.70 (STRONG_UP), 0.30 (STRONG_DOWN), 0.40-0.60 (SIDEWAYS)

2. **Iron Condor Strategy** (probability from DB):
   - Requires probability 0.33-0.66 (neutral)
   - Uses IV rank filter (≥ threshold)
   - Skips if probability outside zone

3. **Call/Put Spreads** (probability from DB):
   - Call spread: Probability ≥ 0.66 (bullish)
   - Put spread: Probability ≤ 0.33 (bearish)

4. **Strategy Router** (probability-based routing):
   - 0.0-0.33 → PutSpreadStrategy (bearish)
   - 0.33-0.66 → IronCondorStrategy (sideways) ⭐ 72% accuracy
   - 0.66-1.0 → CallSpreadStrategy (bullish)

**Confidence Levels:**
- Low: 50-60% probability (weak zones - NO_TRADE)
- Medium: 60-70% probability
- High: 70-100% probability

---

### Model Management

**Versioning:**
- **Model ID**: `{symbol}_binary_model_{timestamp}`
- **Metadata**: Training date, performance, hyperparameters, feature list
- **Storage**: hybrid_models table (pickle blob)
- **Active model**: is_active = 1 flag
- **Schema**:
  ```sql
  CREATE TABLE hybrid_models (
      id INTEGER PRIMARY KEY,
      model_name TEXT NOT NULL,
      model_type TEXT NOT NULL,
      model_blob BLOB NOT NULL,
      feature_names TEXT NOT NULL,        -- JSON array
      woe_bin_ids TEXT NOT NULL,          -- JSON array
      imputer_blob BLOB,
      trained_at TEXT NOT NULL,
      is_active INTEGER DEFAULT 0,
      test_accuracy REAL,
      test_f1 REAL,
      test_auc REAL
  )
  ```

**Retraining Schedule:**
- **Frequency**: Weekly (Sunday night, before Monday open)
- **Trigger**: Auto if performance degradation > 2%
- **Rolling window**: Always use latest 5 years data
- **Deployment**: Auto-update is_active flag if test AUC improves

**Model Monitoring:**
- **Drift detection**: Compare prediction distribution to training
- **Performance tracking**: Weekly accuracy, precision, recall, F1
- **Degradation alert**: If metrics drop > 2%, retrain immediately
- **Backtesting**: Simulate trades with old vs new model

**A/B Testing:**
- **New model**: Shadow mode (generate predictions, don't trade)
- **Evaluation period**: 2 weeks
- **Metrics**: Compare predicted vs actual direction
- **Rollback**: If new model worse, keep old

---

## ML-Strategy Integration

### Probability Zone Strategy Router

**Core Logic (from binary_prediction_strategy.py):**

```python
PROBABILITY_ZONES = {
    'STRONG_UP': {
        'threshold': 0.70,
        'action': TradeAction.SELL_PUT,
        'confidence': 'HIGH',
        'description': 'Strong bullish signal'
    },
    'STRONG_DOWN': {
        'threshold': 0.30,
        'action': TradeAction.SELL_CALL,
        'confidence': 'HIGH',
        'description': 'Strong bearish signal'
    },
    'SIDEWAYS': {
        'range': (0.40, 0.60),
        'action': TradeAction.IRON_CONDOR,
        'confidence': 'HIGH',
        'expected_accuracy': 0.72,  # ⭐ Highest accuracy!
        'description': 'Sideways market - 72% win rate!'
    },
    'WEAK_UP': {
        'range': (0.60, 0.70),
        'action': None,  # NO_TRADE
        'confidence': 'LOW',
        'description': 'Weak bullish - skip'
    },
    'WEAK_DOWN': {
        'range': (0.30, 0.40),
        'action': None,  # NO_TRADE
        'confidence': 'LOW',
        'description': 'Weak bearish - skip'
    }
}
```

**Decision Tree:**
```
1. Get ML probability P(UP) from daily_predictions
2. Determine zone:
   - P(UP) ≥ 0.70 → STRONG_UP → SELL_PUT
   - P(UP) ≤ 0.30 → STRONG_DOWN → SELL_CALL
   - 0.40 ≤ P(UP) ≤ 0.60 → SIDEWAYS → IRON_CONDOR ⭐
   - 0.60 < P(UP) < 0.70 → WEAK_UP → NO_TRADE
   - 0.30 < P(UP) < 0.40 → WEAK_DOWN → NO_TRADE
3. Apply IV rank filter (if configured)
4. Generate signal with confidence and reason
```

**Key Insight:**
- **Sideways zone (0.4-0.6) has 72% win rate** - highest accuracy zone
- Weak zones explicitly skipped to avoid low-confidence trades
- This is the core ML-strategy integration pattern

---

### Cluster Strategy (Market Regimes)

**Clustering Purpose:**
- Identify market regimes (bull, bear, sideways, high vol, low vol)
- Select strategy appropriate for regime

**Cluster Features:**
- IV rank (normalized)
- 5-day return (trend)
- 20-day volatility
- VIX level
- Market momentum

**Clusters (5 identified via HDBSCAN):**
1. Bull/Vol: Rising prices, high volatility → Iron Condor
2. Bull/Stable: Rising prices, low volatility → Wheel, Call Spreads
3. Bear/Vol: Falling prices, high volatility → Put Spreads, avoid IC
4. Bear/Stable: Falling prices, low volatility → Cash, wait
5. Sideways: Flat prices, any volatility → Iron Condor ideal

**Strategy Selection by Cluster:**
```python
CLUSTER_STRATEGY_MAP = {
    "BULL_VOL": "IRON_CONDOR",
    "BULL_STABLE": "WHEEL",
    "BEAR_VOL": "PUT_SPREAD",
    "BEAR_STABLE": "NO_TRADE",
    "SIDEWAYS": "IRON_CONDOR",
}
```

**Cluster Transitions:**
- Recalculate clusters weekly
- If cluster changes: Re-evaluate open positions
- Example: Bull → Bear: Close ICs, open Put Spreads

---

### Rule-Based Entry Decision Logic

**Decision Tree (from daily_rule_based_entry.py):**

```
1. Check market conditions:
   - IV rank > 30? → Yes: Consider IC
   - Trend extreme (±2% daily)? → Yes: Avoid IC, use directional spreads

2. Check ML predictions:
   - Probability > 0.66 UP? → Yes: Call Spread
   - Probability > 0.66 DOWN? → Yes: Put Spread
   - Probability 0.33-0.66? → Yes: Iron Condor (neutral)

3. Check Greeks:
   - Theta positive? → Yes: Proceed
   - Delta manageable (±0.10)? → Yes: Proceed
   - Vega within limits? → Yes: Proceed

4. Check portfolio:
   - Within risk limits? → Yes: Execute trade
   - Too many positions? → No: Wait for exits

5. Final decision:
   - All checks pass → Enter trade
   - Any check fails → No trade, log reason
```

**Fallback When ML Unavailable:**
- Use technical rules only (RSI, trend, IV rank)
- Reduce position size (0.5% vs 1%)
- Log: "ML unavailable, using rules-only fallback"

**Manual Override:**
- User can set flag: `MANUAL_MODE=True`
- All trades require approval
- Used for testing, unusual market conditions

**Logging ML-Driven Decisions:**
```python
log_entry = {
    "timestamp": now,
    "symbol": symbol,
    "ml_probability": prob,
    "ml_direction": direction,
    "ml_confidence": conf,
    "strategy_selected": strategy,
    "decision": "ENTER" or "NO_TRADE",
    "reason": reason_string,
}
db.insert("decision_log", log_entry)
```

---

## Caretaker Monitoring and Decision Engine

### Position Monitoring

**What Monitored:**
- **Real-time Greeks**: Delta, Theta, Vega, Gamma (per position and portfolio)
- **P&L**: Unrealized P&L (UPL), % change, max drawdown
- **DTE**: Days to expiry, roll countdown
- **IV**: Current IV vs entry IV (IV crush risk)
- **Assignment risk**: ITM probability, days to expiry

**Update Frequency:**
- **Real-time**: IB callbacks (tick updates, order status)
- **Greeks recalc**: Every 1 minute during market hours
- **Portfolio checks**: Every 5 minutes
- **Alerts**: Immediate when thresholds breached

**Alerts Generated:**
- **Greeks breach**: Delta > ±0.30 (IC), Theta < -50, Vega > ±200
- **Loss alert**: UPL < -75% of credit
- **DTE warning**: DTE ≤ 7 days (roll coming soon)
- **Assignment risk**: ITM and DTE ≤ 2 days
- **IV spike**: IV increases > 50% from entry (Gamma risk)

**Dashboard Visualization (Streamlit):**
- **Overview page**: Portfolio summary, total Greeks, P&L
- **Open Strategies page**: Per-position Greeks, P&L, DTE
- **Alerts page**: Active alerts, history, resolution

---

### Decision Engine (8 Priority Levels)

**Priority 1: Catastrophe Protection**
- **Trigger**: Underlying down >3% in 1hr OR IV spike >50%
- **Action**: CLOSE (IMMEDIATE)
- **Urgency**: IMMEDIATE

**Priority 1.3: Single-Leg Strategy Exit**
- **Strategies**: LONG_CALL, LONG_PUT, SHORT_CALL, SHORT_PUT
- **Triggers**:
  - UPL ≥ 80% (take profit)
  - UPL ≤ -50% (stop loss)
  - DTE ≤ 21 (time exit)
- **Action**: CLOSE (HIGH - unlimited risk for naked options)
- **Urgency**: HIGH

**Priority 1.4: Dynamic Trailing Stop Loss**
- **Activation**: Profit ≥ 40%
- **Trail formula**: `stop = max_upl - (max_upl × 0.4)`
- **Examples**:
  - Peak 40% → Stop at 24% (lock 24%)
  - Peak 100% → Stop at 60% (lock 60%)
  - Peak 150% → Stop at 90% (lock 90%)
- **Max distance**: 20% from peak → CLOSE (catastrophic protection)
- **Action**: CLOSE (NORMAL)

**Priority 1.5: VIX Exit Signals (for existing positions, NOT entry filters)**
- **Triggers**:
  - VIX > 35 (market stress)
  - VIX changed +5 points in 1 day (volatility spike)
- **Action**: CLOSE (HIGH)
- **Note**: This is for EXIT decisions only, not entry filters

**Priority 2: Take Profit**
- **Triggers**:
  - UPL ≥ 80% → Close 100%
  - UPL ≥ 50% → Close 50% (partial profit)
- **Action**: CLOSE (NORMAL)

**Priority 3: Stop Loss**
- **Triggers**:
  - UPL ≤ -200% (close at 2x premium loss)
  - UPL ≤ -50% AND DTE < 7 (accelerated stop)
- **Action**: CLOSE (IMMEDIATE)

**Priority 4: Delta Risk**
- **Triggers**:
  - Single-leg (naked): |normalized_delta| > 0.95
  - Iron Condor: |normalized_delta| > 0.30
  - Credit Spread: |normalized_delta| > 0.40
- **Action**: CLOSE (HIGH)
- **Note**: Uses `snapshot.has_excessive_delta()` which handles single-leg correctly

**Priority 5: IV Crush**
- **Triggers**:
  - IV drop > 30% AND profit > 20%
- **Action**: CLOSE (NORMAL)
- **Logic**: Close profitable positions before IV crush erodes gains

**Priority 5.5: IV Percentile Exit (for existing positions, NOT entry filters)**
- **Triggers**:
  - IV percentile < 30th (IV crush)
  - Profit > 20%
- **Action**: CLOSE (NORMAL)
- **Note**: This is for EXIT decisions only, not entry filters

**Priority 6: DTE Roll**
- **Triggers**:
  - 10 ≤ DTE ≤ 7 (roll window)
  - DTE ≤ 5 (force roll)
- **Action**: ROLL to 45 DTE (HIGH)
- **Logic**: Roll to next expiry to maintain theta decay

**Priority 7: Gamma Risk**
- **Triggers**:
  - |gamma| > 0.10 AND DTE < 14
- **Action**: CLOSE (HIGH)
- **Logic**: Gamma risk explodes near expiry

**Priority 8: Time Exit**
- **Triggers**:
  - DTE ≤ 1
- **Action**: CLOSE (IMMEDIATE)
- **Logic**: Avoid assignment risk

**Default: HOLD**
- If no rules trigger → HOLD position
- Continue monitoring

---

### Risk Management

**Real-Time Greeks Calculation:**
- **Delta**: Sum of all positions' deltas (normalized by legs)
- **Theta**: Sum of theta (time decay per day)
- **Vega**: Sum of vega (IV sensitivity)
- **Gamma**: Sum of gamma (delta sensitivity)
- **Updated**: Every 1 minute from IB market data

**Portfolio-Level Risk:**
- **Total Delta**: ±0.30 max (IC), ±0.40 (spread), ±0.95 (single-leg)
- **Total Theta**: -50 min (acceptable time decay)
- **Total Vega**: ±200 max (IV exposure)
- **Concentration**: Max 3 positions per symbol, 10 total
- **Correlation check**: Avoid over-exposure to correlated ETFs

**Drawdown Monitoring:**
- **Daily loss limit**: -$2,000 max per day → halt trading
- **Weekly loss limit**: -$5,000 max per week → review
- **Max drawdown**: -$10,000 from peak → emergency stop
- **Alerts**: 50%, 75%, 100% of loss limits

**Circuit Breakers:**
- **Trigger**: Loss limit or Greeks breach
- **Action**: Halt all new trading, close existing positions if needed
- **Reset**: Manual review required to resume
- **Cooldown**: 1 trading day minimum after circuit breaker

---

### Automation vs Manual

**Automated (no approval needed):**
- Alerts: Greeks breaches, loss alerts, DTE warnings
- Small adjustments: Delta < ±0.10, roll profitable positions
- Monitoring: All updates, dashboard refreshes
- Logging: All decisions and actions

**Manual (requires approval):**
- Large trades: Credit > $500, or 3+ legs
- Strategy changes: Switch from IC to Spreads
- Emergency actions: Circuit breaker triggers, stop trading
- Model updates: New ML model deployment
- Configuration changes: Risk limits, position sizing

**Escalation Path:**
1. Alert generated (log, dashboard notification)
2. If critical (loss > 75%): Email/SMS alert
3. Review: User checks dashboard, evaluates position
4. Decision: Approve automated action OR manual intervention
5. Execution: Action taken, result logged

---

## V5 Migration Recommendations

### Preserve from V4

**Strategies:**
- Signal-based pattern (strategies return signals, executor trades)
- Entry/exit rules (DTE, profit/loss thresholds, Greeks limits)
- Risk management (position sizing, Greeks limits, concentration)
- Probability zone routing (0-0.33, 0.33-0.66, 0.66-1.0)
- **72% sideways zone accuracy** - This is the golden zone!

**ML Pipeline:**
- Feature engineering (50+ features, WoE transformation)
- XGBoost/LightGBM models (proven accuracy ~62-65%)
- Weekly retraining (rolling 5-year window)
- Probability-based trading (thresholds at 60%, 65%)
- TimeSeriesSplit CV (prevents look-ahead bias)
- NaN handling within folds (no data leakage)

**Caretaker:**
- 8-priority decision engine (catastrophe → time exit)
- Real-time Greeks monitoring
- Dynamic trailing stop (40% activation, 40% trail)
- Automated roll/close decisions
- Alert system and dashboard
- Circuit breaker for risk limits
- Single-leg strategy protections (unlimited risk detection)

**Key Insight to Preserve:**
- **Sideways zone (0.4-0.6 probability) has 72% win rate with Iron Condors**
- This is the highest accuracy zone - prioritize this in V5!

### Improve for V5

**Storage:**
- Migrate SQLite → Delta Lake (better performance, time-travel queries)
- Store features and predictions in Parquet with partitioning by date
- Use Delta Lake ACID transactions for concurrent access
- Eliminate "database is locked" errors

**ML Pipeline:**
- Train models directly on Delta Lake data (PySpark + XGBoost)
- Feature versioning (track feature schema evolution)
- Model serving: REST API or streaming (not batch files)
- Parallel training for multiple symbols

**Fault Tolerance:**
- Retry logic with exponential backoff (enhance V4)
- Dead letter queue for failed predictions
- Circuit breaker for model degradation
- Better error recovery at all boundaries

**Monitoring:**
- KPI dashboard (data freshness, model performance, trading metrics)
- Real-time alerts (Slack, email, SMS)
- Health checks (IB connection, data pipeline, model availability)
- Model drift detection (automated)

**Caretaker Enhancements:**
- Add more exit rules (volatility regime changes, correlation spikes)
- Portfolio-level optimization (not just per-position)
- ML-based optimal roll timing (predict best roll date)
- Backtesting framework for decision rules

### Add for V5

**Delta Lake Integration:**
- Parquet files with partitioning by date and symbol
- ACID transactions for concurrent access
- Time-travel queries for backtesting
- Schema evolution support

**Custom Collectors Framework:**
- Function-based, composable collectors
- Replace V4 monolithic scripts
- Better error handling and retry logic
- Parallel execution support

**Advanced Fault Tolerance:**
- Exponential backoff at all boundaries
- Circuit breakers with automatic recovery
- Dead letter queue for failed operations
- Comprehensive error categorization

**ML Pipeline Enhancements:**
- PySpark + Delta Lake for scalable training
- Feature store (manage feature lifecycle)
- Model registry (versioning, staging, production)
- A/B testing framework for model comparison

**Real-Time Monitoring:**
- KPI dashboard with live metrics
- Health checks for all components
- Anomaly detection (model drift, data quality)
- Alerting (Slack, email, SMS)

**Integration Testing:**
- End-to-end tests with paper trading
- Backtesting framework for strategies
- Performance regression tests
- Model validation suite

---

## Decisions Made

None yet (extraction phase).

---

## Issues Encountered

None (read-only extraction).

---

## Next Phase Readiness

**Phase 1 Complete:**
- All strategies documented with concrete rules and parameters
- ML pipeline cataloged with features, models, and inference
- Caretaker system documented with monitoring and decision logic
- Clear understanding of what works in V4

**For Phase 2 (V5 Architecture Design):**
- Proven patterns identified (01-02)
- Concrete implementation details extracted (01-03)
- Ready to design V5 architecture:
  - Delta Lake schema and table design (informed by V4 features)
  - Custom collectors framework (informed by V4 scripts)
  - Fault tolerance patterns (informed by V4 retry logic)
  - IB integration architecture (informed by V4 ib_async usage)
  - ML pipeline on Delta Lake (informed by V4 WoE + XGBoost)

**V5 Design Informed by V4:**
- Don't reinvent strategies - evolve proven IronCondor, Spreads, Wheel
- Don't rebuild ML from scratch - migrate WoE + XGBoost to Delta Lake
- Don't discard Caretaker - enhance monitoring with KPIs and health checks
- Don't ignore patterns - preserve signal-based, repository, async patterns

**V5 Architectural Decisions Ready:**
- Delta Lake schema: Tables for features, predictions, market_data (informed by V4)
- Collectors: Function-based, composable (replacing V4 monolithic scripts)
- Fault tolerance: Exponential backoff, circuit breakers, DLQ (enhancing V4 retry)
- IB integration: Connection pooling, rate limiting, async patterns (preserving V4)
- ML pipeline: PySpark + Delta Lake (migrating V4 pandas + SQLite)
- Caretaker: 8-priority decision engine with real-time Greeks (preserving V4)
- Probability zones: 0-0.33, 0.33-0.66, 0.66-1.0 (preserving V4 routing)

**Golden Rule for V5:**
- **Sideways zone (0.4-0.6 probability) has 72% win rate with Iron Condors**
- This is the highest accuracy zone - prioritize and optimize this in V5!
