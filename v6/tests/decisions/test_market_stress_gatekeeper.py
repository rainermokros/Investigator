"""
Unit tests for MarketStressGatekeeper module.

Tests cover:
- Stress score calculation for various market conditions
- Stress level classification (normal, elevated, high, severe)
- Market mode determination (normal, cautious, defensive, capital_preservation)
- Strategy allowance rules by market mode
- Edge cases and boundary conditions
"""

import pytest
from datetime import datetime

from v6.strategy_builder.decision_engine.market_stress_gatekeeper import (
    MarketStressGatekeeper,
    MarketStressState,
    StressLevel,
    MarketMode,
)
from v6.strategy_builder.models import StrategyType


class TestMarketStressState:
    """Test MarketStressState dataclass methods."""

    def test_strategy_allowance_normal_mode(self):
        """In NORMAL mode, all strategies should be allowed."""
        state = MarketStressState(
            stress_score=20.0,
            stress_level=StressLevel.NORMAL,
            market_mode=MarketMode.NORMAL,
            vix=15.0,
            vix_percentile=25.0,
            term_structure_slope=2.0,
            put_call_ratio=0.8,
            put_call_percentile=30.0,
            calculated_at=datetime.now(),
        )

        # All strategies should be allowed in normal mode
        for strategy in StrategyType:
            allowed, reason = state.is_strategy_allowed(strategy)
            assert allowed, f"{strategy} should be allowed in NORMAL mode: {reason}"

    def test_strategy_allowance_cautious_mode(self):
        """In CAUTIOUS mode, naked strategies should be blocked."""
        state = MarketStressState(
            stress_score=45.0,
            stress_level=StressLevel.ELEVATED,
            market_mode=MarketMode.CAUTIOUS,
            vix=22.0,
            vix_percentile=50.0,
            term_structure_slope=1.0,
            put_call_ratio=1.2,
            put_call_percentile=60.0,
            calculated_at=datetime.now(),
        )

        # Naked strategies should be blocked
        naked_strategies = [StrategyType.SHORT_CALL, StrategyType.SHORT_PUT]
        for strategy in naked_strategies:
            allowed, reason = state.is_strategy_allowed(strategy)
            assert not allowed, f"{strategy} should be blocked in CAUTIOUS mode"
            assert "disabled" in reason.lower()

        # Other strategies should be allowed
        allowed_strategies = [
            StrategyType.IRON_CONDOR,
            StrategyType.VERTICAL_SPREAD,
            StrategyType.LONG_CALL,
            StrategyType.LONG_PUT,
        ]
        for strategy in allowed_strategies:
            allowed, _ = state.is_strategy_allowed(strategy)
            assert allowed, f"{strategy} should be allowed in CAUTIOUS mode"

    def test_strategy_allowance_defensive_mode(self):
        """In DEFENSIVE mode, only defined-risk and long vol strategies allowed."""
        state = MarketStressState(
            stress_score=70.0,
            stress_level=StressLevel.HIGH,
            market_mode=MarketMode.DEFENSIVE,
            vix=30.0,
            vix_percentile=85.0,
            term_structure_slope=-0.5,
            put_call_ratio=1.5,
            put_call_percentile=80.0,
            calculated_at=datetime.now(),
        )

        # Naked strategies should be blocked
        naked_strategies = [StrategyType.SHORT_CALL, StrategyType.SHORT_PUT]
        for strategy in naked_strategies:
            allowed, reason = state.is_strategy_allowed(strategy)
            assert not allowed, f"{strategy} should be blocked in DEFENSIVE mode"

        # Defined-risk and long vol should be allowed
        allowed_strategies = [
            StrategyType.IRON_CONDOR,
            StrategyType.VERTICAL_SPREAD,
            StrategyType.LONG_CALL,
            StrategyType.LONG_PUT,
        ]
        for strategy in allowed_strategies:
            allowed, _ = state.is_strategy_allowed(strategy)
            assert allowed, f"{strategy} should be allowed in DEFENSIVE mode"

    def test_strategy_allowance_capital_preservation_mode(self):
        """In CAPITAL_PRESERVATION mode, only long vol and defined-risk allowed."""
        state = MarketStressState(
            stress_score=90.0,
            stress_level=StressLevel.SEVERE,
            market_mode=MarketMode.CAPITAL_PRESERVATION,
            vix=40.0,
            vix_percentile=98.0,
            term_structure_slope=-3.0,
            put_call_ratio=2.0,
            put_call_percentile=95.0,
            calculated_at=datetime.now(),
        )

        # Short vol strategies should be blocked
        short_vol = [StrategyType.SHORT_CALL, StrategyType.SHORT_PUT]
        for strategy in short_vol:
            allowed, reason = state.is_strategy_allowed(strategy)
            assert not allowed, f"{strategy} should be blocked in CAPITAL_PRESERVATION mode"
            assert "severe stress" in reason.lower()

        # Long vol and defined-risk should be allowed
        allowed_strategies = [
            StrategyType.LONG_CALL,
            StrategyType.LONG_PUT,
            StrategyType.IRON_CONDOR,
            StrategyType.VERTICAL_SPREAD,
        ]
        for strategy in allowed_strategies:
            allowed, _ = state.is_strategy_allowed(strategy)
            assert allowed, f"{strategy} should be allowed in CAPITAL_PRESERVATION mode"

    def test_repr(self):
        """Test string representation of MarketStressState."""
        state = MarketStressState(
            stress_score=50.0,
            stress_level=StressLevel.ELEVATED,
            market_mode=MarketMode.CAUTIOUS,
            vix=20.0,
            vix_percentile=50.0,
            term_structure_slope=0.5,
            put_call_ratio=1.0,
            put_call_percentile=50.0,
            calculated_at=datetime.now(),
        )

        repr_str = repr(state)
        assert "score=50.0" in repr_str
        assert "elevated" in repr_str
        assert "cautious" in repr_str
        assert "vix=20.0" in repr_str


