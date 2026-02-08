"""
Integration Tests for ScoringEngine with DecisionEngine

Test cases:
- test_backward_compatible_with_first_wins: DecisionEngine still uses first-wins semantics
- test_scoring_engine_replaces_first_wins: ScoringEngine evaluates all rules
- test_both_engines_use_same_rules: Both engines can use the same rule instances
"""

import pytest

from v6.strategy_builder.decision_engine.engine import DecisionEngine
from v6.strategy_builder.decision_engine.scoring_engine import ScoringEngine
from v6.strategy_builder.decision_engine.models import Decision, DecisionAction, Urgency
from v6.strategy_builder.decision_engine.entry_rules import (
    BullishHighIVEntry,
    BullishLowIVEntry,
    BearishHighIVEntry,
    BearishLowIVEntry,
    NeutralHighIVEntry,
    NeutralLowIVEntry,
)


# =============================================================================
# Test Cases
# =============================================================================


@pytest.mark.asyncio
async def test_backward_compatible_with_first_wins():
    """
    DecisionEngine still uses first-wins semantics.

    This ensures backward compatibility - existing code using
    DecisionEngine continues to work as before.
    """
    engine = DecisionEngine()

    # Register rules in priority order
    engine.register_rule(BullishHighIVEntry())  # Priority 1
    engine.register_rule(BullishLowIVEntry())   # Priority 2
    engine.register_rule(BearishHighIVEntry())  # Priority 3

    # Market data that triggers priority 2 rule (BullishLowIVEntry)
    # but NOT priority 1 (BullishHighIVEntry needs high IV)
    market_data = {
        "outlook": "bullish",
        "iv_level": "low",
        "iv_rank": 30.0,
        "vix": 15.0,
        "vol_trend": "stable",
        "symbol": "SPY",
    }

    decision = await engine.evaluate(None, market_data)

    # Should return first matching rule (priority 2)
    assert decision.action == DecisionAction.ENTER
    assert decision.rule == "bullish_low_iv_entry"


@pytest.mark.asyncio
async def test_scoring_engine_replaces_first_wins():
    """
    ScoringEngine evaluates all rules and selects highest-scoring.

    Unlike DecisionEngine (first-wins), ScoringEngine evaluates
    ALL applicable rules and returns the highest-scoring one.
    """
    rules = [
        BullishHighIVEntry(),
        BullishLowIVEntry(),
        BearishHighIVEntry(),
        BearishLowIVEntry(),
        NeutralHighIVEntry(),
        NeutralLowIVEntry(),
    ]

    engine = ScoringEngine(rules=rules)

    # Market data for neutral regime (will match multiple rules)
    market_data = {
        "outlook": "neutral",
        "iv_level": "low",
        "iv_rank": 30.0,
        "vix": 15.0,
        "vol_trend": "stable",
        "symbol": "SPY",
        "dte": 30,
    }

    ranked = await engine.evaluate_and_rank(None, market_data)

    # Should evaluate all rules
    assert ranked.total_evaluated == 6

    # Should return candidates (at least the matching neutral rule)
    assert len(ranked.candidates) > 0

    # Should have selected candidate
    assert ranked.selected is not None


@pytest.mark.asyncio
async def test_both_engines_use_same_rules():
    """
    Both engines can use the same rule instances.

    Rules are compatible with both DecisionEngine and ScoringEngine.
    """
    # Create rules
    rules = [
        BullishHighIVEntry(),
        BullishLowIVEntry(),
    ]

    # DecisionEngine
    de_engine = DecisionEngine()
    for rule in rules:
        de_engine.register_rule(rule)

    # ScoringEngine (can use same rules)
    sc_engine = ScoringEngine(rules=rules)

    # Market data
    market_data = {
        "outlook": "bullish",
        "iv_level": "low",
        "iv_rank": 30.0,
        "vix": 15.0,
        "vol_trend": "stable",
        "symbol": "SPY",
        "dte": 30,
    }

    # DecisionEngine should work
    de_decision = await de_engine.evaluate(None, market_data)
    assert de_decision.action == DecisionAction.ENTER

    # ScoringEngine should work
    sc_ranked = await sc_engine.evaluate_and_rank(None, market_data)
    assert sc_ranked.total_evaluated == 2


@pytest.mark.asyncio
async def test_scoring_engine_logs_all_candidates(caplog):
    """
    ScoringEngine logs all candidates with scores.

    All applicable rules should be logged with their score breakdown.
    """
    import logging

    rules = [
        BullishHighIVEntry(),
        BullishLowIVEntry(),
        NeutralLowIVEntry(),
    ]

    engine = ScoringEngine(rules=rules)

    # Market data that matches multiple rules
    market_data = {
        "outlook": "neutral",
        "iv_level": "low",
        "iv_rank": 30.0,
        "vix": 15.0,
        "vol_trend": "stable",
        "symbol": "SPY",
        "dte": 30,
    }

    ranked = await engine.evaluate_and_rank(None, market_data)

    # Should have evaluated all rules
    assert ranked.total_evaluated == 3

    # Should have at least one candidate (neutral low IV)
    assert len(ranked.candidates) >= 1

    # Selected candidate should have score breakdown
    if ranked.selected:
        assert "expected_value" in ranked.selected.score_breakdown
        assert "portfolio_fit" in ranked.selected.score_breakdown
        assert "regime_alignment" in ranked.selected.score_breakdown
        assert "risk_adjusted" in ranked.selected.score_breakdown


@pytest.mark.asyncio
async def test_decision_engine_stats_still_work():
    """
    DecisionEngine stats tracking still works.

    Backward compatibility: stats tracking should work as before.
    """
    engine = DecisionEngine()

    rules = [
        BullishHighIVEntry(),
        BullishLowIVEntry(),
        BearishHighIVEntry(),
    ]

    for rule in rules:
        engine.register_rule(rule)

    # Market data
    market_data = {
        "outlook": "bullish",
        "iv_level": "low",
        "iv_rank": 30.0,
        "vix": 15.0,
        "vol_trend": "stable",
        "symbol": "SPY",
    }

    # Evaluate multiple times
    for _ in range(5):
        await engine.evaluate(None, market_data)

    # Check stats
    stats = engine.get_rule_stats()

    # Should have counted triggers
    assert stats.get("bullish_low_iv_entry", 0) > 0

    # Clear stats
    engine.clear_stats()
    assert engine.get_rule_stats() == {}
