# QQQ Wheel Strategy - Daily Trading & Monitoring Guide

## 🎯 CORE CONCEPT (CORRECTED)

### **WRONG Approach (What I Had Before):**
```
QQQ at $622 → TP at $640 (+2.9%), SL at $603 (-3.1%)
Based on: Stock price movement
Problem: This is for STOCK trading, not OPTIONS!
```

### **CORRECT Approach (What We Do Now):**
```
Sell PUT for $1.00 premium → TP at $0.20, SL at $2.00
Based on: Option premium (decay works in our favor)
```

---

## 📊 OPTION-PREMIUM-BASED TP/SL

### **For SELL_PUT (I'm a seller, time is my friend)**

**Entry:** Collect $1.00 premium for selling PUTs

**Take-Profit (80-90% profit):**
- **Target:** Buy back option at $0.10-$0.20
- **Why:** Time decay (theta) erodes option price
- **Stock Trigger:** Price moves UP ~3%
- **Example:**
  - Monday: Sell PUT for $1.00
  - Wednesday: PUT now worth $0.15 (time decay + price moved up)
  - ✅ **Buy back for $0.15 = $0.85 profit (85%)**

**Stop-Loss (2x credit OR delta threshold):**
- **Target:** Option hits $2.00 (doubled in value)
- **Delta Trigger:** |delta| > 0.30 (assignment risk)
- **Stock Trigger:** Price moves DOWN ~3%
- **Example:**
  - Monday: Sell PUT for $1.00
  - Tuesday: PUT now worth $2.50 (stock crashed)
  - ❌ **Buy back for $2.50 = $1.50 loss**

**Friday Exit (Time):**
- If option < $0.50: Let it expire worthless (100% profit)
- If option > $0.50: Buy back to avoid assignment

---

### **For SELL_CALL (I'm a seller, time is my friend)**

**Entry:** Collect $1.00 premium for selling CALLs

**Take-Profit (80-90% profit):**
- **Target:** Buy back at $0.10-$0.20
- **Stock Trigger:** Price moves DOWN ~3%
- **Example:**
  - Monday: Sell CALL for $1.00
  - Thursday: CALL now worth $0.20 (time decay + price dropped)
  - ✅ **Buy back for $0.20 = $0.80 profit (80%)**

**Stop-Loss:**
- **Target:** Option hits $2.00
- **Delta Trigger:** delta > 0.30
- **Stock Trigger:** Price moves UP ~3%

**Friday Exit:**
- If option < $0.50: Let it expire
- If option > $0.50: Buy back

---

### **For IRON_CONDOR (I'm neutral, time is my friend)**

**Entry:** Collect $1.00 total credit ($0.50 PUT side + $0.50 CALL side)

**Take-Profit (80-90% profit):**
- **Target:** Total debit to buy back = $0.10-$0.20
- **Stock Trigger:** Price stays in range (sideways)
- **Example:**
  - Monday: Sell IC for $1.00 credit
  - Friday: Both sides decayed, total cost $0.15 to close
  - ✅ **$0.85 profit (85%)**

**Stop-Loss:**
- **Target:** Total debit to buy back = $2.00
- **Delta Trigger:** Either side |delta| > 0.30
- **Stock Trigger:** Price breaks out of range

**Friday Exit:**
- If total debit < $0.50: Let it expire
- If total debit > $0.50: Close position

---

## 🔬 RESEARCH: Daily Re-Clustering

### **Purpose (NOT for Trading):**

We re-calculate cluster DAILY to understand:
1. **Cluster stability** - Does regime change during week?
2. **Impact analysis** - How does cluster affect delta/IV?
3. **Learning** - Which clusters lead to which outcomes?
4. **Future improvement** - Better models, better TP/SL

### **What We Track:**

| Metric | Purpose | Use For |
|--------|---------|---------|
| **Monday Cluster** | Entry signal | Trading decision |
| **Daily Cluster** | Regime evolution | Research only |
| **Delta** | Assignment risk | Exit if \|delta\| > 0.30 |
| **IV** | Volatility regime | Adjust strategy |
| **Option Price** | P/L calculation | TP/SL decisions |
| **Stock Price** | Option pricing | Convert to TP/SL |

### **Example: Week Analysis**

