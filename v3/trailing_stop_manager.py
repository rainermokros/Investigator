#!/usr/bin/env python3
"""
V3 Trailing Stop Manager

Implements trailing stop functionality to lock in gains.
Moves take-profit level as position becomes profitable.

Features:
- Trail at specified percentage of peak profit
- Activate trail after profit threshold reached
- Never move TP below breakeven
- Configurable trail distance and activation

Usage:
    from v3.trailing_stop_manager import TrailingStopManager

    manager = TrailingStopManager()
    manager.update_trailing_stops()  # Run during monitoring
    should_close, new_tp = manager.check_trailing_stop(position_id)
"""

import sqlite3
import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from pathlib import Path

logger = logging.getLogger(__name__)


class TrailingStopManager:
    """
    Manages trailing stop orders for open positions.

    As positions become profitable, moves take-profit level to lock in gains.
    """

    def __init__(
        self,
        db_path: str = 'v3/database/trading.db',
        enable_trailing_stop: bool = True,
        trail_activation_pct: float = 0.70,      # Activate trail at 70% profit
        trail_distance_pct: float = 0.75,        # Trail at 75% of peak
        min_trail_profit_pct: float = 0.50,      # Minimum profit to trail (50%)
        never_below_breakeven: bool = True,       # Don't trail below breakeven
        max_trail_adjustments: int = 10           # Max trail adjustments per position
    ):
        """
        Initialize trailing stop manager.

        Args:
            db_path: Path to trading database
            enable_trailing_stop: Whether trailing stop is enabled
            trail_activation_pct: Profit % to activate trailing
            trail_distance_pct: Trail at this % of peak profit
            min_trail_profit_pct: Minimum profit before trailing
            never_below_breakeven: Never trail below breakeven
            max_trail_adjustments: Maximum number of trail adjustments
        """
        self.db_path = db_path
        self.enable_trailing_stop = enable_trailing_stop
        self.trail_activation_pct = trail_activation_pct
        self.trail_distance_pct = trail_distance_pct
        self.min_trail_profit_pct = min_trail_profit_pct
        self.never_below_breakeven = never_below_breakeven
        self.max_trail_adjustments = max_trail_adjustments

    def get_open_positions(self) -> List[Dict]:
        """
        Get all open positions with trailing stop data.

        Returns:
            List of position dicts
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT
                    id,
                    symbol,
                    action,
                    entry_price,
                    current_price,
                    premium,
                    unrealized_pnl,
                    unrealized_pnl_percent,
                    entry_date,
                    take_profit,
                    stop_loss,
                    trailing_stop_enabled,
                    trailing_stop_activation_pnl_pct,
                    trailing_stop_current_pnl_pct,
                    trailing_stop_adjustments_count,
                    peak_unrealized_pnl_pct,
                    peak_unrealized_pnl_date
                FROM positions
                WHERE exit_date IS NULL
                ORDER BY entry_date
            """)

            positions = []
            for row in cursor.fetchall():
                positions.append({
                    'id': row['id'],
                    'symbol': row['symbol'],
                    'action': row['action'],
                    'entry_price': row['entry_price'],
                    'current_price': row['current_price'],
                    'premium': row['premium'],
                    'unrealized_pnl': row['unrealized_pnl'] or 0.0,
                    'unrealized_pnl_pct': row['unrealized_pnl_percent'] or 0.0,
                    'entry_date': row['entry_date'],
                    'take_profit': row['take_profit'],
                    'stop_loss': row['stop_loss'],
                    'trailing_stop_enabled': row['trailing_stop_enabled'],
                    'trailing_stop_activation_pnl_pct': row['trailing_stop_activation_pnl_pct'],
                    'trailing_stop_current_pnl_pct': row['trailing_stop_current_pnl_pct'],
                    'trailing_stop_adjustments_count': row['trailing_stop_adjustments_count'] or 0,
                    'peak_unrealized_pnl_pct': row['peak_unrealized_pnl_pct'],
                    'peak_unrealized_pnl_date': row['peak_unrealized_pnl_date']
                })

            return positions

        except Exception as e:
            logger.error(f"Error loading positions: {e}")
            return []
        finally:
            conn.close()

    def check_trailing_stop_trigger(
        self,
        position: Dict
    ) -> Tuple[bool, float, str]:
        """
        Check if trailing stop should be triggered.

        Args:
            position: Position dict

        Returns:
            (should_close, new_tp_price, reason) tuple
        """
        # Check if trailing stop is enabled
        if not self.enable_trailing_stop:
            return False, position.get('take_profit'), "Trailing stop disabled"

        if not position.get('trailing_stop_enabled'):
            return False, position.get('take_profit'), "Trailing stop not enabled for position"

        current_pnl_pct = position.get('unrealized_pnl_pct', 0.0)
        trail_current_pct = position.get('trailing_stop_current_pnl_pct', None)
        adjustments_count = position.get('trailing_stop_adjustments_count', 0)

        # Check if we've hit maximum adjustments
        if adjustments_count >= self.max_trail_adjustments:
            logger.debug(f"Position {position['id']}: Max trail adjustments reached")
            return False, position.get('take_profit'), "Max adjustments reached"

        # Check if position has declined from peak
        if trail_current_pct is not None:
            # If current P&L is below trail level, close position
            if current_pnl_pct < trail_current_pct:
                logger.warning(
                    f"Position {position['id']}: Trailing stop triggered! "
                    f"Current: {current_pnl_pct:.1%}, Trail: {trail_current_pct:.1%}"
                )
                return True, position.get('take_profit'), f"Trailing stop: P&L dropped to {current_pnl_pct:.1%}"

        return False, position.get('take_profit'), "No trailing stop trigger"

    def update_trailing_stop(
        self,
        position: Dict
    ) -> Optional[float]:
        """
        Update trailing stop level for a position.

        Args:
            position: Position dict

        Returns:
            New trailing stop P&L % or None
        """
        current_pnl_pct = position.get('unrealized_pnl_pct', 0.0)
        peak_pnl_pct = position.get('peak_unrealized_pnl_pct', current_pnl_pct)
        trail_activation = position.get('trailing_stop_activation_pnl_pct', None)

        # Check if we should activate trailing stop
        if trail_activation is None:
            # Check if profit meets activation threshold
            if current_pnl_pct >= self.trail_activation_pct:
                # Activate trailing stop
                trail_activation = self.trail_activation_pct

                # Set initial trail level
                new_trail_level = current_pnl_pct * self.trail_distance_pct

                # Ensure minimum profit
                if self.never_below_breakeven:
                    new_trail_level = max(new_trail_level, self.min_trail_profit_pct)

                logger.info(
                    f"Position {position['id']}: Activating trailing stop at {current_pnl_pct:.1%} profit, "
                    f"trail level set to {new_trail_level:.1%}"
                )

                self._update_position_trail(
                    position['id'],
                    trail_activation,
                    new_trail_level,
                    current_pnl_pct
                )

                return new_trail_level

        else:
            # Trailing stop already active, update if we hit new peak
            if current_pnl_pct > peak_pnl_pct:
                # New peak! Update trail level
                new_trail_level = current_pnl_pct * self.trail_distance_pct

                # Ensure minimum profit
                if self.never_below_breakeven:
                    new_trail_level = max(new_trail_level, self.min_trail_profit_pct)

                # Only update if new trail is higher than current
                current_trail = position.get('trailing_stop_current_pnl_pct', 0.0)
                if new_trail_level > current_trail:
                    logger.info(
                        f"Position {position['id']}: New peak {current_pnl_pct:.1%}, "
                        f"raising trail to {new_trail_level:.1%}"
                    )

                    self._update_position_trail(
                        position['id'],
                        trail_activation,
                        new_trail_level,
                        current_pnl_pct,
                        increment_count=True
                    )

                    return new_trail_level

        return None

    def _update_position_trail(
        self,
        position_id: int,
        activation_pct: float,
        current_trail_pct: float,
        peak_pnl_pct: float,
        increment_count: bool = False
    ):
        """
        Update trailing stop data in database.

        Args:
            position_id: Position ID
            activation_pct: Activation P&L %
            current_trail_pct: Current trail P&L %
            peak_pnl_pct: Peak P&L %
            increment_count: Whether to increment adjustment count
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            if increment_count:
                cursor.execute("""
                    UPDATE positions
                    SET
                        trailing_stop_activation_pnl_pct = ?,
                        trailing_stop_current_pnl_pct = ?,
                        peak_unrealized_pnl_pct = ?,
                        peak_unrealized_pnl_date = ?,
                        trailing_stop_adjustments_count = trailing_stop_adjustments_count + 1
                    WHERE id = ?
                """, (
                    activation_pct,
                    current_trail_pct,
                    peak_pnl_pct,
                    datetime.now().isoformat(),
                    position_id
                ))
            else:
                cursor.execute("""
                    UPDATE positions
                    SET
                        trailing_stop_enabled = 1,
                        trailing_stop_activation_pnl_pct = ?,
                        trailing_stop_current_pnl_pct = ?,
                        peak_unrealized_pnl_pct = ?,
                        peak_unrealized_pnl_date = ?
                    WHERE id = ?
                """, (
                    activation_pct,
                    current_trail_pct,
                    peak_pnl_pct,
                    datetime.now().isoformat(),
                    position_id
                ))

            conn.commit()
            logger.debug(f"Updated trailing stop for position {position_id}")

        except Exception as e:
            logger.error(f"Error updating trailing stop: {e}")
            conn.rollback()
        finally:
            conn.close()

    def update_all_trailing_stops(self) -> List[Dict]:
        """
        Update trailing stops for all open positions.

        Returns:
            List of positions that triggered trailing stop (should close)
        """
        positions = self.get_open_positions()
        positions_to_close = []

        for position in positions:
            try:
                # Update trailing stop level
                self.update_trailing_stop(position)

                # Check if trailing stop triggered
                should_close, tp_price, reason = self.check_trailing_stop_trigger(position)

                if should_close:
                    positions_to_close.append({
                        'position_id': position['id'],
                        'symbol': position['symbol'],
                        'action': position['action'],
                        'reason': reason,
                        'unrealized_pnl_pct': position['unrealized_pnl_pct']
                    })

            except Exception as e:
                logger.error(f"Error updating trailing stop for position {position['id']}: {e}")

        return positions_to_close

    def enable_trailing_stop_for_position(self, position_id: int):
        """
        Enable trailing stop for a specific position.

        Args:
            position_id: Position ID
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                UPDATE positions
                SET trailing_stop_enabled = 1
                WHERE id = ?
            """, (position_id,))

            conn.commit()
            logger.info(f"Enabled trailing stop for position {position_id}")

        except Exception as e:
            logger.error(f"Error enabling trailing stop: {e}")
        finally:
            conn.close()

    def disable_trailing_stop_for_position(self, position_id: int):
        """
        Disable trailing stop for a specific position.

        Args:
            position_id: Position ID
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                UPDATE positions
                SET trailing_stop_enabled = 0
                WHERE id = ?
            """, (position_id,))

            conn.commit()
            logger.info(f"Disabled trailing stop for position {position_id}")

        except Exception as e:
            logger.error(f"Error disabling trailing stop: {e}")
        finally:
            conn.close()

    def print_trailing_stop_status(self):
        """Print trailing stop status for all positions."""
        positions = self.get_open_positions()

        print("\n" + "=" * 70)
        print("TRAILING STOP STATUS".center(70))
        print("=" * 70)

        if not positions:
            print("\nNo open positions")
            print("=" * 70)
            return

        for pos in positions:
            print(f"\nPosition {pos['id']}: {pos['symbol']} {pos['action']}")
            print(f"  Current P&L: {pos['unrealized_pnl_pct']:.1%}")
            print(f"  Trailing Stop: {'ENABLED' if pos.get('trailing_stop_enabled') else 'DISABLED'}")

            if pos.get('trailing_stop_enabled'):
                print(f"  Activation Level: {pos.get('trailing_stop_activation_pnl_pct', 0):.1%}")
                print(f"  Current Trail: {pos.get('trailing_stop_current_pnl_pct', 0):.1%}")
                print(f"  Peak P&L: {pos.get('peak_unrealized_pnl_pct', 0):.1%}")
                print(f"  Adjustments: {pos.get('trailing_stop_adjustments_count', 0)}")

                # Check if would trigger now
                should_close, _, reason = self.check_trailing_stop_trigger(pos)
                if should_close:
                    print(f"  ⚠ {reason}")
                else:
                    print(f"  ✓ No trigger")
            else:
                print(f"  Note: Trailing stop not enabled")

        print("\n" + "=" * 70)


# Convenience functions

def update_trailing_stops(db_path: str = 'v3/database/trading.db') -> List[Dict]:
    """
    Update trailing stops for all positions.

    Args:
        db_path: Path to trading database

    Returns:
        List of positions to close
    """
    manager = TrailingStopManager(db_path)
    return manager.update_all_trailing_stops()


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    manager = TrailingStopManager()

    # Show trailing stop status
    if len(sys.argv) > 1 and sys.argv[1] == '--status':
        manager.print_trailing_stop_status()

    # Update trailing stops
    elif len(sys.argv) > 1 and sys.argv[1] == '--update':
        print("Updating trailing stops...")
        positions_to_close = manager.update_all_trailing_stops()

        if positions_to_close:
            print(f"\n⚠ {len(positions_to_close)} position(s) hit trailing stop:")
            for pos in positions_to_close:
                print(f"  Position {pos['position_id']}: {pos['symbol']} {pos['action']}")
                print(f"    Reason: {pos['reason']}")
                print(f"    P&L at close: {pos['unrealized_pnl_pct']:.1%}")
        else:
            print("\n✓ No trailing stops triggered")

    else:
        print("Usage:")
        print("  python3 trailing_stop_manager.py --status    # Show trailing stop status")
        print("  python3 trailing_stop_manager.py --update    # Update trailing stops")
