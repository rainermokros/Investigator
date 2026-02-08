"""
Regime-Specific Performance Analysis

Analyzes strategy performance across different market regimes.
Helps understand when a strategy performs best and guide deployment decisions.

Key features:
- RegimePerformanceAnalyzer: Analyze performance by regime
- Uses EnhancedMarketRegimeDetector for regime classification
- Calculates per-regime metrics (Sharpe, win rate, avg P&L)
- Identifies best/worst regimes for strategy
- Regime distribution analysis

Reference: .planning/phases/11-backtesting-validation/11-RESEARCH.md Pattern 5
"""

from dataclasses import dataclass, field
from datetime import datetime, date
from typing import Optional, List, Dict, Any, Union
from enum import Enum

import numpy as np
import polars as pl
from loguru import logger

from v6.strategy_builder.decision_engine.enhanced_market_regime import (
    EnhancedMarketRegimeDetector,
    EnhancedMarketRegime,
)
from v6.strategy_builder.decision_engine.market_regime import MarketOutlook, IVLevel


class Regime(str, Enum):
    """Market regimes for analysis."""
    BULL = "bull"
    BEAR = "bear"
    VOLATILE = "volatile"
    NEUTRAL = "neutral"


@dataclass
class RegimeMetrics:
    """Performance metrics for a specific regime."""
    regime: str
    num_trades: int
    total_pnl: float
    avg_pnl: float
    std_pnl: float
    win_rate: float
    profit_factor: float
    sharpe_ratio: float
    avg_duration: float
    max_drawdown: float
    total_return: float


@dataclass
class RegimeAnalysisResult:
    """Results from regime performance analysis."""
    regime_metrics: Dict[str, RegimeMetrics]
    best_regime: str
    worst_regime: str
    regime_distribution: Dict[str, float]  # Percentage of trades in each regime
    regime_comparison: Dict[str, Any]  # Comparative metrics
    num_total_trades: int
    overall_return: float


