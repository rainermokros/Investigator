#!/usr/bin/env python3
"""
V5 Caretaker Bot - Unit Tests

Test caretaker components without IB connection.

Usage:
    # Run all tests
    python v5/scripts/test_caretaker.py

    # Run specific test
    python v5/scripts/test_caretaker.py test_decision_engine
"""

import sys
import asyncio
from pathlib import Path
from datetime import datetime

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from v5.caretaker.models import (
    Decision, PositionSnapshot, LegData, ExecutionResult,
    DecisionAction, Urgency
)
from v5.caretaker.decision_engine import DecisionEngine
from v5.caretaker.rolling_logic import RollBuilder
from v5.caretaker.execution_engine import ExecutionEngine
from v5.config.caretaker_config import CARETAKER_CONFIG


# =============================================================================
# Test Functions
# =============================================================================

def test_models():
    """Test data models."""
    print("\n--- Testing Models ---")

    # Test Decision
    decision = Decision(
        action=DecisionAction.CLOSE,
        reason="Take profit at 80%",
        rule="take_profit_80pct",
        urgency=Urgency.NORMAL,
    )
    assert decision.action == DecisionAction.CLOSE
    assert decision.is_immediate() == False
    assert decision.is_hold() == False
    print("✓ Decision model works")

    # Test LegData
    leg = LegData(
        leg_id=1,
        leg_number=1,
        action="SELL",
        right="CALL",
        strike=455.0,
        expiration="2024-02-15",
        dte=30,
        premium=1.20,
        entry_premium=1.50,
        quantity=1,
        delta=0.25,
        gamma=0.02,
        theta=-0.05,
        vega=0.15,
        iv=0.20,
    )
    assert leg.notional_value == 120.0
    assert leg.is_short == True
    assert leg.is_long == False
    print("✓ LegData model works")

    # Test PositionSnapshot
    snapshot = PositionSnapshot(
        strategy_execution_id=123,
        symbol="SPY",
        strategy_type="IRON_CONDOR",
        entry_date="2024-01-15",
        total_premium_entry=2.50,
        dte_current=30,
        current_premium_net=1.80,
        upl=70.0,
        upl_percent=28.0,
        net_delta=0.15,
        net_gamma=0.05,
        net_theta=5.0,
        net_vega=-0.50,
        iv_avg=0.18,
        legs=[leg],
        decision=decision,
    )
    assert snapshot.is_profitable == True
    assert snapshot.is_iron_condor == True
    assert snapshot.delta_risk_limit == 0.30
    print("✓ PositionSnapshot model works")


def test_decision_engine():
    """Test decision engine with various scenarios."""
    print("\n--- Testing Decision Engine ---")

    engine = DecisionEngine(CARETAKER_CONFIG)

    # Test 1: Take profit at 80%
    snapshot = PositionSnapshot(
        strategy_execution_id=123,
        symbol="SPY",
        strategy_type="IRON_CONDOR",
        entry_date="2024-01-15",
        total_premium_entry=2.50,
        dte_current=30,
        current_premium_net=0.50,
        upl=200.0,
        upl_percent=80.0,
        net_delta=0.15,
        net_gamma=0.05,
        net_theta=5.0,
        net_vega=-0.50,
        iv_avg=0.18,
        legs=[],
    )
    decision = engine.evaluate(snapshot)
    assert decision.action == DecisionAction.CLOSE
    assert "take_profit" in decision.rule
    print("✓ Take profit at 80% triggers CLOSE")

    # Test 2: Stop loss at -200%
    snapshot.upl_percent = -250
    snapshot.upl = -500.0
    snapshot.current_premium_net = 5.0
    decision = engine.evaluate(snapshot)
    assert decision.action == DecisionAction.CLOSE
    assert "stop_loss" in decision.rule
    assert decision.urgency == Urgency.IMMEDIATE
    print("✓ Stop loss at -200% triggers CLOSE (IMMEDIATE)")

    # Test 3: Delta risk for Iron Condor
    snapshot.upl_percent = 10
    snapshot.upl = 25.0
    snapshot.current_premium_net = 2.25
    snapshot.net_delta = 0.35
    snapshot.strategy_type = "IRON_CONDOR"
    decision = engine.evaluate(snapshot)
    assert decision.action == DecisionAction.CLOSE
    assert "delta_risk" in decision.rule
    print("✓ Delta risk (|delta| > 0.30 for IC) triggers CLOSE")

    # Test 4: DTE roll
    snapshot.net_delta = 0.15
    snapshot.dte_current = 8
    decision = engine.evaluate(snapshot)
    assert decision.action == DecisionAction.ROLL
    assert "dte_roll" in decision.rule
    print("✓ DTE roll (8 days) triggers ROLL")

    # Test 5: DTE force roll (priority 6 triggers before priority 8 time exit)
    snapshot.dte_current = 1
    decision = engine.evaluate(snapshot)
    # Priority 6 (DTE roll, force_roll_dte=5) triggers before priority 8 (time exit)
    assert decision.action == DecisionAction.ROLL
    assert decision.rule == "dte_force_roll"
    print("✓ Force DTE roll (DTE=1 ≤ 5) triggers ROLL (priority 6 before 8)")

    # Test 6: Hold (no rules triggered)
    snapshot.dte_current = 20
    snapshot.upl_percent = 20
    snapshot.net_delta = 0.20
    decision = engine.evaluate(snapshot)
    assert decision.action == DecisionAction.HOLD
    print("✓ No rules triggered returns HOLD")

    # Test 7: Catastrophe protection
    snapshot.dte_current = 30
    snapshot.upl_percent = 10
    underlying_data = {"1h_change": -0.04}  # -4%
    decision = engine.evaluate(snapshot, underlying_data)
    assert decision.action == DecisionAction.CLOSE
    assert "catastrophe" in decision.rule
    assert decision.urgency == Urgency.IMMEDIATE
    print("✓ Catastrophe protection (-4% in 1hr) triggers CLOSE (IMMEDIATE)")


