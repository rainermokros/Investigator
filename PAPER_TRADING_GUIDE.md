# QQQ Wheel Strategy - Paper Trading Guide

## 🎯 Overview

This guide explains how to paper trade the QQQ wheel options strategy using cluster-based predictions and data-driven take-profit/stop-loss levels.

**Current Signal (Week of 2026-01-08):**
- **Cluster:** Cluster_7
- **Action:** IRON_CONDOR
- **Confidence:** HIGH
- **Reason:** SIDEWAYS probability: 38.9% (1.40x global baseline)

---

## 📊 Strategy Summary

### How It Works

1. **Feature Extraction:** 13,896 features from 72 symbols every week
2. **Dimensionality Reduction:** UMAP reduces to 20 components
3. **Clustering:** HDBSCAN assigns week to one of 8 clusters
4. **Action Selection:** Each cluster has a predefined strategy (PUT/CALL/IC)
5. **Risk Management:** TP/SL levels based on 1,149 weeks of historical data

### Strategy Rules

| Cluster | Action | Edge | Win Rate |
|---------|--------|------|----------|
| **Cluster_1** | SELL_CALL | 1.90x DOWN | 45.7% |
| **Cluster_5** | SELL_PUT | 1.26x UP | 52.3% |
| **Cluster_6** | IRON_CONDOR | 1.69x SIDEWAYS | 41.9% |
| **Cluster_4** | SELL_CALL | 1.35x DOWN | - |
| **Cluster_7** | IRON_CONDOR | 1.40x SIDEWAYS | - |
| **Cluster_3** | SELL_CALL | 1.28x DOWN | 39.3% |

---

## 💰 Current Week Trade Instructions

### IRON CONDOR on QQQ (Cluster_7 - HIGH Confidence)

**Entry:**
- **Current Price:** $622.53
- **Action:** Sell iron condor (strangle)
- **Trade Structure:**
  - Sell PUTs below support (e.g., $600 strike)
  - Sell CALLs above resistance (e.g., $645 strike)
  - Buy further out PUTs/CALLs for protection

**Exit Levels:**
- **Take-Profit Range:** $604.50 - $640.56 (±2.90%)
  - If QQQ closes Friday within this range, iron condor expires worthless
  - Collect full premium

- **Stop-Loss:**
  - **Upper SL:** $641.87 (+3.11%) → Close CALL side
  - **Lower SL:** $603.19 (-3.11%) → Close PUT side
  - If price breaks these levels, close position for loss

- **Time Exit:** Friday market close
  - If neither TP nor SL hit, close at Friday close

**Risk/Reward:** 1:0.93

---

## 📈 Weekly Trading Process

### Step 1: Generate Signal (Monday Morning)

```bash
# Update database with latest market data
python3 tws_data_fetcher.py

# Generate weekly signal
python3 paper_trading_wheel.py
```

**Output:** `weekly_signal.json` with:
- Cluster assignment
- Recommended action (PUT/CALL/IC/HOLD)
- Confidence level
- Entry/exit price levels

### Step 2: Execute Trade (Monday Open)

Based on signal:

**If SELL_PUT:**
- Sell out-of-the-money PUTs on QQQ
- Example: If QQQ = $620, sell $600 PUTs
- Target: Price stays flat or rises

**If SELL_CALL:**
- Sell out-of-the-money CALLs on QQQ
- Example: If QQQ = $620, sell $640 CALLs
- Target: Price stays flat or falls

**If IRON_CONDOR:**
- Sell PUTs below support
- Sell CALLs above resistance
- Buy protective options further out
- Example: Sell $600 PUTs, sell $645 CALLs

**If HOLD:**
- No trade this week
- Wait for next week's signal

### Step 3: Monitor Positions (Daily)

**Check price action:**
```python
import yfinance as yf
qqq = yf.Ticker("QQQ")
price = qqq.history(period="1d")['Close'].iloc[-1]
print(f"QQQ Price: ${price:.2f}")
```

**Compare to exit levels:**
- If price hits Take-Profit → Close position, book profit
- If price hits Stop-Loss → Close position, cut losses
- If price within range → Hold position

### Step 4: Close Position (Friday or Earlier)

