"""
Test suite for StrategyBuilder bug fixes.

Tests cover:
- Strike selection logic
- Iron Condor structure validation
- Premium calculations
- Quantity validation
- Edge cases and error handling

Run with: pytest v5/tests/test_strategy_builder.py -v
"""

import pytest
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from v5.strategies.strategy_builder import StrategyBuilder
import polars as pl


class TestStrikeSelection:
    """Test strike selection methods."""

    def test_offset_selection_finds_closest_strike(self):
        """Offset-based selection should find closest available strike."""
        # StrategyBuilder works with config dict or None
        builder = StrategyBuilder(config=None)

        # Create test dataframe
        test_df = pl.DataFrame({
            'strike': [250, 255, 260, 265, 270, 275, 280],
            'right': ['CALL'] * 7,
            'bid': [1.0] * 7,
            'ask': [1.1] * 7,
            'delta': [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7],
        })

        # Test positive offset (should return strike > reference)
        result = builder._select_strike(
            test_df, 'CALL', 260, offset=10
        )
        assert result > 260, f"Expected >260, got {result}"
        assert result == 270, f"Expected 270, got {result}"

        # Test negative offset (should return strike < reference)
        result = builder._select_strike(
            test_df, 'CALL', 260, offset=-10
        )
        assert result < 260, f"Expected <260, got {result}"
        assert result == 250, f"Expected 250, got {result}"

    def test_offset_selection_raises_error_when_no_strike_available(self):
        """Should raise error when offset goes beyond available strikes."""
        config = None
        builder = StrategyBuilder(config)

        test_df = pl.DataFrame({
            'strike': [260, 265],
            'right': ['CALL'] * 2,
            'bid': [1.0] * 2,
            'ask': [1.1] * 2,
        })

        with pytest.raises(ValueError, match="No CALL strikes available"):
            builder._select_strike(test_df, 'CALL', 260, offset=100)

    def test_delta_range_selection(self):
        """Delta-based selection should find option within range."""
        config = None
        builder = StrategyBuilder(config)

        test_df = pl.DataFrame({
            'strike': [250, 255, 260, 265, 270],
            'right': ['CALL'] * 5,
            'bid': [1.0] * 5,
            'ask': [1.1] * 5,
            'delta': [0.10, 0.20, 0.30, 0.40, 0.50],
        })

        result = builder._select_strike(
            test_df, 'CALL', 260, delta_range=(0.25, 0.35)
        )
        assert result == 260, f"Expected 260 (delta=0.30), got {result}"


class TestIronCondorValidation:
    """Test Iron Condor structure validation."""

    def test_valid_structure_passes(self):
        """Valid Iron Condor structure should pass validation."""
        config = None
        builder = StrategyBuilder(config)

        # Should not raise
        builder._validate_iron_condor_structure(
            long_put_strike=250,
            short_put_strike=255,
            short_call_strike=265,
            long_call_strike=270,
            symbol='TEST'
        )

    def test_inverted_strikes_fail(self):
        """Inverted strikes should fail validation (Strategy 18 bug)."""
        config = None
        builder = StrategyBuilder(config)

        with pytest.raises(ValueError, match="Strikes not in ascending order"):
            builder._validate_iron_condor_structure(
                long_put_strike=260,
                short_put_strike=266,  # Too high
                short_call_strike=260,  # Too low (inverted!)
                long_call_strike=270,
                symbol='TEST'
            )

    def test_zero_width_spreads_fail(self):
        """Zero-width spreads should fail validation."""
        config = None
        builder = StrategyBuilder(config)

        with pytest.raises(ValueError, match="width <= 0"):
            builder._validate_iron_condor_structure(
                long_put_strike=260,
                short_put_strike=260,  # Same strike (zero width)
                short_call_strike=265,
                long_call_strike=270,
                symbol='TEST'
            )

    def test_narrow_widths_fail(self):
        """Widths < 1.0 should fail validation."""
        config = None
        builder = StrategyBuilder(config)

        with pytest.raises(ValueError, match="too narrow"):
            builder._validate_iron_condor_structure(
                long_put_strike=260,
                short_put_strike=260.5,  # Width = 0.5 (too narrow)
                short_call_strike=265,
                long_call_strike=270,
                symbol='TEST'
            )


class TestLegValidation:
    """Test leg validation."""

    def test_zero_premium_rejected(self):
        """Legs with zero premium should be rejected."""
        config = None
        builder = StrategyBuilder(config)

        legs = [
            {'premium': 1.50, 'quantity': 1},
            {'premium': 0.00, 'quantity': 1}  # Invalid
        ]

        with pytest.raises(ValueError, match="zero premium"):
            builder._validate_strategy_legs(legs, "TEST", "TEST")

    def test_zero_quantity_rejected(self):
        """Legs with zero quantity should be rejected."""
        config = None
        builder = StrategyBuilder(config)

        legs = [
            {'premium': 1.50, 'quantity': 1},
            {'premium': 1.50, 'quantity': 0}  # Invalid
        ]

        with pytest.raises(ValueError, match="zero quantity"):
            builder._validate_strategy_legs(legs, "TEST", "TEST")

    def test_missing_greeks_warning(self):
        """Missing Greeks should log warning but not fail."""
        config = None
        builder = StrategyBuilder(config)

        legs = [
            {'premium': 1.50, 'quantity': 1, 'delta': 0.20},
            {'premium': 1.50, 'quantity': 1, 'delta': 0.0}  # Missing delta
        ]

        # Should not raise, just warn
        builder._validate_strategy_legs(legs, "TEST", "TEST")

    def test_empty_legs_rejected(self):
        """Empty legs list should be rejected."""
        config = None
        builder = StrategyBuilder(config)

        with pytest.raises(ValueError, match="No legs generated"):
            builder._validate_strategy_legs([], "TEST", "TEST")


