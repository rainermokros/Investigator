# V4 ML Entry Data Collection System

## Overview
Collects **50+ features** for each of **24 individual option legs** every 10 minutes during market hours to build an ML model for optimal entry timing.

## Data Architecture

### 9 Strategy Combinations
```
SPY  × Iron Condor         = 4 legs
SPY  × Credit Call Spread  = 2 legs
SPY  × Credit Put Spread   = 2 legs

QQQ  × Iron Condor         = 4 legs
QQQ  × Credit Call Spread  = 2 legs
QQQ  × Credit Put Spread   = 2 legs

IWM  × Iron Condor         = 4 legs
IWM  × Credit Call Spread  = 2 legs
IWM  × Credit Put Spread   = 2 legs

Total: 24 individual option legs tracked
```

### Data Volume
- **Snapshots per day**: 39 (every 10 min, 9:30 AM - 4:00 PM)
- **Records per snapshot**: 24 legs
- **Records per day**: 936
- **Records per month**: ~18,720
- **Records in 3 months**: ~56,160

## 50+ Features Per Leg

### 1. Identification Features (6)
- `timestamp` - When snapshot was taken
- `symbol` - SPY/QQQ/IWM
- `strategy_type` - IRON_CONDOR, CREDIT_CALL_SPREAD, CREDIT_PUT_SPREAD
- `leg_number` - 1, 2, 3, or 4
- `leg_action` - BUY or SELL
- `conId` - IB contract ID

### 2. Option Features (5)
- `strike` - Strike price
- `expiration` - Expiration date (YYYYMMDD)
- `dte` - Days to expiration
- `right` - CALL or PUT
- `otm_percentage` - How far OTM (%)

### 3. Individual Greeks (5) ⭐ KEY FOR ML
- `delta` - Price sensitivity to underlying
- `gamma` - Delta sensitivity
- `theta` - Time decay (daily)
- `vega` - Volatility sensitivity
- `implied_volatility` - Option IV

### 4. Price Data (5)
- `bid` - Current bid
- `ask` - Current ask
- `last_price` - Last trade price
- `bid_ask_spread` - Bid-ask spread
- `mid_price` - Midpoint

### 5. Volume & Open Interest (2)
- `volume` - Trading volume
- `open_interest` - Open interest

### 6. Underlying Features (9)
- `underlying_price` - Current price
- `underlying_change_5m` - 5-minute change
- `underlying_change_15m` - 15-minute change
- `underlying_change_1h` - 1-hour change
- `underlying_change_4h` - 4-hour change
- `underlying_change_1d` - 1-day change
- `underlying_volume` - Volume
- `underlying_avg_volume` - Average volume
- `volume_ratio` - Current/average ratio

### 7. VIX & Volatility (6)
- `vix` - VIX value
- `vix_change_5m` - 5-minute change
- `vix_change_1h` - 1-hour change
- `vix_change_1d` - 1-day change
- `vix_ma20` - 20-day MA
- `vix_rank` - VIX percentile rank

### 8. Technical Indicators (7)
- `rsi_14` - 14-period RSI
- `rsi_30` - 30-period RSI
- `macd` - MACD value
- `macd_signal` - MACD signal line
- `macd_histogram` - MACD histogram
- `atr_14` - 14-period ATR
- `atr_ratio` - ATR/price ratio

### 9. Moving Averages (8)
- `ma_5` - 5-day MA
- `ma_10` - 10-day MA
- `ma_20` - 20-day MA
- `ma_50` - 50-day MA
- `ma_200` - 200-day MA
- `price_vs_ma5` - Price vs MA5 (%)
- `price_vs_ma20` - Price vs MA20 (%)
- `price_vs_ma50` - Price vs MA50 (%)

### 10. Time Features (6)
- `hour` - Hour of day (9-16)
- `day_of_week` - 0=Monday, 6=Sunday
- `day_of_month` - 1-31
- `month` - 1-12
- `minutes_from_open` - Minutes from 9:30 AM
- `is_earnings_season` - Binary flag

### 11. Market Regime (6)
- `market_trend_1h` - UP/DOWN/SIDEWAYS (1h)
- `market_trend_4h` - UP/DOWN/SIDEWAYS (4h)
- `market_trend_1d` - UP/DOWN/SIDEWAYS (1d)
- `volatility_regime` - LOW/NORMAL/HIGH/EXTREME
- `momentum_1h` - 1h momentum
- `momentum_4h` - 4h momentum

