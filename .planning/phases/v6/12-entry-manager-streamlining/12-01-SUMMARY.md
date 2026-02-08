---
phase: 12-entry-manager-streamlining
plan: 12-01
subsystem: strategy-selection
tags: [scoring-engine, delta-lake, ranking, composite-scoring]

# Dependency graph
requires:
  - phase: 11-backtesting-validation
    provides: backtest_results table for EV calculations
provides:
  - ScoringEngine with composite scoring (EV + portfolio fit + regime alignment + risk-adjusted return)
  - StrategyPerformanceTable for Delta Lake storage of historical performance
  - Test suite covering all scoring components and backward compatibility
affects:
  - 12-02-greeks-budget-pre-filter (uses ScoringEngine for candidate evaluation)
  - 12-04-backtesting-feedback-loop (populates strategy_performance table)

# Tech tracking
tech-stack:
  added: [StrategyPerformanceTable, test_scoring_engine.py, test_scoring_integration.py]
  patterns: [composite-scoring, Delta Lake performance aggregation, backward-compatible Rule protocol]

key-files:
  created:
    - v6/tests/decisions/test_scoring_engine.py
    - v6/tests/decisions/test_scoring_integration.py
    - v6/src/v6/data/strategy_performance.py
  modified:
    - v6/src/v6/strategy_builder/decision_engine/scoring_functions.py

key-decisions:
  - "ScoringEngine evaluates ALL rules (not stopped at first match) - replaces first-wins for entry selection"
  - "Composite scoring: EV (40%) + Portfolio Fit (25%) + Regime Alignment (20%) + Risk-Adjusted (15%)"
  - "StrategyPerformanceTable aggregates backtest_results by strategy/regime/DTE/IV rank for EV lookup"
  - "Backward compatible with DecisionEngine - both engines can use same Rule protocol"

patterns-established:
  - "ScoredCandidate dataclass with score_breakdown for analysis transparency"
  - "RankedDecision return type with selected, candidates, rejected lists"
  - "Fallback to heuristic scoring when backtest data unavailable"
  - "Min score threshold to reject weak candidates"

# Metrics
duration: 15min
completed: 2026-02-08
---

# Phase 12 Plan 12-01: Scoring & Ranking Engine Summary

**ScoringEngine with composite scoring (EV + portfolio fit + regime alignment + risk-adjusted return) replacing first-wins semantics for entry strategy selection**

## Performance

- **Duration:** 15 minutes
- **Started:** 2026-02-08T16:26:38Z
- **Completed:** 2026-02-08T16:41:00Z
- **Tasks:** 2 main tasks (tests + integration)
- **Files created:** 3
- **Files modified:** 1
- **Tests added:** 20 tests (15 unit + 5 integration)

## Accomplishments

- ScoringEngine already existed with full implementation (created in earlier phase)
- Added comprehensive test suite covering all scoring components
- Created StrategyPerformanceTable Delta Lake table for historical EV data
- Integrated backtest data lookup with fallback to heuristic scoring
- Verified backward compatibility with DecisionEngine

## Task Commits

Each task was committed atomically:

1. **Task 1: Scoring Engine Tests and Strategy Performance Table** - `4213750` (test)
2. **Task 2: Integration Tests for ScoringEngine and DecisionEngine** - `0b6f9f2` (test)

**Plan metadata:** TBD (final commit)

## Files Created/Modified

### Created

- `v6/tests/decisions/test_scoring_engine.py` - 15 unit tests for ScoringEngine covering:
  * Empty engine behavior
  * All rules evaluated (not stopped at first match)
  * Candidates ranked by score
  * Highest-scoring strategy returned
  * Portfolio fit scoring with capacity checks
  * Regime alignment scoring by strategy type
  * EV scoring with backtest data
  * Min score threshold rejection
  * Score breakdown verification
  * Custom scoring weights validation

- `v6/tests/decisions/test_scoring_integration.py` - 5 integration tests for:
  * Backward compatibility with DecisionEngine first-wins
  * ScoringEngine evaluates all and selects highest
  * Both engines use same rule instances
  * All candidates logged with scores
  * DecisionEngine stats still work

- `v6/src/v6/data/strategy_performance.py` - Delta Lake table for:
  * strategy_performance with partitioning by strategy_type
  * Aggregates backtest results by strategy/regime/DTE/IV rank
  * Provides EV lookup for scoring engine
  * Includes seed data for common strategies

### Modified

- `v6/src/v6/strategy_builder/decision_engine/scoring_functions.py` - Updated to:
  * Query StrategyPerformanceTable for real backtest data
  * Use avg_return_pct and win_rate for EV scoring
  * Fallback to heuristic scoring if no data available

## Existing Files (Already Implemented)

The following files were already implemented in earlier work:

- `v6/src/v6/strategy_builder/decision_engine/scoring_engine.py` - Full ScoringEngine implementation
- `v6/src/v6/strategy_builder/decision_engine/scoring_functions.py` - All scoring functions
- `v6/src/v6/strategy_builder/decision_engine/portfolio_risk.py` - PortfolioRiskCalculator
- `v6/src/v6/strategy_builder/decision_engine/models.py` - Decision models with Rule protocol

## Decisions Made

1. **ScoringEngine separate from DecisionEngine** - The ScoringEngine is a separate module for entry strategy selection, not a replacement for DecisionEngine's first-wins exit rules. This maintains separation of concerns.

2. **StrategyPerformanceTable uses Delta Lake** - Chose Delta Lake for performance data storage to enable time-travel queries and efficient partitioning by strategy_type.

3. **Seed data with heuristic estimates** - Added default performance data based on strategy characteristics so ScoringEngine works immediately without waiting for backtest results.

4. **Fallback to heuristic scoring** - When backtest data is unavailable, the system falls back to strategy-regime alignment heuristics rather than returning no score.

## Deviations from Plan

None - plan executed as specified. The ScoringEngine already existed from earlier work, so this plan focused on adding tests and the Delta Lake integration.

## Issues Encountered

None - all tests pass successfully. Note: Pre-existing test failures in test_strategy_selection.py (expecting different strategy types) and test_portfolio_risk.py (import errors) are unrelated to this work.

## Success Criteria Verification

- [x] All applicable rules evaluated (not stopped at first match) - Tests verify `total_evaluated == rule_count`
- [x] Candidates ranked by composite score - Tests verify score sorting descending
- [x] Highest-scoring strategy returned - Tests verify `selected == candidates[0]`
- [x] All candidates logged for analysis - Score breakdown verified in tests
- [x] Backward compatible with existing DecisionEngine - Integration tests confirm both engines work

## Next Phase Readiness

- StrategyPerformanceTable ready for population by backtest results
- ScoringEngine ready for integration with entry workflow
- Phase 12-02 (Greeks Budget Pre-Filter) can use ScoringEngine for candidate evaluation
- Phase 12-04 (Backtesting Feedback Loop) will populate strategy_performance table

---
*Phase: 12-entry-manager-streamlining*
*Completed: 2026-02-08*

## Self-Check: PASSED

- [x] test_scoring_engine.py created with 15 tests
- [x] test_scoring_integration.py created with 5 tests
- [x] strategy_performance.py created with Delta Lake table
- [x] 12-01-SUMMARY.md created
- [x] Commit 4213750: scoring engine tests and strategy performance table
- [x] Commit 0b6f9f2: integration tests for ScoringEngine and DecisionEngine
