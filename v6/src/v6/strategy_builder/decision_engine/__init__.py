"""
Decision Rules Package

This package contains all decision rules for the trading bot.
Rules are organized by category and follow the Rule protocol.

Per the "Spread Integrity" plan:
- TP/SL rules removed (handled by Bracket Orders at entry time)
- 13 rules → 6 rules (-54% reduction)

Key patterns:
- Protocol-based rules (duck-typing, no inheritance required)
- Priority 1-6 (lower = higher priority)
- async evaluate() method
- Return Decision or None

Usage:
    from v6.strategy_builder.decision_engine import create_decision_engine

    # Create DecisionEngine with all rules registered
    engine = create_decision_engine()

Intraday Momentum Detection:
    from v6.strategy_builder.decision_engine.intraday_momentum import (
        IntradayMomentumDetector,
        integrate_momentum_with_regime,
    )

    detector = IntradayMomentumDetector(num_candles=5)
    momentum = await detector.detect_momentum(symbol="SPY", ...)
"""

from typing import Optional

# Export all rule classes and DecisionEngine
from v6.strategy_builder.decision_engine.engine import DecisionEngine
from v6.strategy_builder.decision_engine.catastrophe import CatastropheProtection
from v6.strategy_builder.decision_engine.intraday_momentum import (
    IntradayMomentum,
    IntradayMomentumDetector,
    MomentumSignal,
    integrate_momentum_with_regime,
)
from v6.strategy_builder.decision_engine.protection_rules import IVCrushDelta
from v6.strategy_builder.decision_engine.roll_rules import DTERoll, TimeExit
from v6.strategy_builder.decision_engine.market_stress_gatekeeper import (
    MarketStressGatekeeper,
    MarketStressState,
    StressLevel,
    MarketMode,
    create_market_stress_gatekeeper,
)
# Scoring & Ranking Engine
from v6.strategy_builder.decision_engine.scoring_engine import (
    ScoringEngine,
    ScoredCandidate,
    RankedDecision,
)
from v6.strategy_builder.decision_engine.scoring_functions import (
    calculate_expected_value,
    calculate_portfolio_fit,
    calculate_regime_alignment,
    calculate_risk_adjusted_return,
    calculate_composite_score,
)

__all__ = [
    "DecisionEngine",
    "create_decision_engine",
    "register_all_rules",
    "CatastropheProtection",
    "IVCrushDelta",
    "DTERoll",
    "TimeExit",
    "IntradayMomentum",
    "IntradayMomentumDetector",
    "MomentumSignal",
    "integrate_momentum_with_regime",
    "MarketStressGatekeeper",
    "MarketStressState",
    "StressLevel",
    "MarketMode",
    "create_market_stress_gatekeeper",
    # Scoring Engine
    "ScoringEngine",
    "ScoredCandidate",
    "RankedDecision",
    "calculate_expected_value",
    "calculate_portfolio_fit",
    "calculate_regime_alignment",
    "calculate_risk_adjusted_return",
    "calculate_composite_score",
    "create_scoring_engine",
]


def register_all_rules(engine) -> None:
    """
    Register all 4 Risk Manager rules with DecisionEngine.

    Per the "Spread Integrity" plan:
    - Bracket Orders handle TP/SL (entry-time)
    - Risk Manager handles 4 runtime rules
    - Total: 6 rules (4 Risk Manager + 2 Bracket)

    This function registers all decision rules in priority order.
    Rules are automatically sorted by the engine, so order here doesn't matter.

    Args:
        engine: DecisionEngine instance to register rules with

    Example:
        >>> from v6.strategy_builder.decision_engine.engine import DecisionEngine
        >>> from v6.strategy_builder.decision_engine import register_all_rules
        >>>
        >>> engine = DecisionEngine()
        >>> register_all_rules(engine)
        >>> print(f"Registered {engine.rule_count} rules")
    """
    # Import here to avoid circular imports
    from v6.strategy_builder.decision_engine.catastrophe import CatastropheProtection
    from v6.strategy_builder.decision_engine.protection_rules import IVCrushDelta
    from v6.strategy_builder.decision_engine.roll_rules import DTERoll, TimeExit

    # Register all 4 Risk Manager rules (priority 1, 4, 5, 6)
    # Bracket Orders handle priority 2-3 (SL/TP)
    rules = [
        CatastropheProtection(),  # Priority 1
        IVCrushDelta(),            # Priority 4
        DTERoll(),                 # Priority 5
        TimeExit(),                # Priority 6
    ]

    for rule in rules:
        engine.register_rule(rule)


