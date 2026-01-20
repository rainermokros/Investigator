# V4 to V5 Skills Mapping - Objectives Plan

**Date:** 2026-01-17
**Purpose:** Systematically map all V4 skills for extraction into V5
**Approach:** Comprehensive audit → Categorize → Prioritize → Extract

---

## Objective 1: Complete V4 Codebase Audit

**Goal:** Identify all reusable skills across V4 modules

**Tasks:**
1. ✅ List all Python files in V4 (done: 57 core modules)
2. ⬜ Analyze each module for skill extraction potential
3. ⬜ Document dependencies between modules
4. ⬜ Identify pure functions vs coupled code
5. ⬜ Catalog existing tests for each skill

**Deliverable:** Complete inventory of V4 skills with metadata

**Output Format:**
```markdown
| Module | File | Functions | Dependencies | Test Coverage | Extractable |
|--------|------|-----------|--------------|---------------|-------------|
```

---

## Objective 2: Categorize Skills by Domain

**Goal:** Organize skills into logical domains for V5

**Categories:**

### A. Trading & Options Skills
**Source:** `v4/strategies/`, `v4/utils/calculations.py`

**Skills to Map:**
- ⬜ Greeks Calculator (delta, gamma, theta, vega, rho)
- ⬜ Strike Selector (delta-based selection)
- ⬜ Spread Calculator (iron condor, call/put spreads)
- ⬜ P&L Calculator (profit/loss at expiration)
- ⬜ Breakeven Calculator
- ⬜ Margin Estimator
- ⬜ Position Sizing Calculator
- ⬜ Expiration Date Management
- ⬜ DTE (Days to Expiration) Calculations

### B. IB Integration Skills
**Source:** `v4/execution/`

**Skills to Map:**
- ⬜ Rate Limiter (token bucket algorithm)
- ⬜ Connection Pool Manager
- ⬜ Order Validator (pre-flight checks)
- ⬜ Order Executor (transactional execution)
- ⬜ Order Monitor (fill monitoring)
- ⬜ Position Monitor (real-time tracking)
- ⬜ Assignment Monitor (option assignment detection)
- ⬜ Retry Helper (exponential backoff)
- ⬜ Error Handler (IB error codes)
- ⬜ Market Data Fetcher (option chains, Greeks)

### C. ML Pipeline Skills
**Source:** `v4/ml/`

**Skills to Map:**
- ⬜ Feature Engineering (technical indicators)
- ⬜ WoE Transformer (OptBinning)
- ⬜ Feature Selector (IV-based selection)
- ⬜ Model Trainer (XGBoost + LR hybrid)
- ⬜ Model Validator (cross-validation)
- ⬜ Inference Engine (production predictions)
- ⬜ Model Drift Tracker
- ⬜ Target Generator (label creation)

### D. Data Collection Skills
**Source:** `v4/data/`

**Skills to Map:**
- ⬜ Market Data Collector (IB API)
- ⬜ Option Chain Fetcher
- ⬜ Portfolio Data Manager
- ⬜ Strategy Logger (trade history)
- ⬜ Data Validator (quality checks)
- ⬜ Data Storage Interface (SQLite → Delta Lake adapter)

### E. Risk Management Skills
**Source:** `v4/risk/`, `v4/execution/risk_manager.py`

**Skills to Map:**
- ⬜ Position Risk Calculator
- ⬜ Portfolio Risk Calculator
- ⬜ Greeks Exposure Calculator
- ⬜ Drawdown Monitor
- ⬜ Stop Loss Calculator
- ⬜ Take Profit Calculator
- ⬜ Margin Usage Monitor

### F. Utility Skills
**Source:** `v4/utils/`

**Skills to Map:**
- ⬜ Volatility Calculator (historical, implied)
- ⬜ Formatters (price, percentage, Greeks)
- ⬜ Validators (input validation)
- ⬜ Error Handlers (custom exceptions)
- ⬜ Logger Setup (structured logging)

### G. Strategy Skills
**Source:** `v4/strategies/`