class TestPremiumCalculation:
    """Test premium calculation methods."""

    def test_mid_price_calculation(self):
        """Mid-price should be average of bid and ask."""
        config = None
        builder = StrategyBuilder(config)

        test_df = pl.DataFrame({
            'strike': [260],
            'right': ['CALL'],
            'bid': [1.50],
            'ask': [1.70],
            'delta': [0.30],
            'gamma': [0.01],
            'theta': [-0.05],
        })

        result = builder._get_option_data(test_df, 260, 'CALL')

        assert result['mid'] == 1.60, f"Expected 1.60, got {result['mid']}"
        assert result['bid'] == 1.50
        assert result['ask'] == 1.70

    def test_missing_price_raises_error(self):
        """Missing price data should raise error, not return zero."""
        config = None
        builder = StrategyBuilder(config)

        test_df = pl.DataFrame({
            'strike': [260],
            'right': ['CALL'],
            'bid': [0.0],  # No bid
            'ask': [0.0],  # No ask
            'delta': [0.30],
        })

        with pytest.raises(ValueError, match="No valid price data"):
            builder._get_option_data(test_df, 260, 'CALL')

    def test_missing_data_raises_error(self):
        """Missing option data should raise error."""
        config = None
        builder = StrategyBuilder(config)

        test_df = pl.DataFrame({
            'strike': [270],  # Different strike
            'right': ['CALL'],
            'bid': [1.50],
            'ask': [1.70],
        })

        with pytest.raises(ValueError, match="No option data found"):
            builder._get_option_data(test_df, 260, 'CALL')  # Strike not in DF

    def test_fallback_to_bid_when_ask_missing(self):
        """Should use bid if ask is missing."""
        config = None
        builder = StrategyBuilder(config)

        test_df = pl.DataFrame({
            'strike': [260],
            'right': ['CALL'],
            'bid': [1.50],
            'ask': [0.0],  # Missing ask
            'delta': [0.30],
        })

        result = builder._get_option_data(test_df, 260, 'CALL')
        assert result['mid'] == 1.50, f"Expected 1.50, got {result['mid']}"

    def test_fallback_to_ask_when_bid_missing(self):
        """Should use ask if bid is missing."""
        config = None
        builder = StrategyBuilder(config)

        test_df = pl.DataFrame({
            'strike': [260],
            'right': ['CALL'],
            'bid': [0.0],  # Missing bid
            'ask': [1.70],
            'delta': [0.30],
        })

        result = builder._get_option_data(test_df, 260, 'CALL')
        assert result['mid'] == 1.70, f"Expected 1.70, got {result['mid']}"


class TestIronCondorBuilding:
    """Test Iron Condor building with realistic data."""

    def test_build_iron_condor_with_realistic_data(self):
        """Should build valid Iron Condor from realistic option chain."""
        config = None
        builder = StrategyBuilder(config)

        # Create realistic option chain
        test_df = pl.DataFrame({
            'strike': [250, 255, 260, 265, 270, 275],
            'right': ['CALL'] * 3 + ['PUT'] * 3,
            'bid': [3.50, 2.00, 1.00, 0.80, 1.50, 2.50],
            'ask': [3.70, 2.20, 1.10, 0.90, 1.70, 2.70],
            'delta': [0.60, 0.45, 0.30, -0.25, -0.40, -0.55],
            'gamma': [0.02] * 6,
            'theta': [-0.10] * 6,
            'expiration_date': ['20250301'] * 6,
        })

        # Mock _get_option_snapshots to return test data
        def mock_get_snapshots(symbol):
            return test_df

        builder._get_option_snapshots = mock_get_snapshots

        # Mock _get_market_data
        async def mock_get_market_data(symbol, ib_conn):
            return (262.50, 0.20)

        builder._get_market_data = mock_get_market_data

        # Mock IB connection (not used in validation tests)
        class MockIB:
            pass

        import asyncio

        # This should succeed without errors
        try:
            legs = asyncio.run(builder.build_iron_condor('TEST', MockIB()))

            # Verify we got 4 legs
            assert len(legs) == 4, f"Expected 4 legs, got {len(legs)}"

            # Verify leg order
            assert legs[0]['action'] == 'SELL'
            assert legs[0]['right'] == 'CALL'
            assert legs[1]['action'] == 'BUY'
            assert legs[1]['right'] == 'CALL'
            assert legs[2]['action'] == 'SELL'
            assert legs[2]['right'] == 'PUT'
            assert legs[3]['action'] == 'BUY'
            assert legs[3]['right'] == 'PUT'

            # Verify all premiums > 0
            for leg in legs:
                assert leg['premium'] > 0, f"Leg has premium=0: {leg}"

            # Verify all quantities = 1
            for leg in legs:
                assert leg['quantity'] == 1, f"Leg has quantity != 1: {leg}"

        except Exception as e:
            pytest.fail(f"Failed to build Iron Condor: {e}")


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
