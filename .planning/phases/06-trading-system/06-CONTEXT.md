# Phase 6: Trading System - Context

**Gathered:** 2026-01-28
**Status:** Ready for planning

<vision>
## How This Should Work

Every morning, the system analyzes market conditions for each asset and selects the optimal strategy from a 6-condition matrix (bullish/neutral/bearish × high/low IV). It's not about fixed dollar widths — it's about delta-based strike selection where each strategy targets a specific net delta range.

The decision engine picks one strategy per asset per day based on risk/reward ratio (max profit / max loss). When a strategy is selected, the system calculates the optimal strikes to hit the target delta range, then uses IB combo orders for atomic execution — all legs fill or none fill.

Before execution, the system calls IB's whatIfOrder API to verify margin requirements and costs. Once executed, the strategy and its legs are saved to Delta Lake with a proper strategy-to-legs relationship, so the Risk Manager (which runs separately) can work at the strategy level, not individual leg level.

**Critical**: Every step of this process must be logged to Delta Lake for post-mortem analysis. When you look back weeks later and ask "why did we make this trade?", the data should tell the complete story: market conditions, strategy selection rationale, strike selection details, whatIfOrder validation, execution results, and any errors or warnings.

The system uses V4 strategies (Iron Condor, Call/Put Spreads) as a baseline but enhances them with delta-based selection instead of fixed widths.

</vision>

<essential>
## What Must Be Nailed

All three components are equally essential — Phase 6 fails without any of them:

- **Strategy Matrix Engine**: The core intelligence that maps market conditions (regime, IV level, trend) to the right strategy type, using delta-based strike selection to hit target ranges instead of fixed dollar widths

- **Atomic Combo Execution**: Reliable all-or-nothing execution using IB combo orders, with whatIfOrder API called before every submission to verify margin and costs

- **Delta Lake Integration**: Strategy-to-legs relationship properly designed and stored — Risk Manager needs to query and operate at the strategy level, not leg level

</essential>

<boundaries>
## What's Out of Scope

- **Real-time monitoring**: Live position monitoring and intraday adjustments are Phase 7 (Monitoring & Testing)

- **Brand new strategy development**: Not inventing new strategy types — focus on porting V4 strategies (Iron Condor, Call Spreads, Put Spreads) with delta-based improvements

- **Risk Manager implementation**: This is a separate model already running — Phase 6 just needs to store data in a way it can consume

- **Backtesting research**: Strategy performance research is assumed to be complete — this phase implements the trading system, not validates which strategies work

</boundaries>

<specifics>
## Specific Ideas

**Strategy Matrix Structure:**
- 6 conditions: Bullish/Neutral/Bearish × High IV/Low IV
- One strategy per asset per day (strict limit, no exceptions)
- Strategy selection uses risk/reward ratio: max profit / max loss

**Strike Selection:**
- Delta-based, not fixed dollar widths (e.g., not "$5 wide spreads")
- Each strategy targets a delta range (e.g., neutral strategies target net delta between -5 and +5)
- System selects strikes to achieve the target delta range based on actual option chain deltas

**Execution Requirements:**
- Always use Combo Legs for all-or-nothing fills
- MUST call whatIfOrder API before submission to verify margin and costs
- Save both strategy metadata and leg details to Delta Lake

**Delta Lake Schema:**
- Must preserve strategy-to-legs relationship
- Risk Manager queries at strategy level
- Legs table needs foreign key to strategies table

**V4 Baseline Strategies:**
- Iron Condor (neutral)
- Call Spread (bullish)
- Put Spread (bearish)
- Enhanced with delta-based selection instead of fixed widths

**Comprehensive Logging (Critical):**
- ALL decision data must be saved to Delta Lake for post-mortem analysis
- Log market conditions at decision time (regime, IV level, trend, prices)
- Log strategy selection rationale (why this strategy was chosen, what was ranked #2, #3, etc.)
- Log strike selection details (delta values considered, strikes selected, why)
- Log whatIfOrder results (margin requirement, commission estimates, Greeks at entry)
- Log execution results (order ID, fill prices, slippage, timing)
- Log any errors or warnings during the process
- Every entry should be traceable end-to-end for "why did we make this trade?" analysis

</specifics>

<notes>
## Additional Context

The user emphasized that delta selection is central to this phase — not fixed dollar widths. This is a significant shift from V4's approach.

**Comprehensive logging is non-negotiable**: Every decision point must be captured for post-mortem analysis. The user needs to be able to reconstruct weeks later why a specific trade was made, including all the data that went into the decision.

The Risk Manager is a separate system already in production, so the data schema must be designed to integrate with it, not replace it.

Strategy research (which strategies work in which conditions) should inform implementation but is not part of this phase — focus is on building the execution engine with delta-based improvements to proven V4 strategies.

</notes>

---

*Phase: 06-trading-system*
*Context gathered: 2026-01-28*
