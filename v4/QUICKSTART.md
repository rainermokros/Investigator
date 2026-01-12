# V4 Trading Bot - Quick Start Guide

**Last Updated:** 2026-01-11
**Status:** ✅ Ready for Paper Trading

---

## Overview

V4 is a complete architectural rewrite with clean separation of concerns. It's **NOT** the same scripts as V3 - all components have been refactored.

### Key Differences from V3

| V3 | V4 |
|-----|-----|
| Direct IB API calls scattered everywhere | Centralized execution layer |
| Hardcoded values | Configuration-driven |
| Strategies execute trades directly | Strategies return signals only |
| Duplicated DB code in 15 files | Repository pattern |
| No type hints | 100% type hints |
| Monolithic files | Modular, testable components |

---

## Prerequisites Checklist

Before running V4 tomorrow morning:

- [ ] **IB Gateway Running**: Paper trading account on port 4002
- [ ] **Market Open**: NYSE must be open (9:30 AM - 4:00 PM ET)
- [ ] **Python Environment**: Python 3.9+ with dependencies installed
- [ ] **Configuration**: Review `v4/.env` and `v4/config.yaml`

---

## Quick Start (5 Minutes)

### Step 1: Verify IB Gateway Connection

```bash
# From project root
cd /home/bigballs/project/bot

# Run integration tests
python3 v4/scripts/test_ib_integration.py
```

**Expected Output:**
```
✓ ALL TESTS PASSED
V4 system is ready for paper trading!
```

**If this fails:**
1. Check IB Gateway is running on port 4002
2. Verify API connections are enabled in IB Gateway
3. Check firewall settings

---

### Step 2: Review Configuration

```bash
# Check current configuration
cat v4/.env

# Edit if needed
nano v4/.env
```

**Key Settings:**
```bash
IB_PORT=4002              # Paper trading port
MAX_POSITIONS=3           # Maximum concurrent positions
CAPITAL_PER_TRADE=1000    # Capital per trade
DTE_TARGET=45             # Days to expiration target
MIN_PROBABILITY=0.7       # Minimum probability threshold
```

---

### Step 3: Dry Run Test (No Trades)

```bash
# Test with wheel strategy - dry run mode
python3 v4/run_trading_bot.py --strategy wheel --dry-run --verbose
```

**What This Does:**
1. ✅ Connects to IB Gateway
2. ✅ Fetches current market data
3. ✅ Generates trading signals
4. ✅ Shows what WOULD be traded
5. ❌ Does NOT execute any trades

**Expected Output:**
```
======================================================================
V4 TRADING BOT STARTING
======================================================================
Strategy: wheel_strategy
Mode: DRY RUN
...
DRY RUN MODE - NO TRADES EXECUTED
```

---

### Step 4: Live Trading (Paper Account)

**⚠️ ONLY run during market hours (9:30 AM - 4:00 PM ET)**

```bash
# Execute trades with wheel strategy
python3 v4/run_trading_bot.py --strategy wheel --verbose
```

**What This Does:**
1. ✅ Connects to IB Gateway
2. ✅ Fetches real-time market data
3. ✅ Generates trading signals
4. ✅ Validates against risk limits
5. ✅ **EXECUTES REAL PAPER TRADES**

---

## Strategy Options

### 1. Wheel Strategy (Default)

**Best for:** Cash-secured puts on QQQ

```bash
python3 v4/run_trading_bot.py --strategy wheel
```

**Entry Conditions:**
- Quality score ≥ 70
- Premium ≥ $0.50
- Target delta: -0.30
- DTE: 30-45 days

**When to use:** Monday mornings or when you have no positions

---

### 2. Binary Prediction Strategy

**Best for:** XGBoost model-based predictions

```bash
python3 v4/run_trading_bot.py --strategy binary
```

**Probability Zones:**
- ≥ 70%: SELL PUT
- ≤ 30%: SELL CALL
- 40-60%: IRON CONDOR

**When to use:** When model shows high confidence

---

### 3. Cluster Strategy

**Best for:** Regime-based trading

```bash
python3 v4/run_trading_bot.py --strategy cluster
```

**Entry Conditions:**
- Historical cluster probability ≥ 60%
- Minimum cluster size: 5 samples

**When to use:** When market regime is clear

---

## Command-Line Options

```bash
python3 v4/run_trading_bot.py [OPTIONS]

Options:
  --strategy {wheel,binary,cluster}
                        Trading strategy to use (default: wheel)
  --dry-run            Dry run mode - no actual trades
  --verbose            Verbose output (debug logging)
  -h, --help           Show help message
```

---

## Typical Trading Workflow

### Monday Morning (9:45 AM ET)

```bash
# 1. Verify system
python3 v4/scripts/test_ib_integration.py

# 2. Check market conditions
python3 v4/run_trading_bot.py --strategy wheel --dry-run --verbose

# 3. Execute trades if signals look good
python3 v4/run_trading_bot.py --strategy wheel --verbose
```

### Tuesday - Thursday

```bash
# Monitor positions (no new trades)
python3 v4/scripts/test_ib_integration.py
```

### Friday Afternoon (3:00 PM ET)

```bash
# Check positions before weekend
python3 v4/run_trading_bot.py --strategy wheel --dry-run
```

---

