"""
V4 Portfolio and Position Tracking

Tracks positions, calculates P&L, and manages portfolio state.
This module only handles data tracking - no trading execution logic.

Usage:
    from v4.data.portfolio import PositionTracker, Portfolio
    from v4.config import load_config

    config = load_config()
    tracker = PositionTracker(config)
    portfolio = tracker.get_portfolio()
"""

import logging
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum
import pandas as pd

from v4.utils.logging_setup import get_logger
from v4.utils.calculations import (
    calculate_pnl,
    calculate_pnl_percent,
    calculate_portfolio_delta,
)
from v4.utils.formatters import format_pnl, format_position
from v4.utils.errors import DataError
from v4.config import Config


class PositionStatus(Enum):
    """Position status enum."""
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    PENDING = "PENDING"


@dataclass
class Position:
    """
    Represents a trading position.

    Attributes:
        id: Unique position ID
        symbol: Underlying symbol
        action: Trade action (SELL_PUT, BUY_CALL, etc.)
        strike: Strike price
        expiration: Expiration date (YYYYMMDD)
        entry_date: Entry date
        entry_price: Entry price per share
        quantity: Number of contracts
        multiplier: Contract multiplier (usually 100)
        dte_entry: Days to expiration at entry
        current_price: Current option price
        current_dte: Current days to expiration
        delta: Current delta
        gamma: Current gamma
        theta: Current theta
        vega: Current vega
        status: Position status
        exit_date: Exit date (None if open)
        exit_price: Exit price (None if not exited)
        unrealized_pnl: Unrealized P&L
        realized_pnl: Realized P&L (when closed)
    """

    id: str
    symbol: str
    action: str
    strike: float
    expiration: str
    entry_date: str
    entry_price: float
    quantity: int = 1
    multiplier: int = 100
    dte_entry: int = 45
    current_price: float = 0.0
    current_dte: int = 45
    delta: float = 0.0
    gamma: float = 0.0
    theta: float = 0.0
    vega: float = 0.0
    status: PositionStatus = PositionStatus.OPEN
    exit_date: Optional[str] = None
    exit_price: Optional[float] = None
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0

    @property
    def is_open(self) -> bool:
        """Check if position is open."""
        return self.status == PositionStatus.OPEN

    @property
    def days_held(self) -> int:
        """Calculate days position has been held."""
        entry = datetime.fromisoformat(self.entry_date)
        if self.exit_date:
            exit_dt = datetime.fromisoformat(self.exit_date)
        else:
            exit_dt = datetime.now()
        return (exit_dt - entry).days

    @property
    def premium_received(self) -> float:
        """Premium received (for short positions) or paid (for long)."""
        if self.action.startswith('SELL'):
            return self.entry_price * self.quantity * self.multiplier
        else:
            return -self.entry_price * self.quantity * self.multiplier

    def calculate_unrealized_pnl(self) -> float:
        """
        Calculate unrealized P&L.

        Returns:
            Unrealized P&L in dollars
        """
        if not self.is_open:
            return 0.0

        pnl = calculate_pnl(
            self.entry_price,
            self.current_price,
            self.quantity,
            self.multiplier,
            self.action
        )
        return pnl

    def calculate_unrealized_pnl_percent(self) -> float:
        """
        Calculate unrealized P&L as percentage.

        Returns:
            Unrealized P&L percentage
        """
        if not self.is_open:
            return 0.0

        return calculate_pnl_percent(
            self.entry_price,
            self.current_price,
            self.action
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'id': self.id,
            'symbol': self.symbol,
            'action': self.action,
            'strike': self.strike,
            'expiration': self.expiration,
            'entry_date': self.entry_date,
            'entry_price': self.entry_price,
            'quantity': self.quantity,
            'multiplier': self.multiplier,
            'dte_entry': self.dte_entry,
            'current_price': self.current_price,
            'current_dte': self.current_dte,
            'delta': self.delta,
            'gamma': self.gamma,
            'theta': self.theta,
            'vega': self.vega,
            'status': self.status.value,
            'exit_date': self.exit_date,
            'exit_price': self.exit_price,
            'unrealized_pnl': self.unrealized_pnl,
            'realized_pnl': self.realized_pnl,
            'days_held': self.days_held,
            'premium_received': self.premium_received
        }


