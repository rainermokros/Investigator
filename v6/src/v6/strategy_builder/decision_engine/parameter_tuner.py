"""
Parameter Tuner - Auto-tune execution parameters based on historical performance.

This module provides the ParameterTuner class that analyzes historical execution
data from Delta Lake to automatically calculate optimal execution parameters.

Key features:
- Queries historical executions from Delta Lake
- Analyzes fill rates and slippage by symbol/strategy
- Calculates optimal tolerances automatically
- Updates EntryWorkflow parameters

Usage:
    from v6.strategy_builder.decision_engine.parameter_tuner import ParameterTuner

    tuner = ParameterTuner(lookback_days=30)

    # Get recommended parameters for a symbol
    params = await tuner.get_tolerance_for_symbol("SPY")
    print(f"Tolerance: {params['limit_tolerance']:.2%}")
    print(f"Min fill rate: {params['min_fill_rate']:.1%}")
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

import polars as pl
from loguru import logger


@dataclass
class ExecutionStats:
    """
    Historical execution statistics for a symbol/strategy combo.

    Attributes:
        symbol: Underlying symbol (SPY, QQQ, IWM)
        strategy_type: Strategy type (IRON_CONDOR, etc.) or "ALL"
        sample_count: Number of executions in sample

        Fill rate stats:
        - fill_rate: % of orders filled
        - fill_rate_limit: % filled at limit price
        - fill_rate_mid: % filled at mid or better

        Slippage stats:
        - avg_slippage_pct: Average vs mid
        - p90_slippage_pct: 90th percentile
        - max_slippage_pct: Worst case

        Timing stats:
        - avg_fill_time_sec: Average time to fill

        Calculated tolerances:
        - recommended_limit_tolerance: Limit price offset % from mid
        - recommended_min_fill_rate: Minimum fill rate threshold
    """
    symbol: str
    strategy_type: str
    sample_count: int

    # Fill rate stats
    fill_rate: float              # % of orders filled
    fill_rate_limit: float        # % filled at limit price
    fill_rate_mid: float          # % filled at mid or better

    # Slippage stats
    avg_slippage_pct: float       # Average vs mid
    p90_slippage_pct: float       # 90th percentile
    max_slippage_pct: float       # Worst case

    # Timing stats
    avg_fill_time_sec: float      # Average time to fill

    # Calculated tolerances
    recommended_limit_tolerance: float  # Limit price offset % from mid
    recommended_min_fill_rate: float    # Minimum fill rate threshold


class ParameterTuner:
    """
    Auto-tune execution parameters based on historical performance.

    Queries Delta Lake for:
    - Fill rates by symbol/strategy
    - Slippage distribution
    - Fill times

    Calculates optimal:
    - Limit price tolerance (offset from mid)
    - Minimum fill rate threshold
    - Order timeout (based on fill time)

    Attributes:
        lookback_days: Number of days to look back for historical data
        min_samples: Minimum samples required for statistical significance
        confidence_level: Confidence level for calculations (default 0.90)
    """

    def __init__(
        self,
        lookback_days: int = 30,
        min_samples: int = 10,
        confidence_level: float = 0.90
    ):
        """
        Initialize ParameterTuner.

        Args:
            lookback_days: Number of days to look back for historical data
            min_samples: Minimum samples required for statistical significance
            confidence_level: Confidence level for calculations
        """
        self.lookback_days = lookback_days
        self.min_samples = min_samples
        self.confidence_level = confidence_level
        self.logger = logger.bind(component="ParameterTuner")

    async def analyze_symbol(
        self,
        symbol: str,
        strategy_type: Optional[str] = None
    ) -> ExecutionStats:
        """
        Analyze execution statistics for a symbol.

        Queries historical executions from Delta Lake and calculates
        performance statistics. Returns conservative defaults if
        insufficient data available.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            strategy_type: Optional strategy filter (IRON_CONDOR, etc.)

        Returns:
            ExecutionStats with historical performance data
        """
        from v6.system_monitor.data.executions import ExecutionsTable

        executions = ExecutionsTable()

        # Query historical executions
        df = await executions.get_execution_stats(
            symbol=symbol,
            strategy_type=strategy_type,
            start_date=datetime.now() - timedelta(days=self.lookback_days)
        )

        if len(df) < self.min_samples:
            # Not enough data - return conservative defaults
            self.logger.info(
                f"Insufficient data for {symbol}: {len(df)} < {self.min_samples}. "
                f"Using conservative defaults."
            )
            return ExecutionStats(
                symbol=symbol,
                strategy_type=strategy_type or "ALL",
                sample_count=len(df),
                fill_rate=0.95,
                fill_rate_limit=0.90,
                fill_rate_mid=0.80,
                avg_slippage_pct=0.10,
                p90_slippage_pct=0.20,
                max_slippage_pct=0.50,
                avg_fill_time_sec=5.0,
                recommended_limit_tolerance=0.15,  # 15% default
                recommended_min_fill_rate=0.80,
            )

        # Calculate statistics
        # First calculate intermediate stats
        fill_rate = len(df.filter(pl.col('filled'))) / len(df)
        fill_rate_limit = len(df.filter(pl.col('filled_at_limit'))) / len(df)
        fill_rate_mid = len(df.filter(pl.col('filled_at_or_better_mid'))) / len(df)
        avg_slippage_pct = df['slippage_pct'].mean()
        p90_slippage_pct = df['slippage_pct'].quantile(0.9)
        max_slippage_pct = df['slippage_pct'].max()
        avg_fill_time_sec = df['fill_time_sec'].mean()

        # Calculate optimal tolerances
        recommended_limit_tolerance = self._calculate_tolerance_from_data(
            fill_rate_mid, p90_slippage_pct
        )
        recommended_min_fill_rate = self._calculate_min_fill_rate_from_data(fill_rate)

        # Now create the stats object with all values
        stats = ExecutionStats(
            symbol=symbol,
            strategy_type=strategy_type or "ALL",
            sample_count=len(df),
            fill_rate=fill_rate,
            fill_rate_limit=fill_rate_limit,
            fill_rate_mid=fill_rate_mid,
            avg_slippage_pct=avg_slippage_pct,
            p90_slippage_pct=p90_slippage_pct,
            max_slippage_pct=max_slippage_pct,
            avg_fill_time_sec=avg_fill_time_sec,
            recommended_limit_tolerance=recommended_limit_tolerance,
            recommended_min_fill_rate=recommended_min_fill_rate,
        )

        self.logger.info(
            f"Analyzed {symbol}: {stats.sample_count} samples, "
            f"fill_rate={stats.fill_rate:.1%}, "
            f"slippage={stats.avg_slippage_pct:.2f}%, "
            f"tolerance={stats.recommended_limit_tolerance:.2%}"
        )

        return stats

    def _calculate_tolerance_from_data(
        self,
        fill_rate_mid: float,
        p90_slippage_pct: float
    ) -> float:
        """
        Calculate optimal limit price tolerance from raw data.

        Logic:
        - If high slippage (>0.2%), tighten tolerance to avoid bad fills
        - If low slippage (<0.1%), relax tolerance for faster fills
        - Target 80% fill rate at mid or better

        Args:
            fill_rate_mid: Fill rate at midpoint or better
            p90_slippage_pct: 90th percentile slippage

        Returns:
            Recommended tolerance as percentage (0.15 = 15%)
        """
        # Start with P90 slippage as baseline
        base_tolerance = p90_slippage_pct

        # Adjust based on fill quality
        if fill_rate_mid < 0.7:
            # Poor fill quality - tighten tolerance
            return base_tolerance * 0.8
        elif fill_rate_mid > 0.9:
            # Excellent fill quality - relax tolerance
            return base_tolerance * 1.2
        else:
            return base_tolerance

    def _calculate_min_fill_rate_from_data(self, fill_rate: float) -> float:
        """
        Calculate minimum acceptable fill rate from raw data.

        Logic:
        - If fill rate is consistently high (>95%), set high threshold
        - If fill rate is volatile, set lower threshold to avoid false rejects

        Args:
            fill_rate: Overall fill rate

        Returns:
            Minimum fill rate threshold (0.0-1.0)
        """
        if fill_rate > 0.98:
            return 0.95
        elif fill_rate > 0.90:
            return 0.85
        else:
            return 0.75  # Conservative

    def _calculate_tolerance(self, stats: ExecutionStats) -> float:
        """
        Calculate optimal limit price tolerance.

        Logic:
        - If high slippage (>0.2%), tighten tolerance to avoid bad fills
        - If low slippage (<0.1%), relax tolerance for faster fills
        - Target 80% fill rate at mid or better

        Args:
            stats: ExecutionStats with historical performance

        Returns:
            Recommended tolerance as percentage (0.15 = 15%)
        """
        # Start with P90 slippage as baseline
        base_tolerance = stats.p90_slippage_pct

        # Adjust based on fill quality
        if stats.fill_rate_mid < 0.7:
            # Poor fill quality - tighten tolerance
            return base_tolerance * 0.8
        elif stats.fill_rate_mid > 0.9:
            # Excellent fill quality - relax tolerance
            return base_tolerance * 1.2
        else:
            return base_tolerance

    def _calculate_min_fill_rate(self, stats: ExecutionStats) -> float:
        """
        Calculate minimum acceptable fill rate.

        Logic:
        - If fill rate is consistently high (>95%), set high threshold
        - If fill rate is volatile, set lower threshold to avoid false rejects

        Args:
            stats: ExecutionStats with historical performance

        Returns:
            Minimum fill rate threshold (0.0-1.0)
        """
        if stats.fill_rate > 0.98:
            return 0.95
        elif stats.fill_rate > 0.90:
            return 0.85
        else:
            return 0.75  # Conservative

    async def get_tolerance_for_symbol(
        self,
        symbol: str
    ) -> dict:
        """
        Get recommended execution parameters for a symbol.

        Analyzes historical performance and returns a dict with
        recommended parameters for execution.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)

        Returns:
            Dict with keys:
            - limit_tolerance: Limit price offset % from mid
            - min_fill_rate: Minimum fill rate threshold
            - order_timeout: Order timeout in seconds
        """
        stats = await self.analyze_symbol(symbol)

        return {
            'limit_tolerance': stats.recommended_limit_tolerance,
            'min_fill_rate': stats.recommended_min_fill_rate,
            'order_timeout': min(30, stats.avg_fill_time_sec * 3),
        }

    async def analyze_all_symbols(
        self,
        symbols: list[str]
    ) -> dict[str, ExecutionStats]:
        """
        Analyze execution statistics for multiple symbols.

        Args:
            symbols: List of underlying symbols

        Returns:
            Dict mapping symbol to ExecutionStats
        """
        results = {}

        for symbol in symbols:
            try:
                stats = await self.analyze_symbol(symbol)
                results[symbol] = stats
            except Exception as e:
                self.logger.error(f"Failed to analyze {symbol}: {e}")
                # Continue with other symbols

        return results
