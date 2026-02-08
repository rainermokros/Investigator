"""
Data Freshness Checker for Strategy Module

Ensures option data is up-to-date before opening positions.
This prevents trading on stale data.

Usage:
    from v6.data.data_freshness import DataFreshnessChecker

    checker = DataFreshnessChecker()

    # Check if data is fresh enough
    if await checker.is_data_fresh(max_age_minutes=5):
        # Safe to open positions
        pass

    # Wait for fresh data (blocking)
    await checker.wait_for_fresh_data(max_age_minutes=5, timeout_seconds=120)
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import polars as pl
from loguru import logger


@dataclass
class FreshnessStatus:
    """Data freshness status for a symbol."""
    symbol: str
    latest_timestamp: datetime
    age_seconds: float
    is_fresh: bool
    unique_contracts: int
    total_snapshots: int


class DataFreshnessChecker:
    """
    Checks if option data is fresh enough for trading.

    **Freshness Criteria:**
    - Latest snapshot must be within max_age_minutes
    - Must have minimum unique contracts
    - All required symbols must have fresh data

    **Usage in Strategy:**
    - Check before opening positions
    - Wait for fresh data if stale
    - Log warnings when data is stale
    """

    def __init__(
        self,
        symbols: List[str] = ["SPY", "QQQ", "IWM"],
        option_snapshots_path: str = "data/lake/option_snapshots",
        default_max_age_minutes: int = 5,
        min_contracts_per_symbol: int = 50,
    ):
        """
        Initialize data freshness checker.

        Args:
            symbols: Symbols to check (default: SPY, QQQ, IWM)
            option_snapshots_path: Path to option snapshots Delta Lake
            default_max_age_minutes: Default maximum data age (default: 5 minutes)
            min_contracts_per_symbol: Minimum unique contracts required
        """
        self.symbols = symbols
        self.option_snapshots_path = option_snapshots_path
        self.default_max_age_minutes = default_max_age_minutes
        self.min_contracts_per_symbol = min_contracts_per_symbol

    def check_freshness(self, max_age_minutes: Optional[int] = None) -> Dict[str, FreshnessStatus]:
        """
        Check data freshness for all symbols.

        Args:
            max_age_minutes: Maximum data age in minutes (uses default if None)

        Returns:
            Dictionary mapping symbol to freshness status
        """
        max_age = max_age_minutes or self.default_max_age_minutes
        now = datetime.now()
        results = {}

        try:
            df = pl.read_delta(self.option_snapshots_path)

            for symbol in self.symbols:
                symbol_df = df.filter(pl.col("symbol") == symbol)

                if len(symbol_df) == 0:
                    logger.warning(f"⚠️  No data for {symbol}")
                    results[symbol] = FreshnessStatus(
                        symbol=symbol,
                        latest_timestamp=None,
                        age_seconds=float('inf'),
                        is_fresh=False,
                        unique_contracts=0,
                        total_snapshots=0
                    )
                    continue

                # Get latest timestamp
                latest_ts = symbol_df.select(pl.col("timestamp").max()).item()
                age_seconds = (now - latest_ts).total_seconds()

                # Count unique contracts
                unique_contracts = symbol_df.select(
                    ['symbol', 'strike', 'expiry', 'right']
                ).unique().height

                # Check if fresh
                is_fresh = (
                    age_seconds <= (max_age * 60) and
                    unique_contracts >= self.min_contracts_per_symbol
                )

                results[symbol] = FreshnessStatus(
                    symbol=symbol,
                    latest_timestamp=latest_ts,
                    age_seconds=age_seconds,
                    is_fresh=is_fresh,
                    unique_contracts=unique_contracts,
                    total_snapshots=len(symbol_df)
                )

        except Exception as e:
            logger.error(f"Error checking data freshness: {e}")
            # Return all symbols as not fresh on error
            for symbol in self.symbols:
                results[symbol] = FreshnessStatus(
                    symbol=symbol,
                    latest_timestamp=None,
                    age_seconds=float('inf'),
                    is_fresh=False,
                    unique_contracts=0,
                    total_snapshots=0
                )

        return results

    def is_data_fresh(self, max_age_minutes: Optional[int] = None) -> bool:
        """
        Check if all symbols have fresh data.

        Args:
            max_age_minutes: Maximum data age in minutes

        Returns:
            True if all symbols have fresh data, False otherwise
        """
        results = self.check_freshness(max_age_minutes)
        return all(status.is_fresh for status in results.values())

    async def wait_for_fresh_data(
        self,
        max_age_minutes: Optional[int] = None,
        timeout_seconds: int = 120,
        check_interval_seconds: int = 10,
    ) -> bool:
        """
        Wait for fresh data (blocking).

        Polls data freshness until all symbols are fresh or timeout.

        Args:
            max_age_minutes: Maximum data age in minutes
            timeout_seconds: Maximum time to wait (default: 2 minutes)
            check_interval_seconds: Time between checks (default: 10 seconds)

        Returns:
            True if data is fresh, False if timeout
        """
        max_age = max_age_minutes or self.default_max_age_minutes
        start_time = datetime.now()

        logger.info(f"⏳ Waiting for fresh option data (max_age: {max_age}min, timeout: {timeout_seconds}s)...")

        while True:
            # Check freshness
            results = self.check_freshness(max_age)

            # Log current status
            stale_symbols = [s for s, status in results.items() if not status.is_fresh]

            if len(stale_symbols) == 0:
                logger.info("✅ All option data is FRESH - ready for trading!")
                self._log_freshness_summary(results)
                return True

            # Check timeout
            elapsed = (datetime.now() - start_time).total_seconds()
            if elapsed >= timeout_seconds:
                logger.error(f"⏱️  Timeout waiting for fresh data ({timeout_seconds}s)")
                logger.error(f"   Stale symbols: {stale_symbols}")
                self._log_freshness_summary(results)
                return False

            # Log waiting status
            for symbol in stale_symbols:
                status = results[symbol]
                age_min = status.age_seconds / 60
                logger.info(
                    f"   ⏳ Waiting for {symbol}: "
                    f"{age_min:.1f} min old ({status.unique_contracts} contracts)"
                )

            # Wait before next check
            await asyncio.sleep(check_interval_seconds)

    def _log_freshness_summary(self, results: Dict[str, FreshnessStatus]) -> None:
        """Log freshness summary."""
        logger.info("=" * 70)
        logger.info("OPTION DATA FRESHNESS SUMMARY")
        logger.info("=" * 70)

        for symbol, status in results.items():
            if status.latest_timestamp:
                age_min = status.age_seconds / 60
                status_icon = "✅" if status.is_fresh else "⚠️"
                logger.info(
                    f"{status_icon} {symbol}: {age_min:.1f} min old | "
                    f"{status.unique_contracts} contracts | "
                    f"{status.total_snapshots} snapshots"
                )
            else:
                logger.warning(f"❌ {symbol}: NO DATA")

        all_fresh = all(status.is_fresh for status in results.values())
        logger.info("=" * 70)
        if all_fresh:
            logger.info("✅ ALL SYMBOLS FRESH - READY FOR TRADING")
        else:
            logger.warning("⚠️  SOME SYMBOLS STALE - WAIT FOR FRESH DATA")
        logger.info("=" * 70)


# Convenience function for quick checks
def check_option_data_fresh(
    symbols: List[str] = ["SPY", "QQQ", "IWM"],
    max_age_minutes: int = 5,
) -> bool:
    """
    Quick check if option data is fresh.

    Args:
        symbols: Symbols to check
        max_age_minutes: Maximum data age

    Returns:
        True if all symbols have fresh data
    """
    checker = DataFreshnessChecker(symbols=symbols)
    return checker.is_data_fresh(max_age_minutes=max_age_minutes)
