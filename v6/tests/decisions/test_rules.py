"""
Integration tests for decision rules.

Tests the "Spread Integrity" decision rules system with 6 total rules:
- 4 Risk Manager rules (runtime evaluation)
- 2 Bracket Order rules (entry-time TP/SL)

Tests priority ordering, first-wins semantics, and rule-specific logic.

Usage:
    pytest tests/decisions/test_rules.py -v
"""

from datetime import date, datetime, timedelta

import pytest

from src.v6.strategy_builder.decision_engine import DecisionEngine, register_all_rules
from src.v6.strategy_builder.decision_engine.models import DecisionAction, Urgency


class MockPosition:
    """Mock position snapshot for testing."""

    def __init__(
        self,
        strategy_id: str = "test_strategy",
        strategy_type: str = "iron_condor",
        symbol: str = "SPY",
        unrealized_pnl: float = 100.0,
        entry_price: float = 200.0,
        expiry: date = None,
    ):
        """Initialize mock position."""
        self.strategy_id = strategy_id
        self.strategy_type = strategy_type
        self.symbol = symbol
        self.unrealized_pnl = unrealized_pnl
        self.entry_price = entry_price
        self.expiry = expiry or (date.today() + timedelta(days=30))

    def __getitem__(self, key):
        """Support dictionary-style access for Polars Row compatibility."""
        return getattr(self, key)


@pytest.mark.asyncio
async def test_all_risk_manager_rules_registered():
    """Test that all 4 Risk Manager rules are registered with the engine."""
    engine = DecisionEngine()
    register_all_rules(engine)

    # 4 Risk Manager rules + 2 Bracket Order rules (SL/TP handled at entry)
    assert engine.rule_count == 4, f"Expected 4 Risk Manager rules, got {engine.rule_count}"


@pytest.mark.asyncio
async def test_priority_order():
    """Test that rules are sorted by priority (1, 4, 5, 6)."""
    engine = DecisionEngine()
    register_all_rules(engine)

    rule_names = engine.get_rules()

    # Expected priority order (Risk Manager rules only)
    # Priority 1: catastrophe_protection
    # Priority 2: Hard Stop Loss (Bracket Order - not in Risk Manager)
    # Priority 3: Hard Take Profit (Bracket Order - not in Risk Manager)
    # Priority 4: iv_crush_delta
    # Priority 5: dte_roll
    # Priority 6: time_exit

    expected_order = [
        "catastrophe_protection",  # Priority 1
        "iv_crush_delta",           # Priority 4
        "dte_roll",                 # Priority 5
        "time_exit",                # Priority 6
    ]

    assert rule_names == expected_order, f"Rule order mismatch: {rule_names}"


@pytest.mark.asyncio
async def test_catastrophe_triggers_market_crash():
    """Test that catastrophe rule triggers on market crash (>3% drop)."""
    engine = DecisionEngine()
    register_all_rules(engine)

    # Create position with market crash condition
    position = MockPosition(
        unrealized_pnl=0.0,
        entry_price=200.0,
    )

    market_data = {
        "1h_change": -0.05,  # -5% (triggers catastrophe)
        "iv_change_percent": 0.0,
    }

    decision = await engine.evaluate(position, market_data)

    assert decision.action == DecisionAction.CLOSE
    assert decision.rule == "catastrophe_3pct_drop"
    assert decision.urgency == Urgency.IMMEDIATE
    assert "Market crash" in decision.reason


@pytest.mark.asyncio
async def test_catastrophe_triggers_iv_spike():
    """Test that catastrophe rule triggers on IV spike (>50%)."""
    engine = DecisionEngine()
    register_all_rules(engine)

    position = MockPosition(
        unrealized_pnl=0.0,
        entry_price=200.0,
    )

    market_data = {
        "1h_change": 0.0,
        "iv_change_percent": 0.60,  # +60% (triggers catastrophe)
    }

    decision = await engine.evaluate(position, market_data)

    assert decision.action == DecisionAction.CLOSE
    assert decision.rule == "catastrophe_iv_spike"
    assert decision.urgency == Urgency.IMMEDIATE
    assert "IV explosion" in decision.reason