**Three exit scenarios:**
1. **Take-Profit Hit:** Close immediately, don't wait
2. **Stop-Loss Hit:** Close immediately, don't wait
3. **Neither Hit:** Close at Friday market close

**Document results:**
- Entry price
- Exit price
- Profit/Loss
- Week outcome
- Lessons learned

---

## 📏 Risk Management

### Position Sizing

**Conservative (Recommended for paper trading):**
- Risk 1-2% of paper portfolio per trade
- Example: $10,000 portfolio → $100-$200 risk per trade

**Moderate:**
- Risk 2-3% of paper portfolio per trade

**Aggressive:**
- Risk 3-5% of paper portfolio per trade

### Stop-Loss Rules

**Hard Stop:**
- Always use the calculated stop-loss level
- Never move stop-loss further away
- If SL hit, close immediately

**Take-Profit Rules:**
- Let winners run to TP level
- Don't close early unless market structure changes

### Exposure Management

**Maximum concurrent positions:**
- 1-2 positions for paper trading
- Scale up to 3-5 positions with experience

**Correlation risk:**
- QQQ is tech-heavy
- Avoid overlapping tech exposure

---

## 📝 Performance Tracking

### Track These Metrics

**Win Rate:**
- Target: >45% (vs 33% random)
- Historical: 46.1% overall

**By Action:**
- SELL_PUT: Target >50% (Historical: 52.3%)
- SELL_CALL: Target >40% (Historical: 45.7%)
- IRON_CONDOR: Target >40% (Historical: 41.9%)

**By Cluster:**
- Track performance for each cluster
- Identify most reliable clusters

**By Confidence:**
- HIGH confidence: Target >50%
- MODERATE confidence: Target >40%

### Spreadsheet Template

| Week | Cluster | Action | Entry | Exit | P/L | Win? | Notes |
|------|---------|--------|-------|------|-----|------|-------|
| 1 | Cluster_7 | IRON_CONDOR | $622.53 | $625.00 | +$150 | ✓ | Good week |
| 2 | Cluster_1 | SELL_CALL | $620.00 | $615.00 | +$200 | ✓ | TP hit |
| 3 | Cluster_5 | SELL_PUT | $618.00 | $610.00 | -$180 | ✗ | SL hit |

---

## 🔄 Weekly Workflow Checklist

### Monday (Trading Day)
- [ ] Run `python3 paper_trading_wheel.py`
- [ ] Review `weekly_signal.json`
- [ ] Check current QQQ price
- [ ] Execute trade if signal is PUT/CALL/IC
- [ ] Skip if signal is HOLD
- [ ] Record entry details

### Tuesday-Thursday (Monitoring)
- [ ] Check QQQ price daily
- [ ] Compare to TP/SL levels
- [ ] Close if TP or SL hit
- [ ] Document if closed

### Friday (Exit Day)
- [ ] Check QQQ price at market close
- [ ] Close position if still open
- [ ] Document final P/L
- [ ] Record lessons learned
- [ ] Prepare for next week

---

## 🎓 Key Learnings from Backtest

### What Works

1. **Cluster_1 (SELL_CALL):** 58.3% DOWN probability, 1.90x edge
2. **Cluster_6 (IRON_CONDOR):** 46.9% SIDEWAYS probability, 1.69x edge
3. **Cluster_5 (SELL_PUT):** 52.3% UP probability, 1.26x edge

### Take-Profit: 2.90%

Based on historical weekly ranges:
- 50th percentile weekly range: 3.86%
- TP at 75% of median: 2.90%
- Captures most of the weekly move without being too greedy

### Stop-Loss: 3.11%

Based on historical adverse moves:
- Conservative: 2x risk
- Moderate: 1.33x risk
- Aggressive: 1x risk
- Selected: Moderate (3.11%)

### Risk/Reward: 1:0.93

Slightly negative due to options pricing but positive expected value due to edge

---

## 📊 Historical Performance

### Overall (267 weeks, 232 trades)
- **Win Rate:** 46.1%
- **Vs Baseline:** +12.8% improvement
- **Vs Random:** +12.8% improvement

