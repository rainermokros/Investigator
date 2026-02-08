"""
Paper Trading Validation Module

This module provides components for live paper trading validation through IBKR:
- PaperTradingOrchestrator: Automated paper trading execution
- PsychologyTracker: Track manual overrides and emotional decisions
- BacktestComparator: Compare paper trading vs backtest results
- GoNoGoEvaluator: Objective go/no-go decision criteria

Usage:
    from v6.paper_trading import (
        PaperTradingOrchestrator,
        PsychologyTracker,
        BacktestComparator,
        GoNoGoEvaluator,
    )

    # Start paper trading session
    orchestrator = PaperTradingOrchestrator(ib_port=7497)
    await orchestrator.run_validation_session(duration_days=30)

    # Compare with backtest
    comparator = BacktestComparator()
    comparison = comparator.generate_comparison_report()

    # Evaluate go/no-go
    evaluator = GoNoGoEvaluator()
    decision = evaluator.evaluate_readiness(paper_metrics, comparison, psychology)
"""

from v6.paper_trading.orchestrator import (
    PaperTradingOrchestrator,
    run_paper_trading_session,
)
from v6.paper_trading.psychology_tracker import (
    PsychologyTracker,
    record_override,
    get_override_summary,
)

__all__ = [
    # Orchestrator
    "PaperTradingOrchestrator",
    "run_paper_trading_session",
    # Psychology
    "PsychologyTracker",
    "record_override",
    "get_override_summary",
]
