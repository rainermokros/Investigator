"""
V4 Execution Package

Handles IB connectivity, order management, and trade execution.

All trading logic passes through this layer with proper risk checks.

Modules:
- ib_connection: IB connection lifecycle management
- order_manager: Order placement and management
- risk_manager: Pre-trade risk validation
- executor: Trade execution coordination

Usage:
    from v4.execution import (
        IBConnection,
        OrderManager,
        RiskManager,
        TradeExecutor
    )
"""

# =============================================================================
# IB Connection
# =============================================================================
from v4.execution.ib_connection import (
    IBConnection,
    ConnectionState,
)

__all__ = [
    "IBConnection",
    "ConnectionState",
]

# =============================================================================
# Order Management
# =============================================================================
from v4.execution.order_manager import (
    OrderManager,
    OrderInfo,
    OrderType,
    OrderStatus,
    OrderAction,
)

__all__ += [
    "OrderManager",
    "OrderInfo",
    "OrderType",
    "OrderStatus",
    "OrderAction",
]

# =============================================================================
# Risk Management
# =============================================================================
from v4.execution.risk_manager import (
    RiskManager,
)

__all__ += [
    "RiskManager",
]

# =============================================================================
# Trade Executor
# =============================================================================
from v4.execution.executor import (
    TradeExecutor,
    TradeParams,
    TradeResult,
)

__all__ += [
    "TradeExecutor",
    "TradeParams",
    "TradeResult",
]

__version__ = "4.0.0"