### 12. Spread Context (4)
- `spread_width` - Width of spread
- `distance_from_underlying` - Strike distance from current price
- `itm_percentage` - In-the-money %
- `otm_percentage` - Out-of-the-money %

### 13. Probability Features (4)
- `delta_abs` - Absolute delta
- `probability_itm` - Prob of being ITM
- `probability_otm` - Prob of being OTM
- `probability_touch` - Prob of touching strike

### 14. Correlation Features (2)
- `beta` - Beta to market
- `correlation_to_market` - Correlation

### 15. Metadata (3)
- `market_cap` - Large/Mid/Small
- `sector` - Sector
- `industry` - Industry

### 16. Target Labels (4) - TO BE FILLED LATER
- `future_pnl_1d` - P&L after 1 day
- `future_pnl_1w` - P&L after 1 week
- `future_pnl_expiry` - P&L at expiration
- `optimal_entry` - 1 if optimal entry, 0 otherwise

## Database Schema

### Table: `option_leg_features`
One record per option leg per snapshot.

### Table: `market_snapshots`
One record per snapshot with aggregate market data.

### Table: `price_history`
Historical prices for technical indicators.

## Usage

### Collect One Snapshot
```bash
python3 v4/scripts/collect_entry_data.py --once
```

### Continuous Collection (Every 10 min)
```bash
python3 v4/scripts/collect_entry_data.py --continuous --interval 10
```

### With Verbose Output
```bash
python3 v4/scripts/collect_entry_data.py --continuous --interval 10 --verbose
```

## Timeline

### Phase 1: Data Collection (Weeks 1-12)
- Run continuous data collection
- Collect ~56,000 records with 50+ features each
- Store in SQLite database

### Phase 2: Labeling (Week 13)
- For each entry, track actual outcomes:
  - P&L after 1 day
  - P&L after 1 week
  - P&L at expiration
  - Was this an optimal entry? (compare to best/worst 10% of entries)

### Phase 3: ML Training (Week 14)
- Train model to predict optimal entry timing
- Features: 50+ market/Greek/time features
- Target: `optimal_entry` (binary classification)
- Alternative: Regression to predict expected P&L

### Phase 4: Deployment (Week 15+)
- Use model to score potential entries in real-time
- Only enter when model predicts high probability of success
- Continuously collect more data to retrain model

## ML Model Features (Priority Order)

### Critical Features (Must Have)
1. **Individual Greeks**: delta, gamma, theta, vega, IV
2. **Time Features**: hour, day_of_week, minutes_from_open
3. **Volatility**: VIX, vix_change_1h, implied_volatility
4. **Underlying**: underlying_price, underlying_change_1h
5. **OTM**: otm_percentage, distance_from_underlying

### Important Features
6. **Market Trend**: market_trend_1h, market_trend_4h
7. **Price Data**: bid, ask, mid_price, volume
8. **Moving Averages**: price_vs_ma20, price_vs_ma50
9. **Spread Context**: spread_width

### Nice to Have
10. **Technical**: RSI, MACD, ATR
11. **Correlation**: beta, correlation_to_market
12. **Probability**: probability_itm, probability_touch

## Next Steps

1. **✅ Database Schema** - Complete
2. **✅ Collection Script** - Complete
3. **⏳ Test Collection** - In progress
4. **⏳ Add Real Option Chains** - Need to integrate from execute_prediction_trades.py
5. **⏳ Add Technical Indicators** - Calculate RSI, MACD, ATR
6. **⏳ Add Labeling Script** - Track outcomes for each entry
7. **⏳ Build ML Model** - Train XGBoost/LightGBM model

## Why This Will Work

ML models love features, and we're giving them **50+ features per leg**:
- Individual Greeks capture option pricing dynamics
- Time features capture intraday patterns
- Market regime features capture overall market state
- Technical indicators capture momentum/trend
- Volatility features capture risk environment

With **56,000 labeled examples** over 3 months, the model can learn:
- Which market conditions favor which strategies
- What time of day is best for entries
- What IV levels are optimal
- What delta thresholds work best

This will give you a **data-driven edge** in selecting optimal entry times!
