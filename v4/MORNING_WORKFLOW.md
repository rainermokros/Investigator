# V4 Tomorrow Morning Workflow

**Complete step-by-step guide for Monday morning trading.**

---

## Timeline Overview

| Time | Step | Command | Duration |
|------|------|---------|----------|
| 8:30 AM | Refresh Data | `refresh_market_data.py` | ~2 min |
| 8:35 AM | Run Models | `run_model_predictions.py` | ~1 min |
| 9:30 AM | Start IB Gateway | Manual | - |
| 9:35 AM | Test Connection | `test_ib_integration.py` | ~30 sec |
| 9:45 AM | Check Signals | `run_trading_bot.py --dry-run` | ~1 min |
| 9:50 AM | Execute Trades | `run_trading_bot.py` | ~2 min |

**Total Time:** ~7 minutes of actual work

---

## STEP 1: Data Refresh (8:30 AM ET)

### Purpose
Update historical market data and run model predictions for SPY, QQQ, IWM.

### Commands

```bash
# Navigate to project
cd /home/bigballs/project/bot

# Refresh market data (fetch latest OHLCV)
python3 v4/scripts/refresh_market_data.py

# Run binary prediction models
python3 v4/scripts/run_model_predictions.py
```

### What Happens

**refresh_market_data.py:**
- Fetches latest OHLCV data from yfinance
- Calculates technical features (MA, RSI, BB, etc.)
- Saves to `v4/data/{SYMBOL}_features_latest.parquet`

**run_model_predictions.py:**
- Loads trained models for SPY, QQQ, IWM
- Makes predictions on latest features
- Determines trading zone and action
- Saves predictions to `v4/data/predictions_YYYYMMDD_HHMMSS.json`

### Expected Output

```
======================================================================
V4 MARKET DATA REFRESH
======================================================================
Symbols: SPY, QQQ, IWM
Mode: QUICK (1 year)

REFRESHING SPY
  ✓ Retrieved 252 rows
  ✓ Calculated 50 features
  ✓ Saved: v4/data/SPY_features_latest.parquet

REFRESHING QQQ
  ✓ Retrieved 252 rows
  ...

REFRESHING IWM
  ...

✓ All symbols refreshed successfully

======================================================================
V4 MODEL PREDICTIONS
======================================================================

MODEL PREDICTION - SPY
  ✓ Model loaded
  P(UP) = 72.3%
  Zone: STRONG_UP
  Action: SELL_PUT
  Confidence: HIGH
  Trade: YES

MODEL PREDICTION - QQQ
  P(UP) = 65.2%
  Zone: WEAK_UP
  Action: WAIT
  Confidence: LOW
  Trade: NO

...

PREDICTION SUMMARY
Trading Signals: 1
✓ SPY: SELL_PUT (HIGH)
```

---

## STEP 2: Pre-Market Check (9:30 AM ET)

### Purpose
Verify IB Gateway is running and connection is working.

### Commands

```bash
# Start IB Gateway (manually)
# - Open IB Gateway
# - Login to paper trading account
# - Verify API is enabled on port 4002

# Test connection
python3 v4/scripts/test_ib_integration.py
```

### Expected Output

```
======================================================================
V4 IB INTEGRATION TEST SUITE
======================================================================

TEST 1: Configuration Loading
✓ Configuration loaded successfully

TEST 2: IB Connection
✓ Connected to IB successfully

...

TEST SUMMARY
Total Tests: 7
Passed: 7 ✓
Success Rate: 100.0%

✓ ALL TESTS PASSED
```

---

## STEP 3: Check Signals (9:45 AM ET)

### Purpose
Review what trades WOULD be executed without actually trading.

### Commands

```bash
# Dry run for all three ETFs
python3 v4/run_trading_bot.py --symbol all --dry-run --verbose
```

### What Happens

