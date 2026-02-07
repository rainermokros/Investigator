# Entry Rules Architecture - v6 Trading Bot

## Overview

The v6 trading bot uses a multi-layered entry decision process that evaluates market conditions, portfolio constraints, and strategy scoring to determine when and which strategies to execute.

**Current Status (Post-Critical Fixes):**
- IV Rank filtering: **REMOVED** - Let StrategySelector decide based on IV conditions
- VIX filtering: **REMOVED** - High VIX = premium selling opportunity
- Portfolio constraints: **ACTIVE** - Delta limits, position counts

## Entry Decision Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                     Strategy Selector                             │
│  Analyzes ALL strategies (IC, Bull Put, Bear Call) and scores    │
│  based on risk/reward metrics. Returns best strategy per symbol. │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     Entry Workflow                               │
│  evaluate_entry_signal() - Portfolio constraints only:           │
│  - Portfolio delta < 0.3                                         │
│  - Position count < 5 per symbol                                │
│  - Valid underlying price                                       │
│                                                                 │
│  NOTE: IV Rank and VIX are logged but NOT filtered.             │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     Execute Entry                                │
│  execute_entry() - Builds strategy via StrategyBuilderFactory   │
│  and places orders via OrderExecutionEngine.                    │
└─────────────────────────────────────────────────────────────────┘
```

## Active Entry Path

1. **Schedule Trigger (10:00 AM ET)**
   - Scheduler runs `scripts/execute_best_strategies.py`
   - Only on trading days (NYSE calendar aware)

2. **Strategy Analysis (`StrategySelector`)**
   - Analyzes all strategies for SPY, QQQ, IWM
   - Scores based on: risk/reward ratio, probability of success, expected return, IV rank context
   - Returns best strategy per symbol (if score >= 70)

3. **Price Estimation (`UnderlyingPriceService`)**
   - Primary: IB real-time market data
   - Fallback: Delta Lake ATM crossover (< 5 minutes old)
   - Cached for 30 seconds to avoid excessive IB calls

4. **Entry Signal Evaluation (`EntryWorkflow.evaluate_entry_signal()`)**
   - **Portfolio Constraints Only:**
     - Portfolio delta < 0.3 (configurable)
     - Position count < 5 per symbol (configurable)
     - Valid underlying price (> 0)
   - **IV Rank and VIX:** Logged for context, NOT filtered

5. **Order Execution (`EntryWorkflow.execute_entry()`)**
   - Uses `StrategyBuilderFactory` to build strategy
   - Validates strategy before execution
   - Places orders via `OrderExecutionEngine`
   - Saves execution to `StrategyRepository`

## Removed Filters (and Why)

### IV Rank Filter (REMOVED)
**Previous:** `iv_rank < 25 or iv_rank > 50` (blocked 25-50 range)
**Reason:** StrategySelector already scores strategies based on IV conditions. Blocking mid-IV range misses opportunities where vertical spreads or iron condors could be profitable.

**Behavior Now:**
- IV Rank logged for context in decision logs
- StrategySelector chooses appropriate strategy based on IV:
  - Low IV (< 25): May prefer debit spreads
  - Mid IV (25-50): All strategies viable
  - High IV (> 50): Credit spreads/iron condors favored

### VIX Filter (REMOVED)
**Previous:** `vix < 35` (blocked entry when VIX >= 35)
**Reason:** High VIX indicates elevated volatility, which is actually good for premium selling. Blocking VIX >= 35 missed some of the best opportunities for selling premium.

**Behavior Now:**
- VIX logged for context
- High VIX = higher premiums, better for credit strategies
- StrategySelector scoring accounts for risk/reward

## Market Data Context

The entry workflow receives market_data dict with:

| Key | Type | Used For |
|-----|------|----------|
| `iv_rank` | float | Context logging (not filtered) |
| `vix` | float | Context logging (not filtered) |
| `underlying_price` | float | Validation (must be > 0) |
| `portfolio_delta` | float | Portfolio constraint check |
| `position_count` | int | Per-symbol position limit |

## Portfolio Constraints

### Delta Limit
- **Default:** 0.3 (can be adjusted via `max_portfolio_delta` parameter)
- **Purpose:** Limit net portfolio exposure to directional moves
- **Check:** `abs(portfolio_delta) < max_portfolio_delta`

### Position Count Limit
- **Default:** 5 positions per symbol (configurable via `max_positions_per_symbol`)
- **Purpose:** Prevent over-concentration in single underlying
- **Check:** `position_count < max_positions_per_symbol`

## Configuration Files

| File | Purpose |
|------|---------|
| `v6/src/v6/risk_manager/trading_workflows/entry.py` | Entry workflow with evaluate_entry_signal() |
| `v6/src/v6/strategy_builder/strategy_selector.py` | Strategy analysis and scoring |
| `v6/src/v6/data/underlying_price.py` | Centralized price service |
| `v6/scripts/execute_best_strategies.py` | Main execution script |
| `v6/config/client_ids.json` | Client ID registry |
| `v6/data/lake/scheduler_config` | Delta Lake scheduler config |

## Base vs Enhanced Entry Rules

**Historical Context:** Earlier versions discussed "Base" and "Enhanced" entry rules.

**Current Implementation:**
- Only ONE entry path: `EntryWorkflow.evaluate_entry_signal()`
- The method was simplified to portfolio constraints only
- "Enhanced" logic (strategy selection) moved to `StrategySelector`
- Decision-making is distributed:
  - `StrategySelector`: Which strategy is best?
  - `EntryWorkflow`: Can we enter (portfolio constraints)?
  - `DecisionEngine`: When to exit (12-priority rules)

## Testing Entry Signals

### Dry Run Mode
```bash
cd /home/bigballs/project/bot/v6
PYTHONPATH=/home/bigballs/project/bot/v6/src python scripts/execute_best_strategies.py --dry-run
```

### Check Filter Behavior
```bash
# Should see IV Rank and VIX logged but NOT blocking
tail -100 logs/scheduler/scheduler.log | grep "Entry signal"
```

## Verification Checklist

- [ ] IV Rank 30, VIX 20 → Entry signal PASSES (previously blocked by IV filter)
- [ ] IV Rank 40, VIX 40 → Entry signal PASSES (previously blocked by VIX filter)
- [ ] Price service returns IB real-time price when available
- [ ] Price service falls back to Delta Lake when IB unavailable
- [ ] Price service rejects data older than 5 minutes
- [ ] execute_strategies task appears in scheduler config (enabled=True, 10:00)
- [ ] Dry run completes without errors
- [ ] All scripts use ClientIDRegistry (no hardcoded IDs)

## Related Documentation

- `CLAUDE.md` - Project context and critical rules
- `README.md` - System overview
- `.planning/PROJECT.md` - Full requirements and roadmap
