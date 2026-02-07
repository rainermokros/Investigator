"""
Derived Statistics Table (Stub)

This module provides a stub implementation for derived statistics.
The full implementation with Delta Lake integration will be added later.

For now, this provides a minimal interface that allows EnhancedMarketRegimeDetector
to function with default values when derived statistics are not available.
"""

import polars as pl
from loguru import logger


class DerivedStatisticsTable:
    """
    Stub implementation of DerivedStatisticsTable.

    This provides a minimal interface for derived statistics.
    Returns empty DataFrame when statistics are requested.
    """

    def __init__(self):
        """Initialize the derived statistics table (stub)."""
        logger.debug("DerivedStatisticsTable stub initialized")

    def read_latest_statistics(self, symbol: str, days: int = 5) -> pl.DataFrame:
        """
        Read latest derived statistics (stub - returns empty DataFrame).

        Args:
            symbol: Underlying symbol
            days: Number of days to look back

        Returns:
            Empty polars DataFrame
        """
        logger.debug(f"DerivedStatisticsTable.read_latest_statistics({symbol}, {days}) called - returning empty")
        return pl.DataFrame()
