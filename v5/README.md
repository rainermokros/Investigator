# V5 Trading Bot

## What This Is

Next-generation automated options trading system for ETFs using ML predictions.
High performance, fault tolerant data collection from Interactive Brokers.

## Core Value

> Reliable, fault-tolerant data collection with error recovery

## Project Rules (Fixed)

1. **Python 3.11** - All code uses Python 3.11 features
2. **Interactive Brokers** - Only source of market data
3. **ib_async** - Local IB connection library
4. **Delta Lake** - Local storage (lakehouse architecture)
5. **Fault Tolerance** - High performance, error recovering
6. **Custom Collectors** - Functions define what to collect

## Status

**Current Phase:** Initial Setup (Complete)
- [x] Archive V4 milestone
- [x] Define project rules
- [ ] Design V5 architecture (deferred)
- [ ] Implement V5 (deferred)

## Directory Structure

```
v5/
├── skills/           # Extracted skills from V4 (created as needed)
│   ├── trading/      # Trading-related skills
│   ├── ml_pipeline/  # ML pipeline skills
│   └── integration/  # IB integration skills
└── README.md         # This file
```

## Skills TODO List

See `/home/bigballs/project/bot/SKILLS_TODO.md` for the complete list of skills to extract from V4.

**Key Principle:** Extract skills AS NEEDED, not all at once.

## Storage Migration

| V4 | V5 |
|----|----|
| SQLite | Delta Lake |
| Single database | Lakehouse architecture |
| Tables | Parquet files |
| SQL queries | DataFrame operations |

## Context

**V4 Status:**
- 80% complete, 21/24 plans done
- Proven strategies, ML pipeline, IB integration
- SQLite storage (archived in `.planning/archive/v4-milestone/`)

**V5 Focus:**
- Extract V4 expertise into skills (see SKILLS_TODO.md)
- Design new architecture later (deferred)
- Delta Lake storage (not SQLite)

## Next Steps

1. **When you need a skill** - Pick from SKILLS_TODO.md
2. **Extract the skill** - Create standalone module from V4
3. **Test the skill** - Verify it works independently
4. **Design architecture** - When you're ready to start building
5. **Implement V5** - After architecture is designed

## Documentation

- **Project Rules:** `.planning/PROJECT.md`
- **Skills TODO:** `SKILLS_TODO.md` (in project root)
- **V4 Archive:** `.planning/archive/v4-milestone/`
