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
