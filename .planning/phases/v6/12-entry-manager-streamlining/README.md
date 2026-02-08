# Phase 12: Entry Manager - Strategy Builder Streamlining

## Overview

**Goal:** Streamline the Entry Manager - Strategy Builder system by replacing "First-Wins" logic with a **Scoring & Ranking Engine**, adding **Greeks Budget Pre-Filter**, implementing a **Market Stress Gatekeeper**, and creating a **Backtesting Feedback Loop**.

**Current State:** Architecturally sound but operationally fragile due to "Rule Explosion" and "First-Wins" semantics.

**Duration Estimate:** 5-6 hours (4 plans)

---

## Phase Summary

This phase addresses the core architectural limitations identified in the Entry Manager - Strategy Builder analysis:

### Problem Statement
1. **"First-Wins" Logic** - Priority queue stops at first valid rule, potentially missing better strategies
2. **Safety Gaps** - Builders don't check "Greeks Budget" until after construction
3. **Missing Gatekeeper** - Derived stats used within rules, not as central filter
4. **No Feedback Loop** - Variance analysis data exists but not used for tuning

### Solution Approach
1. **Scoring & Ranking Engine** - Evaluate all applicable rules, score by EV and portfolio fit
2. **Greeks Budget Pre-Filter** - Check remaining capacity before building strategies
3. **Market Stress Gatekeeper** - Central stress detector that blocks unsafe strategies
4. **Backtesting Feedback Loop** - Auto-tune parameters based on historical performance

---

## Plans

| Plan | Title | Duration | Status |
|------|-------|----------|--------|
| 12-01 | Scoring & Ranking Engine | 1-2 hours | Pending |
| 12-02 | Greeks Budget Pre-Filter | 1 hour | Pending |
| 12-03 | Market Stress Gatekeeper | 2 hours | Pending |
| 12-04 | Backtesting Feedback Loop | 1.5 hours | Pending |

---

## Success Criteria

### Phase-Level
- [ ] DecisionEngine uses scoring instead of first-wins
- [ ] Budget checked before strategy construction
- [ ] Gatekeeper blocks unsafe strategies during stress
- [ ] Parameters auto-tuned from historical data

### System-Level
- [ ] No naked short risk (atomic execution)
- [ ] Better strategy selection (highest EV)
- [ ] Reduced rejected trades (pre-filtering)
- [ ] Continuous improvement (feedback loop)

---

## Dependencies

**Within Phase:**
- Plan 12-02 depends on uncommitted entry.py changes (commit first)
- Plan 12-04 depends on executions table (create during implementation)

**External:**
- `v6/src/v6/strategy_builder/decision_engine/portfolio_risk.py`
- `v6/src/v6/risk_manager/trading_workflows/entry.py` (uncommitted changes)
- Delta Lake `backtest_results` table (Phase 11)
- Delta Lake `futures_snapshots` table (Phase 8)

---

## Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Scoring complexity increases latency | Medium | Cache scores, async evaluation |
| Gatekeeper blocks all trades in stress | High | Manual override, alert on mode change |
| Feedback loop overfits to past data | Medium | Minimum sample size, confidence intervals |

---

## Next Steps

1. **Commit uncommitted entry.py changes** (portfolio risk integration)
2. **Execute Plan 12-01** (Scoring & Ranking Engine)
3. **Execute Plan 12-02** (Greeks Budget Pre-Filter)
4. **Execute Plan 12-03** (Market Stress Gatekeeper)
5. **Execute Plan 12-04** (Backtesting Feedback Loop)
6. **Update ROADMAP.md and STATE.md**

---

## Files Created

```
.planning/phases/v6/12-entry-manager-streamlining/
├── README.md (this file)
├── 12-CONTEXT.md (context and vision)
├── 12-01-PLAN.md (Scoring & Ranking Engine)
├── 12-02-PLAN.md (Greeks Budget Pre-Filter)
├── 12-03-PLAN.md (Market Stress Gatekeeper)
└── 12-04-PLAN.md (Backtesting Feedback Loop)
```

---

## References

- Current Decision Engine: `v6/src/v6/strategy_builder/decision_engine/engine.py`
- Entry Workflow: `v6/src/v6/risk_manager/trading_workflows/entry.py`
- Portfolio Risk Calculator: `v6/src/v6/strategy_builder/decision_engine/portfolio_risk.py`
- Phase 11.5 (Spread Integrity): `.planning/phases/v6/11.5-spread-integrity/`