@dataclass
class PortfolioState:
    """
    Portfolio state snapshot.

    Attributes:
        timestamp: State timestamp
        total_value: Total portfolio value
        cash_balance: Cash balance
        positions_value: Value of all positions
        total_delta: Portfolio delta
        total_gamma: Portfolio gamma
        total_theta: Portfolio theta
        total_vega: Portfolio vega
        unrealized_pnl: Total unrealized P&L
        realized_pnl: Total realized P&L
        num_positions: Number of open positions
    """

    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    total_value: float = 0.0
    cash_balance: float = 0.0
    positions_value: float = 0.0
    total_delta: float = 0.0
    total_gamma: float = 0.0
    total_theta: float = 0.0
    total_vega: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    num_positions: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'timestamp': self.timestamp,
            'total_value': self.total_value,
            'cash_balance': self.cash_balance,
            'positions_value': self.positions_value,
            'total_delta': self.total_delta,
            'total_gamma': self.total_gamma,
            'total_theta': self.total_theta,
            'total_vega': self.total_vega,
            'unrealized_pnl': self.unrealized_pnl,
            'realized_pnl': self.realized_pnl,
            'num_positions': self.num_positions
        }


class PositionTracker:
    """
    Tracks positions and portfolio state.

    Provides methods for adding, updating, and querying positions.
    """

    def __init__(self, config: Config):
        """
        Initialize position tracker.

        Args:
            config: V4 configuration object
        """
        self.config = config
        self.logger = get_logger(__name__)
        self.positions: Dict[str, Position] = {}
        self._position_counter = 0

        self.logger.info("PositionTracker initialized")

    def add_position(
        self,
        symbol: str,
        action: str,
        strike: float,
        expiration: str,
        entry_price: float,
        quantity: int = 1,
        dte_entry: int = 45,
        **kwargs
    ) -> Position:
        """
        Add a new position.

        Args:
            symbol: Underlying symbol
            action: Trade action
            strike: Strike price
            expiration: Expiration date (YYYYMMDD)
            entry_price: Entry price
            quantity: Number of contracts
            dte_entry: Days to expiration at entry
            **kwargs: Additional position attributes

        Returns:
            Position object

        Example:
            >>> pos = tracker.add_position(
            ...     'SPY', 'SELL_PUT', 450, '20250228', 1.50,
            ...     quantity=2, dte_entry=45
            ... )
        """
        self._position_counter += 1
        position_id = f"POS_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{self._position_counter}"

        position = Position(
            id=position_id,
            symbol=symbol,
            action=action,
            strike=strike,
            expiration=expiration,
            entry_date=datetime.now().strftime('%Y-%m-%d'),
            entry_price=entry_price,
            quantity=quantity,
            dte_entry=dte_entry,
            current_price=entry_price,
            current_dte=dte_entry,
            status=PositionStatus.OPEN,
            **kwargs
        )

        self.positions[position_id] = position
        self.logger.info(
            f"Added position {position_id}: {symbol} {action} ${strike} "
            f"@ ${entry_price:.2f} x{quantity}"
        )

        return position

    def update_position(
        self,
        position_id: str,
        **kwargs
    ) -> Optional[Position]:
        """
        Update position attributes.

        Args:
            position_id: Position ID
            **kwargs: Attributes to update

        Returns:
            Updated position or None if not found

        Example:
            >>> tracker.update_position(
            ...     'POS_20250111_123456_1',
            ...     current_price=0.75,
            ...     delta=-0.15
            ... )
        """
        if position_id not in self.positions:
            self.logger.warning(f"Position {position_id} not found")
            return None

        position = self.positions[position_id]

        for key, value in kwargs.items():
            if hasattr(position, key):
                setattr(position, key, value)

        # Recalculate unrealized P&L if price updated
        if 'current_price' in kwargs:
            position.unrealized_pnl = position.calculate_unrealized_pnl()

        self.logger.debug(f"Updated position {position_id}")
        return position

    def close_position(
        self,
        position_id: str,
        exit_price: float
    ) -> Optional[Position]:
        """
        Close a position.

        Args:
            position_id: Position ID
            exit_price: Exit price

        Returns:
            Closed position or None if not found

        Example:
            >>> closed = tracker.close_position('POS_123', 0.75)
            >>> print(closed.realized_pnl)
            75.0
        """
        if position_id not in self.positions:
            self.logger.warning(f"Position {position_id} not found")
            return None

        position = self.positions[position_id]

        if not position.is_open:
            self.logger.warning(f"Position {position_id} already closed")
            return position

        # Calculate final P&L
        position.exit_price = exit_price
        position.exit_date = datetime.now().strftime('%Y-%m-%d')
        position.status = PositionStatus.CLOSED
        position.realized_pnl = calculate_pnl(
            position.entry_price,
            exit_price,
            position.quantity,
            position.multiplier,
            position.action
        )

        self.logger.info(
            f"Closed position {position_id}: P&L = {format_pnl(position.realized_pnl)}"
        )

        return position

    def get_position(self, position_id: str) -> Optional[Position]:
        """
        Get position by ID.

        Args:
            position_id: Position ID

        Returns:
            Position object or None
        """
        return self.positions.get(position_id)

    def get_open_positions(self) -> List[Position]:
        """
        Get all open positions.

        Returns:
            List of open positions
        """
        return [p for p in self.positions.values() if p.is_open]

    def get_closed_positions(self) -> List[Position]:
        """
        Get all closed positions.

        Returns:
            List of closed positions
        """
        return [p for p in self.positions.values() if not p.is_open]

    def get_positions_by_symbol(self, symbol: str) -> List[Position]:
        """
        Get all positions for a symbol.

        Args:
            symbol: Underlying symbol

        Returns:
            List of positions
        """
        return [p for p in self.positions.values() if p.symbol == symbol]

    def calculate_portfolio_state(self) -> PortfolioState:
        """
        Calculate current portfolio state.

        Returns:
            PortfolioState object

        Example:
            >>> state = tracker.calculate_portfolio_state()
            >>> print(f"Unrealized P&L: ${state.unrealized_pnl:.2f}")
        """
        open_positions = self.get_open_positions()

        total_delta = 0.0
        total_gamma = 0.0
        total_theta = 0.0
        total_vega = 0.0
        unrealized_pnl = 0.0
        realized_pnl = 0.0

        for position in open_positions:
            # Aggregate Greeks
            total_delta += position.delta * position.quantity * position.multiplier
            total_gamma += position.gamma * position.quantity * position.multiplier
            total_theta += position.theta * position.quantity * position.multiplier
            total_vega += position.vega * position.quantity * position.multiplier

            # Aggregate P&L
            unrealized_pnl += position.unrealized_pnl

        # Add realized P&L from closed positions
        for position in self.get_closed_positions():
            realized_pnl += position.realized_pnl

        state = PortfolioState(
            num_positions=len(open_positions),
            total_delta=total_delta,
            total_gamma=total_gamma,
            total_theta=total_theta,
            total_vega=total_vega,
            unrealized_pnl=unrealized_pnl,
            realized_pnl=realized_pnl
        )

        return state

    def get_portfolio_summary(self) -> Dict[str, Any]:
        """
        Get portfolio summary as dictionary.

        Returns:
            Portfolio summary dictionary

        Example:
            >>> summary = tracker.get_portfolio_summary()
            >>> print(summary['unrealized_pnl'])
            150.00
        """
        state = self.calculate_portfolio_state()
        open_positions = self.get_open_positions()
        closed_positions = self.get_closed_positions()

        # Calculate win/loss stats
        wins = sum(1 for p in closed_positions if p.realized_pnl > 0)
        losses = len(closed_positions) - wins

        return {
            **state.to_dict(),
            'open_positions': len(open_positions),
            'closed_positions': len(closed_positions),
            'wins': wins,
            'losses': losses,
            'win_rate': (wins / len(closed_positions) * 100) if closed_positions else 0.0
        }

    def to_dataframe(self, open_only: bool = True) -> pd.DataFrame:
        """
        Convert positions to pandas DataFrame.

        Args:
            open_only: Only include open positions

        Returns:
            DataFrame with position data
        """
        if open_only:
            positions = self.get_open_positions()
        else:
            positions = list(self.positions.values())

        data = [p.to_dict() for p in positions]
        return pd.DataFrame(data)

    def clear_closed_positions(self, days_old: int = 30) -> int:
        """
        Remove old closed positions from memory.

        Args:
            days_old: Remove positions closed more than this many days ago

        Returns:
            Number of positions removed

        Example:
            >>> removed = tracker.clear_closed_positions(days_old=90)
            >>> print(f"Removed {removed} old positions")
        """
        cutoff_date = datetime.now() - pd.Timedelta(days=days_old)
        to_remove = []

        for position_id, position in self.positions.items():
            if not position.is_open and position.exit_date:
                exit_date = datetime.fromisoformat(position.exit_date)
                if exit_date < cutoff_date:
                    to_remove.append(position_id)

        for position_id in to_remove:
            del self.positions[position_id]

        if to_remove:
            self.logger.info(f"Removed {len(to_remove)} old closed positions")

        return len(to_remove)
