# Roadmap: V6 Trading Bot

## Overview

Build a next-generation automated options trading system for 70+ ETFs using ML predictions and fault-tolerant Delta Lake storage. V6 includes futures data collection (ES/NQ/RTY) as leading indicators, real-time dashboard monitoring, and performance optimizations for time-series queries.

**Journey:** V4 Analysis → V6 Enhancement → Future Development

## Domain Expertise

- ~/.claude/skills/expertise/ib-async-api/SKILL.md (IB connection library, patterns, error handling)
- ~/.claude/skills/expertise/ib-data/SKILL.md (IB data collection, historical data, market data)
- ~/.claude/skills/expertise/ib-order-manager/SKILL.md (IB order execution, bracket orders, OCA patterns)
- ~/.claude/skills/expertise/position-manager/SKILL.md (Position tracking, Greeks, P&L management)
- ~/.claude/skills/expertise/quant-options/SKILL.md (Options strategies, Greeks, risk management)
- ~/.claude/skills/expertise/delta-lake-lakehouse/SKILL.md (Delta Lake storage, lakehouse architecture, Parquet files)

## Key Architectural Decisions

- **Delta Lake Storage**: Lakehouse architecture with Parquet files (migrating from V4's SQLite)
- **Fault Tolerance**: High-performance data collection with error recovery and retry logic
- **Custom Collectors**: Functions define what to collect (flexible, composable data collection)
- **ib_async Library**: Local IB connection library (specified in project rules)
- **V4 Expertise Extraction**: Document patterns, strategies, and proven approaches before redesign

## Completed Milestones

<details>
<summary>✅ v1.0 V6 Futures Enhancement (Phase 8) — SHIPPED 2026-01-30</summary>

**Futures data collection with real-time streaming, dashboard integration, and performance optimizations**

- [x] Phase 1: V4 Codebase Analysis (3/3 plans) — completed 2026-01-26
- [x] Phase 8: Futures Data Collection (3/3 plans) — completed 2026-01-30

**Details:** See [milestones/v1.0-V6-Futures-Enhancement.md](milestones/v1.0-V6-Futures-Enhancement.md)

</details>

## Current Work

No active phases. Ready to plan next milestone.

## Future Work

To be defined based on v1.0 results and futures data analysis.

## Progress

**Milestone v1.0 (V6 Futures Enhancement):** COMPLETE — Shipped 2026-01-30

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. V4 Codebase Analysis | v1.0 | 3/3 | Complete | 2026-01-26 |
| 8. Futures Data Collection | v1.0 | 3/3 | Complete | 2026-01-30 |