**Skills to Map:**
- ⬜ Iron Condor Strategy Builder
- ⬜ Call Spread Strategy Builder
- ⬜ Put Spread Strategy Builder
- ⬜ Wheel Strategy Builder
- ⬜ Base Strategy Interface
- ⬜ Strategy Router (selection logic)
- ⬜ Strategy Executor (orchestration)

---

## Objective 3: Prioritize Skills for V5

**Goal:** Rank skills by business value and V5 requirements

**Prioritization Criteria:**

### Tier 1: Critical (Extract First)
**Required for V5 MVP:**
- Market Data Collector (IB integration)
- Rate Limiter (IB API compliance)
- Greeks Calculator (options pricing)
- Strike Selector (strategy construction)
- Connection Pool Manager (reliability)

### Tier 2: High (Extract Soon)
**Required for V5 feature complete:**
- Order Executor (transactional execution)
- WoE Transformer (ML features)
- Feature Engineering (ML pipeline)
- Option Chain Fetcher (data collection)
- Position Monitor (risk management)

### Tier 3: Medium (Extract Later)
**Nice to have:**
- P&L Calculator (analytics)
- Margin Estimator (risk limits)
- Volatility Calculator (indicators)
- Strategy Builders (iron condor, spreads)
- Model Trainer (ML models)

### Tier 4: Low (Extract As Needed)
**Optional / Can be deferred:**
- Dashboard components (V4-specific UI)
- Formatters (cosmetic)
- Legacy validators (replaced by Delta Lake)
- Strategy Router (V4-specific logic)

**Deliverable:** Ranked skills list with tier assignments

---

## Objective 4: Define Skill Transfer Specifications

**Goal:** Create extraction template for each skill

**Template:**
```markdown
# Skill: [Name]

## Source
- **File:** `v4/[module]/[file].py`
- **Lines:** [Start]-[End]
- **Functions/Classes:** [List]
- **Dependencies:** [Internal] [External]

## Extraction Plan
1. Extract function/class from V4
2. Remove V4-specific dependencies (SQLite, V4 config)
3. Add V5-specific interfaces (Delta Lake, V5 config)
4. Write unit tests
5. Document usage

## V5 Integration
- **Target:** `v5/skills/[domain]/[skill_name].py`
- **Dependencies:** [List V5 deps]
- **Tests:** `v5/skills/[domain]/tests/test_[skill_name].py`

## Validation
- [ ] Extracted code runs independently
- [ ] All tests pass
- [ ] No V4 dependencies remain
- [ ] Documented with examples
```

**Deliverable:** Skill transfer spec for each Tier 1 & 2 skill

---

## Objective 5: Create Skills Transfer Timeline

**Goal:** Plan extraction sequence

### Phase 1: Foundation (Week 1-2)
**Skills:**
1. Market Data Collector
2. Rate Limiter
3. Connection Pool Manager
4. Greeks Calculator
5. Error Handlers

**Milestone:** V5 can connect to IB and fetch market data

### Phase 2: Data Layer (Week 3-4)
**Skills:**
1. Option Chain Fetcher
2. Data Validator
3. Volatility Calculator
4. Feature Engineering
5. WoE Transformer

**Milestone:** V5 can collect and prepare data for ML

### Phase 3: Trading Logic (Week 5-6)
**Skills:**
1. Strike Selector
2. Spread Calculator
3. Order Executor
4. Order Monitor
5. Position Monitor

**Milestone:** V5 can execute trades

### Phase 4: ML Pipeline (Week 7-8)
**Skills:**
1. Model Trainer
2. Inference Engine
3. Model Drift Tracker
4. Strategy Builders

**Milestone:** V5 has ML-driven trading

**Deliverable:** Gantt chart or timeline document

---

## Objective 6: Document Skill Dependencies

**Goal:** Map dependency graph for extraction order

**Example:**
```
Greeks Calculator (no deps)
  ↓
Spread Calculator (depends on Greeks)
  ↓
Iron Condor Builder (depends on Spread Calculator)
  ↓
Strategy Executor (depends on Iron Condor Builder)
```

