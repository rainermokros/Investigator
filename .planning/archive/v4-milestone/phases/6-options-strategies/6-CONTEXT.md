# Phase 6: Options Strategies - Context

**Gathered:** 2026-01-14
**Status:** Ready for planning

<vision>
## How This Should Work

When the ML prediction system generates a probability (0-1) for SPY, QQQ, or IWM, the system automatically routes to the appropriate options strategy and executes it:

- **Probability 0.00 - 0.33** → Execute Put Spread (bearish)
- **Probability 0.33 - 0.66** → Execute Iron Condor (neutral)
- **Probability 0.66 - 1.00** → Execute Call Spread (bullish)

The execution should be automatic and atomic - all legs of the strategy execute simultaneously as a single unit. There's no manual approval step; if the ML model generates a prediction, the corresponding strategy fires immediately.

The system uses existing *.md strategy documents that define strike prices for each leg, take profit, and stop loss components.

</vision>

<essential>
## What Must Be Nailed

All three components are equally critical - the system fails if any one breaks:

- **Strategy Probability Routing**: Correctly mapping ML prediction probabilities to the right strategy type (Put Spread/Iron Condor/Call Spread)
- **Atomic Execution**: All legs of the strategy must execute simultaneously as a package - no partial fills or failed legs
- **Exact Logging**: Complete audit trail from entry to exit for every option leg, tracking which leg belongs to which day's strategy execution

</essential>

<boundaries>
## What's Out of Scope

- **Strategy Backtesting**: Not validating strategies against historical ML predictions - that's a future phase
- **Open Position Monitoring**: Real-time P&L tracking during open positions is not part of this phase
- **Dynamic Strategy Adjustment**: Strategies are fixed based on probability bands - no adjusting based on market conditions
- **Manual Override**: No manual intervention in strategy selection - it's fully automated based on ML probability

</boundaries>

<specifics>
## Specific Ideas

- **Follow Existing Strategy Docs**: Use the *.md files that already define strike selection, take profit, and stop loss for each leg
- **Per-Leg Lifecycle Logging**: Each option leg gets its own complete log from open to close, linked back to the parent strategy execution
- **Simultaneous Execution**: All legs execute at once using the transactional execution framework from Phase 2 (OCA orders)

</specifics>

<notes>
## Additional Context

The ML prediction system from Phase 5 provides daily probability scores for SPY, QQQ, and IWM. This phase connects those predictions to actionable options strategies.

Key requirement: "We need an exact logging because we need to see the performance of each leg and we need to know which leg is for which days strategy" - this suggests the logging system must maintain clear lineage between each option leg and the specific strategy execution that created it.

The probability band thresholds (0.33, 0.66) are fixed boundaries that determine which strategy to deploy.

</notes>

---

*Phase: 6-options-strategies*
*Context gathered: 2026-01-14*
