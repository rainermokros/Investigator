# Tomorrow Morning - Paper Trading Quick Start

**Date**: Tomorrow morning (before market open)
**Location**: `/home/bigballs/project/bot`

## Step 1: Update Market Data (8:30 AM ET)

```bash
cd /home/bigballs/project/bot

# Full refresh (update DB + regenerate features) - DO THIS FIRST
python3 v4/scripts/refresh_market_data.py --update-db

# Expected: "✓ All symbols refreshed successfully"
# Time: ~5-10 minutes
```

---

## Step 2: Generate Paper Trading Signals (9:00 AM ET)

```bash
# Generate aggressive signals for paper trading practice
python3 v4/scripts/run_paper_trading_signals.py

# Expected: 3 trade signals (SPY, QQQ, IWM)
# Time: ~30 seconds
```

**Output Example**:
```
======================================================================
PAPER TRADING SIGNAL - SPY
======================================================================
Action:        ENTER
Strategy:       Iron Condor
Probability:    68.4%
Confidence:     HIGH

Risk Management:
  Stop Loss:     5.0%
  Take Profit:   8.0%
  Trailing Stop: Yes
  Max Hold:      24 days
```

---

## Step 3: Review & Execute Trades

Signals saved to: `v4/data/predictions/paper_trading_signals_YYYYMMDD_HHMMSS.json`

**Key Fields**:
- `action`: ENTER, CONSIDER, PRACTICE
- `strategy`: PUT Spread, CALL Spread, Iron Condor
- `probability`: 0-100%
- `confidence`: HIGH, MODERATE, LOW
- `risk_management.stop_loss_percent`: Exit if position drops this much
- `risk_management.take_profit_percent`: Exit if position gains this much
- `risk_management.trailing_stop`: Adjust stop as position moves in your favor

---

## Step 4: Monitor Positions Daily

**Every morning** (before market open):

```bash
# Re-run predictions to check if signals changed
python3 v4/scripts/run_paper_trading_signals.py

# Exit Triggers:
# - Probability drops below entry threshold → Consider closing
# - Probability drops >20% from entry → EXIT
# - Hit stop loss (e.g., -5%) → EXIT
# - Hit take profit (e.g., +8%) → EXIT
# - 24 days max hold → EXIT
```

---

## Expected Trade Frequency

With 35-40% thresholds:
- **6-9 trades per day** across 3 symbols
- **Purpose**: Test execution infrastructure
- **Acceptable**: Lower win rate for learning

---

## If Something Goes Wrong

### "Model not found" error:
```bash
# Models should already be in v4/models/
# If missing, retrain:
python3 v4/scripts/train_hierarchical_models.py
```

### "Insufficient data" error:
```bash
# Refresh database first
python3 v4/scripts/refresh_market_data.py --update-db
```

### "Feature file not found" error:
```bash
# Rebuild features
python3 v4/scripts/build_hierarchical_features.py
```

---

## Quick Commands Summary

```bash
# Complete morning workflow (one-liner)
cd /home/bigballs/project/bot && \
python3 v4/scripts/refresh_market_data.py --update-db && \
python3 v4/scripts/run_paper_trading_signals.py

# View latest signals
cat v4/data/predictions/paper_trading_signals_*.json | grep -A 15 "SPY"

# Check model performance
python3 v4/scripts/evaluate_models.py --symbols SPY QQQ IWM
```

---

## System Status

✅ **Models Trained**:
- SPY: Regime 93.0%, Strategy 76.7% (F1=0.752)
- QQQ: Regime 93.7%, Strategy 77.4% (F1=0.739)
- IWM: Regime 92.2%, Strategy 75.6% (F1=0.729)

✅ **Features Ready**: 5,383 samples per symbol, 888 features

✅ **Scripts Ready**: All prediction and evaluation scripts

✅ **Documentation**: See `v4/QUICKSTART.md` for full guide

---

## What You're Testing

**Paper Trading Goals**:
1. ✅ Stop loss execution (exit when -5%)
2. ✅ Take profit orders (exit when +8%)
3. ✅ Trailing stop logic (adjust stops as position moves)
4. ✅ Position management (hold up to 24 days)
5. ✅ Exit triggers (probability degradation)

**Since it's paper money**, you can afford:
- Lower quality trades (30-40% threshold)
- Testing edge cases (Bear Volatile regime)
- Learning from mistakes (no real loss)

---

**That's it! You're ready for tomorrow morning.** 🚀

---

## Reference

- **Full guide**: `v4/HIERARCHICAL_DAILY_GUIDE.md`
- **Model performance**: `v4/MODEL_STATUS_REPORT.md`
- **Architecture**: `v4/ARCHITECTURE.md`
- **Quick start**: `v4/QUICKSTART.md`