def create_decision_engine() -> DecisionEngine:
    """
    Create a DecisionEngine with all rules registered.

    **Factory function** - This is the RECOMMENDED way to create a DecisionEngine
    for production use. It ensures all 4 Risk Manager rules are registered.

    Per the "Spread Integrity" plan:
    - Bracket Orders handle TP/SL (entry-time)
    - Risk Manager handles 4 runtime rules
    - Total: 6 rules (4 Risk Manager + 2 Bracket)

    Returns:
        DecisionEngine with all rules registered

    Example:
        >>> from v6.strategy_builder.decision_engine import create_decision_engine
        >>>
        >>> engine = create_decision_engine()
        >>> print(f"Created engine with {engine.rule_count} rules")
        Created engine with 4 rules

    **Usage in Workflows:**
        ```python
        from v6.strategy_builder.decision_engine import create_decision_engine
        from v6.risk_manager.trading_workflows import PositionMonitoringWorkflow

        # Create DecisionEngine with rules
        decision_engine = create_decision_engine()

        # Pass to workflow
        monitoring = PositionMonitoringWorkflow(
            decision_engine=decision_engine,
            alert_manager=alert_manager,
            strategy_repo=strategy_repo,
        )
        ```
    """
    engine = DecisionEngine()
    register_all_rules(engine)
    return engine


def create_scoring_engine(
    rules: Optional[list] = None,
    portfolio_risk_calc=None,
    use_first_wins: bool = False,
) -> ScoringEngine:
    """
    Create a ScoringEngine for strategy selection with ranking.

    **Factory function** - This is the RECOMMENDED way to create a ScoringEngine
    for entry strategy selection. It evaluates ALL applicable rules and selects
    the highest-scoring strategy, replacing first-wins semantics.

    Args:
        rules: Optional list of entry rules to evaluate.
               If None, uses default entry rules.
        portfolio_risk_calc: Optional PortfolioRiskCalculator for portfolio fit scoring
        use_first_wins: If True, maintains backward compatibility with first-wins

    Returns:
        ScoringEngine configured for strategy selection

    Example:
        >>> from v6.strategy_builder.decision_engine import create_scoring_engine
        >>> from v6.strategy_builder.decision_engine.portfolio_risk import PortfolioRiskCalculator
        >>>
        >>> portfolio_calc = PortfolioRiskCalculator()
        >>> engine = create_scoring_engine(portfolio_risk_calc=portfolio_calc)
        >>>
        >>> ranked = await engine.evaluate_and_rank(snapshot, market_data)
        >>> if ranked.selected:
        >>>     print(f"Selected {ranked.selected.rule_name} with score {ranked.selected.score:.2f}")
    """
    from v6.strategy_builder.decision_engine.entry_rules import (
        BullishHighIVEntry,
        BullishLowIVEntry,
        BearishHighIVEntry,
        BearishLowIVEntry,
        NeutralHighIVEntry,
        NeutralLowIVEntry,
    )

    if rules is None:
        # Default entry rules for strategy selection
        rules = [
            BullishHighIVEntry(),   # Priority 1
            BullishLowIVEntry(),    # Priority 2
            BearishHighIVEntry(),   # Priority 3
            BearishLowIVEntry(),    # Priority 4
            NeutralHighIVEntry(),   # Priority 5
            NeutralLowIVEntry(),    # Priority 6
        ]

    return ScoringEngine(
        rules=rules,
        portfolio_risk_calc=portfolio_risk_calc,
    )