```
Monday:
  Cluster: Cluster_7 (SIDEWAYS bias)
  Action: IRON_CONDOR
  Entry: Sell IC for $1.00 credit
  Delta PUT: -0.15, Delta CALL: 0.12
  IV: 22%

Tuesday:
  Cluster: Cluster_7 (unchanged)
  Stock: $622 → $625 (+0.5%)
  Option: IC worth $0.85 (time decay kicking in)
  Delta PUT: -0.12, Delta CALL: 0.15
  IV: 21%
  Status: Holding, looking good

Wednesday:
  Cluster: Cluster_1 (changed to DOWN bias!)
  Stock: $625 → $618 (-1.1%)
  Option: IC worth $1.40 (CALL side losing)
  Delta PUT: -0.22, Delta CALL: 0.08
  IV: 28% (spiking!)
  Status: Delta PUT approaching threshold
  Research Note: "Cluster flip + IV spike = volatility regime change"

Thursday:
  Cluster: Cluster_1 (still DOWN)
  Stock: $618 → $615 (-0.5%)
  Option: IC worth $1.80 ( approaching SL)
  Delta PUT: -0.28 (NEAR SL!)
  IV: 30%
  Status: CLOSE (delta threshold)

Result:
  Closed for $0.80 loss (avoided bigger loss)
  Research: Cluster_1 + high IV = bearish, should exit early
```

---

## 🔄 CONVERTING OPTION PREMIUM TO IBKR ORDERS

### **The Challenge:**

IBKR needs **stock price** or **percentage** for orders, but we want to exit based on **option premium**.

### **The Solution:**

**Step 1: Define Option Premium Target**
```
Target: Buy back at $0.20 (80% profit from $1.00 entry)
```

**Step 2: Calculate What Stock Price Makes Option Worth $0.20**
```
Use Black-Scholes:
- Option = PUT
- Strike = $600
- Days to expiry = 5
- Target price = $0.20
- IV = 25%

Solve for stock price → $615 (approximately)
```

**Step 3: Place IBKR Order**
```
Limit Order to Close at $615 (when stock hits this, PUT ≈ $0.20)
```

### **Practical Simplification:**

For paper trading, use **rules of thumb**:

| Strategy | Entry Premium | TP Stock Price | SL Stock Price |
|----------|--------------|----------------|----------------|
| SELL_PUT | $1.00 | +3% | -3% |
| SELL_CALL | $1.00 | -3% | +3% |
| IRON_CONDOR | $1.00 | Stay in ±3% range | Breakout ±5% |

**Why ±3%?**
- At 3% move, option typically decays 70-90%
- This is where we take profit
- Beyond 5%, option typically increases (stop loss)

---

## 📅 WEEKLY WORKFLOW

### **MONDAY (Entry Day)**

```bash
# 1. Complete routine (updates DB, generates signal, places order)
python3 monday_complete_routine.py --auto
```

**What happens:**
1. ✓ Database updated with latest QQQ data
2. ✓ Trading signal generated
3. ✓ Bracket order placed (Entry + TP + SL)
4. ✓ Order IDs saved

**Expected Output:**
```
Signal: IRON_CONDOR
Entry: $622.53
TP: Stay in $604-$641 range
SL: Breakout below $603 or above $642
Status: Order placed
```

---

### **TUESDAY - THURSDAY (Monitoring Days)**

```bash
# 2. Daily monitoring (check position, delta, IV, cluster)
python3 daily_monitoring.py
```

**What happens:**
1. ✓ Get current QQQ price
2. ✓ Calculate option prices (Black-Scholes)
3. ✓ Calculate delta and IV
4. ✓ Re-calculate cluster (research)
5. ✓ Check if TP/SL hit
6. ✓ Save daily metrics

**Expected Output:**
```
Current Price: $625.00 (+0.4%)
Option Value: $0.85 (decaying!)
Delta PUT: -0.12, Delta CALL: 0.15
IV: 21%
Cluster: Cluster_7 (stable)
Status: HOLDING (looking good)
```

**If TP/SL Hit:**
```bash
# Automatic exit
python3 daily_monitoring.py --exit
```

---

### **FRIDAY (Exit Day)**

```bash
# 3. Close position (if still open)
python3 daily_monitoring.py --exit
```

**What happens:**
1. ✓ Check if position should close
2. ✓ Close all positions in IBKR
3. ✓ Record final P/L
4. ✓ Save to tracking log

---

## 🔬 DAILY MONITORING OUTPUT

### **Metrics Tracked:**

**Price Metrics:**
- Entry price
- Current price
- Price change (%)
- Implied TP/SL stock prices

**Option Metrics:**
- Option price (estimated via Black-Scholes)
- Delta (assignment risk)
- IV (volatility regime)
- Time decay (theta)

**Cluster Metrics:**
- Monday cluster (entry signal)
- Current cluster (regime check)
- Cluster changed? (yes/no)

**Trade Metrics:**
- Current P/L (%)
- Status (OPEN/TP_HIT/SL_HIT)
- Action (HOLD/CLOSE)

### **Example Daily Report:**

