# Phase 2 Research: Feature Engineering Pipeline

**Phase:** 02 - Feature Engineering Pipeline
**Goal:** Build ticker-agnostic rolling feature system with no look-ahead bias
**Research Date:** 2026-01-29
**Result:** Commodity domain with established patterns - ready to plan

---

## Executive Summary

Phase 2 focuses on **commodity knowledge** - rolling statistics, pandas operations, and time series feature engineering are well-established patterns in financial ML. No niche or experimental technologies required.

**Key Finding:** This phase does NOT require extensive research. The roadmap correctly marked this as "Research: Unlikely." All required patterns are:
- Standard pandas rolling operations
- Established financial technical indicators
- Well-documented look-ahead bias prevention techniques
- Straightforward Parquet storage patterns

**Recommendation:** Proceed directly to `/gsd:plan-phase 2` with confidence.

---

## 1. Rolling Statistics & Look-Ahead Bias Prevention

### Critical Pattern: Time-Aware Normalization

**The Problem:** Standardizing features using global mean/std introduces look-ahead bias because future data contaminates historical calculations.

**The Solution:** Use **rolling window** statistics for normalization:

```python
# WRONG - uses global statistics (look-ahead bias)
df['normalized'] = (df['price'] - df['price'].mean()) / df['price'].std()

# CORRECT - uses rolling statistics (no look-ahead)
df['normalized'] = (
    (df['price'] - df['price'].rolling(20).mean()) /
    df['price'].rolling(20).std()
)
```

**Key Principle:** All feature calculations must use **only information available at timestamp t** when computing features for row t.

