"""
V4 Execution Types

Common data types used across execution modules.
"""

from typing import Dict, Any, Optional, List
from datetime import datetime
from dataclasses import dataclass


@dataclass
class TradeParams:
    """
    Trade parameters container.

    Attributes:
        symbol: Underlying symbol
        action: Trade action (SELL_PUT, BUY_CALL, etc.)
        strike: Strike price
        expiration: Expiration date (YYYYMMDD)
        dte: Days to expiration
        premium: Premium per share
        quantity: Number of contracts
        order_type: Order type (MARKET, LIMIT, STOP)
        limit_price: Limit price (for limit orders)
        stop_price: Stop price (for stop orders)
        probability: Model probability
        zone: Prediction zone
        time_in_force: Time in force for order (GTT, DAY, GTC, etc.)
        gtt_expire_time: Auto-cancel time for GTT orders
    """

    symbol: str
    action: str
    strike: float
    expiration: str
    dte: int
    premium: float
    quantity: int = 1
    order_type: str = 'LIMIT'
    limit_price: Optional[float] = None
    stop_price: Optional[float] = None
    probability: Optional[float] = None
    zone: Optional[str] = None
    time_in_force: str = 'GTT'  # GTT = Good Till Time
    gtt_expire_time: Optional[datetime] = None  # Auto-cancel time

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'symbol': self.symbol,
            'action': self.action,
            'strike': self.strike,
            'expiration': self.expiration,
            'dte': self.dte,
            'premium': self.premium,
            'quantity': self.quantity,
            'order_type': self.order_type,
            'limit_price': self.limit_price,
            'stop_price': self.stop_price,
            'probability': self.probability,
            'zone': self.zone,
            'time_in_force': self.time_in_force,
            'gtt_expire_time': self.gtt_expire_time.isoformat() if self.gtt_expire_time else None
        }


@dataclass
class TradeResult:
    """
    Trade execution result.

    Attributes:
        success: Whether execution was successful
        trade_id: Unique trade ID
        order_id: IB order ID
        message: Result message
        order_info: OrderInfo object
        execution_time: Time of execution
        errors: List of error messages
    """

    success: bool
    trade_id: Optional[str] = None
    order_id: Optional[int] = None
    message: str = ""
    order_info: Optional[Any] = None
    execution_time: Optional[datetime] = None
    errors: List[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'success': self.success,
            'trade_id': self.trade_id,
            'order_id': self.order_id,
            'message': self.message,
            'execution_time': self.execution_time.isoformat() if self.execution_time else None,
            'errors': self.errors
        }