class RegimePerformanceAnalyzer:
    """
    Analyze strategy performance across market regimes.

    Uses EnhancedMarketRegimeDetector to classify market conditions
    and calculates performance metrics for each regime.

    Usage:
        analyzer = RegimePerformanceAnalyzer()

        result = analyzer.analyze_by_regime(
            trades=trades_df,
            market_data=market_df
        )

        print(f"Best regime: {result.best_regime}")
        for regime, metrics in result.regime_metrics.items():
            print(f"{regime}: Sharpe={metrics.sharpe_ratio:.2f}, Win Rate={metrics.win_rate:.1%}")
    """

    def __init__(
        self,
        regime_detector: Optional[EnhancedMarketRegimeDetector] = None,
    ):
        """
        Initialize regime performance analyzer.

        Args:
            regime_detector: Optional EnhancedMarketRegimeDetector
        """
        self.regime_detector = regime_detector or EnhancedMarketRegimeDetector()

        logger.info("Initialized regime performance analyzer")

    async def analyze_by_regime(
        self,
        trades: Union[pl.DataFrame, List[Dict[str, Any]]],
        market_data: Optional[pl.DataFrame] = None,
        symbol: str = "SPY",
    ) -> RegimeAnalysisResult:
        """
        Analyze trade performance by market regime.

        For each trade:
        1. Get market state at entry date
        2. Detect regime using detector
        3. Group trades by regime
        4. Calculate per-regime metrics

        Args:
            trades: DataFrame with columns or list of dicts:
                - entry_date: Entry timestamp
                - exit_date: Exit timestamp
                - pnl: Profit/loss
                - return_pct: Return percentage
                - symbol: Underlying symbol (optional)
            market_data: Optional market data for regime detection
            symbol: Default symbol for regime detection

        Returns:
            RegimeAnalysisResult with regime-specific metrics

        Example:
            trades_df = pl.DataFrame({
                "entry_date": [datetime(2024, 1, 1), ...],
                "pnl": [100, -50, 75, ...],
                "symbol": ["SPY", "SPY", "QQQ", ...]
            })

            result = await analyzer.analyze_by_regime(trades_df)
        """
        # Convert to DataFrame if list
        if isinstance(trades, list):
            trades = pl.DataFrame(trades)

        # Ensure required columns exist
        required_cols = ["entry_date", "pnl"]
        missing = [c for c in required_cols if c not in trades.columns]
        if missing:
            raise ValueError(f"Trades DataFrame missing columns: {missing}")

        # Detect regime for each trade
        trades_with_regime = await self._detect_regimes(trades, market_data, symbol)

        # Group by regime and calculate metrics
        regime_metrics = {}
        for regime in [Regime.BULL, Regime.BEAR, Regime.VOLATILE, Regime.NEUTRAL]:
            regime_df = trades_with_regime.filter(pl.col("regime") == regime.value)

            if len(regime_df) > 0:
                regime_metrics[regime.value] = self._calculate_regime_metrics(regime_df)

        # Find best and worst regimes (by Sharpe ratio)
        valid_regimes = {k: v for k, v in regime_metrics.items() if v.num_trades >= 3}

        if valid_regimes:
            best_regime = max(valid_regimes.items(), key=lambda x: x[1].sharpe_ratio)[0]
            worst_regime = min(valid_regimes.items(), key=lambda x: x[1].sharpe_ratio)[0]
        else:
            best_regime = "neutral"
            worst_regime = "neutral"

        # Calculate regime distribution
        total_trades = len(trades_with_regime)
        regime_distribution = {}
        for regime_value, metrics in regime_metrics.items():
            regime_distribution[regime_value] = metrics.num_trades / total_trades

        # Overall metrics
        overall_return = trades_with_regime.select(pl.col("pnl").sum()).item() / 100000  # Normalize

        # Comparative metrics
        regime_comparison = self._compare_regimes(regime_metrics)

        return RegimeAnalysisResult(
            regime_metrics=regime_metrics,
            best_regime=best_regime,
            worst_regime=worst_regime,
            regime_distribution=regime_distribution,
            regime_comparison=regime_comparison,
            num_total_trades=total_trades,
            overall_return=overall_return,
        )

    async def _detect_regimes(
        self,
        trades: pl.DataFrame,
        market_data: Optional[pl.DataFrame],
        default_symbol: str,
    ) -> pl.DataFrame:
        """
        Detect market regime for each trade.

        Args:
            trades: Trades DataFrame
            market_data: Optional market data
            default_symbol: Default symbol for regime detection

        Returns:
            DataFrame with regime column added
        """
        # Since we can't call async detect_regime for each trade efficiently,
        # we'll use a simplified classification based on market conditions

        trades_with_regime = trades.with_columns([
            pl.lit(None).cast(pl.String).alias("regime")
        ])

        # If market_data provided, use it to classify regimes
        if market_data is not None and len(market_data) > 0:
            # Group by date and classify regime for each date
            market_by_date = market_data.with_columns([
                pl.col("timestamp").dt.truncate("1d").alias("date")
            ]).group_by("date").agg([
                pl.col("underlying_price").mean().alias("avg_price"),
                pl.col("iv").mean().alias("avg_iv"),
            ])

            # Calculate price changes and IV for regime classification
            market_by_date = market_by_date.sort("date").with_columns([
                pl.col("avg_price").pct_change().alias("price_change"),
                pl.col("avg_iv").alias("iv_level"),
            ])

            # Classify regimes
            market_by_date = market_by_date.with_columns([
                pl.when(pl.col("price_change") > 0.002)
                .then(pl.lit("bull"))
                .when(pl.col("price_change") < -0.002)
                .then(pl.lit("bear"))
                .when(pl.col("iv_level") > 0.25)
                .then(pl.lit("volatile"))
                .otherwise(pl.lit("neutral"))
                .alias("regime")
            ])

            # Join regimes to trades
            trades_with_regime = trades_with_regime.with_columns([
                pl.col("entry_date").dt.truncate("1d").alias("date")
            ])

            trades_with_regime = trades_with_regime.join(
                market_by_date.select(["date", "regime"]),
                on="date",
                how="left"
            ).drop("date")

        # Fill missing regimes with neutral
        trades_with_regime = trades_with_regime.with_columns([
            pl.col("regime").fill_null("neutral")
        ])

        return trades_with_regime

    def _calculate_regime_metrics(self, regime_df: pl.DataFrame) -> RegimeMetrics:
        """
        Calculate performance metrics for a specific regime.

        Args:
            regime_df: DataFrame of trades in a single regime

        Returns:
            RegimeMetrics with performance statistics
        """
        num_trades = len(regime_df)
        pnls = regime_df["pnl"].to_numpy()

        # Basic metrics
        total_pnl = float(np.sum(pnls))
        avg_pnl = float(np.mean(pnls))
        std_pnl = float(np.std(pnls, ddof=1) if num_trades > 1 else 0)

        # Win rate
        winning_trades = np.sum(pnls > 0)
        win_rate = winning_trades / num_trades if num_trades > 0 else 0

        # Profit factor
        gross_profit = np.sum(pnls[pnls > 0])
        gross_loss = abs(np.sum(pnls[pnls < 0]))
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf') if gross_profit > 0 else 0

        # Sharpe ratio
        if num_trades > 1:
            returns = pnls / 100000  # Normalize
            sharpe = (np.mean(returns) / np.std(returns, ddof=1)) * np.sqrt(252) if np.std(returns) > 0 else 0
        else:
            sharpe = 0.0

        # Average duration
        if "duration_days" in regime_df.columns:
            avg_duration = float(regime_df.select(pl.col("duration_days").mean()).item())
        else:
            avg_duration = 0.0

        # Max drawdown (cumulative P&L curve)
        cumulative_pnl = np.cumsum(pnls)
        running_max = np.maximum.accumulate(cumulative_pnl)
        drawdown = (cumulative_pnl - running_max) / np.abs(running_max + 1)  # Avoid div by zero
        max_drawdown = abs(np.min(drawdown))

        # Total return
        total_return = total_pnl / 100000  # Normalize

        return RegimeMetrics(
            regime=regime_df.select(pl.col("regime").first()).item(),
            num_trades=num_trades,
            total_pnl=total_pnl,
            avg_pnl=avg_pnl,
            std_pnl=std_pnl,
            win_rate=win_rate,
            profit_factor=profit_factor,
            sharpe_ratio=sharpe,
            avg_duration=avg_duration,
            max_drawdown=max_drawdown,
            total_return=total_return,
        )

    def _compare_regimes(
        self,
        regime_metrics: Dict[str, RegimeMetrics],
    ) -> Dict[str, Any]:
        """
        Compare performance across regimes.

        Args:
            regime_metrics: Dict of regime metrics

        Returns:
            Dict with comparative metrics
        """
        if not regime_metrics:
            return {}

        # Get regimes with sufficient data
        valid = {k: v for k, v in regime_metrics.items() if v.num_trades >= 3}

        if not valid:
            return {}

        # Sharpe ratio comparison
        sharpe_by_regime = {k: v.sharpe_ratio for k, v in valid.items()}
        win_rate_by_regime = {k: v.win_rate for k, v in valid.items()}
        return_by_regime = {k: v.total_return for k, v in valid.items()}

        return {
            "sharpe_by_regime": sharpe_by_regime,
            "win_rate_by_regime": win_rate_by_regime,
            "return_by_regime": return_by_regime,
            "best_sharpe": max(sharpe_by_regime.items(), key=lambda x: x[1]),
            "worst_sharpe": min(sharpe_by_regime.items(), key=lambda x: x[1]),
            "sharpe_range": max(sharpe_by_regime.values()) - min(sharpe_by_regime.values()),
        }


