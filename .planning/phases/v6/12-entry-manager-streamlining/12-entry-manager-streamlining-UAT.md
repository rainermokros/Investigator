---
status: testing
phase: 12-entry-manager-streamlining
source: 12-01-SUMMARY.md, 12-02-SUMMARY.md, 12-03-SUMMARY.md, 12-04-SUMMARY.md
started: 2026-02-08T16:42:39Z
updated: 2026-02-08T16:48:00Z
---

## Current Test

number: 6
name: Position size auto-adjusts based on remaining budget
expected: |
  When executing an entry, if the requested quantity exceeds affordable quantity based on remaining Greeks budget,
  the position size is automatically reduced using get_affordable_quantity(). The adjustment is logged for visibility.
awaiting: user response

## Tests

### 1. Scoring Engine evaluates all rules
expected: When multiple entry rules are applicable, the ScoringEngine evaluates ALL of them (not stopping at first match) and returns the highest-scoring strategy. The score is a composite of Expected Value (40%), Portfolio Fit (25%), Regime Alignment (20%), and Risk-Adjusted Return (15%).
result: pass

### 2. StrategyPerformanceTable provides EV data
expected: The StrategyPerformanceTable Delta Lake table aggregates backtest_results by strategy/regime/DTE/IV rank and provides Expected Value lookup for the scoring engine. When backtest data is unavailable, the system falls back to heuristic scoring.
result: pass

### 3. ScoringEngine integration tests pass
expected: All 20 tests (15 unit + 5 integration) pass, verifying: empty engine behavior, all rules evaluated, candidate ranking, highest-scoring selection, portfolio fit, regime alignment, EV scoring, min score threshold, and backward compatibility with DecisionEngine.
result: pass

### 4. GreeksBudget pre-filter checks budget before rule evaluation
expected: EntryWorkflow.evaluate_entry_signal() calculates remaining Greeks budget (delta/gamma capacity) BEFORE evaluating entry rules. If insufficient delta capacity exists, rules are skipped immediately (fast-fail) without expensive strategy construction.
result: pass

### 5. GreeksBudget tests pass (14 tests)
expected: All 14 GreeksBudget unit tests pass, verifying: can_afford with sufficient/insufficient budget, get_affordable_quantity with delta/gamma limits, minimum quantity of 1, utilization alerts (WARNING at 80%, CRITICAL at 90%), and 5-second cache TTL.
result: pass

### 6. Position size auto-adjusts based on remaining budget
expected: When executing an entry, if the requested quantity exceeds affordable quantity based on remaining Greeks budget, the position size is automatically reduced using get_affordable_quantity(). The adjustment is logged for visibility.
result: pending

### 7. Market Stress Gatekeeper calculates stress score (0-100)
expected: MarketStressGatekeeper calculates stress score based on: VIX percentile (40% weight, 60-day lookback), term structure slope (30%), and Put/Call ratio percentile (30%, 30-day lookback). Stress levels are NORMAL (<30), ELEVATED (30-60), HIGH (60-80), SEVERE (>80).
result: pending

### 8. Gatekeeper blocks unsafe strategies during stress
expected: Based on stress level, strategies are blocked: CAPITAL_PRESERVATION (SEVERE) allows only long vol and debit spreads; DEFENSIVE (HIGH) allows only defined-risk and long vol (naked blocked); CAUTIOUS (ELEVATED) allows all except naked; NORMAL allows all strategies.
result: pending

### 9. Gatekeeper integration with EntryWorkflow
expected: EntryWorkflow has check_gatekeeper() method that calls MarketStressGatekeeper.is_strategy_allowed() before entry execution. If gatekeeper blocks the strategy, entry is rejected with clear error message. Gatekeeper errors don't block entries (fail-open behavior).
result: pending

### 10. Market Stress Dashboard page displays real-time indicators
expected: Dashboard page 8 (Market Stress) shows: current stress score with color-coded indicator, VIX percentile, term structure slope, Put/Call ratio, current market mode, and strategy availability table (which strategies are allowed/blocked in each mode).
result: pending

### 11. ParameterTuner calculates optimal tolerances from execution data
expected: ParameterTuner queries ExecutionsTable for last 30 days of fill rates and slippage per symbol. Calculates optimal limit price tolerance using P90 slippage as baseline with fill quality adjustments (0.8x for poor, 1.2x for excellent). Returns conservative defaults (15% tolerance, 80% fill rate) when insufficient data (<10 samples).
result: pending

### 12. ExecutionsTable tracks execution metadata
expected: ExecutionsTable stores: fill status, slippage %, fill time, bid/ask/midpoint at order entry, market context (IV rank, VIX, regime). Partitioned by symbol for efficient queries. Non-blocking execution tracking (errors logged but don't fail entries).
result: pending

### 13. EntryWorkflow uses auto-tuned parameters
expected: EntryWorkflow.execute_entry() gets tuned parameters (limit_tolerance, min_fill_rate) from ParameterTuner before building strategy. Uses these parameters when setting limit prices and evaluating fill quality.
result: pending

### 14. Weekly parameter tuning scheduler job
expected: Scheduler script (schedule_parameter_tuning.py) runs weekly on Sundays at 6 AM ET. Analyzes last 30 days of executions for SPY/QQQ/IWM, calculates new tolerances, stores recommendations in ParameterRecommendationsTable, and detects significant changes (>20% threshold).
result: pending

### 15. Parameter Tuning Dashboard page
expected: Dashboard page 9 (Parameter Tuning) displays: current recommended parameters per symbol, historical execution summary (fill rate, slippage, fill time), parameter evolution over time plot, and cross-symbol comparison tables.
result: pending

## Summary

total: 15
passed: 5
issues: 0
pending: 10
skipped: 0

## Gaps

[none yet]
