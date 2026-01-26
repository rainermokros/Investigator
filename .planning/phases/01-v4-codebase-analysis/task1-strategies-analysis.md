# Task 1: V4 Strategies Catalog

## Strategy Hierarchy

```
AbstractStrategy (base class)
├── WheelStrategy - Cash-secured puts on quality stocks
├── BinaryPredictionStrategy - XGBoost binary classifier with probability zones
├── ClusterStrategy - HDBSCAN clustering-based regime detection
├── IronCondorStrategy - Neutral market strategy
├── CallSpreadStrategy - Bullish strategy (sells OTM calls)
└── PutSpreadStrategy - Bearish strategy (sells OTM puts)
```

## Strategy Factory & Router

**StrategyFactory** (`v4/strategies/strategy_factory.py`)
- Registration pattern for all strategy classes
- Built-in strategies: wheel, binary_prediction, cluster, iron_condor, call_spread, put_spread
- Aliases supported (e.g., 'binary', 'wheel')
- Global factory instance with lazy initialization
- Validation through StrategyParameters class

**StrategyRouter** (`v4/strategies/strategy_router.py`)
- Routes ML predictions to appropriate strategies based on probability bands:
  - 0.00 - 0.33 → Put Spread (bearish)
  - 0.33 - 0.66 → Iron Condor (neutral)
  - 0.66 - 1.00 → Call Spread (bullish)
- Batch routing for multiple symbols

## Strategy Builder

**StrategyBuilder** (`v4/strategies/strategy_builder.py`)
- Direct IB connection using ib_async
- Delta-based strike selection (15-20 delta targets)
- Builds Iron Condor, Call Spread, Put Spread
- Async methods for IB API calls
- Returns legs with Greeks (delta, gamma, theta, vega)

## Base Abstractions

**AbstractStrategy** (`v4/strategies/base_strategy.py`)
- Core method: `analyze(market_data, positions) -> List[Signal]`
- Position sizing: `calculate_position_size()`
- Signal validation: `validate_signal()`
- Signal filtering: `filter_signals()` (by confidence, max count)
- Strategy info: `get_info()`

**Signal Types:**
- `SignalType`: ENTRY, EXIT, ADJUST, HOLD
- `TradeAction`: SELL_PUT, BUY_PUT, SELL_CALL, BUY_CALL, IRON_CONDOR, NO_TRADE

**Signal Containers:**
- `Signal`: signal_type, symbol, confidence, reason, trade_signal (optional), metadata
- `TradeSignal`: symbol, action, strike, expiration, dte, premium, quantity, probability, confidence, zone, reason, metadata

## Individual Strategies

### 1. WheelStrategy
**Purpose:** Classic wheel strategy selling cash-secured puts

**Parameters:**
- target_delta: -0.30 (default)
- min_premium: $0.50
- max_dte: 45 days
- min_dte: 30 days

**Entry Conditions:**
- Quality score ≥ 70
- Adequate premium available
- Strike OTM with acceptable delta
- Sufficient DTE

**Exit Conditions:**
- 50% profit target
- DTE ≤ 5 (from config)
- Assignment (acquire shares)

**Strike Selection:**
- Filter puts by DTE range
- Filter by premium ≥ min_premium
- Filter by delta (-0.40 to -0.20)
- Select closest to target delta (-0.30)

### 2. BinaryPredictionStrategy
**Purpose:** XGBoost binary classifier with probability zones

**Parameters:**
- model_path: Path to trained model (.pkl)
- min_confidence: 0.70
- use_optimized_zones: True

**Probability Zones (Optimized):**
- P(UP) ≥ 0.70: SELL_PUT (strong bullish)
- P(UP) ≤ 0.30: SELL_CALL (strong bearish)
- 0.40 ≤ P(UP) ≤ 0.60: IRON_CONDOR (sideways, 72% win rate!)
- 0.60-0.70 or 0.30-0.40: NO_TRADE (low confidence)

**Key Insight:** SIDEWAYS zone (0.4-0.6) has highest win rate at 72%

**Model Loading:**
- Uses joblib to load model
- Requires feature_names and label_names
- Predict returns class and probabilities

### 3. ClusterStrategy
**Purpose:** HDBSCAN clustering-based regime detection