- Connects to IB Gateway
- Fetches current prices for SPY, QQQ, IWM
- Generates trading signals
- **Does NOT execute trades** (dry run mode)

### Expected Output

```
======================================================================
V4 TRADING BOT STARTING
======================================================================
Strategy: wheel_strategy
Symbols: SPY, QQQ, IWM
Mode: DRY RUN

======================================================================
MARKET ANALYSIS - SPY
======================================================================
SPY Price: $478.50

Generated 1 signals:
  Signal 1:
    Type: entry
    Symbol: SPY
    Confidence: 0.85
    Reason: Wheel entry: All conditions met
    Action: SELL_PUT
    Strike: $470
    Expiration: 20250228 (45 DTE)
    Premium: $1.75
    Quantity: 1

======================================================================
MARKET ANALYSIS - QQQ
======================================================================
QQQ Price: $450.25
No trading signals for QQQ

...

======================================================================
SIGNAL SUMMARY
======================================================================
Total signals generated: 1

======================================================================
DRY RUN MODE - NO TRADES EXECUTED
======================================================================
```

---

## STEP 4: Execute Trades (9:50 AM ET)

### Purpose
Execute trades if signals look good.

### Commands

```bash
# Live trading for all three ETFs
python3 v4/run_trading_bot.py --symbol all --verbose
```

### ⚠️ IMPORTANT

- Only run during market hours (9:30 AM - 4:00 PM ET)
- Review signals from dry run first
- Make sure you're okay with the trades
- This will execute REAL paper trades

---

## Quick One-Liner Summary

```bash
# 8:30 AM - Data refresh
cd /home/bigballs/project/bot && \
python3 v4/scripts/refresh_market_data.py && \
python3 v4/scripts/run_model_predictions.py

# 9:35 AM - Test connection
python3 v4/scripts/test_ib_integration.py

# 9:45 AM - Check signals (dry run)
python3 v4/run_trading_bot.py --symbol all --dry-run --verbose

# 9:50 AM - Execute trades (if signals good)
python3 v4/run_trading_bot.py --symbol all --verbose
```

---

## Files Used

| Script | Purpose | Output |
|--------|---------|--------|
| `refresh_market_data.py` | Fetch OHLCV data | `v4/data/*_features_latest.parquet` |
| `run_model_predictions.py` | Run binary models | `v4/data/predictions_*.json` |
| `test_ib_integration.py` | Test IB connection | Console output |
| `run_trading_bot.py` | Execute trades | IB paper trading account |

---

## Data Files Created

After running the scripts:

```
v4/data/
├── SPY_features_latest.parquet
├── QQQ_features_latest.parquet
├── IWM_features_latest.parquet
└── predictions_20260113_083500.json
```

---

## Troubleshooting

### Data Refresh Fails

**Problem:** yfinance timeout or no data

**Solution:**
```bash
# Try again or use --full flag for more data
python3 v4/scripts/refresh_market_data.py --full
```

### Model Not Found

**Problem:** `Model not found: v4/models/spy_binary_model.pkl`

**Solution:**
- Models need to be trained first
- Use V3 models as temporary workaround:
  ```bash
  cp models/binary_model_spy_final.pkl v4/models/spy_binary_model.pkl
  cp models/binary_model_qqq_final.pkl v4/models/qqq_binary_model.pkl
  cp models/binary_model_iwm_final.pkl v4/models/iwm_binary_model.pkl
  ```

### IB Connection Fails

**Problem:** "Failed to connect to IB"

**Solution:**
- Check IB Gateway is running
- Verify port 4002
- Check API is enabled in IB Gateway settings

---

## Next Steps

After trades execute:

1. **Monitor positions** throughout the day
2. **Check logs** for any errors:
   ```bash
   tail -f v4/logs/trading_bot_$(date +%Y%m%d).log
   ```
3. **Review trades** in IB Gateway
4. **Plan exits** based on strategy rules

---

**That's it! You're ready for tomorrow morning.** 🚀
