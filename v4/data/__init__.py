"""
V4 Data Package

Handles market data retrieval, option chains, position tracking,
and database persistence.

All data operations - no trading logic.

Modules:
- market_data: Market data fetching with caching
- option_chain: Option chain management and filtering
- portfolio: Position tracking and portfolio state
- storage: Database persistence (trades, positions)

Usage:
    from v4.data import (
        MarketDataHandler,
        OptionChain,
        PositionTracker,
        TradeRepository,
        PositionRepository
    )
"""

# =============================================================================
# Market Data
# =============================================================================
from v4.data.market_data import (
    MarketDataHandler,
    MarketDataCache,
)

__all__ = [
    "MarketDataHandler",
    "MarketDataCache",
]

# =============================================================================
# Option Chain
# =============================================================================
from v4.data.option_chain import (
    OptionChain,
    OptionContract,
)

__all__ += [
    "OptionChain",
    "OptionContract",
]

# =============================================================================
# Portfolio
# =============================================================================
from v4.data.portfolio import (
    PositionTracker,
    Position,
    PositionStatus,
    PortfolioState,
)

__all__ += [
    "PositionTracker",
    "Position",
    "PositionStatus",
    "PortfolioState",
]

# =============================================================================
# Storage
# =============================================================================
from v4.data.storage import (
    TradeRepository,
    PositionRepository,
    DatabaseInitializer,
    get_db_connection,
)

__all__ += [
    "TradeRepository",
    "PositionRepository",
    "DatabaseInitializer",
    "get_db_connection",
]

__version__ = "4.0.0"