**Parameters:**
- rules_path: Path to cluster rules JSON
- cluster_model_path: Path to HDBSCAN model (optional)
- min_cluster_size: 30 samples
- min_relative_prob: 1.15x threshold

**Cluster Rules Format:**
```json
{
  "cluster_id": {
    "action": "SELL_PUT" | "SELL_CALL" | "IRON_CONDOR",
    "confidence": "HIGH" | "MODERATE" | "LOW",
    "probabilities": {"up": 0.55, "sideways": 0.30, "down": 0.15},
    "relative_probabilities": {"up": 1.25, "sideways": 0.95, "down": 0.65},
    "n_samples": 120,
    "reason": "UP probability: 55% (1.25x global)"
  }
}
```

**Entry Conditions:**
- Current market state assigned to known cluster
- Cluster has sufficient samples (≥ 30)
- Relative probability meets threshold (≥ 1.15x)
- Action is not HOLD/NO_TRADE

### 4. IronCondorStrategy
**Purpose:** Iron Condor strategy for neutral market conditions

**Parameters:**
- target_dte: 45 days
- min_premium: $0.50
- delta_short: 0.15 (short strikes)
- wing_width: $5.0
- tp_percent: 0.80 (80% profit)
- sl_multiplier: 2.0 (2x premium)

**Entry Conditions:**
- ML probability 0.33-0.66 (neutral zone)
- IV rank ≥ threshold
- Sufficient DTE (30-45 days)
- Adequate premium available ($0.50+)

**Exit Conditions:**
- 80% profit target (premium down to $0.10-$0.20)
- DTE ≤ 5 days
- |delta| > 0.30 (assignment risk)

**Structure:**
- Short PUT (OTM below current price, Δ = -0.15)
- Long PUT (wing: short_strike - wing_width)
- Short CALL (OTM above current price, Δ = +0.15)
- Long CALL (wing: short_strike + wing_width)

**Strike Selection:**
- Two methods:
  1. Direct IB connection via StrategyBuilder (preferred)
  2. Fallback: option_chain method with delta lookup

### 5. CallSpreadStrategy
**Purpose:** Bearish call spread for bullish ML predictions

**Parameters:**
- target_dte: 45 days
- min_premium: $0.50
- delta_short: 0.25 (more OTM than IC)
- wing_width: $5.0
- tp_percent: 0.80
- sl_multiplier: 2.0

**Entry Conditions:**
- ML probability ≥ 0.66 (bullish zone)
- IV rank ≥ threshold
- Sufficient DTE and premium

**Structure:**
- Short CALL (OTM above current price, Δ = +0.20 to +0.30)
- Long CALL (wing: short_strike + wing_width)

### 6. PutSpreadStrategy
**Purpose:** Bullish put spread for bearish ML predictions

**Parameters:**
- target_dte: 45 days
- min_premium: $0.50
- delta_short: 0.25 (more OTM than IC)
- wing_width: $5.0
- tp_percent: 0.80
- sl_multiplier: 2.0

**Entry Conditions:**
- ML probability ≤ 0.33 (bearish zone)
- IV rank ≥ threshold
- Sufficient DTE and premium

**Structure:**
- Short PUT (OTM below current price, Δ = -0.20 to -0.30)
- Long PUT (wing: short_strike - wing_width)

## Cross-Strategy Patterns

**Shared Utilities:**
- All strategies inherit from AbstractStrategy
- Signal-based pattern: strategies return signals, don't execute
- Configuration injection via config object
- Logging via get_logger(__name__)

**Common Strike Selection Methods:**
- `_find_strike_by_delta()` - Find closest delta to target
- `_get_dte()` - Get days to expiration
- `_get_premium()` - Get premium from option chain
- `_get_greek()` - Get Greek values (delta, gamma, theta, vega)

**Error Handling:**
- Strategies fail loudly if IB data unavailable
- ValueError raised with descriptive messages
- Logging at all stages (debug, info, warning, error)

**Integration Points:**
- StrategyFactory for instantiation
- StrategyRouter for probability-based routing
- StrategyBuilder for IB data fetching
- Config for parameters (max_positions, capital_per_trade, min_probability_threshold)
