# V4 Skills Mapping - Quick Start Guide

**Purpose:** Systematically extract skills from V4 for V5
**Timeline:** 8-10 weeks for complete extraction
**Status:** Phase 1 - Inventory & Analysis

---

## Overview Documents Created

1. **V4_SKILLS_MAPPING_OBJECTIVES.md** - Complete 10-objective plan
2. **v4_skills_inventory.json** - Skills database (15 skills cataloged so far)
3. **SKILLS_TODO.md** - Original skills reference list

---

## Quick Start: 5 Steps to Map Skills

### Step 1: Pick a Module to Analyze

**Start with high-priority modules:**

```
✅ v4/utils/calculations.py       (Greeks, P&L, spreads)
✅ v4/execution/ib_connection.py  (Rate limiter, connection pool)
✅ v4/data/market_data.py         (Market data collector)
✅ v4/ml/optbinning_features.py   (WoE transformer)
✅ v4/strategies/strategy_builder.py (Strike selector)
```

### Step 2: Read the Source Code

```bash
# Example: Read Greeks calculator
cat v4/utils/calculations.py | head -120
```

**Document:**
- Function names
- Line ranges
- Dependencies (import statements)
- Complexity (LOC, cyclomatic complexity)
- Test coverage (look for tests/)

### Step 3: Add to Inventory

Edit `v4_skills_inventory.json`:

```json
{
  "id": "016",
  "name": "P&L Calculator",
  "source_file": "v4/utils/calculations.py",
  "line_range": "182-247",
  "functions": ["calculate_profit_loss()"],
  "category": "trading",
  "tier": "tier_3_medium",
  "dependencies": {
    "external": ["numpy"],
    "internal": ["Greeks Calculator"],
    "v4_specific": []
  },
  "status": "analyzed",
  "v5_location": "v5/skills/trading/pnl_calculator.py",
  "notes": "Options profit/loss calculations at expiration",
  "estimated_effort_hours": 2
}
```

### Step 4: Prioritize the Skill

**Tier Assignment Criteria:**

**Tier 1 (Critical):**
- Required for V5 MVP
- No alternatives available
- High business value

**Tier 2 (High):**
- Required for feature complete
- Can build MVP without it
- High complexity to rebuild

**Tier 3 (Medium):**
- Nice to have
- Medium complexity
- Can defer

**Tier 4 (Low):**
- Optional
- Low complexity
- Can rebuild from scratch

### Step 5: Plan Extraction Order

**Rule:** Extract dependencies first!

```
Example dependency chain:

1. Greeks Calculator (no deps) ✅ Extract first
2. Volatility Calculator (no deps) ✅ Extract in parallel
3. Spread Calculator (depends on Greeks) ⬜ Extract after #1
4. Iron Condor Builder (depends on Spread) ⬜ Extract after #3
```

---

## Current Inventory Status

**Total Skills Cataloged:** 15
**Status Distribution:**
- Pending Analysis: 15
- Analyzed: 0
- Extraction Planned: 0
- Extracted: 0
- Validated: 0

**Category Distribution:**
- Trading: 4 skills
- IB Integration: 5 skills
- ML Pipeline: 4 skills
- Data Collection: 1 skill
- Utility: 1 skill
- Strategy: 1 skill

**Tier Distribution:**
- Tier 1 (Critical): 5 skills
- Tier 2 (High): 8 skills
- Tier 3 (Medium): 2 skills
- Tier 4 (Low): 0 skills

---

## Phase 1: Complete Inventory (Week 1)

**Goal:** Catalog all 50+ V4 skills

**Tasks:**
- [ ] Analyze v4/utils/ (5 files) ⬜
- [ ] Analyze v4/execution/ (10 files) ⬜
- [ ] Analyze v4/data/ (5 files) ⬜
- [ ] Analyze v4/ml/ (13 files) ⬜
- [ ] Analyze v4/strategies/ (8 files) ⬜
- [ ] Analyze v4/risk/ (1 file) ⬜
- [ ] Analyze v4/scripts/ (20+ files) ⬜

**Deliverable:** Complete v4_skills_inventory.json with all skills

---

## Phase 2: Dependency Mapping (Week 2)

**Goal:** Map skill dependencies for extraction order

**Tasks:**
- [ ] Create dependency graph
- [ ] Identify circular dependencies
- [ ] Plan extraction order
- [ ] Document integration points

**Deliverable:** dependency_graph.md (Mermaid diagram)

---

## Phase 3: Extract Tier 1 Skills (Week 3-4)

**Skills to Extract:**

1. **Greeks Calculator** (2 hours)
   - Source: v4/utils/calculations.py:29-117
   - Target: v5/skills/trading/greeks_calculator.py
   - Dependencies: numpy, scipy

2. **Rate Limiter** (2 hours)
   - Source: v4/execution/ib_connection.py
   - Target: v5/skills/integration/rate_limiter.py
   - Dependencies: asyncio

3. **Connection Pool Manager** (4 hours)
   - Source: v4/execution/connection_pool.py
   - Target: v5/skills/integration/connection_pool.py
   - Dependencies: ib_async, Rate Limiter

4. **Strike Selector** (3 hours)
   - Source: v4/strategies/strategy_builder.py:45-103
   - Target: v5/skills/trading/strike_selector.py
   - Dependencies: numpy, Greeks Calculator

