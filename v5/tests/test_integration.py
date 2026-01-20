"""
V5 Integration Tests

Tests for critical V5 components and workflows.

Test Structure:
- test_circuit_breaker.py: Circuit breaker state transitions
- test_trading_calendar.py: Market calendar validation
- test_execution_engine.py: Order execution flow
- test_decision_engine.py: Decision rule evaluation
- test_retry.py: Retry logic with backoff

Usage:
    pytest v5/tests/test_integration.py -v
    pytest v5/tests/test_integration.py::test_circuit_breaker_transitions -v
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, date, timedelta

# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def sample_position_snapshot():
    """Create a sample PositionSnapshot for testing."""
    from v5.caretaker.models import PositionSnapshot, LegData, Decision

    return PositionSnapshot(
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
        iv_entry=0.20,
        legs=[
            LegData(
                leg_id=1, leg_number=1, action="SELL", right="PUT",
                strike=440.0, expiration="2024-01-26", dte=8,
                premium=0.80, entry_premium=1.00, quantity=1,
                delta=-0.15, gamma=0.02, theta=-0.03, vega=0.10, iv=0.18
            ),
        ],
    )


# =============================================================================
# Circuit Breaker Tests
# =============================================================================

class TestCircuitBreaker:
    """Test circuit breaker pattern implementation."""

    def test_circuit_breaker_initial_state(self):
        """Test circuit breaker starts in CLOSED state."""
        from v5.utils.circuit_breaker import CircuitBreaker

        breaker = CircuitBreaker("test", failure_threshold=3, timeout=5.0)

        assert breaker.state == "CLOSED"
        assert not breaker.is_open
        assert breaker._failure_count == 0

    def test_circuit_breaker_trip_on_threshold(self):
        """Test circuit breaker trips after threshold failures."""
        from v5.utils.circuit_breaker import CircuitBreaker, CircuitBreakerError

        breaker = CircuitBreaker("test", failure_threshold=3, timeout=5.0)

        async def test_trip():
            # Record failures until trip
            for i in range(3):
                await breaker.on_failure(Exception("Simulated failure"))

            # Should be OPEN now
            assert breaker.state == "OPEN"
            assert breaker.is_open

            # Trying to use circuit breaker should raise error
            try:
                await breaker._check_state()
                assert False, "Should have raised CircuitBreakerError"
            except CircuitBreakerError:
                pass  # Expected

        asyncio.run(test_trip())

    def test_circuit_breaker_recovery_to_half_open(self):
        """Test circuit breaker transitions to HALF_OPEN after timeout."""
        from v5.utils.circuit_breaker import CircuitBreaker

        breaker = CircuitBreaker("test", failure_threshold=2, timeout=1.0)

        async def test_recovery():
            # Trip the circuit
            await breaker.on_failure(Exception("Failure 1"))
            await breaker.on_failure(Exception("Failure 2"))

            assert breaker.state == "OPEN"

            # Wait for timeout
            await asyncio.sleep(1.1)

            # Check state (should transition to HALF_OPEN)
            await breaker._check_state()
            assert breaker.state == "HALF_OPEN"

        asyncio.run(test_recovery())

    def test_circuit_breaker_close_after_success(self):
        """Test circuit breaker closes after successful attempts in HALF_OPEN."""
        from v5.utils.circuit_breaker import CircuitBreaker

        breaker = CircuitBreaker("test", failure_threshold=2, timeout=1.0, half_open_attempts=1)

        async def test_close():
            # Trip the circuit
            await breaker.on_failure(Exception("Failure 1"))
            await breaker.on_failure(Exception("Failure 2"))
            assert breaker.state == "OPEN"

            # Wait for timeout
            await asyncio.sleep(1.1)
            await breaker._check_state()
            assert breaker.state == "HALF_OPEN"

            # Record success
            await breaker.on_success()
            assert breaker.state == "CLOSED"

        asyncio.run(test_close())


# =============================================================================
# Trading Calendar Tests
# =============================================================================

class TestTradingCalendar:
    """Test market calendar validation."""

    def test_is_trading_day_weekday(self):
        """Test that weekdays are trading days (not holidays)."""
        from v5.utils.trading_calendar import is_trading_day

        # Monday (should be trading day unless holiday)
        monday = date(2024, 1, 22)  # Jan 22, 2024 is a Monday
        assert is_trading_day(monday) == True  # Not a holiday

    def test_is_trading_day_weekend(self):
        """Test that weekends are not trading days."""
        from v5.utils.trading_calendar import is_trading_day

        saturday = date(2024, 1, 20)  # Jan 20, 2024 is a Saturday
        sunday = date(2024, 1, 21)    # Jan 21, 2024 is a Sunday

        assert is_trading_day(saturday) == False
        assert is_trading_day(sunday) == False

    def test_is_trading_day_christmas(self):
        """Test that Christmas is not a trading day."""
        from v5.utils.trading_calendar import is_trading_day

        christmas = date(2024, 12, 25)  # Wednesday
        assert is_trading_day(christmas) == False

    def test_get_next_trading_day(self):
        """Test getting next trading day."""
        from v5.utils.trading_calendar import get_next_trading_day

        friday = date(2024, 1, 19)  # Friday
        next_trading = get_next_trading_day(friday)

        # Should be Monday (Saturday and Sunday skipped)
        assert next_trading.day == 22  # Jan 22, 2024 (Monday)
        assert next_trading.month == 1
        assert next_trading.year == 2024

    def test_market_hours_validation(self):
        """Test market hours validation."""
        from v5.utils.trading_calendar import is_market_open

        # 9:30 AM ET (market open)
        market_open = datetime(2024, 1, 22, 9, 30)
        assert is_market_open(market_open) == True

        # 4:00 PM ET (market close)
        market_close = datetime(2024, 1, 22, 16, 0)
        assert is_market_open(market_close) == False  # Exactly close is closed

        # 8:00 AM ET (pre-market)
        pre_market = datetime(2024, 1, 22, 8, 0)
        assert is_market_open(pre_market) == False

        # 5:00 PM ET (after-hours)
        after_hours = datetime(2024, 1, 22, 17, 0)
        assert is_market_open(after_hours) == False


# =============================================================================
# Decision Engine Tests
# =============================================================================

class TestDecisionEngine:
    """Test decision engine rule evaluation."""

    def test_take_profit_rule(self, sample_position_snapshot):
        """Test take profit decision at 80% threshold."""
        from v5.caretaker.decision_engine import DecisionEngine
        from v5.caretaker.models import DecisionAction
        from v5.config.caretaker_config import CARETAKER_CONFIG

        engine = DecisionEngine(CARETAKER_CONFIG)

        # Modify snapshot to trigger take profit (>80%)
        sample_position_snapshot.upl_percent = 85.0
        sample_position_snapshot.upl = 212.5  # 85% of 2.50 * 100

        decision = engine.evaluate(sample_position_snapshot)

        assert decision is not None
        assert decision.action == DecisionAction.CLOSE
        assert "take_profit" in decision.rule

    def test_stop_loss_rule(self, sample_position_snapshot):
        """Test stop loss decision at -200% threshold."""
        from v5.caretaker.decision_engine import DecisionEngine
        from v5.caretaker.models import DecisionAction
        from v5.config.caretaker_config import CARETAKER_CONFIG

        engine = DecisionEngine(CARETAKER_CONFIG)

        # Modify snapshot to trigger stop loss (<-200%)
        sample_position_snapshot.upl_percent = -250.0
        sample_position_snapshot.upl = -625.0  # -250% of 2.50 * 100

        decision = engine.evaluate(sample_position_snapshot)

        assert decision is not None
        assert decision.action == DecisionAction.CLOSE
        assert "stop_loss" in decision.rule

    def test_delta_risk_rule(self, sample_position_snapshot):
        """Test delta risk decision for iron condor."""
        from v5.caretaker.decision_engine import DecisionEngine
        from v5.caretaker.models import DecisionAction
        from v5.config.caretaker_config import CARETAKER_CONFIG

        engine = DecisionEngine(CARETAKER_CONFIG)

        # Modify snapshot to trigger delta risk (>0.30 for IC)
        sample_position_snapshot.net_delta = 0.35

        decision = engine.evaluate(sample_position_snapshot)

        assert decision is not None
        assert decision.action == DecisionAction.CLOSE
        assert "delta_risk" in decision.rule

    def test_dte_roll_rule(self, sample_position_snapshot):
        """Test DTE roll decision at roll window."""
        from v5.caretaker.decision_engine import DecisionEngine
        from v5.caretaker.models import DecisionAction
        from v5.config.caretaker_config import CARETAKER_CONFIG

        engine = DecisionEngine(CARETAKER_CONFIG)

        # Modify snapshot to trigger DTE roll (7-10 DTE)
        sample_position_snapshot.dte_current = 8

        decision = engine.evaluate(sample_position_snapshot)

        assert decision is not None
        assert decision.action == DecisionAction.ROLL
        assert "dte_roll" in decision.rule

    def test_hold_decision(self, sample_position_snapshot):
        """Test HOLD decision when no rules triggered."""
        from v5.caretaker.decision_engine import DecisionEngine
        from v5.caretaker.models import DecisionAction
        from v5.config.caretaker_config import CARETAKER_CONFIG

        engine = DecisionEngine(CARETAKER_CONFIG)

        # Snapshot already has safe values
        decision = engine.evaluate(sample_position_snapshot)

        assert decision is not None
        assert decision.action == DecisionAction.HOLD


# =============================================================================
# Retry Logic Tests
# =============================================================================

class TestRetryLogic:
    """Test retry decorator with exponential backoff."""

    def test_retry_success(self):
        """Test retry succeeds after failures."""
        from v5.utils.retry import async_retry

        call_count = 0

        @async_retry(max_retries=3, base_delay=0.1)
        async def flaky_function():
            nonlocal call_count
            call_count += 1

            if call_count < 2:
                raise ConnectionError("Simulated failure")

            return "success"

        async def test():
            result = await flaky_function()
            assert result == "success"
            assert call_count == 2  # Failed once, succeeded on 2nd try

        asyncio.run(test())

    def test_retry_all_fail(self):
        """Test retry exhausts all attempts."""
        from v5.utils.retry import async_retry

        @async_retry(max_retries=2, base_delay=0.1)
        async def always_fail():
            raise ValueError("Always fails")

        async def test():
            with pytest.raises(ValueError, match="Always fails"):
                await always_fail()

        asyncio.run(test())


# =============================================================================
# Confidence Calculation Tests
# =============================================================================

class TestConfidenceCalculation:
    """Test confidence calculation for decisions."""

    def test_confidence_immediate_urgency(self):
        """Test confidence calculation with IMMEDIATE urgency."""
        from v5.caretaker.caretaker_bot import CaretakerBot
        from v5.caretaker.models import Decision, DecisionAction, Urgency
        from v5.config.caretaker_config import CARETAKER_CONFIG

        bot = CaretakerBot(CARETAKER_CONFIG)

        decision = Decision(
            action=DecisionAction.CLOSE,
            reason="Test",
            rule="test_rule",
            urgency=Urgency.IMMEDIATE,
        )

        confidence = bot._calculate_confidence(
            decision=decision,
            snapshot=None  # Not needed for this test
        )

        # IMMEDIATE urgency should add 0.3 to base confidence
        assert confidence >= 0.8  # 0.5 base + 0.3 IMMEDIATE
        assert confidence <= 1.0

    def test_confidence_signal_strength(self):
        """Test confidence increases with signal strength."""
        from v5.caretaker.caretaker_bot import CaretakerBot
        from v5.caretaker.models import Decision, DecisionAction, Urgency, PositionSnapshot
        from v5.config.caretaker_config import CARETAKER_CONFIG

        bot = CaretakerBot(CARETAKER_CONFIG)

        # Create snapshot with strong signal (85% profit vs 80% threshold)
        snapshot = PositionSnapshot(
            strategy_execution_id=1,
            symbol="SPY",
            strategy_type="IRON_CONDOR",
            entry_date="2024-01-15",
            total_premium_entry=2.0,
            dte_current=10,
            current_premium_net=0.3,
            upl=170.0,
            upl_percent=85.0,  # 5% past threshold
            net_delta=0.0,
            net_gamma=0.0,
            net_theta=0.0,
            net_vega=0.0,
            iv_avg=0.18,
            legs=[],
        )

        decision = Decision(
            action=DecisionAction.CLOSE,
            reason="Take profit",
            rule="take_profit_80pct",
            urgency=Urgency.NORMAL,
        )

        confidence = bot._calculate_confidence(snapshot, decision)

        # Should be higher due to signal strength
        assert confidence > 0.5  # Base + signal strength bonus


# =============================================================================
# Test Runner
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