## Monitoring Your Trades

### View Current Positions

```python
# In Python console
from v4.execution.ib_connection import IBConnection
from v4.config.loader import load_config

config = load_config()
ib_conn = IBConnection(config)
await ib_conn.connect()

positions = ib_conn.ib.positions()
for pos in positions:
    print(f"{pos.contract.symbol}: {pos.position}")
```

### View Trade Logs

```bash
# View today's log
tail -f v4/logs/trading_bot_$(date +%Y%m%d).log

# View all logs
ls -lh v4/logs/
```

---

## Troubleshooting

### "Failed to connect to IB"

**Solution:**
```bash
# Check IB Gateway is running
ps aux | grep ibgateway

# Check port
netstat -an | grep 4002

# Restart IB Gateway if needed
```

---

### "No market data available"

**Solution:**
- Verify market is open (9:30 AM - 4:00 PM ET)
- Check market data farm connections in IB Gateway
- Wait 1-2 minutes after connection before running

---

### "Strategy generated no signals"

**Solution:**
- This is normal! Market conditions may not meet entry criteria
- Try `--verbose` flag to see why
- Check quality score, premium, DTE requirements

---

### "Module not found" errors

**Solution:**
```bash
# Reinstall V4 in development mode
cd /home/bigballs/project/bot/v4
pip install -e .

# Or add to PYTHONPATH
export PYTHONPATH=/home/bigballs/project/bot:$PYTHONPATH
```

---

## Safety Features (Built-in)

V4 includes multiple safety checks:

1. ✅ **Risk Validation**: Pre-trade checks on all parameters
2. ✅ **Position Limits**: Max 3 positions by default
3. ✅ **Capital Limits**: Max $1,000 per trade
4. ✅ **Probability Threshold**: Minimum 70% confidence
5. ✅ **Greeks Limits**: Delta, Theta, Vega limits
6. ✅ **Dry Run Mode**: Test without trading

---

## V3 vs V4 Scripts Comparison

### V3 Scripts (Deprecated)

```bash
# Old V3 workflow
python3 v2/paper_trader.py --action execute
python3 v2/daily_monitor.py
```

### V4 Scripts (Current)

```bash
# New V4 workflow (use these)
python3 v4/run_trading_bot.py --strategy wheel
python3 v4/scripts/test_ib_integration.py
```

---

## What Changed?

### V3 → V4 Migration

| Component | V3 | V4 |
|-----------|-----|-----|
| Entry Point | `v2/paper_trader.py` | `v4/run_trading_bot.py` |
| Configuration | Hardcoded values | `config.yaml` + `.env` |
| Strategies | Direct execution | Signal generation only |
| IB Connection | Scattered throughout | `IBConnection` class |
| Order Management | Mixed in strategies | `OrderManager` class |
| Risk Checks | Basic | 5-dimensional validation |
| Data Access | Raw SQL | Repository pattern |

---

## Next Steps

### Before First Live Trade

1. ✅ Run integration tests: `python3 v4/scripts/test_ib_integration.py`
2. ✅ Dry run test: `python3 v4/run_trading_bot.py --dry-run --verbose`
3. ✅ Review configuration: `cat v4/.env`
4. ✅ Check IB Gateway connection status

### Tomorrow Morning (Market Open)

1. **9:30 AM ET**: Start IB Gateway
2. **9:40 AM ET**: Run integration tests
3. **9:45 AM ET**: Dry run to check signals
4. **9:50 AM ET**: Execute trades if signals good

---

## Files You'll Use

```
v4/
├── run_trading_bot.py          # ← MAIN SCRIPT (run this)
├── scripts/
│   └── test_ib_integration.py  # ← TEST SCRIPT (verify system)
├── .env                         # ← CONFIGURATION (edit settings)
├── config.yaml                  # ← CONFIGURATION (advanced settings)
└── logs/                        # ← LOGS (monitor here)
```

---

## Support

### If Something Goes Wrong

1. **Check logs**: `v4/logs/trading_bot_YYYYMMDD.log`
2. **Run tests**: `python3 v4/scripts/test_ib_integration.py`
3. **Dry run**: `python3 v4/run_trading_bot.py --dry-run --verbose`
4. **Review docs**: `v4/README.md`, `v4/ARCHITECTURE.md`

### Quick Reference

- **Main Script**: `v4/run_trading_bot.py`
- **Test Script**: `v4/scripts/test_ib_integration.py`
- **Config**: `v4/.env`
- **Logs**: `v4/logs/`
- **Docs**: `v4/README.md`, `v4/TEST_RESULTS.md`

---

## Summary

**To run V4 tomorrow morning:**

```bash
# 1. Navigate to project
cd /home/bigballs/project/bot

# 2. Test connection
python3 v4/scripts/test_ib_integration.py

# 3. Dry run (check signals)
python3 v4/run_trading_bot.py --strategy wheel --dry-run --verbose

# 4. Live trade (when ready)
python3 v4/run_trading_bot.py --strategy wheel --verbose
```

**That's it!** V4 handles the rest with:
- ✅ Automatic connection management
- ✅ Market data fetching
- ✅ Signal generation
- ✅ Risk validation
- ✅ Trade execution
- ✅ Comprehensive logging

---

**Ready to trade! 🚀**
