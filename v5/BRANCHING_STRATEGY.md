# V5 Fix Branching Strategy

**Date:** 2026-01-19
**Purpose:** Organized approach to fixing V5 issues
**Timeline:** 5 weeks

---

## Branch Strategy Overview

```
main (production)
├── fix/phase1-security-validation (Week 1) ✅ READY
│   └── quick-wins (6 fixes, 30 min)
│
├── fix/phase2-critical-bugs (Week 2)
│   ├── remove-v4-dependencies
│   ├── delta-lake-atomic-updates
│   ├── connection-state-locking
│   └── complete-incomplete-features
│
├── fix/phase3-reliability (Week 3)
│   ├── circuit-breaker
│   ├── market-calendar-validation
│   ├── fill-verification
│   └── retry-with-backoff
│
├── fix/phase4-performance (Week 4)
│   ├── optimize-feature-calculations
│   ├── delta-lake-z-ordering
│   └── query-caching
│
└── fix/phase5-testing-docs (Week 5)
    ├── integration-tests
    ├── api-documentation
    └── deployment-guide
```

---

## Phase 1: Security & Validation ✅ READY

**Branch:** `fix/phase1-security-validation`
**Timeline:** Week 1
**Quick Wins:** 6 fixes, 30 minutes

### Changes

| File | Change | Time | Risk |
|------|--------|------|------|
| `.env.example` | Create template | 2 min | Low |
| `constants.py` | Add env var imports | 5 min | Low |
| `run_caretaker.py` | Call validate_config() | 5 min | Low |
| `execution_engine.py` | Remove V4 import | 2 min | Low |
| `strategy_repository.py` | Add symbol validation | 10 min | Low |
| `caretaker_config.py` | Add delta limits | 5 min | Low |
| `models.py` | Add enum validation | 5 min | Low |

### Branch Commands

```bash
# Create branch
git checkout -b fix/phase1-security-validation

# Apply quick wins
# (See QUICK_WINS.md for detailed steps)

# Commit
git add .
git commit -m "fix(phase1): security and validation improvements

- Add .env.example template for credentials
- Move IB config to environment variables
- Enable configuration validation at startup
- Remove V4 dependency from execution engine
- Add symbol whitelist validation
- Move delta limits to configuration
- Add enum validation with error handling

Closes: #security-1, #security-2, #arch-1
Related: QUICK_WINS.md

Co-Authored-By: Claude Sonnet 4.5 <noreply@anthropic.com>"
```

---

## Phase 2: Critical Bugs

**Branch:** `fix/phase2-critical-bugs`
**Timeline:** Week 2

### Sub-branches

1. **`fix/phase2-1-remove-v4-dependencies`**
   - Remove all V4 imports
   - Complete V5 migration

2. **`fix/phase2-2-delta-lake-atomic-updates`**
   - Fix race condition in strategy_repository
   - Implement atomic swap pattern

3. **`fix/phase2-3-connection-state-locking`**
   - Add RLock to ib_connection
   - Fix heartbeat race condition

4. **`fix/phase2-4-complete-incomplete-features`**
   - Implement IV crush rule
   - Add confidence calculation
   - Fix delta limits

### Branch Commands

```bash
# Main phase 2 branch
git checkout -b fix/phase2-critical-bugs

# Create sub-branches
git checkout -b fix/phase2-1-remove-v4-dependencies
# Apply fixes...
git commit -m "fix(phase2-1): remove all V4 dependencies"

git checkout -b fix/phase2-2-delta-lake-atomic-updates
# Apply fixes...
git commit -m "fix(phase2-2): implement atomic Delta Lake updates"

# Merge sub-branches to phase2
git checkout fix/phase2-critical-bugs
git merge fix/phase2-1-remove-v4-dependencies
git merge fix/phase2-2-delta-lake-atomic-updates
# ... merge all
```

---

## Phase 3: Reliability

**Branch:** `fix/phase3-reliability`
**Timeline:** Week 3

### Sub-branches

1. **`fix/phase3-1-circuit-breaker`**
   - Create circuit_breaker.py
   - Integrate into ib_connection

2. **`fix/phase3-2-market-calendar`**
   - Add trading_calendar.py
   - Validate before operations

3. **`fix/phase3-3-fill-verification`**
   - Add fill verification logic
   - Timeout handling

4. **`fix/phase3-4-retry-with-backoff`**
   - Implement retry decorator
   - Add to all IB calls

---

## Phase 4: Performance

**Branch:** `fix/phase4-performance`
**Timeline:** Week 4`

### Sub-branches

1. **`fix/phase4-1-optimize-features`**
   - Vectorize calculations
   - Use Polars rolling ops

2. **`fix/phase4-2-delta-lake-optimization`**
   - Add Z-ordering
   - Configure partitions

3. **`fix/phase4-3-caching`**
   - Implement query cache
   - Cache IB responses

---

## Phase 5: Testing & Documentation

**Branch:** `fix/phase5-testing-docs`
**Timeline:** Week 5

### Sub-branches

1. **`fix/phase5-1-integration-tests`**
   - Create test suite
   - IB API mocking

2. **`fix/phase5-2-api-documentation`**
   - Generate API docs
   - Create examples

3. **`fix/phase5-3-deployment-guide`**
   - Write deployment procedures
   - Create runbooks

---

## Git Workflow

### For Each Phase

```bash
# 1. Start phase branch
git checkout main
git checkout -b fix/phaseX-name

# 2. Create sub-branches if needed
git checkout -b fix/phaseX-1-subtask-name

# 3. Apply fixes
# (edit files)

# 4. Commit changes
git add .
git commit -m "fix(phaseX-Y): description"

# 5. If sub-branch, merge back to phase
git checkout fix/phaseX-name
git merge fix/phaseX-1-subtask-name

# 6. Test thoroughly
python -m pytest v5/tests/ -v

# 7. Merge to main when ready
git checkout main
git merge fix/phaseX-name --no-ff

# 8. Push to remote
git push origin fix/phaseX-name
```

---

## Phase 1: Start Now

Let me create the first branch and apply the quick wins:

```bash
# Start Phase 1
git checkout -b fix/phase1-security-validation

# Apply fixes from QUICK_WINS.md
# (I will execute these)
```