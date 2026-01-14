"""
Unit tests for StrategyRouter class.

Tests:
    - test_route_bearish: prob=0.25 → PutSpreadStrategy
    - test_route_neutral: prob=0.55 → IronCondorStrategy
    - test_route_bullish: prob=0.75 → CallSpreadStrategy
    - test_route_invalid_probability: prob=1.5 returns None
    - test_route_batch: Routes multiple symbols correctly
"""

import pytest

from v4.strategies.strategy_router import StrategyRouter
from v4.strategies.base_strategy import TradeAction
from v4.config import Config


@pytest.fixture
def config():
    """Create test configuration."""
    return Config()


@pytest.fixture
def router(config):
    """Create StrategyRouter instance."""
    return StrategyRouter(config)


@pytest.fixture
def market_data():
    """Create mock market data."""
    return {
        'price': 450.0,
        'option_chain': {},
        'greeks': {}
    }


def test_router_initialization(router):
    """Test that router initializes with 3 strategies."""
    assert hasattr(router, 'put_spread')
    assert hasattr(router, 'iron_condor')
    assert hasattr(router, 'call_spread')


def test_route_bearish(router, market_data):
    """Test that probability 0.25 routes to PutSpreadStrategy."""
    signal = router.route(
        symbol='SPY',
        ml_probability=0.25,
        market_data=market_data
    )

    assert signal is not None
    assert signal.trade_signal.action == TradeAction.SELL_PUT
    assert signal.trade_signal.zone == 'BEARISH'
    assert signal.trade_signal.probability == 0.25


def test_route_neutral(router, market_data):
    """Test that probability 0.55 routes to IronCondorStrategy."""
    signal = router.route(
        symbol='SPY',
        ml_probability=0.55,
        market_data=market_data
    )

    assert signal is not None
    assert signal.trade_signal.action == TradeAction.IRON_CONDOR
    assert signal.trade_signal.zone == 'NEUTRAL'
    assert signal.trade_signal.probability == 0.55


def test_route_bullish(router, market_data):
    """Test that probability 0.75 routes to CallSpreadStrategy."""
    signal = router.route(
        symbol='SPY',
        ml_probability=0.75,
        market_data=market_data
    )

    assert signal is not None
    assert signal.trade_signal.action == TradeAction.SELL_CALL
    assert signal.trade_signal.zone == 'BULLISH'
    assert signal.trade_signal.probability == 0.75


def test_route_boundary_bearish_neutral(router, market_data):
    """Test boundary at 0.33 (should be neutral)."""
    # Exactly 0.33 should route to iron_condor (not bearish)
    signal = router.route(
        symbol='SPY',
        ml_probability=0.33,
        market_data=market_data
    )

    assert signal is not None
    assert signal.trade_signal.action == TradeAction.IRON_CONDOR
    assert signal.trade_signal.zone == 'NEUTRAL'


def test_route_boundary_neutral_bullish(router, market_data):
    """Test boundary at 0.66 (should be bullish)."""
    # Exactly 0.66 should route to call_spread (not neutral)
    signal = router.route(
        symbol='SPY',
        ml_probability=0.66,
        market_data=market_data
    )

    assert signal is not None
    assert signal.trade_signal.action == TradeAction.SELL_CALL
    assert signal.trade_signal.zone == 'BULLISH'


def test_route_invalid_probability(router, market_data):
    """Test that invalid probability returns None."""
    signal = router.route(
        symbol='SPY',
        ml_probability=1.5,  # Invalid
        market_data=market_data
    )

    assert signal is None


def test_route_probability_zero(router, market_data):
    """Test that probability 0.0 routes to bearish."""
    signal = router.route(
        symbol='SPY',
        ml_probability=0.0,
        market_data=market_data
    )

    assert signal is not None
    assert signal.trade_signal.action == TradeAction.SELL_PUT
    assert signal.trade_signal.zone == 'BEARISH'


def test_route_probability_one(router, market_data):
    """Test that probability 1.0 routes to bullish."""
    signal = router.route(
        symbol='SPY',
        ml_probability=1.0,
        market_data=market_data
    )

    assert signal is not None
    assert signal.trade_signal.action == TradeAction.SELL_CALL
    assert signal.trade_signal.zone == 'BULLISH'


def test_route_batch(router):
    """Test routing multiple symbols in batch."""
    predictions = {
        'SPY': 0.25,
        'QQQ': 0.55,
        'IWM': 0.75
    }

    def mock_loader(symbol):
        return {
            'price': 450.0,
            'option_chain': {},
            'greeks': {}
        }

    signals = router.route_batch(predictions, mock_loader)

    assert len(signals) == 3
    assert 'SPY' in signals
    assert 'QQQ' in signals
    assert 'IWM' in signals

    # Check strategies
    assert signals['SPY'].trade_signal.action == TradeAction.SELL_PUT
    assert signals['QQQ'].trade_signal.action == TradeAction.IRON_CONDOR
    assert signals['IWM'].trade_signal.action == TradeAction.SELL_CALL


def test_route_batch_with_invalid(router):
    """Test batch routing with one invalid probability."""
    predictions = {
        'SPY': 0.25,
        'QQQ': 1.5,  # Invalid
        'IWM': 0.75
    }

    def mock_loader(symbol):
        return {
            'price': 450.0,
            'option_chain': {},
            'greeks': {}
        }

    signals = router.route_batch(predictions, mock_loader)

    assert len(signals) == 3
    assert signals['SPY'] is not None
    assert signals['QQQ'] is None  # Invalid probability
    assert signals['IWM'] is not None
