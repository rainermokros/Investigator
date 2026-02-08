# Phase 12: Entry Manager - Strategy Builder Streamlining

## Context

### Current State

The Entry Manager - Strategy Builder system is **architecturally sound** but **operationally fragile** due to two core issues:

1. **"Rule Explosion"**: 6 priority levels × 2 regime types = 12 rule paths with complex branching
2. **"First-Wins" Logic**: Priority queue stops at first valid rule, potentially missing better strategies

### Recent Progress

| Component | Status |
|-----------|--------|
| Spread Integrity (Phase 11.5) | Exit rules reduced from 13 → 6 (-54%) |
| Portfolio Risk Integration | Partially implemented (uncommitted entry.py) |
| Prediction Tracking | Partially implemented (uncommitted entry.py) |
| Atomic Order Execution | Implemented (OCA groups for bracket orders) |

### Problem Statement

**"First-Wins" Semantics Issues:**
- Priority 1 rules execute before Priority 6, even if Priority 6 has better EV
- No scoring or ranking of candidate strategies
- System stops evaluating after first match

**Safety Gaps:**
- Builders don't check "Greeks Budget" until after construction
- No pre-filtering based on available risk capacity
- Derived stats used within rules, not as gatekeeper

**Missing Feedback Loop:**
- Variance analysis data exists but not used for tuning
- No automatic adjustment of tolerances based on slippage
- No regime-aware strategy filtering

---

## Architectural Vision

### Shift from Priority Queue → Scoring & Ranking

**Current Path:**
```
Market Data → Rule Engine (Priority 1-6) → Build Strategy → Execute
                     ↓ (stop at first match)
```

**Proposed Path:**
```
Market Data → Greeks Budget Pre-Filter → Scoring Engine → Best Strategy → Execute
                              ↓                    ↓
                         (capacity check)    (rank all candidates)
```

---

## Success Criteria

1. **Scoring & Ranking**: All applicable rules evaluated, scored by EV and portfolio fit
2. **Greeks Budget Pre-Filter**: Strategy builder queries remaining capacity before construction
3. **Atomic Safety**: Minimum margin & net-delta check BEFORE any leg proposed
4. **Gatekeeper**: Market Stress Index blocks unsafe strategies automatically
5. **Feedback Loop**: Delta Lake variance data tunes tolerances automatically

---

## References

- Current Decision Engine: `v6/src/v6/strategy_builder/decision_engine/engine.py`
- Entry Workflow: `v6/src/v6/risk_manager/trading_workflows/entry.py`
- Phase 11.5 Summary: `.planning/phases/v6/11.5-spread-integrity/`
- Portfolio Risk Calculator: `v6/src/v6/strategy_builder/decision_engine/portfolio_risk.py`