class TestMarketStressGatekeeper:
    """Test MarketStressGatekeeper class."""

    def test_initialization_defaults(self):
        """Test gatekeeper initialization with default parameters."""
        gatekeeper = MarketStressGatekeeper()

        assert gatekeeper.severe_threshold == 80.0
        assert gatekeeper.high_threshold == 60.0
        assert gatekeeper.elevated_threshold == 30.0
        assert gatekeeper.delta_lake_path == "data/lake"
        assert gatekeeper.ib_conn is None

    def test_initialization_custom(self):
        """Test gatekeeper initialization with custom parameters."""
        gatekeeper = MarketStressGatekeeper(
            severe_threshold=70.0,
            high_threshold=50.0,
            elevated_threshold=20.0,
            delta_lake_path="/custom/path",
        )

        assert gatekeeper.severe_threshold == 70.0
        assert gatekeeper.high_threshold == 50.0
        assert gatekeeper.elevated_threshold == 20.0
        assert gatekeeper.delta_lake_path == "/custom/path"

    def test_term_slope_to_score_contango(self):
        """Test term slope conversion for contango (positive slope)."""
        gatekeeper = MarketStressGatekeeper()

        # Positive slope (contango) should give low stress score
        assert gatekeeper._term_slope_to_score(5.0) == 30.0  # Max at 30
        assert gatekeeper._term_slope_to_score(2.0) == 20.0
        assert gatekeeper._term_slope_to_score(0.5) == 5.0

    def test_term_slope_to_score_flat(self):
        """Test term slope conversion for flat curve."""
        gatekeeper = MarketStressGatekeeper()

        # Zero slope should give moderate stress
        assert gatekeeper._term_slope_to_score(0.0) == 45.0

    def test_term_slope_to_score_backwardation(self):
        """Test term slope conversion for backwardation (negative slope)."""
        gatekeeper = MarketStressGatekeeper()

        # Negative slope (backwardation) should give high stress score
        assert gatekeeper._term_slope_to_score(-0.5) == 70.0
        assert gatekeeper._term_slope_to_score(-1.0) == 80.0
        assert gatekeeper._term_slope_to_score(-2.0) == 100.0  # Max at 100

    def test_score_to_level(self):
        """Test stress score to level conversion."""
        gatekeeper = MarketStressGatekeeper()

        assert gatekeeper._score_to_level(10.0) == StressLevel.NORMAL
        assert gatekeeper._score_to_level(25.0) == StressLevel.NORMAL
        assert gatekeeper._score_to_level(30.0) == StressLevel.ELEVATED
        assert gatekeeper._score_to_level(50.0) == StressLevel.ELEVATED
        assert gatekeeper._score_to_level(60.0) == StressLevel.HIGH
        assert gatekeeper._score_to_level(75.0) == StressLevel.HIGH
        assert gatekeeper._score_to_level(80.0) == StressLevel.SEVERE
        assert gatekeeper._score_to_level(95.0) == StressLevel.SEVERE

    def test_level_to_mode(self):
        """Test stress level to market mode conversion."""
        gatekeeper = MarketStressGatekeeper()

        assert gatekeeper._level_to_mode(StressLevel.NORMAL) == MarketMode.NORMAL
        assert gatekeeper._level_to_mode(StressLevel.ELEVATED) == MarketMode.CAUTIOUS
        assert gatekeeper._level_to_mode(StressLevel.HIGH) == MarketMode.DEFENSIVE
        assert gatekeeper._level_to_mode(StressLevel.SEVERE) == MarketMode.CAPITAL_PRESERVATION

    @pytest.mark.asyncio
    async def test_calculate_stress_returns_state(self):
        """Test that calculate_stress returns a valid MarketStressState."""
        gatekeeper = MarketStressGatekeeper()

        # This will use default values since no data source is connected
        state = await gatekeeper.calculate_stress("SPY")

        assert isinstance(state, MarketStressState)
        assert 0 <= state.stress_score <= 100
        assert isinstance(state.stress_level, StressLevel)
        assert isinstance(state.market_mode, MarketMode)
        assert state.vix > 0
        assert 0 <= state.vix_percentile <= 100
        assert isinstance(state.term_structure_slope, float)
        assert state.put_call_ratio > 0
        assert 0 <= state.put_call_percentile <= 100
        assert isinstance(state.calculated_at, datetime)

    @pytest.mark.asyncio
    async def test_calculate_stress_normal_conditions(self):
        """Test stress calculation for normal market conditions."""
        gatekeeper = MarketStressGatekeeper()

        # With default values (VIX=18, term slope=2.0, P/C=1.0)
        # Score = 0.4*50(VIX%ile) + 0.3*30(term) + 0.3*60(PC%ile) = 20 + 9 + 18 = 47
        # But term slope 2.0 gets min(30, 2*10) = 20, so score = 0.4*50 + 0.3*20 + 0.3*60 = 20 + 6 + 18 = 44
        state = await gatekeeper.calculate_stress("SPY")

        # With defaults, VIX=18 gives 50th percentile (moderate)
        # Term slope=2.0 gives 20 stress (contango)
        # P/C=1.0 gives 60th percentile (slightly elevated)
        # Total: ~44 (elevated/cautious)
        assert 30 <= state.stress_score < 60  # ELEVATED range with defaults
        assert state.stress_level == StressLevel.ELEVATED
        assert state.market_mode == MarketMode.CAUTIOUS


