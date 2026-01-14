"""
Unit tests for PutSpreadStrategy class.

Tests:
    - test_bearish_zone_entry: ML probability 0.25 generates signal
    - test_above_zone_skip: ML probability 0.55 returns empty list
    - test_bullish_zone_skip: ML probability 0.75 returns empty list
    - test_two_legs_structure: Signal metadata has 2 legs
    - test_strategy_logging: log_strategy_execution() inserts to database
"""

import pytest
import sqlite3
from datetime import datetime

from v4.strategies.put_spread_strategy import PutSpreadStrategy
from v4.strategies.base_strategy import SignalType, TradeAction
from v4.config import Config


@pytest.fixture
def config():
    """Create test configuration."""
    return Config()


@pytest.fixture
def strategy(config):
    """Create PutSpreadStrategy instance."""
    return PutSpreadStrategy(config, target_dte=35, delta_short=0.25, wing_width=5.0)


@pytest.fixture
def market_data_bearish():
    """Create market data with bearish ML probability."""
    return {
        'symbol': 'SPY',
        'price': 450.0,
        'ml_probability': 0.25,  # Bearish zone
        'option_chain': {},
        'greeks': {}
    }


@pytest.fixture
def market_data_neutral():
    """Create market data with neutral ML probability."""
    return {
        'symbol': 'SPY',
        'price': 450.0,
        'ml_probability': 0.55,  # Neutral zone
        'option_chain': {},
        'greeks': {}
    }


@pytest.fixture
def market_data_bullish():
    """Create market data with bullish ML probability."""
    return {
        'symbol': 'SPY',
        'price': 450.0,
        'ml_probability': 0.75,  # Bullish zone
        'option_chain': {},
        'greeks': {}
    }


def test_bearish_zone_entry(strategy, market_data_bearish):
    """Test that ML probability 0.25 generates signal."""
    signals = strategy.analyze(market_data_bearish)

    assert len(signals) == 1
    signal = signals[0]

    assert signal.signal_type == SignalType.ENTRY
    assert signal.symbol == 'SPY'
    assert signal.confidence == 0.7
    assert signal.trade_signal is not None
    assert signal.trade_signal.action == TradeAction.SELL_PUT
    assert signal.trade_signal.zone == 'BEARISH'
    assert signal.trade_signal.probability == 0.25
    assert 'bearish zone' in signal.reason.lower()


def test_above_zone_skip(strategy, market_data_neutral):
    """Test that ML probability 0.55 returns empty list."""
    signals = strategy.analyze(market_data_neutral)

    assert len(signals) == 0


def test_bullish_zone_skip(strategy, market_data_bullish):
    """Test that ML probability 0.75 returns empty list."""
    signals = strategy.analyze(market_data_bullish)

    assert len(signals) == 0


def test_two_legs_structure(strategy, market_data_bearish):
    """Test that signal metadata has 2 legs."""
    signals = strategy.analyze(market_data_bearish)

    assert len(signals) == 1
    signal = signals[0]

    legs = signal.trade_signal.metadata.get('legs', [])
    assert len(legs) == 2

    # First leg: Short PUT
    assert legs[0]['leg_number'] == 1
    assert legs[0]['action'] == 'SELL'
    assert legs[0]['right'] == 'PUT'
    assert legs[0]['quantity'] == 1

    # Second leg: Long PUT
    assert legs[1]['leg_number'] == 2
    assert legs[1]['action'] == 'BUY'
    assert legs[1]['right'] == 'PUT'
    assert legs[1]['quantity'] == 1

    # Wing width
    short_strike = legs[0]['strike']
    long_strike = legs[1]['strike']
    assert short_strike - long_strike == 5.0  # wing_width


def test_strategy_parameters(strategy):
    """Test that strategy parameters are set correctly."""
    assert strategy.target_dte == 35
    assert strategy.delta_short == 0.25
    assert strategy.wing_width == 5.0
    assert strategy.min_premium == 0.50
    assert strategy.tp_percent == 0.80
    assert strategy.sl_multiplier == 2.0


def test_strategy_metadata(strategy):
    """Test that strategy metadata is set correctly."""
    assert strategy.name == 'PutSpreadStrategy'
    assert strategy.description == 'Bullish put spread for bearish ML predictions'
    assert 'target_dte' in strategy.parameters
    assert 'delta_short' in strategy.parameters


def test_strategy_logging(config, strategy, market_data_bearish):
    """Test that log_strategy_execution() inserts to database."""
    from v4.data.strategy_logger import StrategyLogger

    # Generate signal
    signals = strategy.analyze(market_data_bearish)
    assert len(signals) == 1

    signal = signals[0]
    legs = signal.trade_signal.metadata.get('legs', [])

    # Log to database
    logger_db = StrategyLogger()
    execution_id = logger_db.log_strategy_execution(
        execution_date=datetime.now().strftime('%Y-%m-%d'),
        symbol='SPY',
        ml_probability=0.25,
        strategy_type='PUT_SPREAD',
        oca_group='',
        legs=legs
    )

    # Verify insertion
    conn = sqlite3.connect('db/sentiment_data.db')
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM strategy_executions WHERE id = ?",
        (execution_id,)
    )
    row = cursor.fetchone()
    conn.close()

    assert row is not None
    assert row[2] == 'SPY'  # symbol (column index 2)
    assert row[4] == 'PUT_SPREAD'  # strategy_type (column index 4)

    # Clean up
    conn = sqlite3.connect('db/sentiment_data.db')
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM strategy_executions WHERE id = ?",
        (execution_id,)
    )
    conn.commit()
    conn.close()