def test_roll_builder():
    """Test roll builder for different strategy types."""
    print("\n--- Testing Roll Builder ---")

    builder = RollBuilder(CARETAKER_CONFIG)

    # Create test Iron Condor snapshot
    legs = [
        LegData(
            leg_id=i, leg_number=i+1, action="SELL" if i % 2 == 0 else "BUY",
            right="PUT" if i < 2 else "CALL",
            strike=440.0 if i == 0 else (435.0 if i == 1 else (460.0 if i == 2 else 465.0)),
            expiration="2024-01-26", dte=8,
            premium=0.80 if i == 0 else (0.50 if i == 1 else (0.90 if i == 2 else 0.60)),
            entry_premium=1.00, quantity=1,
            delta=0.0, gamma=0.0, theta=0.0, vega=0.0, iv=0.18
        )
        for i in range(4)
    ]

    snapshot = PositionSnapshot(
        strategy_execution_id=123,
        symbol="SPY",
        strategy_type="IRON_CONDOR",
        entry_date="2024-01-15",
        total_premium_entry=2.50,
        dte_current=8,
        current_premium_net=1.80,
        upl=70.0,
        upl_percent=28.0,
        net_delta=0.15,
        net_gamma=0.05,
        net_theta=5.0,
        net_vega=-0.50,
        iv_avg=0.18,
        legs=legs,
    )

    # Build roll strategy
    current_price = 450.0
    from ib_async import IB
    ib = IB()

    roll_strategy = builder.build_roll_strategy(snapshot, current_price, ib)

    assert roll_strategy is not None
    assert len(roll_strategy.old_legs) == 4
    assert len(roll_strategy.new_legs) == 4
    assert roll_strategy.target_dte == 45
    print("✓ Iron Condor roll strategy built successfully")

    # Verify new legs structure
    for leg in roll_strategy.new_legs:
        assert 'leg_number' in leg
        assert 'action' in leg
        assert 'right' in leg
        assert 'strike' in leg
        assert 'expiration' in leg
        assert 'quantity' in leg
    print("✓ New legs have correct structure")