```
======================================================================
DAILY MONITORING - 2025-01-09
======================================================================

CURRENT POSITION
Entry Date:   2025-01-06
Signal:       IRON_CONDOR
Cluster:      Cluster_7
QQQ Entry:    $622.53
Status:       OPEN

Price Movement:
  Entry:  $622.53
  Current: $625.00
  Change: +0.40%

Option-Based TP/SL:
  Premium Collected: $1.00
  Take-Profit Target: $0.20 (80% profit)
  Stop-Loss Target: $2.00 (2x credit)

Iron Condor Range:
  Profit Range: $604.50 - $640.56
  SL Range: Below $603.19 or above $641.87

Position Status: PROFITABLE
  Current P/L: 15.0%

Delta Analysis:
  Delta PUT: -0.12
  Delta CALL: 0.18
  SL Threshold: |delta| > 0.30
  ✓ Delta safe

IV Analysis:
  Current IV: 22%
  IV Range: Normal (15-25%)
  ✓ IV stable

RESEARCH: Re-calculating Cluster (NOT for trading)
--------------------------------------------------------------------
  Original Cluster (Monday): Cluster_7
  Current Cluster (Today):   Cluster_7
  ✓ Cluster stable

✓ Metrics saved to daily_metrics_202501.csv

======================================================================
POSITION OK
======================================================================
Status: PROFITABLE
Action: Hold position, monitor again tomorrow
```

---

## ⚠️ WHEN TO EXIT EARLY

### **Automatic Exit Triggers:**

1. **Take-Profit Hit** (80% profit achieved)
   - Option value drops to $0.10-$0.20
   - Stock price moves in favorable direction
   - **Action:** Close immediately, lock in profit

2. **Stop-Loss Hit** (Losses mounting)
   - Option value increases to $2.00 (2x credit)
   - Delta exceeds ±0.30 (assignment risk)
   - **Action:** Cut losses immediately

3. **IV Explosion** (Volatility regime change)
   - IV spikes above 35%
   - Combined with cluster flip
   - **Action:** Consider exit (regime changed)

4. **Friday Expiration** (Time)
   - Option < $0.50: Let expire
   - Option > $0.50: Close to avoid assignment

---

## 📊 TRACKING & ANALYSIS

### **Daily Metrics File:** `daily_metrics_YYYYMM.csv`

Columns:
- date, time, current_price, price_change_pct, cluster, action, status, pnl_pct

**Usage:**
```python
import pandas as pd

# Load month's data
df = pd.read_csv('daily_metrics_202501.csv')

# Analysis
print(df.groupby('cluster')['pnl_pct'].mean())
print(df.groupby('action')['status'].value_counts())
```

### **Research Questions to Answer:**

1. **Cluster Stability:**
   - How often does cluster change during week?
   - Which clusters are most stable?

2. **Delta Impact:**
   - Which clusters have highest delta risk?
   - When does delta exceed 0.30?

3. **IV Impact:**
   - How does IV affect P/L?
   - Which clusters have highest IV?

4. **Time Decay:**
   - How much theta (time decay) per day?
   - Which day is best for TP?

5. **Outcome Prediction:**
   - Can we predict TP/SL hit from cluster?
   - Which clusters have best win rate?

---

## 🎯 COMMAND SUMMARY

| Day | Command | Purpose |
|-----|---------|---------|
| **Monday** | `python3 monday_complete_routine.py --auto` | Enter trade |
| **Tue-Thu** | `python3 daily_monitoring.py` | Check position |
| **Anytime** | `python3 daily_monitoring.py --exit` | Close position |
| **Research** | `python3 daily_monitoring.py --check` | View status |

---

## ✅ SUCCESS CRITERIA

**Paper Trading Goals:**
1. ✓ **Weekly win rate > 45%**
2. ✓ **Average hold time: 2-4 days** (not always Friday)
3. ✓ **TP hit before SL** (profitable exits)
4. ✓ **Delta stays below 0.30** (avoid assignment)
5. ✓ **IV stays manageable** (< 35%)

**Research Goals:**
1. ✓ **Track cluster changes** (understand regimes)
2. ✓ **Measure delta impact** (assignment risk)
3. ✓ **Correlate IV with P/L** (volatility effect)
4. ✓ **Find best exit day** (optimize theta)
5. ✓ **Improve TP/SL levels** (data-driven)

---

## 🔄 ADVANCED: Iterative Improvement

**After 3-6 months of data:**

1. **Analyze which clusters** have best TP/SL ratio
2. **Adjust TP/SL** based on cluster characteristics
3. **Add IV filters** (avoid high IV weeks)
4. **Optimize exit day** (maybe Wednesday is best?)
5. **Refine delta thresholds** (maybe 0.25 instead of 0.30?)

**Example Data-Driven Rules:**
```
IF Cluster_1 AND IV > 30%:
  Skip trade (high risk)

IF Cluster_7 AND IV < 20%:
  Widen TP/SL (more profit potential)

IF Delta hits 0.25 on Day 2:
  Exit early (trend forming)
```

---

**This approach combines:**
- ✅ **Weekly signals** (from clusters)
- ✅ **Option-based exits** (premium decay)
- ✅ **Daily monitoring** (delta, IV, price)
- ✅ **Research tracking** (learn relationships)
- ✅ **Data-driven improvement** (optimize over time)
