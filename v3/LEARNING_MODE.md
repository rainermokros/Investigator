# V3 Learning Mode - Aggressive Paper Trading

**Purpose:** Generate "bad experience" to test edge cases and prepare for live trading reality

**Status:** Currently ACTIVE 🔴

---

## The Philosophy

**Your insight:** "If we only trade on perfect signals during paper trading, we're not testing the full reality of live trading."

This mode implements that philosophy by:
- Trading on WEAK signals (not just STRONG)
- Allowing more trades per day (3 vs 1)
- Ignoring some risk limits temporarily
- Testing error recovery systems
- **Goal: Break things now so they don't break in live trading**

---

## Current Settings

### Learning Mode (Current)

```yaml
mode: learning

# Aggressive thresholds
min_probability_threshold: 0.35  # Trade on weak signals
max_daily_trades: 3              # More opportunities
trade_weak_zones: true           # Trade WEAK_UP/WEAK_DOWN
force_correlation_tests: true    # Ignore correlation warnings
allow_overloaded_positions: true # Can exceed max positions
extended_dte_range: true         # Allow 35-60 day DTE
```

### Validation Mode (Strict - switch after learning)

```yaml
mode: validation

# Conservative thresholds
min_probability_threshold: 0.70  # Only strong signals
max_daily_trades: 1              # Conservative
trade_weak_zones: false          # Skip WEAK zones
force_correlation_tests: false   # Respect correlation
allow_overloaded_positions: false # Strict max positions
extended_dte_range: false        # Strict 40-50 DTE
```

---

## Zone Changes

### Learning Mode Zones

| Zone | Probability | Action | Trade? |
|------|-------------|--------|--------|
| VERY_STRONG_UP | 80-100% | SELL_PUT | ✓ YES |
| STRONG_UP | 70-80% | SELL_PUT | ✓ YES |
| **WEAK_UP** | **60-70%** | **SELL_PUT** | **✓ YES** *(NEW!)* |
| SIDEWAYS | 40-60% | IRON_CONDOR | ✓ YES |
| **WEAK_DOWN** | **30-40%** | **SELL_CALL** | **✓ YES** *(NEW!)* |
| STRONG_DOWN | 0-30% | SELL_CALL | ✓ YES |

### Validation Mode Zones

| Zone | Probability | Action | Trade? |
|------|-------------|--------|--------|
| STRONG_UP | ≥70% | SELL_PUT | ✓ YES |
| WEAK_UP | 60-70% | NO_TRADE | ✗ NO |
| SIDEWAYS | 40-60% | IRON_CONDOR | ✓ YES |
| WEAK_DOWN | 30-40% | NO_TRADE | ✗ NO |
| STRONG_DOWN | ≤30% | SELL_CALL | ✓ YES |

---

## Expected Outcomes

### Learning Mode (30-60 days)

**Goal:** Generate 50-100 trades quickly

**Expected Performance:**
- **Win rate:** 50-60% (lower than validation)
- **Trade frequency:** 1-3 trades/day
- **Profit factor:** Likely lower
- **Max drawdown:** Higher (testing limits)

**What You're Testing:**
- ✓ Error handling when trades go wrong
- ✓ System behavior with low-confidence signals
- ✓ Correlation risk scenarios
- ✓ Position overload recovery
- ✓ Stop-loss effectiveness
- ✓ Greeks monitoring stress

### Validation Mode (90+ days)

**Goal:** Prove strategy profitability

**Expected Performance:**
- **Win rate:** ≥65% (target)
- **Sharpe ratio:** ≥1.5 (target)
- **Max drawdown:** ≤20% (target)
- **Monthly return:** 5-10% (target)

**Go-Live Criteria:**
- ✓ ≥90 days of paper trading
- ✓ ≥50 trades completed
- ✓ Win rate ≥65%
- ✓ Sharpe ratio ≥1.5
- ✓ Max drawdown ≤20%
- ✓ System reliability ≥99%

---

## Mode Switching

### Check Current Mode
```bash
python3 v3/mode_switcher.py --status
python3 v3/mode_switcher.py --compare
```

### Switch to Learning Mode
```bash
python3 v3/mode_switcher.py --mode learning
```

### Switch to Validation Mode
```bash
python3 v3/mode_switcher.py --mode validation
```

---

## Daily Workflow

### Learning Mode

1. **7:00 AM** - Data update (same as always)
2. **7:30 AM** - Generate predictions
3. **9:30 AM** - Execute trades
   - **Trade on ALL zones** (including WEAK)
   - Allow up to 3 trades/day
   - Monitor correlation warnings