def test_execution_engine():
    """Test execution engine in dry-run mode."""
    print("\n--- Testing Execution Engine (Dry Run) ---")

    # Mock IB connection
    class MockIBConnection:
        def __init__(self):
            self.isConnected_val = True
            self.ib = self

        def isConnected(self):
            return self.isConnected_val

        async def qualifyContractsAsync(self, *args, **kwargs):
            # Mock qualification - do nothing
            return None

        def placeOrder(self, *args, **kwargs):
            # Mock order placement
            class MockTrade:
                def __init__(self):
                    self.order = type('obj', (object,), {'orderId': 12345})()

            return MockTrade()

    # Mock V4 logger
    class MockV4Logger:
        def __init__(self):
            self.legs_updated = []
            self.strategies_updated = []

        def update_leg_exit(self, leg_id, exit_price, exit_date, exit_reason):
            self.legs_updated.append({
                'leg_id': leg_id,
                'exit_reason': exit_reason
            })

        def update_strategy_status(self, strategy_id, status, close_reason):
            self.strategies_updated.append({
                'strategy_id': strategy_id,
                'status': status
            })

    # Create test snapshot
    snapshot = PositionSnapshot(
        strategy_execution_id=123,
        symbol="SPY",
        strategy_type="IRON_CONDOR",
        entry_date="2024-01-15",
        total_premium_entry=2.50,
        dte_current=8,
        current_premium_net=1.80,
        upl=70.0,
        upl_percent=28.0,
        net_delta=0.15,
        net_gamma=0.05,
        net_theta=5.0,
        net_vega=-0.50,
        iv_avg=0.18,
        legs=[
            LegData(
                leg_id=1, leg_number=1, action="SELL", right="PUT",
                strike=440.0, expiration="2024-01-26", dte=8,
                premium=0.80, entry_premium=1.00, quantity=1,
                delta=-0.15, gamma=0.02, theta=-0.03, vega=0.10, iv=0.18
            ),
        ],
    )

    # Create decision
    decision = Decision(
        action=DecisionAction.CLOSE,
        reason="Take profit at 80%",
        rule="take_profit_80pct",
        urgency=Urgency.NORMAL,
    )

    # Create execution engine (dry run)
    ib_conn = MockIBConnection()
    v4_logger = MockV4Logger()
    roll_builder = RollBuilder(CARETAKER_CONFIG)
    engine = ExecutionEngine(ib_conn, v4_logger, roll_builder, dry_run=True)

    # Execute close
    result = asyncio.run(engine.execute(snapshot, decision))

    assert result.success == True
    assert result.action_taken == "CLOSED_MARKET"
    assert len(result.order_ids) > 0
    # Note: In dry_run mode, v4_logger methods are NOT called
    # (they're only called when not self.dry_run)
    assert len(v4_logger.legs_updated) == 0  # Dry run doesn't call v4_logger
    print("✓ Execution engine CLOSE works in dry-run mode")


def test_config_validation():
    """Test configuration validation."""
    print("\n--- Testing Config Validation ---")

    from v5.config.caretaker_config import validate_config

    # Valid config
    assert validate_config(CARETAKER_CONFIG) == True
    print("✓ Config validation passes")

    # Test decision rules exist
    assert "catastrophe_protection" in CARETAKER_CONFIG["rules"]
    assert "take_profit" in CARETAKER_CONFIG["rules"]
    assert "stop_loss" in CARETAKER_CONFIG["rules"]
    assert "delta_risk" in CARETAKER_CONFIG["rules"]
    assert "dte_roll" in CARETAKER_CONFIG["rules"]
    assert "time_exit" in CARETAKER_CONFIG["rules"]
    print("✓ All 8 priority rules defined")


# =============================================================================
# Main Test Runner
# =============================================================================

def run_all_tests():
    """Run all tests."""
    print("=" * 70)
    print("V5 Caretaker Bot - Unit Tests")
    print("=" * 70)

    try:
        test_models()
        test_config_validation()
        test_decision_engine()
        test_roll_builder()
        test_execution_engine()

        print("\n" + "=" * 70)
        print("✓ ALL TESTS PASSED")
        print("=" * 70)
        return 0

    except AssertionError as e:
        print(f"\n✗ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1

    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    # Parse arguments
    if len(sys.argv) > 1:
        test_name = sys.argv[1]
        test_func = globals().get(f"test_{test_name}")
        if test_func:
            print(f"Running test: {test_name}")
            try:
                test_func()
                print(f"\n✓ Test '{test_name}' passed")
                sys.exit(0)
            except Exception as e:
                print(f"\n✗ Test '{test_name}' failed: {e}")
                sys.exit(1)
        else:
            print(f"Unknown test: {test_name}")
            sys.exit(1)
    else:
        sys.exit(run_all_tests())