**Deliverable:** Dependency graph (Mermaid diagram or DOT)

---

## Objective 7: Define V5 Architecture for Skills

**Goal:** Design skill integration architecture

**Questions:**
1. How do skills load configuration? (V5 config system)
2. How do skills log? (V5 logging framework)
3. How do skills handle errors? (V5 error handling)
4. How do skills access storage? (Delta Lake interface)
5. How do skills connect to IB? (ib_async wrapper)

**Deliverable:** V5 skill architecture document

---

## Objective 8: Create Validation Checklist

**Goal:** Ensure skill quality before extraction

**Checklist:**
- [ ] Skill has no V4-specific dependencies
- [ ] Skill has unit tests (>80% coverage)
- [ ] Skill has documentation (docstrings, examples)
- [ ] Skill has type hints (Python 3.11)
- [ ] Skill follows V5 project rules
- [ ] Skill is pure function (no side effects) OR documented side effects
- [ ] Skill handles errors appropriately
- [ ] Skill is performant (benchmarked if needed)

**Deliverable:** Skills validation checklist

---

## Objective 9: Build Skills Inventory Database

**Goal:** Create searchable database of V4 skills

**Schema:**
```python
{
  "skill_name": "Greeks Calculator",
  "source_file": "v4/utils/calculations.py",
  "line_range": "29-117",
  "category": "Trading",
  "tier": 1,
  "dependencies": ["numpy", "scipy"],
  "test_coverage": 0.85,
  "complexity": "Medium",
  "status": "Pending Extraction",
  "v5_location": "v5/skills/trading/greeks_calculator.py",
  "notes": "Pure functions, well-tested"
}
```

**Deliverable:** JSON file with all V4 skills metadata

---

## Objective 10: Create Skills Transfer Execution Plan

**Goal:** Document step-by-step extraction process

**Process:**
1. Select skill from inventory (by tier)
2. Read source code in V4
3. Identify dependencies
4. Extract function/class
5. Remove V4-specific code
6. Add V5 interfaces
7. Write tests (if not exist)
8. Document usage
9. Validate against checklist
10. Mark as complete

**Deliverable:** Skills transfer playbook

---

## Summary: Objectives Hierarchy

### Immediate (This Week)
1. ✅ Objective 1: Complete V4 codebase audit
2. ⬜ Objective 2: Categorize skills by domain
3. ⬜ Objective 3: Prioritize skills for V5

### Short-term (Next 2 Weeks)
4. ⬜ Objective 4: Define skill transfer specifications
5. ⬜ Objective 6: Document skill dependencies
6. ⬜ Objective 9: Build skills inventory database

### Medium-term (Month 1)
7. ⬜ Objective 7: Define V5 architecture for skills
8. ⬜ Objective 8: Create validation checklist
9. ⬜ Objective 10: Create transfer execution plan

### Long-term (Ongoing)
10. ⬜ Objective 5: Execute skills transfer timeline

---

## Next Actions

**To start skills mapping:**

1. **Read V4 modules systematically** - Start with `/v4/utils/calculations.py`
2. **Document each function** - Name, purpose, dependencies, complexity
3. **Create inventory** - Add to skills database (Objective 9)
4. **Categorize** - Assign domain (Objective 2)
5. **Prioritize** - Assign tier (Objective 3)

**First Skill to Extract:** Greeks Calculator (v4/utils/calculations.py:29-117)

---

## Success Criteria

Skills mapping is complete when:
- ✅ All 57 V4 modules analyzed
- ✅ All skills categorized by domain
- ✅ All skills prioritized by tier
- ✅ Skills inventory database created
- ✅ Dependency graph documented
- ✅ Transfer specifications written for Tier 1 skills
- ✅ V5 architecture defined for skills
- ✅ Validation checklist created
- ✅ Execution plan documented

**Status:** ⬜ Not Started | 🟡 In Progress | ✅ Complete
