#!/usr/bin/env python3
"""
V3 Paper Trading Engine - Tasty Strategy

Handles paper trading execution with database logging.
Supports automated trade entry, validation, and monitoring.

Usage:
    from v3.src.paper_trader import PaperTrader

    trader = PaperTrader()
    trade = trader.execute_trade(action="SELL_PUT", dte=45, strike=500, premium=2.50)
"""

import sqlite3
import logging
from typing import Dict, Optional, List, Tuple
from datetime import datetime
import pandas as pd
import yaml
import os

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class PaperTrader:
    """
    Paper trading engine for Tasty Strategy.

    Handles trade execution, validation, and database logging.
    """

    def __init__(self, config_path: str = 'v3/config/config.yaml', db_path: Optional[str] = None):
        """
        Initialize paper trader.

        Args:
            config_path: Path to configuration file
            db_path: Path to database (overrides config)
        """
        self.config = self._load_config(config_path)
        self.db_path = db_path or self.config.get('database', {}).get('path', 'v3/database/trading.db')
        self.trading_config = self.config.get('trading', {})

        # Initialize database
        self._init_database()

        logger.info("✓ PaperTrader initialized")

    def _load_config(self, config_path: str) -> Dict:
        """Load configuration from YAML file."""
        try:
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            logger.info(f"✓ Loaded config from {config_path}")
            return config
        except Exception as e:
            logger.error(f"✗ Error loading config: {e}")
            return {}

    def _init_database(self):
        """Initialize database connection and schema."""
        try:
            # Check if database exists
            if not os.path.exists(self.db_path):
                logger.info(f"Creating database at {self.db_path}")
                os.makedirs(os.path.dirname(self.db_path), exist_ok=True)

                # Read and execute schema
                schema_path = 'v3/database/schema.sql'
                if os.path.exists(schema_path):
                    with open(schema_path, 'r') as f:
                        schema_sql = f.read()

                    conn = sqlite3.connect(self.db_path)
                    cursor = conn.cursor()
                    cursor.executescript(schema_sql)
                    conn.commit()
                    conn.close()

                    logger.info("✓ Database schema created")
                else:
                    logger.warning(f"Schema file not found: {schema_path}")

        except Exception as e:
            logger.error(f"✗ Error initializing database: {e}")

    def _get_db_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # Return rows as dictionaries
        return conn

    def get_open_positions(self) -> List[Dict]:
        """
        Get all open positions.

        Returns:
            List of open position dictionaries
        """
        try:
            conn = self._get_db_connection()
            cursor = conn.cursor()

            cursor.execute("""
                SELECT * FROM v_open_positions
                ORDER BY entry_date DESC
            """)

            positions = [dict(row) for row in cursor.fetchall()]
            conn.close()

            logger.info(f"✓ Found {len(positions)} open positions")
            return positions

        except Exception as e:
            logger.error(f"✗ Error getting open positions: {e}")
            return []

    def get_available_capital(self) -> float:
        """
        Get available capital for new trades.

        Returns:
            Available capital in dollars
        """
        try:
            capital_per_trade = self.trading_config.get('capital_per_trade', 1000)
            max_positions = self.trading_config.get('max_positions', 3)

            open_positions = self.get_open_positions()
            used_capital = len(open_positions) * capital_per_trade
            total_capital = max_positions * capital_per_trade

            available = total_capital - used_capital

            logger.info(f"✓ Available capital: ${available:.2f} (${used_capital:.2f} used of ${total_capital:.2f})")
            return available

        except Exception as e:
            logger.error(f"✗ Error calculating available capital: {e}")
            return 0.0

    def validate_trade(
        self,
        action: str,
        dte: int,
        strike: float,
        premium: float
    ) -> Tuple[bool, str]:
        """
        Validate trade before execution.

        Args:
            action: Trading action (SELL_PUT, SELL_CALL, IRON_CONDOR)
            dte: Days to expiration
            strike: Strike price
            premium: Premium received

        Returns:
            Tuple of (is_valid, message)
        """
        logger.info("="*70)
        logger.info("Trade Validation")
        logger.info("="*70)

        # 1. Check DTE is in valid range
        dte_min = self.trading_config.get('dte_min', 40)
        dte_max = self.trading_config.get('dte_max', 50)

        logger.info(f"\n1. Checking DTE...")
        if not (dte_min <= dte <= dte_max):
            msg = f"DTE {dte} outside target range [{dte_min}-{dte_max}]"
            logger.warning(f"   ✗ {msg}")
            return False, msg
        logger.info(f"   ✓ DTE {dte} is in range [{dte_min}-{dte_max}]")

        # 2. Check position limits
        logger.info(f"\n2. Checking position limits...")
        max_positions = self.trading_config.get('max_positions', 3)
        open_positions = self.get_open_positions()

        if len(open_positions) >= max_positions:
            msg = f"Max positions reached ({max_positions})"
            logger.warning(f"   ✗ {msg}")
            return False, msg
        logger.info(f"   ✓ {len(open_positions)}/{max_positions} positions used")

        # 3. Check capital available
        logger.info(f"\n3. Checking capital...")
        capital_per_trade = self.trading_config.get('capital_per_trade', 1000)
        available_capital = self.get_available_capital()

        if capital_per_trade > available_capital:
            msg = f"Insufficient capital (${available_capital:.2f} < ${capital_per_trade:.2f})"
            logger.warning(f"   ✗ {msg}")
            return False, msg
        logger.info(f"   ✓ Sufficient capital (${available_capital:.2f} available)")

        # 4. Check premium is reasonable
        logger.info(f"\n4. Checking premium...")
        min_premium = self.trading_config.get('min_premium', 0.10)

        if premium < min_premium:
            msg = f"Premium too low (${premium:.2f} < ${min_premium:.2f})"
            logger.warning(f"   ✗ {msg}")
            return False, msg
        logger.info(f"   ✓ Premium acceptable (${premium:.2f})")

        logger.info(f"\n✓ Trade validation passed")
        return True, "Trade validation passed"

    def execute_trade(
        self,
        action: str,
        dte: int,
        strike: float,
        premium: float,
        prediction: Dict,
        vix_entry: Optional[float] = None,
        spy_price_at_entry: Optional[float] = None,
        delta: Optional[float] = None
    ) -> Optional[Dict]:
        """
        Execute paper trade and log to database.

        Args:
            action: Trading action (SELL_PUT, SELL_CALL, IRON_CONDOR)
            dte: Days to expiration
            strike: Strike price
            premium: Premium received
            prediction: Prediction dictionary from model
            vix_entry: VIX at entry
            spy_price_at_entry: SPY price at entry
            delta: Delta at entry

        Returns:
            Trade dictionary or None if execution fails
        """
        logger.info("="*70)
        logger.info("Executing Paper Trade")
        logger.info("="*70)

        # 1. Validate trade
        is_valid, msg = self.validate_trade(action, dte, strike, premium)
        if not is_valid:
            logger.error(f"✗ Trade validation failed: {msg}")
            return None

        # 2. Calculate TP and SL
        logger.info(f"\n2. Calculating TP and SL...")
        tp_percent = self.trading_config.get('tp_percent', 85) / 100  # 85%
        sl_multiplier = self.trading_config.get('sl_multiplier', 1.8)

        take_profit = premium * (1 - tp_percent)  # Buy back at 15% of premium
        stop_loss = premium * sl_multiplier  # Stop if loss > 1.8x credit

        logger.info(f"   Take Profit: ${take_profit:.2f} (85% profit)")
        logger.info(f"   Stop Loss: ${stop_loss:.2f} (1.8x credit)")

        # 3. Simulate slippage
        logger.info(f"\n3. Simulating slippage...")
        paper_trading_config = self.config.get('paper_trading', {})
        if paper_trading_config.get('simulate_slippage', True):
            slippage = paper_trading_config.get('slippage_per_contract', 0.05)
            premium -= slippage
            logger.info(f"   Slippage: ${slippage:.2f} per contract")
            logger.info(f"   Adjusted premium: ${premium:.2f}")

        # 4. Create trade record
        logger.info(f"\n4. Creating trade record...")

        trade_data = {
            'entry_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'dte_entry': dte,
            'strike': strike,
            'action': action,
            'premium': premium,
            'entry_price': premium,
            'prediction': prediction.get('prediction_name', 'UNKNOWN'),
            'probability': prediction.get('prob_up', 0.5),
            'zone': prediction.get('zone', 'UNKNOWN'),
            'take_profit': take_profit,
            'stop_loss': stop_loss,
            'delta': delta,
            'vix_entry': vix_entry,
            'spy_price_at_entry': spy_price_at_entry,
            'status': 'OPEN'
        }

        # 5. Save to database
        logger.info(f"\n5. Saving to database...")
        try:
            conn = self._get_db_connection()
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO trades (
                    entry_date, dte_entry, strike, action, premium, entry_price,
                    prediction, probability, zone, take_profit, stop_loss,
                    delta, vix_entry, spy_price_at_entry, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                trade_data['entry_date'],
                trade_data['dte_entry'],
                trade_data['strike'],
                trade_data['action'],
                trade_data['premium'],
                trade_data['entry_price'],
                trade_data['prediction'],
                trade_data['probability'],
                trade_data['zone'],
                trade_data['take_profit'],
                trade_data['stop_loss'],
                trade_data['delta'],
                trade_data['vix_entry'],
                trade_data['spy_price_at_entry'],
                trade_data['status']
            ))

            trade_id = cursor.lastrowid
            conn.commit()
            conn.close()

            trade_data['id'] = trade_id

            logger.info(f"   ✓ Trade saved with ID: {trade_id}")

        except Exception as e:
            logger.error(f"   ✗ Error saving to database: {e}")
            return None

        # 6. Create position record
        logger.info(f"\n6. Creating position record...")
        try:
            conn = self._get_db_connection()
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO positions (
                    trade_id, current_price, current_delta, current_dte,
                    unrealized_pnl, unrealized_pnl_percent, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                trade_id,
                premium,
                delta,
                dte,
                0.0,  # Unrealized P/L starts at 0
                0.0,  # Unrealized P/L % starts at 0%
                'OPEN'
            ))

            conn.commit()
            conn.close()

            logger.info(f"   ✓ Position created")

        except Exception as e:
            logger.error(f"   ✗ Error creating position: {e}")
            return None

        logger.info(f"\n✓ Trade executed successfully")
        logger.info(f"  ID: {trade_id}")
        logger.info(f"  Action: {action}")
        logger.info(f"  DTE: {dte}")
        logger.info(f"  Strike: ${strike}")
        logger.info(f"  Premium: ${premium:.2f}")
        logger.info(f"  Zone: {trade_data['zone']}")

        return trade_data

    def close_position(
        self,
        trade_id: int,
        exit_price: float,
        exit_reason: str,
        dte_exit: int
    ) -> Optional[Dict]:
        """
        Close position and update database.

        Args:
            trade_id: Trade ID
            exit_price: Exit price
            exit_reason: Reason for exit (TP, SL, Delta, DTE_21, Expiry)
            dte_exit: DTE at exit

        Returns:
            Updated trade dictionary or None if fails
        """
        logger.info("="*70)
        logger.info("Closing Position")
        logger.info("="*70)
        logger.info(f"Trade ID: {trade_id}")
        logger.info(f"Exit Reason: {exit_reason}")

        try:
            conn = self._get_db_connection()
            cursor = conn.cursor()

            # Get trade details
            cursor.execute("SELECT * FROM trades WHERE id = ?", (trade_id,))
            trade = dict(cursor.fetchone())

            if not trade:
                logger.error(f"✗ Trade {trade_id} not found")
                return None

            # Calculate P/L
            entry_price = trade['entry_price']
            profit_loss = (entry_price - exit_price) * 100  # Convert to dollars

            if profit_loss > 0:
                win_loss = "WIN"
            elif profit_loss < 0:
                win_loss = "LOSS"
            else:
                win_loss = "BREAKEVEN"

            # Update trade
            cursor.execute("""
                UPDATE trades SET
                    exit_date = ?,
                    dte_exit = ?,
                    exit_price = ?,
                    exit_reason = ?,
                    profit_loss = ?,
                    win_loss = ?,
                    status = 'CLOSED'
                WHERE id = ?
            """, (
                datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                dte_exit,
                exit_price,
                exit_reason,
                profit_loss,
                win_loss,
                trade_id
            ))

            # Update position
            cursor.execute("""
                UPDATE positions SET
                    status = 'CLOSED',
                    current_price = ?,
                    last_updated = ?
                WHERE trade_id = ?
            """, (
                exit_price,
                datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                trade_id
            ))

            conn.commit()
            conn.close()

            logger.info(f"✓ Position closed")
            logger.info(f"  P/L: ${profit_loss:.2f}")
            logger.info(f"  Result: {win_loss}")

            # Return updated trade
            trade['exit_date'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            trade['dte_exit'] = dte_exit
            trade['exit_price'] = exit_price
            trade['exit_reason'] = exit_reason
            trade['profit_loss'] = profit_loss
            trade['win_loss'] = win_loss
            trade['status'] = 'CLOSED'

            return trade

        except Exception as e:
            logger.error(f"✗ Error closing position: {e}")
            return None


def test_paper_trader():
    """Test paper trading engine."""
    logger.info("Testing paper trading engine...")

    trader = PaperTrader()

    # Test prediction
    prediction = {
        'prediction': 1,
        'prediction_name': 'UP',
        'prob_up': 0.75,
        'prob_down': 0.25,
        'zone': 'STRONG_UP',
        'action': 'SELL_PUT',
        'should_trade': True,
        'confidence': 0.8
    }

    # Execute test trade
    trade = trader.execute_trade(
        action="SELL_PUT",
        dte=45,
        strike=500.0,
        premium=2.50,
        prediction=prediction,
        vix_entry=15.0,
        spy_price_at_entry=500.0,
        delta=-0.3
    )

    if trade:
        logger.info(f"\n✓ Test successful!")
        logger.info(f"  Trade ID: {trade['id']}")
    else:
        logger.error(f"\n✗ Test failed")


if __name__ == '__main__':
    test_paper_trader()
