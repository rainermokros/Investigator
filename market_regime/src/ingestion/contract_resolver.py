"""
IBKR Contract Resolver

Creates properly configured IBKR contracts for different security types.
Handles Stock (STK) and Index (IND) contracts with correct exchange and currency settings.
"""

from ib_async import Stock, Index
from ib_async.contract import Contract


def get_contract(symbol: str, sec_type: str = "STK") -> Contract:
    """
    Create an IBKR contract with proper exchange and currency settings.

    Contract specifications:
    - STK (Stock/ETF): SMART exchange, USD currency (e.g., SPY, QQQ, IWM, GLD)
    - IND (Index): CBOE exchange (e.g., VIX)

    Args:
        symbol: Ticker symbol (e.g., 'SPY', 'QQQ', 'IWM', 'VIX', 'GLD')
        sec_type: Security type - 'STK' for stocks/ETFs, 'IND' for indexes

    Returns:
        Properly configured IBKR Contract object

    Raises:
        ValueError: If sec_type is not supported

    Examples:
        >>> spy_contract = get_contract('SPY', 'STK')
        >>> assert spy_contract.symbol == 'SPY'
        >>> assert spy_contract.secType == 'STK'

        >>> vix_contract = get_contract('VIX', 'IND')
        >>> assert vix_contract.symbol == 'VIX'
        >>> assert vix_contract.secType == 'IND'
    """
    if sec_type == "IND":
        # Index contract (e.g., VIX)
        # CBOE is the primary exchange for VIX
        return Index(symbol, "CBOE")

    elif sec_type == "STK":
        # Stock/ETF contract (e.g., SMART exchange for SPY, QQQ, IWM, GLD)
        # SMART enables smart routing across all available exchanges
        # USD is the currency for US equities
        return Stock(symbol, "SMART", "USD")

    else:
        raise ValueError(
            f"Unknown sec_type: {sec_type}. "
            f"Supported types: 'STK' (Stock/ETF), 'IND' (Index)"
        )