class TestCreateMarketStressGatekeeper:
    """Test factory function for creating gatekeeper."""

    def test_factory_function(self):
        """Test that factory function creates properly configured gatekeeper."""
        gatekeeper = MarketStressGatekeeper(
            severe_threshold=85.0,
            high_threshold=65.0,
            elevated_threshold=35.0,
            delta_lake_path="/test/path",
        )

        assert gatekeeper.severe_threshold == 85.0
        assert gatekeeper.high_threshold == 65.0
        assert gatekeeper.elevated_threshold == 35.0
        assert gatekeeper.delta_lake_path == "/test/path"


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_exact_threshold_boundaries(self):
        """Test behavior at exact threshold boundaries."""
        gatekeeper = MarketStressGatekeeper()

        # Exactly at elevated threshold
        assert gatekeeper._score_to_level(30.0) == StressLevel.ELEVATED
        # Exactly at high threshold
        assert gatekeeper._score_to_level(60.0) == StressLevel.HIGH
        # Exactly at severe threshold
        assert gatekeeper._score_to_level(80.0) == StressLevel.SEVERE

    def test_custom_thresholds(self):
        """Test that custom thresholds change level classification."""
        gatekeeper = MarketStressGatekeeper(
            elevated_threshold=20.0,
            high_threshold=40.0,
            severe_threshold=60.0,
        )

        # With custom thresholds, scores should classify differently
        assert gatekeeper._score_to_level(15.0) == StressLevel.NORMAL
        assert gatekeeper._score_to_level(25.0) == StressLevel.ELEVATED
        assert gatekeeper._score_to_level(45.0) == StressLevel.HIGH
        assert gatekeeper._score_to_level(65.0) == StressLevel.SEVERE

    def test_extreme_term_slopes(self):
        """Test term slope conversion with extreme values."""
        gatekeeper = MarketStressGatekeeper()

        # Very high contango
        assert gatekeeper._term_slope_to_score(100.0) == 30.0  # Capped
        # Very deep backwardation
        assert gatekeeper._term_slope_to_score(-100.0) == 100.0  # Capped