@pytest.mark.asyncio
async def test_iv_crush_delta_triggers():
    """Test that IV crush rule triggers when IV drops >30% with profit >20%."""
    from src.v6.strategy_builder.decision_engine.protection_rules import IVCrushDelta

    rule = IVCrushDelta()

    # Create position with 30% profit and IV drop
    position = MockPosition(
        unrealized_pnl=60.0,  # 30% profit
        entry_price=200.0,
    )

    market_data = {
        "iv_change_percent": -0.40,  # IV dropped 40%
    }

    decision = await rule.evaluate(position, market_data)

    assert decision is not None
    assert decision.action == DecisionAction.CLOSE
    assert decision.rule == "iv_crush_delta"
    assert "IV crush" in decision.reason


@pytest.mark.asyncio
async def test_iv_crush_delta_requires_profit():
    """Test that IV crush rule requires both IV drop AND profit."""
    from src.v6.strategy_builder.decision_engine.protection_rules import IVCrushDelta

    rule = IVCrushDelta()

    # IV dropped but no profit - should not trigger
    position = MockPosition(
        unrealized_pnl=10.0,  # 5% profit (below 20% threshold)
        entry_price=200.0,
    )

    market_data = {
        "iv_change_percent": -0.40,  # IV dropped 40%
    }

    decision = await rule.evaluate(position, market_data)

    assert decision is None, "IV crush should not trigger without sufficient profit"


@pytest.mark.asyncio
async def test_dte_roll_triggers():
    """Test that DTE roll rule triggers at 22 DTE."""
    engine = DecisionEngine()
    register_all_rules(engine)

    # Create position with 22 DTE (should trigger roll)
    position = MockPosition(
        unrealized_pnl=0.0,
        entry_price=200.0,
        expiry=date.today() + timedelta(days=22),
    )

    decision = await engine.evaluate(position)

    assert decision.action == DecisionAction.ROLL
    assert decision.rule == "dte_roll"
    assert decision.urgency == Urgency.NORMAL
    assert "DTE roll" in decision.reason
    assert decision.metadata["current_dte"] == 22
    assert decision.metadata["roll_to_dte"] == 45
    assert decision.metadata["force_roll"] is False


@pytest.mark.asyncio
async def test_dte_roll_force_at_21_dte():
    """Test that DTE roll forces at 21 DTE."""
    engine = DecisionEngine()
    register_all_rules(engine)

    # Create position with 21 DTE (force roll)
    position = MockPosition(
        unrealized_pnl=0.0,
        entry_price=200.0,
        expiry=date.today() + timedelta(days=21),
    )

    decision = await engine.evaluate(position)

    assert decision.action == DecisionAction.ROLL
    assert decision.rule == "dte_roll"
    assert decision.urgency == Urgency.HIGH  # Force roll = HIGH urgency
    assert decision.metadata["force_roll"] is True


@pytest.mark.asyncio
async def test_time_exit_triggers():
    """Test that time exit rule triggers at DTE ≤ 20 (assignment safety)."""
    from src.v6.strategy_builder.decision_engine.roll_rules import TimeExit

    # Test time exit rule directly (not through engine)
    # because DTE roll (priority 5) will trigger before time exit (priority 6)
    rule = TimeExit()

    # Create position with 20 DTE (should trigger time exit)
    position = MockPosition(
        unrealized_pnl=0.0,
        entry_price=200.0,
        expiry=date.today() + timedelta(days=20),
    )

    decision = await rule.evaluate(position)

    assert decision.action == DecisionAction.CLOSE
    assert decision.rule == "time_exit"
    assert decision.urgency == Urgency.HIGH
    assert "assignment safety" in decision.reason


@pytest.mark.asyncio
async def test_no_trigger_returns_hold():
    """Test that healthy position returns HOLD decision."""
    engine = DecisionEngine()
    register_all_rules(engine)

    # Create healthy position (10% profit, 30 DTE, no IV crush)
    position = MockPosition(
        unrealized_pnl=20.0,  # 10% profit (below IV crush threshold)
        entry_price=200.0,
        expiry=date.today() + timedelta(days=30),
    )

    market_data = {
        "iv_change_percent": 0.0,  # No IV change
    }

    decision = await engine.evaluate(position, market_data)

    assert decision.action == DecisionAction.HOLD
    assert decision.rule == "none"
    assert decision.urgency == Urgency.NORMAL