4. **3:00 PM** - Monitor positions
   - **Pay extra attention** to WEAK zone trades
   - Document any unusual behavior
5. **4:00 PM** - Daily summary
   - **Track zone performance** (especially WEAK zones)

### Key Differences from Validation Mode

| Aspect | Learning | Validation |
|--------|----------|------------|
| Trade frequency | High (3/day) | Low (1/day) |
| Zones traded | All 6 zones | 3 zones only |
| Correlation checks | Warning only | Block trades |
| Position limits | Can exceed | Strict limit |
| Expected win rate | 50-60% | 65%+ |

---

## Monitoring Focus

### Learning Mode - What to Watch

**1. WEAK Zone Performance**
- Are WEAK_UP trades losing money? (expected)
- Are WEAK_DOWN trades losing money? (expected)
- How much do they drag down overall performance?

**2. Error Recovery**
- When correlations are high, what happens?
- When position limits exceeded, how does system cope?
- Stop losses triggering more frequently?

**3. System Stress**
- Multiple trades in same day
- Concurrent positions in same direction
- Greeks limits exceeded

**4. Decision Quality**
- Are model predictions accurate in WEAK zones?
- When should we skip WEAK zones?
- What's the optimal probability threshold?

### Validation Mode - What to Watch

**1. Strategy Performance**
- Win rate by zone
- Average profit per trade
- Sharpe ratio trend

**2. Risk Management**
- Max drawdown
- Correlation impact
- Greeks exposure

**3. System Reliability**
- Execution success rate
- Data freshness
- IB connection stability

---

## When to Switch to Validation Mode

Switch from Learning → Validation when:

- ✓ [ ] 50 trades completed
- ✓ [ ] 30-60 days elapsed
- ✓ [ ] All major error scenarios tested
- ✓ [ ] WEAK zones proven unprofitable (as expected)
- ✓ [ ] System stable under stress
- ✓ [ ] You understand the failure modes

**Command:**
```bash
python3 v3/mode_switcher.py --mode validation
```

---

## Example Scenarios You'll Experience

### Scenario 1: All Three Assets Signal WEAK_UP
**Learning Mode:**
```
SPY: WEAK_UP (62%) → SELL_PUT ✓
QQQ: WEAK_UP (65%) → SELL_PUT ✓
IWM: WEAK_UP (61%) → SELL_PUT ✓
Result: 3 new positions, all bullish, high correlation risk
```

**Validation Mode:**
```
SPY: WEAK_UP (62%) → NO_TRADE ✗
QQQ: WEAK_UP (65%) → NO_TRADE ✗
IWM: WEAK_UP (61%) → NO_TRADE ✗
Result: 0 new positions, avoided correlation risk
```

### Scenario 2: WEAK Signal Turns Against You
**Learning Mode:**
```
Entry: WEAK_UP (62%) → SELL_PUT at $2.00
Next day: Market crashes, position now -200%
Learning: Stop loss triggers, system recovers
```

**Validation Mode:**
```
Entry: STRONG_UP (75%) → SELL_PUT at $2.00
Next day: Market dips slightly, position -50%
Learning: Stronger signal, more likely to recover
```

---

## Key Metrics to Track

### Learning Mode Metrics

```sql
-- Win rate by zone
SELECT zone,
       COUNT(*) as total_trades,
       SUM(CASE WHEN win_loss='WIN' THEN 1 ELSE 0 END) as wins,
       CAST(wins AS FLOAT)/COUNT(*) as win_rate
FROM trades
WHERE status='CLOSED'
GROUP BY zone;

-- WEAK zone performance
SELECT zone,
       AVG(profit_loss) as avg_pl,
       COUNT(*) as trades
FROM trades
WHERE zone IN ('WEAK_UP', 'WEAK_DOWN')
GROUP BY zone;

-- Correlation impact
SELECT COUNT(*) as positions,
       AVG(unrealized_pnl) as avg_pnl
FROM positions
WHERE entry_date IN (
    SELECT date
    FROM model_predictions
    WHERE correlation_warning = 1
);
```

---

## Summary

**Learning Mode = Practice with failure**
- Trade aggressively
- Make mistakes on purpose
- Learn from them
- Fix weak points
- Build resilience

**Validation Mode = Prove it works**
- Trade conservatively
- Follow strict rules
- Validate profitability
- Prepare for live trading
- Go live with confidence

**You are currently in LEARNING MODE** 🔴

This is the right approach. Better to break things now than with real money!

---

**Last Updated:** 2026-01-11
**Current Mode:** LEARNING
**Mode Switcher:** `python3 v3/mode_switcher.py`
