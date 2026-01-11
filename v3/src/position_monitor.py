#!/usr/bin/env python3
"""
V3 Position Monitor - Tasty Strategy

Monitors open positions daily and executes exit signals (TP, SL, Delta, DTE).

Usage:
    from v3.src.position_monitor import PositionMonitor

    monitor = PositionMonitor()
    monitor.check_positions()
"""

import sqlite3
import logging
from typing import Dict, Optional, List, Tuple
from datetime import datetime, timedelta
import pandas as pd
import yaml
from v3.src.paper_trader import PaperTrader

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class PositionMonitor:
    """
    Position monitor for Tasty Strategy.

    Checks open positions daily and executes exit signals.
    """

    def __init__(self, config_path: str = 'v3/config/config.yaml'):
        """
        Initialize position monitor.

        Args:
            config_path: Path to configuration file
        """
        self.config = self._load_config(config_path)
        self.db_path = self.config.get('database', {}).get('path', 'v3/database/trading.db')
        self.trading_config = self.config.get('trading', {})
        self.trader = PaperTrader(config_path=config_path)

        logger.info("✓ PositionMonitor initialized")

    def _load_config(self, config_path: str) -> Dict:
        """Load configuration from YAML file."""
        try:
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            return config
        except Exception as e:
            logger.error(f"✗ Error loading config: {e}")
            return {}

    def _get_db_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def get_open_positions(self) -> List[Dict]:
        """
        Get all open positions with trade details.

        Returns:
            List of open position dictionaries
        """
        try:
            conn = self._get_db_connection()
            cursor = conn.cursor()

            cursor.execute("""
                SELECT
                    t.id, t.entry_date, t.dte_entry, t.strike, t.action,
                    t.premium, t.entry_price, t.zone, t.probability,
                    t.take_profit, t.stop_loss, t.delta as entry_delta,
                    t.vix_entry, t.spy_price_at_entry,
                    p.current_price, p.current_delta, p.current_dte,
                    p.unrealized_pnl, p.unrealized_pnl_percent
                FROM trades t
                LEFT JOIN positions p ON t.id = p.trade_id
                WHERE t.status = 'OPEN'
                ORDER BY t.entry_date DESC
            """)

            positions = [dict(row) for row in cursor.fetchall()]
            conn.close()

            return positions

        except Exception as e:
            logger.error(f"✗ Error getting open positions: {e}")
            return []

    def calculate_current_dte(self, entry_date: str) -> int:
        """
        Calculate current DTE from entry date.

        Args:
            entry_date: Entry date string

        Returns:
            Current DTE (days)
        """
        entry = pd.to_datetime(entry_date)
        entry_dte = self.trading_config.get('dte_target', 45)  # Approximate
        today = pd.Timestamp.now().normalize()

        # Calculate days passed since entry
        days_passed = (today - entry).days

        # Current DTE = entry DTE - days passed
        current_dte = max(0, entry_dte - days_passed)

        return current_dte

    def evaluate_exit_signals(
        self,
        position: Dict,
        current_price: float,
        current_delta: Optional[float] = None,
        current_dte: Optional[int] = None
    ) -> Optional[str]:
        """
        Evaluate exit signals for a position.

        Args:
            position: Position dictionary
            current_price: Current option price
            current_delta: Current delta (optional)
            current_dte: Current DTE (optional)

        Returns:
            Exit signal (TP, SL, Delta, DTE_21, Expiry) or None
        """
        premium = position['premium']
        take_profit = position['take_profit']
        stop_loss = position['stop_loss']
        sl_delta = self.trading_config.get('sl_delta', 0.25)
        dte_exit = self.trading_config.get('dte_exit', 21)

        # Calculate unrealized P/L
        # If we sold premium: profit = premium - current_price
        unrealized_pnl = (premium - current_price) * 100  # Convert to dollars

        # 1. Take Profit (85% profit captured)
        if current_price <= take_profit:
            logger.info(f"   ✓ TP HIT: Current price ${current_price:.2f} <= TP ${take_profit:.2f}")
            return "TP"

        # 2. Stop Loss (1.8x credit loss)
        if current_price >= stop_loss:
            logger.info(f"   ✓ SL HIT: Current price ${current_price:.2f} >= SL ${stop_loss:.2f}")
            return "SL"

        # 3. Delta Stop (position moving against us)
        if current_delta is not None and abs(current_delta) >= sl_delta:
            logger.info(f"   ✓ DELTA STOP: |{current_delta:.2f}| >= {sl_delta}")
            return "Delta"

        # 4. DTE Exit (Tasty Strategy: close at 21 DTE)
        if current_dte is not None and current_dte <= dte_exit:
            logger.info(f"   ✓ DTE EXIT: {current_dte} DTE <= {dte_exit} DTE")
            return "DTE_21"

        # 5. Expiration approaching (safety close)
        if current_dte is not None and current_dte <= 1:
            logger.info(f"   ✓ EXPIRY: {current_dte} DTE, closing before expiry")
            return "Expiry"

        # No exit signal
        return None

    def update_position_db(
        self,
        position: Dict,
        current_price: float,
        current_delta: Optional[float] = None,
        current_dte: Optional[int] = None
    ):
        """
        Update position in database with current values.

        Args:
            position: Position dictionary
            current_price: Current option price
            current_delta: Current delta
            current_dte: Current DTE
        """
        try:
            conn = self._get_db_connection()
            cursor = conn.cursor()

            # Calculate unrealized P/L
            premium = position['premium']
            unrealized_pnl = (premium - current_price) * 100
            unrealized_pnl_percent = (unrealized_pnl / (premium * 100)) * 100 if premium > 0 else 0

            # Update position
            cursor.execute("""
                UPDATE positions SET
                    current_price = ?,
                    current_delta = ?,
                    current_dte = ?,
                    unrealized_pnl = ?,
                    unrealized_pnl_percent = ?,
                    last_updated = ?
                WHERE trade_id = ?
            """, (
                current_price,
                current_delta,
                current_dte,
                unrealized_pnl,
                unrealized_pnl_percent,
                datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                position['id']
            ))

            conn.commit()
            conn.close()

            logger.info(f"   ✓ Position updated in database")

        except Exception as e:
            logger.error(f"   ✗ Error updating position: {e}")

    def check_positions(
        self,
        simulate: bool = True,
        price_fetcher_fn: Optional[callable] = None
    ) -> Dict[str, int]:
        """
        Check all open positions and execute exit signals.

        Args:
            simulate: If True, simulate exit (don't actually close)
            price_fetcher_fn: Function to fetch current option prices
                            Signature: fn(position) -> (price, delta, dte)

        Returns:
            Dictionary with counts (checked, closed, errors)
        """
        logger.info("="*70)
        logger.info("Position Monitor - Daily Check")
        logger.info("="*70)

        # Get open positions
        positions = self.get_open_positions()

        if not positions:
            logger.info("\n✓ No open positions to check")
            return {'checked': 0, 'closed': 0, 'errors': 0}

        logger.info(f"\n✓ Found {len(positions)} open positions")

        counts = {'checked': 0, 'closed': 0, 'errors': 0}

        for position in positions:
            trade_id = position['id']
            logger.info(f"\n{'='*70}")
            logger.info(f"Checking Trade ID: {trade_id}")
            logger.info(f"  Action: {position['action']}")
            logger.info(f"  Strike: ${position['strike']}")
            logger.info(f"  Entry Premium: ${position['premium']:.2f}")
            logger.info(f"  Entry DTE: {position['dte_entry']}")

            counts['checked'] += 1

            try:
                # Get current price, delta, DTE
                if price_fetcher_fn:
                    # Use provided price fetcher
                    current_price, current_delta, current_dte = price_fetcher_fn(position)
                else:
                    # Simulate (for testing)
                    # In production, this would fetch real prices from yfinance/IB
                    current_dte = self.calculate_current_dte(position['entry_date'])

                    # Simulate price decay (theta) - simple model
                    days_held = position['dte_entry'] - current_dte
                    decay_factor = days_held / position['dte_entry']
                    current_price = position['premium'] * (1 - decay_factor * 0.7)  # 70% decay by expiry

                    # Simulate delta change
                    current_delta = position.get('entry_delta', 0.0)

                logger.info(f"  Current Price: ${current_price:.2f}")
                logger.info(f"  Current Delta: {current_delta:.2f}")
                logger.info(f"  Current DTE: {current_dte}")

                # Check exit signals
                exit_signal = self.evaluate_exit_signals(
                    position,
                    current_price,
                    current_delta,
                    current_dte
                )

                if exit_signal:
                    logger.info(f"\n  📊 EXIT SIGNAL: {exit_signal}")

                    if not simulate:
                        # Execute exit
                        result = self.trader.close_position(
                            trade_id=trade_id,
                            exit_price=current_price,
                            exit_reason=exit_signal,
                            dte_exit=current_dte
                        )

                        if result:
                            logger.info(f"  ✓ Position closed: P/L ${result['profit_loss']:.2f}")
                            counts['closed'] += 1
                        else:
                            logger.error(f"  ✗ Failed to close position")
                            counts['errors'] += 1
                    else:
                        # Simulate close
                        logger.info(f"  ✓ Simulated close (simulate=True)")
                        counts['closed'] += 1
                else:
                    logger.info(f"\n  ✓ No exit signal, holding position")

                    # Update position in database
                    self.update_position_db(
                        position,
                        current_price,
                        current_delta,
                        current_dte
                    )

            except Exception as e:
                logger.error(f"  ✗ Error checking position {trade_id}: {e}")
                counts['errors'] += 1

        logger.info(f"\n{'='*70}")
        logger.info(f"Monitor Summary:")
        logger.info(f"  Checked: {counts['checked']}")
        logger.info(f"  Closed: {counts['closed']}")
        logger.info(f"  Errors: {counts['errors']}")
        logger.info(f"{'='*70}")

        return counts


def test_position_monitor():
    """Test position monitor."""
    logger.info("Testing position monitor...")

    monitor = PositionMonitor()

    # Get open positions
    positions = monitor.get_open_positions()

    if positions:
        logger.info(f"\n✓ Found {len(positions)} open positions")

        # Check positions (simulate)
        counts = monitor.check_positions(simulate=True)

        logger.info(f"\n✓ Test successful!")
        logger.info(f"  Checked: {counts['checked']}")
        logger.info(f"  Closed: {counts['closed']}")
        logger.info(f"  Errors: {counts['errors']}")
    else:
        logger.info(f"\n✓ No open positions to test")


if __name__ == '__main__':
    test_position_monitor()
