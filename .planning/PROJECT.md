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

## Scope

### Active (Current Phase)
- [x] Archive V4 milestone
- [x] Define project rules
- [ ] Design V5 architecture (deferred)
- [ ] Implement V5 (deferred)

### Out of Scope
- V4 code migration (not copying V4)
- Architecture decisions (deferred)
- Implementation (deferred)

## Context

**V4 Status:**
- 80% complete, 21/24 plans done
- Proven strategies, ML pipeline, IB integration
- SQLite storage (V5 will use Delta Lake)

**V5 Focus:**
- Extract V4 expertise into skills
- Design new architecture later
- Delta Lake storage (not SQLite)

## Storage Migration

| V4 | V5 |
|----|----|
| SQLite | Delta Lake |
| Single database | Lakehouse architecture |
| Tables | Parquet files |
| SQL queries | DataFrame operations |