5. **Market Data Collector** (6 hours)
   - Source: v4/data/market_data.py
   - Target: v5/skills/data/market_data_collector.py
   - Dependencies: ib_async, Connection Pool, Rate Limiter

**Total Effort:** ~17 hours (2-3 days)

**Milestone:** V5 can connect to IB and fetch market data

---

## Phase 4: Extract Tier 2 Skills (Week 5-6)

**Skills to Extract:**
1. WoE Transformer (8 hours)
2. Order Executor (10 hours)
3. Feature Engineering (8 hours)
4. Position Monitor (5 hours)
5. Order Validator (3 hours)
6. Inference Engine (4 hours)
7. Spread Calculator (4 hours)
8. Model Trainer (12 hours)

**Total Effort:** ~54 hours (1 week)

**Milestone:** V5 has ML pipeline and order execution

---

## Validation Checklist

Before marking a skill as **extracted**, verify:

- [ ] Code extracted to v5/skills/[category]/[skill].py
- [ ] No V4-specific dependencies remain
- [ ] Uses V5 interfaces (Delta Lake, V5 config)
- [ ] Has docstrings with examples
- [ ] Has unit tests (>80% coverage)
- [ ] Tests pass
- [ ] Documented in SKILLS_TODO.md
- [ ] Added to V5 skills registry

---

## Extraction Template

```python
"""
V5 Skill: [Skill Name]

Extracted from: v4/[module]/[file].py
Extraction date: [YYYY-MM-DD]
Extracted by: [Name]

Description:
[What this skill does]

Dependencies:
- [List dependencies]

Usage:
```python
# Example usage
from v5.skills.[category].[skill] import [function]

result = [function](...)
```
"""

import [dependencies]

def [function](...) -> ...:
    """
    [Function description]

    Args:
        [param]: [description]

    Returns:
        [type]: [description]

    Examples:
        >>> [function](...)
        [expected output]
    """
    pass
```

---

## Progress Tracking

**Current Phase:** Phase 1 - Inventory & Analysis

**Progress:**
- Objectives defined: ✅ 10/10
- Skills cataloged: 🟡 15/50+ (30%)
- Dependencies mapped: ⬜ 0/50
- Tier 1 extracted: ⬜ 0/5
- Tier 2 extracted: ⬜ 0/8
- Tier 3 extracted: ⬜ 0/2

**Next Action:** Analyze v4/utils/validators.py

---

## Commands

**Analyze a V4 module:**
```bash
# List functions in a file
grep -n "^def " v4/utils/calculations.py

# Count lines of code
wc -l v4/utils/calculations.py

# Find test files
find v4 -name "*test*calculations*" -type f
```

**Update inventory:**
```bash
# Edit inventory
vim v4_skills_inventory.json

# Validate JSON
python -m json.tool v4_skills_inventory.json

# Count skills by category
jq '.skills | group_by(.category) | map({category: .[0].category, count: length})' v4_skills_inventory.json
```

**Generate dependency graph:**
```bash
# Install graphviz
sudo apt-get install graphviz

# Generate from inventory (TODO: create script)
python scripts/generate_dependency_graph.py v4_skills_inventory.json > deps.dot
dot -Tpng deps.dot -o dependency_graph.png
```

---

## Resources

**Documents:**
- V4_SKILLS_MAPPING_OBJECTIVES.md - Full objectives plan
- v4_skills_inventory.json - Skills database
- SKILLS_TODO.md - Original skills list
- .planning/PROJECT.md - V5 project rules

**V4 Reference:**
- v4/ - Archived V4 codebase
- v4/README.md - V4 documentation
- v4/STRATEGIES_GUIDE.md - Strategy documentation

**V5 Context:**
- v5/README.md - V5 documentation
- .planning/archive/v4-milestone/ - V4 planning archive

---

## FAQ

**Q: How do I know if a skill is worth extracting?**
A: Use the Tier criteria:
- Tier 1: Required for MVP, no alternatives
- Tier 2: High value, complex to rebuild
- Tier 3: Nice to have
- Tier 4: Optional

**Q: What if V4 code has V4-specific dependencies?**
A:
1. Identify the dependency (e.g., SQLite, V4 config)
2. Design V5 interface (e.g., Delta Lake, V5 config)
3. Extract the core logic (pure functions)
4. Add adapter layer for V5 interfaces

**Q: Should I extract tests too?**
A: Yes! Extract or rewrite tests for V5:
1. Copy test from V4
2. Update imports for V5
3. Mock V4 dependencies
4. Add V5-specific tests

**Q: How long does extraction take?**
A: Varies by complexity:
- Low complexity: 1-2 hours
- Medium complexity: 3-5 hours
- High complexity: 6-12 hours

**Q: What if I find a bug in V4 code?**
A:
1. Document the bug in inventory notes
2. Fix bug during extraction
3. Add test case for the bug
4. Update V4 if still in use (unlikely)

---

## Success Criteria

Phase 1 complete when:
- ✅ All V4 modules analyzed
- ✅ All skills cataloged in inventory
- ✅ All skills categorized by domain
- ✅ All skills prioritized by tier
- ✅ JSON inventory validated

Phase 2 complete when:
- ✅ Dependency graph created
- ✅ Extraction order planned
- ✅ Integration points documented

Phase 3 complete when:
- ✅ All Tier 1 skills extracted
- ✅ All Tier 1 skills tested
- ✅ All Tier 1 skills validated

**Overall Success:** All 50+ V4 skills cataloged, prioritized, and ready for extraction
