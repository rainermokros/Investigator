# V5 Trading Bot - Skills TODO List

**Date:** 2026-01-17
**Status:** Reference List - Extract AS NEEDED, not all at once

---

## Overview

This document lists all skills that should be extracted from V4 for reuse in V5.
**Extract skills only when you need them** - do not extract all at once.

---

## Trading Skills (TODO)

| Skill | Source File | Description | Priority |
|-------|-------------|-------------|----------|
| Greeks Calculator | `v4/utils/calculations.py:29-117` | Black-Scholes Greeks (delta, gamma, theta, vega) | Medium |
| Strike Selector | `v4/strategies/strategy_builder.py:45-103` | Delta-based strike selection | High |
| Margin Calculator | `v4/dashboard/components/strategy_planner.py` | Margin estimation for strategies | Medium |
| P&L Calculator | `v4/utils/calculations.py:182-247` | Profit/loss calculations | Low |

---

## ML Pipeline Skills (TODO)

| Skill | Source File | Description | Priority |
|-------|-------------|-------------|----------|
| WoE Transformer | `v4/ml/optbinning_features.py` | OptBinning WoE transformation | High |
| Model Trainer | `v4/ml/train_hybrid_models.py` | XGBoost + LR hybrid training | High |
| Feature Builder | V4 feature engineering scripts | Technical/IV/HV features | Medium |
| Inference Engine | `v4/ml/production_inference.py` | Model loading and prediction | Medium |

---

## IB Integration Skills (TODO)

| Skill | Source File | Description | Priority |
|-------|-------------|-------------|----------|
| Rate Limiter | `v4/execution/ib_connection.py` | Token bucket rate limiting | High |
| Order Executor | `v4/execution/transactional_executor.py` | OCA groups, fill monitoring | High |
| Connection Manager | `v4/execution/ib_connection.py` | IB connection pooling | Medium |

---

## How to Use This TODO List

### When You Need a Skill

1. **Pick from the list** - Choose the skill you need (by priority)
2. **Extract the skill** - Create standalone module from V4 source
3. **Test the skill** - Verify it works independently
4. **Check off the list** - Mark as complete in this document

### Example: Extracting Greeks Calculator

```python
# V4 source: v4/utils/calculations.py:29-117
# V5 target: v5/skills/trading/greeks_calculator.py

# 1. Read V4 source
# 2. Extract the calculate_greeks function
# 3. Create V5 skill module
# 4. Test with sample data
# 5. Mark as complete in this document
```

---

## Critical Files for Extraction

### Top 5 V4 Files to Extract From

1. **`v4/utils/calculations.py`**
   - Lines 29-117: Black-Scholes Greeks
   - Extract to: `v5/skills/trading/greeks_calculator.py`

2. **`v4/strategies/strategy_builder.py`**
   - Lines 45-103: Delta-based strike selection
   - Extract to: `v5/skills/trading/strike_selector.py`

3. **`v4/ml/optbinning_features.py`**
   - WoE transformation with OptBinning
   - Extract to: `v5/skills/ml_pipeline/woe_transformer.py`

4. **`v4/ml/train_hybrid_models.py`**
   - XGBoost + LR hybrid training
   - Extract to: `v5/skills/ml_pipeline/model_trainer.py`

5. **`v4/execution/ib_connection.py`**
   - Rate limiter implementation
   - Extract to: `v5/skills/integration/rate_limiter.py`

---

## Status Tracking

### Completed Skills

*None yet - skills will be extracted as needed*

### In Progress

*None yet*

### Pending

All skills listed above are pending extraction.

---

## Notes

- **Extract AS NEEDED** - Do not extract all skills at once
- **Test each skill** - Verify it works independently
- **Pure functions** - Design skills as pure functions for reusability
- **No V4 dependencies** - Skills should work standalone