@pytest.mark.asyncio
async def test_catastrophe_has_highest_priority():
    """Test that catastrophe rule triggers before all other rules."""
    engine = DecisionEngine()
    register_all_rules(engine)

    # Create position that would trigger multiple rules
    # Catastrophe (priority 1) should win over IV crush (priority 4)
    position = MockPosition(
        unrealized_pnl=60.0,  # 30% profit (triggers IV crush)
        entry_price=200.0,
        expiry=date.today() + timedelta(days=22),  # Triggers DTE roll
    )

    market_data = {
        "1h_change": -0.05,  # Triggers catastrophe
        "iv_change_percent": -0.40,  # Triggers IV crush
    }

    decision = await engine.evaluate(position, market_data)

    # Catastrophe should win (priority 1)
    assert decision.action == DecisionAction.CLOSE
    assert decision.rule == "catastrophe_3pct_drop"
    assert decision.urgency == Urgency.IMMEDIATE


@pytest.mark.asyncio
async def test_time_exit_priority_over_dte_roll():
    """Test that time exit (priority 6) has different behavior than DTE roll (priority 5)."""
    from src.v6.strategy_builder.decision_engine.roll_rules import DTERoll, TimeExit

    dte_rule = DTERoll()
    time_rule = TimeExit()

    # Position at 20 DTE
    position = MockPosition(
        unrealized_pnl=0.0,
        entry_price=200.0,
        expiry=date.today() + timedelta(days=20),
    )

    # Both rules would trigger, but they have different actions
    dte_decision = await dte_rule.evaluate(position)
    time_decision = await time_rule.evaluate(position)

    # DTE roll says ROLL, time exit says CLOSE
    assert dte_decision.action == DecisionAction.ROLL
    assert time_decision.action == DecisionAction.CLOSE

    # In engine, priority 5 (DTE roll) would evaluate first
    # But at 20 DTE, the roll logic triggers
    # Time exit at 20 DTE also triggers
    # The priority determines which wins


@pytest.mark.asyncio
async def test_rule_stats_tracking():
    """Test that rule trigger statistics are tracked."""
    engine = DecisionEngine()
    register_all_rules(engine)

    # Trigger catastrophe rule
    position = MockPosition(
        unrealized_pnl=0.0,
        entry_price=200.0,
    )

    market_data = {
        "1h_change": -0.05,
    }

    await engine.evaluate(position, market_data)

    stats = engine.get_rule_stats()

    assert stats.get("catastrophe_protection", 0) == 1
    assert stats.get("iv_crush_delta", 0) == 0
    assert stats.get("dte_roll", 0) == 0
    assert stats.get("time_exit", 0) == 0


@pytest.mark.asyncio
async def test_clear_stats():
    """Test that rule statistics can be cleared."""
    engine = DecisionEngine()
    register_all_rules(engine)

    # Trigger a rule
    position = MockPosition(
        unrealized_pnl=0.0,
        entry_price=200.0,
    )

    market_data = {
        "1h_change": -0.05,
    }

    await engine.evaluate(position, market_data)

    # Verify stats are tracked
    stats_before = engine.get_rule_stats()
    assert sum(stats_before.values()) > 0

    # Clear stats
    engine.clear_stats()

    # Verify stats are cleared
    stats_after = engine.get_rule_stats()
    assert sum(stats_after.values()) == 0


@pytest.mark.asyncio
async def test_missing_market_data():
    """Test that rules handle missing market data gracefully."""
    engine = DecisionEngine()
    register_all_rules(engine)

    position = MockPosition(
        unrealized_pnl=0.0,
        entry_price=200.0,
    )

    # No market data provided
    decision = await engine.evaluate(position)

    # Should return HOLD (no rule triggers without market data)
    assert decision.action == DecisionAction.HOLD
    assert decision.rule == "none"


@pytest.mark.asyncio
async def test_iv_crush_without_market_data():
    """Test that IV crush rule returns None without market data."""
    from src.v6.strategy_builder.decision_engine.protection_rules import IVCrushDelta

    rule = IVCrushDelta()

    position = MockPosition(
        unrealized_pnl=60.0,  # 30% profit
        entry_price=200.0,
    )

    # No market data
    decision = await rule.evaluate(position)

    assert decision is None