### Sources:
- [Data Leakage, Lookahead Bias, and Causality in Time Series Analytics - Medium](https://medium.com/@kyle-t-jones/data-leakage-lookahead-bias-and-causality-in-time-series-analytics-76e271ba2f6b)
- [Mastering Advanced Time Series Statistics in Pandas - Python in Plain English](https://python.plainenglish.io/mastering-advanced-time-series-statistics-in-pandas-a-complete-developers-guide-ba1fe48932d7)
- [Look-Ahead Bias in Rolling Window Features - MHTechIn](https://www.mhtechin.com/support/look-ahead-bias-in-rolling-window-features/)
- [Pandas: Calculating Z-score to Avoid Look-Ahead Bias - Stack Overflow](https://stackoverflow.com/questions/60238203/pandas-calculating-a-z-score-to-avoid-look-ahead-bias)

### Best Practices:
1. **Use pandas `.rolling()` for all window calculations** - never global aggregations
2. **Store rolling parameters per ticker** - μ and σ must be computed per-symbol to enable proper inference
3. **Handle edge cases** - minimum periods, NaN propagation, warm-up periods
4. **Validate with temporal split** - ensure no data leakage from future into past

---

## 2. Ticker-Agnostic Feature Normalization

### Pattern: Per-Symbol Rolling Statistics

**Concept:** To pool SPY/QQQ/IWM into single training dataset, features must be normalized using rolling statistics computed **per ticker** and **stored for inference**.

**Implementation Pattern:**
```python
# For each ticker, compute rolling statistics
features_by_ticker = {}
for ticker in ['SPY', 'QQQ', 'IWM']:
    ticker_df = df[df['symbol'] == ticker].copy()
    ticker_df['return_5d'] = ticker_df['close'].pct_change(5)
    ticker_df['return_20d'] = ticker_df['close'].pct_change(20)
    ticker_df['volatility_20d'] = ticker_df['close'].pct_change().rolling(20).std()

    # Z-score normalization using rolling statistics
    ticker_df['return_5d_norm'] = (
        (ticker_df['return_5d'] - ticker_df['return_5d'].rolling(252).mean()) /
        ticker_df['return_5d'].rolling(252).std()
    )

    features_by_ticker[ticker] = ticker_df

# Pool normalized features
pooled_df = pd.concat(features_by_ticker.values())
```

### Cross-Asset Transferability Research:

Recent studies show **~58% success rate** for cross-asset model application when using domain-agnostic features:

- **Label-Driven Optimization Across Assets** (MDPI 2025): Demonstrates that 7 of 12 constituents show successful cross-asset transfer when using normalized features
- **Domain Agnostic Features for Financial Classification** (2021): Compares data-driven agnostic features with domain-specific stylized facts
- **RegimeFolio** (IEEE 2025): Shows cross-asset correlations change in different market conditions - regime-aware features help

**Key Insight:** Ticker-agnostic features enable pooling, but regime-specific patterns may still vary by asset class. Monitor model performance per ticker.

### Sources:
- [Label-Driven Optimization of Trading Models Across Assets - MDPI Mathematics](https://www.mdpi.com/2227-7390/13/23/3889)
- [On Classification of Financial Data with Domain Agnostic Features - REM Working Paper](https://rem.rc.iseg.ulisboa.pt/wps/pdf/REM_WP_0185_2021.pdf)
- [RegimeFolio: Regime Aware ML System - IEEE](https://ieeexplore.ieee.org/iel8/6287639/10820123/11215751.pdf)

### Best Practices:
1. **Store rolling μ and σ per ticker** - needed for inference on new data
2. **Use consistent window sizes** - e.g., 252 trading days (1 year) for normalization statistics
3. **Handle different volatilities** - QQQ more volatile than SPY, IWM more volatile than both
4. **Validate normalization** - check that pooled features have similar distributions across tickers

---

## 3. Exogenous Features: VIX and GLD

### VIX Features

**Recent Research (2022-2025):**
- **Dynamic Thresholds**: Static VIX levels (e.g., "VIX > 20 = high vol") are outdated. Use dynamic thresholds based on historical percentiles or rolling statistics.
- **Regime-Switching Models**: VIX exhibits distinct regimes (low vs high volatility) - Markov chain frameworks characterize transitions.
- **Nonlinear Relationships**: VIX-return relationships are nonlinear - simple linear features miss predictive signal.
- **Forward Predictability**: VIX can forecast returns up to 24 months when nonlinearity is properly modeled.

**Feature Recommendations:**
```python
# VIX levels (normalized)
vix['vix_level'] = vix['close']
vix['vix_norm'] = (vix['close'] - vix['close'].rolling(252).mean()) / vix['close'].rolling(252).std()

# VIX changes (momentum)
vix['vix_change_5d'] = vix['close'].pct_change(5)
vix['vix_change_20d'] = vix['close'].pct_change(20)

# VIX volatility (vol of vol)
vix['vix_volatility'] = vix['close'].pct_change().rolling(20).std()

# VIX regime (dynamic threshold)
vix['vix_percentile'] = vix['close'].rolling(252).rank(pct=True)
vix['vix_high_vol_regime'] = (vix['vix_percentile'] > 0.75).astype(int)
```

### GLD Features

**Research on Gold & Volatility Regimes:**
- **Safe Haven Asset:** GLD often rallies during equity market volatility regimes
- **Regime-Dependent Predictability:** Gold price prediction accuracy varies with market volatility regimes
- **Risk-Off Signal:** GLD strength can indicate risk-off sentiment

**Feature Recommendations:**
```python
# GLD returns
gld['gld_return_5d'] = gld['close'].pct_change(5)
gld['gld_return_20d'] = gld['close'].pct_change(20)

# GLD vs SPY ratio (risk appetite)
gld['gld_spy_ratio'] = gld['close'] / spy['close']
gld['gld_spy_ratio_change'] = gld['gld_spy_ratio'].pct_change(5)

# GLD normalized strength
gld['gld_norm'] = (gld['close'] - gld['close'].rolling(252).mean()) / gld['close'].rolling(252).std()
```

### Cross-Asset Features

**Interaction Effects:**
```python
# VIX-Gold interaction (risk-off strength)
df['risk_off_signal'] = (vix['vix_norm'] > 1) & (gld['gld_norm'] > 0)

# VIX-Gold correlation regime
df['vix_gld_corr'] = (
    vix['close'].pct_change().rolling(20).corr(gld['close'].pct_change())
)
```

### Sources:
- [VIX and Stock Market Volatility Predictability - ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S1544612322001696)
- [Predicting VIX with Adaptive Machine Learning - Taylor & Francis](https://www.tandfonline.com/doi/full/10.1080/14697688.2024.2439458)
- [A Practitioner's Guide to Reading VIX - S&P Dow Jones Indices](https://www.spglobal.com/spdji/en/education-a-practitioners-guide-to-reading-vix.pdf)
- [Volatility Regimes for the VIX Index - ResearchGate](https://www.researchgate.net/publication/227601558_Predicting_Regime_Switches_in_the_VIX_Index_with_Macroeconomic_Variables)
- [Using VIX for Forecasting Equity and Bond Returns - MacroSynergy](https://macrosynergy.com/research/using-vix-for-forecasting-equity-and-bond-returns/)
- [The Impact of Market Volatility Regimes on Gold Price - Jurnal UIN](https://jurnal.uindatokarama.ac.id/index.php/djit/article/download/4555/2325)

### Best Practices:
1. **Align timestamps** - VIX and GLD must be merged on date to SPY/QQQ/IWM data
2. **Use dynamic thresholds** - percentiles over rolling windows, not static levels
3. **Capture regime transitions** - VIX percentile crossing thresholds signals regime change
4. **Monitor VIX-Gold correlation** - correlation breakdowns signal unusual market conditions

---

## 4. Technical Indicators Library Options

### Option 1: pandas-ta (Recommended)

**Pros:**
- 130+ indicators implemented in pure pandas
- Easy-to-use API: `df.ta.rsi(close, length=14)`
- Active maintenance, good documentation
- No compilation required (unlike TA-Lib)

**Cons:**
- Slightly slower than TA-Lib for large datasets
- Fewer exotic indicators

**Example:**
```python
import pandas_ta as ta

# Momentum indicators
df['rsi_14'] = ta.rsi(df['close'], length=14)
df['stoch_k'] = ta.stoch(df['high'], df['low'], df['close'])['STOCHk']

# Volatility indicators
df['atr'] = ta.atr(df['high'], df['low'], df['close'])
df['bollinger_upper'] = ta.bbands(df['close'])['BBU_20_2.0']
df['bollinger_lower'] = ta.bbands(df['close'])['BBL_20_2.0']

# Volume indicators
df['obv'] = ta.obv(df['close'], df['volume'])
df['adx'] = ta.adx(df['high'], df['low'], df['close'])['ADX_14']
```

### Option 2: TA-Lib

**Pros:**
- Industry standard, battle-tested
- Faster C implementation
- Extensive indicator library

**Cons:**
- Requires C library compilation
- Older API (less Pythonic)
- Some platforms have installation issues

**Example:**
```python
import talib

df['rsi'] = talib.RSI(df['close'], timeperiod=14)
df['atr'] = talib.ATR(df['high'], df['low'], df['close'], timeperiod=14)
df['adx'] = talib.ADX(df['high'], df['low'], df['close'], timeperiod=14)
```

### Option 3: Pure Pandas (For Custom Features)

**Use for:** Custom rolling features, domain-specific calculations

```python
# Custom momentum
df['momentum_5d'] = df['close'] / df['close'].shift(5) - 1
df['momentum_20d'] = df['close'] / df['close'].shift(20) - 1

# Custom volatility
df['volatility_20d'] = df['close'].pct_change().rolling(20).std()
df['volatility_60d'] = df['close'].pct_change().rolling(60).std()

# Custom volume
df['volume_ratio'] = df['volume'] / df['volume'].rolling(20).mean()
df['volume_price_trend'] = (
    (df['close'] > df['open']).astype(int) *
    df['volume'] /
    df['volume'].rolling(20).mean()
)
```

### Sources:
- [Pandas TA Library - GitHub](https://github.com/Data-Analisis/Technical-Analysis-Indicators---Pandas)
- [Technical Analysis Library Documentation](https://technical-analysis-library-in-python.readthedocs.io/en/latest/ta.html)
- [Pandas Windowing Operations - Official Docs](https://pandas.pydata.org/docs/user_guide/window.html)
- [Financial Feature Engineering with finfeatures - Medium](https://medium.com/@advaitdharmadhikari7/streamlining-financial-feature-engineering-with-finfeatures-9c3683537737)
- [Rolling Window Backtesting - PyQuantLab](https://pyquantlab.medium.com/rolling-window-backtesting-of-a-composite-momentum-strategy-03be48559266)

### Recommendation:

**Use pandas-ta for standard indicators** (RSI, ATR, ADX, Bollinger Bands, Stochastic) - pure Python, easy installation, good performance.

**Use pure pandas for custom features** - gives full control over look-ahead bias prevention.

---

## 5. Feature Storage & Versioning

### Storage Pattern: Parquet with Metadata

**Architecture:**
```
data/
├── features/
│   ├── SPY_features.parquet          # Feature matrix per ticker
│   ├── QQQ_features.parquet
│   ├── IWM_features.parquet
│   └── pooled_features.parquet        # Combined training dataset
├── feature_metadata.json              # Feature definitions & params
└── feature_versions/
    └── v1/
        ├── feature_schema.json        # Feature names & types
        └── normalization_params.json  # Per-ticker μ, σ for inference
```

### Feature Metadata Schema:

```json
{
  "version": "v1",
  "created_at": "2026-01-29",
  "feature_definitions": {
    "return_5d": {
      "type": "rolling_return",
      "params": {"window": 5},
      "description": "5-day price return"
    },
    "volatility_20d": {
      "type": "rolling_volatility",
      "params": {"window": 20},
      "description": "20-day return standard deviation"
    },
    "rsi_14": {
      "type": "momentum_indicator",
      "params": {"window": 14},
      "description": "Relative Strength Index"
    }
  },
  "normalization_params": {
    "SPY": {
      "return_5d": {"mean": 0.001, "std": 0.02},
      "volatility_20d": {"mean": 0.01, "std": 0.005}
    },
    "QQQ": {
      "return_5d": {"mean": 0.0012, "std": 0.025},
      "volatility_20d": {"mean": 0.012, "std": 0.006}
    },
    "IWM": {
      "return_5d": {"mean": 0.0008, "std": 0.018},
      "volatility_20d": {"mean": 0.009, "std": 0.004}
    }
  }
}
```

### Versioning Strategy:

**When to increment version:**
1. **Breaking changes** - Adding/removing features → v1 → v2
2. **Parameter changes** - Window sizes, thresholds → v1 → v2
3. **Bug fixes** - Look-ahead bias corrections → v1.1 (patch)
4. **Non-breaking additions** - New optional features → v1 (same)

**Storage Layout:**
- **Parquet files** - Efficient columnar storage, compression, fast queries
- **JSON metadata** - Feature definitions, normalization params, version info
- **No heavy feature store** - Simple Parquet + JSON is sufficient for this scale

### Sources:
- [Feature Stores: The Powerhouse of ML Pipelines - Medium](https://medium.com/@husein2709/feature-stores-the-powerhouse-of-machine-learning-pipelines-part-1-666517a4b752)
- [Feature Store: Missing Data Layer in ML Pipelines - Hopsworks](https://www.hopsworks.ai/post/feature-store-the-missing-data-layer-in-ml-pipelines)
- [Building MLOps Pipeline for Time Series Prediction - Neptune.ai](https://neptune.ai/blog/mlops-pipeline-for-time-series-prediction-tutorial)
- [Exploring File Format Landscape: Parquet - Dremio](https://www.dremio.com/blog/exploring-the-evolving-file-format-landscape-in-ai-era-parquet-lance-nimble-and-vortex-and-what-it-means-for-apache-iceberg/)
- [Data Engineering: Feature Store Implementation - MLSys Book](https://mlsysbook.ai/book/contents/core/data_engineering/data_engineering.html)

### Best Practices:
1. **Save raw features AND normalized features** - enables debugging and re-normalization
2. **Store normalization parameters** - critical for inference consistency
3. **Version feature definitions** - enables reproducibility and rollback
4. **Use Parquet partitioning** - partition by ticker or date for faster queries
5. **Validate on load** - check schema, missing values, date ranges

---

## 6. Architecture Patterns

### Module Structure:

```python
src/features/
├── __init__.py
├── rolling_stats.py       # Returns, volatility, momentum
├── technical_indicators.py # RSI, ATR, ADX using pandas-ta
├── normalization.py        # Per-ticker z-score normalization
├── exogenous_features.py   # VIX, GLD features
└── feature_store.py        # Save/load features with metadata
```

### Execution Flow:

```
1. Load raw daily bars (from Phase 1)
   ├── SPY_daily.parquet
   ├── QQQ_daily.parquet
   └── IWM_daily.parquet

2. Compute rolling statistics per ticker
   ├── Returns (5d, 20d, 60d)
   ├── Volatility (20d, 60d)
   ├── Momentum (RSI, MACD)
   └── Volume indicators (OBV, volume ratio)

3. Compute exogenous features
   ├── VIX features (level, changes, volatility)
   ├── GLD features (returns, ratio vs SPY)
   └── Cross-asset signals

4. Normalize features (ticker-agnostic)
   ├── Compute rolling μ, σ per ticker
   ├── Apply z-score normalization
   └── Store normalization params

5. Merge and pool data
   ├── Concatenate SPY/QQQ/IWM features
   ├── Split temporal (train/val/test)
   └── Save pooled dataset

6. Save feature metadata
   ├── Feature definitions
   ├── Normalization parameters
   └── Version info
```

### Key Design Principles:

1. **Immutability** - Raw features never modified, create new columns for transformed features
2. **Reproducibility** - All random seeds, window sizes, thresholds stored in metadata
3. **Testability** - Unit tests for look-ahead bias, normalization correctness
4. **Modularity** - Each feature type in separate module, easy to add/remove

---

## 7. Common Pitfalls & How to Avoid Them

### Pitfall 1: Look-Ahead Bias in Normalization

**Wrong:**
```python
# Uses future data (global mean/std)
df['normalized'] = (df['return'] - df['return'].mean()) / df['return'].std()
```

**Correct:**
```python
# Uses only historical data
df['normalized'] = (
    (df['return'] - df['return'].rolling(252).mean()) /
    df['return'].rolling(252).std()
)
```

### Pitfall 2: Data Leakage in Train/Val/Test Split

**Wrong:**
```python
# Random shuffle destroys temporal structure
train, test = train_test_split(df, test_size=0.2)
```

**Correct:**
```python
# Temporal split preserves time order
train = df[df['date'] < '2023-01-01']
val = df[(df['date'] >= '2023-01-01') & (df['date'] < '2024-01-01')]
test = df[df['date'] >= '2024-01-01']
```

### Pitfall 3: Mismatched Feature Schemas

**Problem:** Training features don't match inference features because normalization params weren't stored.

**Solution:** Always save normalization_params.json and load during inference.

```python
# Training
norm_params = {
    'SPY': {'return_5d': {'mean': 0.001, 'std': 0.02}},
    'QQQ': {'return_5d': {'mean': 0.0012, 'std': 0.025}}
}
save_json('normalization_params.json', norm_params)

# Inference
norm_params = load_json('normalization_params.json')
df['return_5d_norm'] = (
    (df['return_5d'] - norm_params[symbol]['return_5d']['mean']) /
    norm_params[symbol]['return_5d']['std']
)
```

### Pitfall 4: Ignoring Warm-Up Periods

**Problem:** Rolling windows produce NaN values at the start of data, biasing training.

**Solution:** Drop rows with insufficient history or use `.dropna()` after feature computation.

```python
# After computing all rolling features
df = df.dropna(subset=['return_5d', 'volatility_20d', 'rsi_14'])
print(f"Dropped {original_len - len(df)} rows during warm-up")
```

### Pitfall 5: Stale Features (Future Data in Past)

**Problem:** Features computed using current data structure, but timestamps not validated.

**Solution:** Add assertions to validate temporal ordering.

```python
assert df['date'].is_monotonic_increasing, "Data must be sorted by date"
assert (df['date'].diff() >= pd.Timedelta(days=0)).all(), "No future dates allowed"
```

---

## 8. Implementation Checklist

### Plan 02-01: Rolling Statistics Module
- [ ] Implement `returns_rolling()` function (5d, 20d, 60d windows)
- [ ] Implement `volatility_rolling()` function (std of returns, 20d, 60d)
- [ ] Implement `momentum_rolling()` function (price momentum, rate of change)
- [ ] Implement `volume_indicators()` function (OBV, volume ratio)
- [ ] Add look-ahead bias tests (assert rolling windows use only past data)
- [ ] Handle edge cases (minimum periods, NaN propagation)

### Plan 02-02: Ticker-Agnostic Normalization
- [ ] Implement `compute_normalization_params()` per ticker (rolling μ, σ)
- [ ] Implement `apply_zscore_normalization()` with stored params
- [ ] Validate normalized features have similar distributions across tickers
- [ ] Save normalization_params.json for inference
- [ ] Add tests for inference consistency (train vs prod)

### Plan 02-03: Exogenous Feature Engineering
- [ ] Implement VIX features (level, changes, volatility, percentile regime)
- [ ] Implement GLD features (returns, GLD/SPY ratio, risk-off signals)
- [ ] Implement cross-asset features (VIX-GLD correlation, interaction terms)
- [ ] Align timestamps (merge on date to SPY/QQQ/IWM data)
- [ ] Validate no missing dates after merging

### Plan 02-04: Feature Storage & Versioning
- [ ] Design feature schema (feature names, types, descriptions)
- [ ] Implement `save_features()` with metadata (Parquet + JSON)
- [ ] Implement `load_features()` with validation
- [ ] Create feature versioning system (v1, v2 for breaking changes)
- [ ] Add feature catalog documentation (what each feature means)

---

## 9. Recommended Technology Stack

### Core Libraries:
- **pandas** - Data manipulation, rolling statistics
- **pandas-ta** - Technical indicators (130+ indicators)
- **numpy** - Numerical operations
- **pyarrow** - Parquet I/O (comes with pandas)

### Storage:
- **Parquet format** - Columnar storage, efficient compression
- **JSON** - Metadata, feature definitions, normalization params

### Development:
- **pytest** - Unit tests for look-ahead bias, normalization
- **pytest-cov** - Coverage reporting

### Optional:
- **TA-Lib** - If pandas-ta insufficient (unlikely)
- **Feast** - If feature store needed at scale (overkill for current scope)

---

## 10. Open Questions & Risks

### Question 1: Optimal Window Sizes
**Current assumption:** 5d, 20d, 60d windows for returns/volatility
**Risk:** These may not capture relevant regime patterns
**Mitigation:** Start with these, validate feature importance in Phase 5, tune if needed

### Question 2: Feature Count
**Current assumption:** ~30-50 features per ticker
**Risk:** Too many features → overfitting; too few → underfitting
**Mitigation:** Start with comprehensive set, use feature selection in Phase 5

### Question 3: VIX Data Availability
**Current assumption:** VIX daily bars available via IBKR
**Risk:** VIX may have different history length or gaps
**Mitigation:** Validate VIX data in Phase 1, handle missing dates

### Question 4: Cross-Asset Correlation Breakdowns
**Current assumption:** VIX-GLD-SPY relationships stable over time
**Risk:** Correlations break down during crises (e.g., March 2020)
**Mitigation:** Add "correlation regime" features, monitor in backtesting

### Question 5: Normalization Stability
**Current assumption:** Z-score normalization using 252-day window stable
**Risk:** Extreme volatility periods (e.g., 2008, 2020) may distort normalization
**Mitigation:** Use robust statistics (median, MAD) as fallback, monitor in prod

---

## Conclusion

Phase 2 is **ready to implement**. All required patterns are well-established:
- Pandas rolling operations prevent look-ahead bias
- Per-ticker normalization enables pooled training
- pandas-ta provides production-ready technical indicators
- Parquet + JSON is simple, effective storage
- VIX/GLD features follow established best practices

**Next Step:** `/gsd:plan-phase 2` - Create detailed execution plans for the 4 plans in Phase 2.

**Estimated Implementation Time:**
- Plan 02-01 (Rolling Statistics): ~2 hours
- Plan 02-02 (Normalization): ~1.5 hours
- Plan 02-03 (Exogenous Features): ~1.5 hours
- Plan 02-04 (Storage): ~1 hour
- **Total:** ~6 hours (1 day) with parallel testing

**Risk Level:** Low - commodity domain knowledge, well-understood patterns.

---

*Research completed: 2026-01-29*
*Ready for planning phase*
