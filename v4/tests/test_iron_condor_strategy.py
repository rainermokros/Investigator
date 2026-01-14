"""
Unit tests for IronCondorStrategy.

Test cases:
1. test_neutral_zone_entry(): ML probability 0.55 generates signal
2. test_below_zone_skip(): ML probability 0.25 returns empty list
3. test_above_zone_skip(): ML probability 0.75 returns empty list
4. test_four_legs_structure(): Signal metadata has 4 legs with correct structure
5. test_strategy_logging(): log_strategy_execution() inserts to database
"""

import pytest
import sqlite3
from datetime import datetime
from v4.strategies.iron_condor_strategy import IronCondorStrategy
from v4.strategies.base_strategy import SignalType, TradeAction
from v4.data.strategy_logger import StrategyLogger
from v4.config import Config


class TestIronCondorStrategy:
    """Test suite for IronCondorStrategy."""

    def setup_method(self):
        """Setup test fixtures."""
        self.config = Config()
        self.strategy = IronCondorStrategy(self.config)
        self.logger_db = StrategyLogger()
        self.test_db_path = "/home/bigballs/project/bot/db/sentiment_data.db"

    def teardown_method(self):
        """Cleanup after tests."""
        # Clean up test data from database
        conn = sqlite3.connect(self.test_db_path)
        cursor = conn.cursor()

        # Delete test executions (from today)
        today = datetime.now().strftime('%Y-%m-%d')
        cursor.execute(
            "DELETE FROM option_legs WHERE strategy_execution_id IN "
            "(SELECT id FROM strategy_executions WHERE execution_date = ?)",
            (today,)
        )
        cursor.execute(
            "DELETE FROM strategy_executions WHERE execution_date = ?",
            (today,)
        )

        conn.commit()
        conn.close()

    def test_neutral_zone_entry(self):
        """Test that ML probability 0.55 generates signal."""
        mock_market_data = {
            'symbol': 'SPY',
            'price': 450.0,
            'ml_probability': 0.55,  # Neutral zone
            'option_chain': {},  # Empty (uses placeholder methods)
            'greeks': {}
        }

        signals = self.strategy.analyze(mock_market_data)

        assert len(signals) == 1
        signal = signals[0]
        assert signal.signal_type == SignalType.ENTRY
        assert signal.symbol == 'SPY'
        assert signal.trade_signal is not None
        assert signal.trade_signal.action == TradeAction.IRON_CONDOR
        assert signal.trade_signal.probability == 0.55
        assert signal.trade_signal.zone == 'NEUTRAL'

    def test_below_zone_skip(self):
        """Test that ML probability 0.25 returns empty list."""
        mock_market_data = {
            'symbol': 'SPY',
            'price': 450.0,
            'ml_probability': 0.25,  # Below neutral zone
            'option_chain': {},
            'greeks': {}
        }

        signals = self.strategy.analyze(mock_market_data)

        assert len(signals) == 0

    def test_above_zone_skip(self):
        """Test that ML probability 0.75 returns empty list."""
        mock_market_data = {
            'symbol': 'SPY',
            'price': 450.0,
            'ml_probability': 0.75,  # Above neutral zone
            'option_chain': {},
            'greeks': {}
        }

        signals = self.strategy.analyze(mock_market_data)

        assert len(signals) == 0

    def test_four_legs_structure(self):
        """Test that Signal metadata has 4 legs with correct structure."""
        mock_market_data = {
            'symbol': 'SPY',
            'price': 450.0,
            'ml_probability': 0.55,
            'option_chain': {},
            'greeks': {}
        }

        signals = self.strategy.analyze(mock_market_data)

        assert len(signals) == 1
        signal = signals[0]
        legs = signal.trade_signal.metadata['legs']

        assert len(legs) == 4

        # Check leg structure
        expected_structure = [
            {'leg_number': 1, 'action': 'SELL', 'right': 'PUT'},
            {'leg_number': 2, 'action': 'BUY', 'right': 'PUT'},
            {'leg_number': 3, 'action': 'SELL', 'right': 'CALL'},
            {'leg_number': 4, 'action': 'BUY', 'right': 'CALL'}
        ]

        for i, leg in enumerate(legs):
            assert leg['leg_number'] == expected_structure[i]['leg_number']
            assert leg['action'] == expected_structure[i]['action']
            assert leg['right'] == expected_structure[i]['right']
            assert 'strike' in leg
            assert 'premium' in leg
            assert 'dte' in leg
            assert 'delta' in leg
            assert 'gamma' in leg
            assert 'theta' in leg
            assert 'vega' in leg

    def test_strategy_logging(self):
        """Test that log_strategy_execution() inserts to database."""
        # Create mock legs
        legs = [
            {
                'leg_number': 1,
                'action': 'SELL',
                'right': 'PUT',
                'strike': 435.0,
                'dte': 35,
                'premium': 1.50,
                'quantity': 1,
                'delta': -0.15,
                'gamma': 0.01,
                'theta': -0.05,
                'vega': 0.10
            },
            {
                'leg_number': 2,
                'action': 'BUY',
                'right': 'PUT',
                'strike': 430.0,
                'dte': 35,
                'premium': 1.00,
                'quantity': 1,
                'delta': -0.10,
                'gamma': 0.01,
                'theta': -0.04,
                'vega': 0.08
            },
            {
                'leg_number': 3,
                'action': 'SELL',
                'right': 'CALL',
                'strike': 465.0,
                'dte': 35,
                'premium': 1.50,
                'quantity': 1,
                'delta': 0.15,
                'gamma': 0.01,
                'theta': -0.05,
                'vega': 0.10
            },
            {
                'leg_number': 4,
                'action': 'BUY',
                'right': 'CALL',
                'strike': 470.0,
                'dte': 35,
                'premium': 1.00,
                'quantity': 1,
                'delta': 0.10,
                'gamma': 0.01,
                'theta': -0.04,
                'vega': 0.08
            }
        ]

        # Log strategy execution
        execution_id = self.logger_db.log_strategy_execution(
            execution_date=datetime.now().strftime('%Y-%m-%d'),
            symbol='SPY',
            ml_probability=0.55,
            strategy_type='IRON_CONDOR',
            oca_group='test_oca_group',
            legs=legs
        )

        # Verify execution record
        executions = self.logger_db.get_executions_by_date(
            datetime.now().strftime('%Y-%m-%d')
        )
        test_executions = [e for e in executions if e['oca_group'] == 'test_oca_group']

        assert len(test_executions) == 1
        execution = test_executions[0]
        assert execution['id'] == execution_id
        assert execution['symbol'] == 'SPY'
        assert execution['ml_probability'] == 0.55
        assert execution['strategy_type'] == 'IRON_CONDOR'
        assert execution['status'] == 'OPEN'

        # Verify leg records
        retrieved_legs = self.logger_db.get_legs_by_execution(execution_id)

        assert len(retrieved_legs) == 4
        for i, leg in enumerate(retrieved_legs):
            assert leg['leg_number'] == legs[i]['leg_number']
            assert leg['action'] == legs[i]['action']
            assert leg['right'] == legs[i]['right']
            assert leg['strike'] == legs[i]['strike']
            assert leg['premium'] == legs[i]['premium']
            assert leg['status'] == 'OPEN'

    def test_strategy_parameters(self):
        """Test that strategy parameters are set correctly."""
        assert self.strategy.target_dte == 35
        assert self.strategy.min_premium == 0.50
        assert self.strategy.delta_short == 0.15
        assert self.strategy.wing_width == 5.0
        assert self.strategy.tp_percent == 0.80
        assert self.strategy.sl_multiplier == 2.0

    def test_custom_parameters(self):
        """Test strategy with custom parameters."""
        custom_strategy = IronCondorStrategy(
            self.config,
            target_dte=40,
            min_premium=0.75,
            delta_short=0.20,
            wing_width=10.0
        )

        assert custom_strategy.target_dte == 40
        assert custom_strategy.min_premium == 0.75
        assert custom_strategy.delta_short == 0.20
        assert custom_strategy.wing_width == 10.0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