def analyze_simple_regime_performance(
    trades: pl.DataFrame,
    market_data: pl.DataFrame,
) -> Dict[str, RegimeMetrics]:
    """
    Quick helper to analyze regime performance without async.

    Args:
        trades: Trades DataFrame with entry_date and pnl
        market_data: Market data with timestamp, underlying_price, iv

    Returns:
        Dict mapping regime to RegimeMetrics

    Example:
        result = analyze_simple_regime_performance(trades_df, market_df)
        for regime, metrics in result.items():
            print(f"{regime}: Sharpe={metrics.sharpe_ratio:.2f}")
    """
    analyzer = RegimePerformanceAnalyzer()

    # Synchronous version using simple classification
    trades_with_regime = _classify_regimes_simple(trades, market_data)

    regime_metrics = {}
    for regime in ["bull", "bear", "volatile", "neutral"]:
        regime_df = trades_with_regime.filter(pl.col("regime") == regime)
        if len(regime_df) > 0:
            regime_metrics[regime] = analyzer._calculate_regime_metrics(regime_df)

    return regime_metrics


def _classify_regimes_simple(
    trades: pl.DataFrame,
    market_data: pl.DataFrame,
) -> pl.DataFrame:
    """
    Classify regimes based on simple market conditions.

    Args:
        trades: Trades DataFrame
        market_data: Market data

    Returns:
        DataFrame with regime column
    """
    # Calculate daily market metrics
    daily_market = market_data.with_columns([
        pl.col("timestamp").dt.truncate("1d").alias("date")
    ]).group_by("date").agg([
        pl.col("underlying_price").mean().alias("avg_price"),
        pl.col("iv").mean().alias("avg_iv"),
        pl.col("volume").sum().alias("total_volume"),
    ])

    # Calculate changes
    daily_market = daily_market.sort("date").with_columns([
        pl.col("avg_price").pct_change().alias("price_change"),
    ])

    # Classify regimes
    daily_market = daily_market.with_columns([
        pl.when(
            (pl.col("price_change") > 0.005) & (pl.col("avg_iv") < 0.20)
        ).then(pl.lit("bull"))
        .when(
            (pl.col("price_change") < -0.005) & (pl.col("avg_iv") < 0.25)
        ).then(pl.lit("bear"))
        .when(pl.col("avg_iv") > 0.25)
        .then(pl.lit("volatile"))
        .otherwise(pl.lit("neutral"))
        .alias("regime")
    ])

    # Join to trades
    trades_with_date = trades.with_columns([
        pl.col("entry_date").dt.truncate("1d").alias("date")
    ])

    result = trades_with_date.join(
        daily_market.select(["date", "regime"]),
        on="date",
        how="left"
    ).drop("date")

    return result.with_columns([
        pl.col("regime").fill_null("neutral")
    ])
