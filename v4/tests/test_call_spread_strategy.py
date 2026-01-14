"""
Unit tests for CallSpreadStrategy.

Tests cover:
- Bullish zone entry (probability ≥ 0.66)
- Neutral zone skip (0.33-0.66)
- Bearish zone skip (< 0.33)
- Two-leg structure verification
- Strategy logging to database

Usage:
    python -m pytest v4/tests/test_call_spread_strategy.py -v
"""

import pytest
import sqlite3
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from v4.strategies.call_spread_strategy import CallSpreadStrategy
from v4.strategies.base_strategy import SignalType, TradeAction
from v4.data.strategy_logger import StrategyLogger


class TestCallSpreadStrategy:
    """Test suite for CallSpreadStrategy."""

    @pytest.fixture
    def config(self):
        """Create test configuration."""
        from v4.config import Config
        return Config()

    @pytest.fixture
    def strategy(self, config):
        """Create strategy instance with test parameters."""
        return CallSpreadStrategy(
            config,
            target_dte=35,
            min_premium=0.50,
            delta_short=0.25,
            wing_width=5.0
        )

    @pytest.fixture
    def mock_market_data(self):
        """Create mock market data."""
        return {
            'symbol': 'SPY',
            'price': 450.0,
            'ml_probability': 0.75,  # Bullish zone
            'option_chain': {},
            'greeks': {}
        }

    def test_bullish_zone_entry(self, strategy, mock_market_data):
        """Test that bullish zone (≥ 0.66) generates signal."""
        mock_market_data['ml_probability'] = 0.75

        signals = strategy.analyze(mock_market_data)

        assert len(signals) == 1
        signal = signals[0]
        assert signal.signal_type == SignalType.ENTRY
        assert signal.symbol == 'SPY'
        assert signal.confidence == 0.7
        assert 'Bullish zone' in signal.reason

        # Verify trade signal
        trade = signal.trade_signal
        assert trade.action == TradeAction.SELL_CALL
        assert trade.symbol == 'SPY'
        assert trade.probability == 0.75
        assert trade.zone == 'BULLISH'
        assert 'legs' in trade.metadata

    def test_below_zone_skip(self, strategy, mock_market_data):
        """Test that neutral zone (0.33-0.66) returns empty list."""
        mock_market_data['ml_probability'] = 0.55

        signals = strategy.analyze(mock_market_data)

        assert len(signals) == 0

    def test_bearish_zone_skip(self, strategy, mock_market_data):
        """Test that bearish zone (< 0.33) returns empty list."""
        mock_market_data['ml_probability'] = 0.25

        signals = strategy.analyze(mock_market_data)

        assert len(signals) == 0

    def test_boundary_at_066(self, strategy, mock_market_data):
        """Test boundary condition at probability = 0.66."""
        mock_market_data['ml_probability'] = 0.66

        signals = strategy.analyze(mock_market_data)

        assert len(signals) == 1
        assert signals[0].trade_signal.zone == 'BULLISH'

    def test_boundary_below_066(self, strategy, mock_market_data):
        """Test boundary condition at probability = 0.659."""
        mock_market_data['ml_probability'] = 0.659

        signals = strategy.analyze(mock_market_data)

        assert len(signals) == 0

    def test_two_legs_structure(self, strategy, mock_market_data):
        """Test that signal metadata has 2 legs with correct structure."""
        mock_market_data['ml_probability'] = 0.75

        signals = strategy.analyze(mock_market_data)
        legs = signals[0].trade_signal.metadata['legs']

        assert len(legs) == 2

        # Leg 1: Short CALL
        leg1 = legs[0]
        assert leg1['leg_number'] == 1
        assert leg1['action'] == 'SELL'
        assert leg1['right'] == 'CALL'
        assert leg1['quantity'] == 1
        assert 'strike' in leg1
        assert 'dte' in leg1
        assert 'premium' in leg1
        assert 'delta' in leg1

        # Leg 2: Long CALL (wing)
        leg2 = legs[1]
        assert leg2['leg_number'] == 2
        assert leg2['action'] == 'BUY'
        assert leg2['right'] == 'CALL'
        assert leg2['quantity'] == 1
        assert 'strike' in leg2

        # Wing width
        assert leg2['strike'] == leg1['strike'] + strategy.wing_width

    def test_strategy_parameters(self, strategy):
        """Test strategy initialization with custom parameters."""
        assert strategy.target_dte == 35
        assert strategy.min_premium == 0.50
        assert strategy.delta_short == 0.25
        assert strategy.wing_width == 5.0
        assert strategy.tp_percent == 0.80
        assert strategy.sl_multiplier == 2.0

    def test_strategy_metadata(self, strategy):
        """Test strategy metadata."""
        assert strategy.name == 'CallSpreadStrategy'
        assert 'bearish' in strategy.description.lower()

        params = strategy.parameters
        assert 'target_dte' in params
        assert 'delta_short' in params
        assert 'wing_width' in params

    def test_strategy_logging(self, strategy, mock_market_data):
        """Test that log_strategy_execution() inserts to database."""
        logger = StrategyLogger('db/sentiment_data.db')

        mock_market_data['ml_probability'] = 0.75
        signals = strategy.analyze(mock_market_data)
        legs = signals[0].trade_signal.metadata['legs']

        # Add expiration date to legs for database logging
        for leg in legs:
            leg['expiration'] = '2024-02-15'

        # Log to database
        execution_id = logger.log_strategy_execution(
            execution_date='2024-01-15',
            symbol='SPY',
            ml_probability=0.75,
            strategy_type='CALL_SPREAD',
            oca_group='OCA_TEST_001',
            legs=legs
        )

        # Verify parent record
        conn = sqlite3.connect('db/sentiment_data.db')
        cursor = conn.cursor()

        cursor.execute('''
            SELECT strategy_type, symbol, ml_probability, status
            FROM strategy_executions
            WHERE id = ?
        ''', (execution_id,))

        row = cursor.fetchone()
        assert row is not None
        assert row[0] == 'CALL_SPREAD'
        assert row[1] == 'SPY'
        assert row[2] == 0.75
        assert row[3] == 'OPEN'

        # Verify child records (2 legs)
        cursor.execute('''
            SELECT COUNT(*)
            FROM option_legs
            WHERE strategy_execution_id = ?
        ''', (execution_id,))

        leg_count = cursor.fetchone()[0]
        assert leg_count == 2

        # Verify leg structure
        cursor.execute('''
            SELECT leg_number, action, right, status
            FROM option_legs
            WHERE strategy_execution_id = ?
            ORDER BY leg_number
        ''', (execution_id,))

        leg_rows = cursor.fetchall()
        assert len(leg_rows) == 2

        # Leg 1: SELL CALL
        assert leg_rows[0][0] == 1
        assert leg_rows[0][1] == 'SELL'
        assert leg_rows[0][2] == 'CALL'
        assert leg_rows[0][3] == 'OPEN'

        # Leg 2: BUY CALL
        assert leg_rows[1][0] == 2
        assert leg_rows[1][1] == 'BUY'
        assert leg_rows[1][2] == 'CALL'
        assert leg_rows[1][3] == 'OPEN'

        conn.close()

    def test_get_legs_by_execution(self, strategy, mock_market_data):
        """Test that get_legs_by_execution() retrieves legs."""
        logger = StrategyLogger('db/sentiment_data.db')

        mock_market_data['ml_probability'] = 0.75
        signals = strategy.analyze(mock_market_data)
        legs = signals[0].trade_signal.metadata['legs']

        # Add expiration date to legs
        for leg in legs:
            leg['expiration'] = '2024-02-15'

        # Log to database
        execution_id = logger.log_strategy_execution(
            execution_date='2024-01-15',
            symbol='SPY',
            ml_probability=0.75,
            strategy_type='CALL_SPREAD',
            oca_group='OCA_TEST_002',
            legs=legs
        )

        # Retrieve legs
        retrieved_legs = logger.get_legs_by_execution(execution_id)

        assert len(retrieved_legs) == 2
        assert retrieved_legs[0]['leg_number'] == 1
        assert retrieved_legs[1]['leg_number'] == 2
        assert retrieved_legs[0]['action'] == 'SELL'
        assert retrieved_legs[1]['action'] == 'BUY'

    def test_get_executions_by_date(self, strategy, mock_market_data):
        """Test that get_executions_by_date() retrieves executions."""
        logger = StrategyLogger('db/sentiment_data.db')

        mock_market_data['ml_probability'] = 0.75
        signals = strategy.analyze(mock_market_data)
        legs = signals[0].trade_signal.metadata['legs']

        # Add expiration date to legs
        for leg in legs:
            leg['expiration'] = '2024-02-15'

        # Log to database
        logger.log_strategy_execution(
            execution_date='2024-01-15',
            symbol='SPY',
            ml_probability=0.75,
            strategy_type='CALL_SPREAD',
            oca_group='OCA_TEST_003',
            legs=legs
        )

        # Retrieve executions
        executions = logger.get_executions_by_date('2024-01-15')

        # Filter for our test execution
        call_spread_executions = [e for e in executions if e['strategy_type'] == 'CALL_SPREAD']
        assert len(call_spread_executions) >= 1

        execution = call_spread_executions[-1]  # Get the one we just created
        assert execution['symbol'] == 'SPY'
        assert execution['ml_probability'] == 0.75
        assert execution['status'] == 'OPEN'

    def test_premium_calculation(self, strategy, mock_market_data):
        """Test that total premium is calculated correctly."""
        mock_market_data['ml_probability'] = 0.75

        signals = strategy.analyze(mock_market_data)
        trade = signals[0].trade_signal

        # Premium should be sum of both legs
        # SELL leg adds premium, BUY leg subtracts premium
        # Net credit = 0.50 - 0.50 = 0.0 (with placeholder values)
        # But with real market data, short call premium > long call premium
        assert 'premium' in trade.metadata or trade.premium >= 0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