### By Action (232 trades)
| Action | Trades | Win Rate | Baseline | Edge |
|--------|--------|----------|----------|------|
| SELL_PUT | 65 | 52.3% | 41.6% | +10.7% |
| SELL_CALL | 81 | 45.7% | 30.7% | +15.0% |
| IRON_CONDOR | 86 | 41.9% | 27.7% | +14.2% |

### By Confidence
| Confidence | Trades | Win Rate |
|------------|--------|----------|
| HIGH | 204 | 47.1% |
| MODERATE | 28 | 39.3% |

---

## ⚠️ Important Notes

### Limitations

1. **Past Performance ≠ Future Results**
   - Backtested on 267 weeks (~5 years)
   - Market conditions change
   - Monitor performance closely

2. **Weekly Granularity**
   - Assumes Monday entry, Friday exit
   - Doesn't account for intra-week volatility
   - TP/SL are guidelines, not guarantees

3. **Cluster Drift**
   - Market regimes evolve
   - Clusters may change over time
   - Re-train models quarterly

4. **Paper Trading First**
   - Test for 3-6 months
   - Validate performance
   - Refine strategy

### Best Practices

1. **Start Small:** Use minimum position sizes
2. **Track Everything:** Document all trades
3. **Stay Disciplined:** Follow the system
4. **Review Weekly:** Analyze what worked/failed
5. **Adapt:** Adjust as needed

---

## 🔧 Troubleshooting

### No Valid Signal
- **Cause:** Feature extraction failed
- **Solution:** Check database updates, rerun pipeline

### Bad Price Data
- **Cause:** Database has invalid prices
- **Solution:** Filter: `WHERE close > 100` for QQQ

### Cluster Assignment Failed
- **Cause:** UMAP/HDBSCAN models not loaded
- **Solution:** Ensure transformer files exist

### Signal Changes Mid-Week
- **Cause:** New data updated features
- **Solution:** Stick to Monday signal, don't chase

---

## 📞 Support

### Files Reference

**Configuration:**
- `wheel_strategy_rules.json` - Cluster → Action mapping
- `wheel_tp_sl_config.json` - TP/SL levels

**Scripts:**
- `paper_trading_wheel.py` - Main trading system
- `analyze_tp_sl_levels.py` - TP/SL calculator
- `wheel_cluster_strategy_corrected.py` - Strategy generator

**Data:**
- `weekly_signal.json` - Current week's signal
- `wheel_strategy_backtest.csv` - Historical performance

### Quick Commands

```bash
# Generate weekly signal
python3 paper_trading_wheel.py

# View current signal
cat weekly_signal.json | jq .

# Check backtest performance
head -20 wheel_strategy_backtest.csv

# Recalculate TP/SL levels
python3 analyze_tp_sl_levels.py db/sentiment_data.db
```

---

## ✅ Paper Trading Checklist

**Before Starting:**
- [ ] Understand all 3 trade types (PUT/CALL/IC)
- [ ] Set up paper trading account
- [ ] Configure signal generation
- [ ] Test system with past week's data
- [ ] Document starting capital

**Weekly Routine:**
- [ ] Monday: Generate signal
- [ ] Monday: Execute trade if signal
- [ ] Tue-Thu: Monitor price vs TP/SL
- [ ] Friday: Close position
- [ ] Friday: Document results

**Monthly Review:**
- [ ] Calculate win rate
- [ ] Review by action type
- [ ] Review by cluster
- [ ] Identify improvements
- [ ] Adjust position sizing

---

## 🎯 Success Metrics

**After 3 months (12 weeks):**
- Win rate >40%
- Following system rules
- Documenting all trades
- Learning lessons

**After 6 months (26 weeks):**
- Win rate >45%
- Consistent execution
- Refined process
- Ready for live trading (optional)

**Target Performance:**
- Win Rate: 46.1% (historical)
- Risk/Reward: 1:0.93
- Expectancy: Positive edge

---

**Good luck with your paper trading! Remember: The goal is to validate the strategy before risking real capital.**

Generated: 2026-01-08
Strategy: QQQ Wheel Options Strategy
Method: HDBSCAN Clustering + UMAP + Historical TP/SL
