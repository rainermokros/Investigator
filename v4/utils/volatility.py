"""
IV Rank calculation utilities.

Implements IV Rank calculation for options strategy filtering.
IV Rank measures current IV relative to historical range (0-100%).

Usage:
    from v4.utils.volatility import calculate_iv_rank, get_iv_history

    # Get IV history from database
    iv_history = get_iv_history('SPY', lookback_days=252)

    # Calculate IV rank
    current_iv = 0.25  # 25% IV
    iv_rank = calculate_iv_rank(current_iv, iv_history)
    print(f"IV Rank: {iv_rank:.1f}%")
"""

from typing import List, Tuple
import sqlite3
from pathlib import Path


def calculate_iv_rank(current_iv: float, iv_history: List[float]) -> float:
    """
    Calculate IV rank as percentile.

    IV Rank = (Current IV - 1-Year Low IV) / (1-Year High IV - 1-Year Low IV) × 100

    Args:
        current_iv: Current implied volatility (0-1, e.g., 0.25 = 25%)
        iv_history: List of historical IV values

    Returns:
        IV rank percentage (0-100)

    Examples:
        >>> iv_history = [0.15, 0.18, 0.20, 0.22, 0.25, 0.28, 0.30]
        >>> calculate_iv_rank(0.25, iv_history)
        57.14  # IV at 57th percentile

        >>> calculate_iv_rank(0.15, iv_history)
        0.0    # At minimum

        >>> calculate_iv_rank(0.30, iv_history)
        100.0  # At maximum
    """
    # Insufficient data - return neutral
    if not iv_history or len(iv_history) < 20:
        return 50.0

    iv_min = min(iv_history)
    iv_max = max(iv_history)

    # No volatility variation - return neutral
    if iv_max == iv_min:
        return 50.0

    # Calculate IV rank as percentile
    iv_rank = ((current_iv - iv_min) / (iv_max - iv_min)) * 100

    # Clamp to valid range
    return max(0.0, min(100.0, iv_rank))


def get_iv_history(symbol: str, lookback_days: int = 252) -> List[float]:
    """
    Get historical IV from iv_history VIEW.

    The VIEW queries market_data with ROW_NUMBER() to deduplicate by day.
    Uses indexes on market_data for performance.

    Args:
        symbol: Underlying symbol (e.g., 'SPY', 'IWM', 'QQQ')
        lookback_days: Days of history (default 252 = 1 year trading days)

    Returns:
        List of IV values (0-1 format, e.g., 0.25 = 25%)

    Examples:
        >>> iv_history = get_iv_history('SPY', lookback_days=252)
        >>> print(f"Got {len(iv_history)} IV data points")
        Got 252 IV data points
    """
    db_path = Path(__file__).parent.parent.parent / 'db' / 'sentiment_data.db'

    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()

        cursor.execute(f"""
            SELECT iv FROM iv_history
            WHERE symbol = ?
            AND date >= date('now', '-{lookback_days} days')
            ORDER BY date DESC
        """, (symbol,))

        result = cursor.fetchall()
        return [row[0] for row in result if row[0] is not None]


def get_latest_iv(symbol: str) -> float:
    """
    Get most recent IV from iv_history VIEW.

    The VIEW queries market_data automatically - no data collection needed.

    Args:
        symbol: Underlying symbol

    Returns:
        Latest IV value (0-1 format) or None if not found

    Examples:
        >>> iv = get_latest_iv('SPY')
        >>> if iv:
        ...     print(f"Latest IV: {iv:.2%}")
    """
    db_path = Path(__file__).parent.parent.parent / 'db' / 'sentiment_data.db'

    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT iv FROM iv_history
            WHERE symbol = ?
            ORDER BY date DESC
            LIMIT 1
        """, (symbol,))

        result = cursor.fetchone()

        if result and result[0] is not None:
            return result[0]

        return None


def get_iv_percentile(current_iv: float, iv_history: List[float]) -> float:
    """
    Calculate IV percentile (alternative to IV rank).

    IV Percentile = % of days with IV below current IV

    Args:
        current_iv: Current implied volatility (0-1)
        iv_history: List of historical IV values

    Returns:
        IV percentile (0-100)

    Examples:
        >>> iv_history = [0.15, 0.18, 0.20, 0.22, 0.25, 0.28, 0.30]
        >>> get_iv_percentile(0.25, iv_history)
        71.43  # 5 of 7 days below current IV
    """
    if not iv_history or len(iv_history) < 20:
        return 50.0

    days_below = sum(1 for iv in iv_history if iv < current_iv)
    percentile = (days_below / len(iv_history)) * 100

    return percentile
