# Phase 11: Backtesting & Validation - Context

**Gathered:** 2026-02-07
**Status:** Ready for planning

## Phase Boundary

Build a backtesting engine to prove the trading system works historically using available Delta Lake data, then validate with live paper trading through IBKR before real capital deployment. This phase does NOT add new strategies — it validates existing ones.

## Implementation Decisions

### Backtest Scope

**Historical Data:**
- Use **all available historical data** in Delta Lake (no arbitrary cutoff)
- More data is better — longer time periods provide more statistical significance

**Strategies to Test:**
- Test **all active strategies**: Iron Condors, put spreads, call spreads, wheel
- Each strategy tested independently
- Combined portfolio backtest also required

**Minimum Requirements:**
- Use **whatever data exists** — no minimum trade/day gates
- Note limitations in report if data is sparse

**Regime Coverage:**
- **All 4 regimes required** for valid backtest: bull, bear, volatile, neutral
- If any regime is missing from historical data, flag as limitation
- Regime-specific performance must be reported

### Paper Trading Criteria

**Go/No-Go Thresholds (STRICT — all must pass):**
- Sharpe ratio > 0.5
- Win rate > 55%
- Maximum drawdown < 15%
- Minimum 30 completed trades

**Minimum Duration:**
- **Both requirements** must be met:
  - 30 trades completed
  - 30 trading days elapsed (~6 weeks)

**Capital Allocation:**
- $2-5k as specified in roadmap

**Failure Handling:**
- If go/no-go criteria not met: **Tune and retry**
- Adjust strategy parameters based on what failed
- Re-run paper trading with tuned parameters
- No automatic escalation to manual review unless multiple failures

### Claude's Discretion

**Slippage Model:**
- Half-spread baseline with IV adjustments
- Specific multipliers and liquidity factors are flexible

**Psychology Tracking:**
- What specific events to log (manual overrides only, or emotional state too)
- Exact schema for Delta Lake table

**Paper Trading Orchestration:**
- Specific execution timing and order routing details
- How to handle partial fills and order cancellations

**Dashboard Design:**
- Visual layout for validation page
- Specific charts and metrics to display

## Specific Ideas

- "Use all available data" — don't artificially limit backtest period
- Regime coverage is a hard requirement — need to know strategy works in all conditions
- Strict go/no-go — no live trading until all criteria pass
- Tune and retry on failure — iterate on parameters before giving up

## Deferred Ideas

None — discussion stayed within phase scope.

---

*Phase: 11-backtesting-validation*
*Context gathered: 2026-02-07*
