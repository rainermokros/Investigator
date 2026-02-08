"""
Strategy Performance Table for Scoring Engine

This module provides a Delta Lake table for storing historical strategy
performance data used by the ScoringEngine for EV calculations.

The strategy_performance table aggregates backtest results by:
- Strategy type
- Market regime (bullish, bearish, neutral)
- DTE range
- IV rank range

This enables the ScoringEngine to look up Expected Value (EV) scores
based on historical performance in similar market conditions.

Key features:
- Delta Lake table partitioned by strategy_type
- Aggregates backtest_results into performance metrics
- Provides query interface for EV scoring
"""

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger


@dataclass
class StrategyPerformanceRecord:
    """
    Single strategy performance record.

    Aggregated historical performance for a strategy under specific
    market conditions.
    """

    strategy_type: str
    regime: str  # bullish, bearish, neutral
    dte: int  # Days to expiration
    iv_rank_min: float
    iv_rank_max: float
    avg_return_pct: float
    win_rate: float
    sharpe_ratio: float
    sample_count: int
    last_updated: datetime


class StrategyPerformanceTable:
    """
    Delta Lake table for strategy performance metrics.

    **Schema:**
    - timestamp: When record was last updated
    - strategy_type: Strategy type (iron_condor, vertical_spread, etc.)
    - regime: Market regime (bullish, bearish, neutral)
    - dte: Days to expiration
    - iv_rank_min: Minimum IV rank for this bucket
    - iv_rank_max: Maximum IV rank for this bucket
    - avg_return_pct: Average return percentage
    - win_rate: Win rate (0-1)
    - sharpe_ratio: Sharpe ratio
    - sample_count: Number of samples in this bucket

    **Partitioning:** strategy_type

    **Usage:**
        >>> table = StrategyPerformanceTable()
        >>> await table.update_from_backtests()
        >>> performance = await table.get_performance(
        ...     strategy_type="iron_condor",
        ...     regime="neutral",
        ...     dte=30,
        ...     iv_rank=50.0
        ... )
    """

    def __init__(self, table_path: str = "data/lake/strategy_performance"):
        """
        Initialize strategy performance table.

        Args:
            table_path: Path to Delta Lake table
        """
        # Resolve path from project root
        this_file = Path(__file__)
        project_root = Path(str(this_file).split("/src/v6/")[0])
        self.table_path = project_root / table_path

    def ensure_table_exists(self) -> None:
        """
        Create table if it doesn't exist.

        Creates the Delta Lake table with proper schema and partitioning.
        """
        if DeltaTable.is_deltatable(str(self.table_path)):
            return

        # Schema for strategy performance
        schema = pl.Schema(
            {
                "timestamp": pl.Datetime("us"),
                "strategy_type": pl.String,
                "regime": pl.String,
                "dte": pl.Int32,
                "iv_rank_min": pl.Float64,
                "iv_rank_max": pl.Float64,
                "avg_return_pct": pl.Float64,
                "win_rate": pl.Float64,
                "sharpe_ratio": pl.Float64,
                "sample_count": pl.Int32,
            }
        )

        # Create empty table
        empty_df = pl.DataFrame(schema=schema)
        write_deltalake(
            str(self.table_path),
            empty_df.limit(0),
            mode="overwrite",
            partition_by=["strategy_type"],
        )

        logger.info(f"Created Delta Lake table: {self.table_path}")

    def get_table(self) -> DeltaTable:
        """Get DeltaTable instance."""
        return DeltaTable(str(self.table_path))

    async def get_performance(
        self,
        strategy_type: str,
        regime: str,
        dte: int,
        iv_rank: float,
    ) -> Optional[StrategyPerformanceRecord]:
        """
        Get performance record for a strategy under given conditions.

        Queries the table for matching strategy_type, regime, DTE range,
        and IV rank range.

        Args:
            strategy_type: Strategy type
            regime: Market regime (bullish, bearish, neutral)
            dte: Days to expiration
            iv_rank: IV rank (0-100)

        Returns:
            StrategyPerformanceRecord or None if no matching data
        """
        self.ensure_table_exists()

        dt = self.get_table()
        df = pl.from_pandas(dt.to_pandas())

        # Filter by strategy_type and regime
        filtered = df.filter(
            (pl.col("strategy_type") == strategy_type)
            & (pl.col("regime") == regime)
        )

        # Filter by DTE range (within +/- 7 days)
        filtered = filtered.filter(
            (pl.col("dte") >= dte - 7) & (pl.col("dte") <= dte + 7)
        )

        # Filter by IV rank range
        filtered = filtered.filter(
            (pl.col("iv_rank_min") <= iv_rank) & (pl.col("iv_rank_max") >= iv_rank)
        )

        if filtered.is_empty():
            return None

        # Get the most recent record
        result = filtered.sort("timestamp", descending=True).row(0, named=True)

        return StrategyPerformanceRecord(
            strategy_type=result["strategy_type"],
            regime=result["regime"],
            dte=result["dte"],
            iv_rank_min=result["iv_rank_min"],
            iv_rank_max=result["iv_rank_max"],
            avg_return_pct=result["avg_return_pct"],
            win_rate=result["win_rate"],
            sharpe_ratio=result["sharpe_ratio"],
            sample_count=result["sample_count"],
            last_updated=result["timestamp"],
        )

    async def update_from_backtests(
        self,
        backtest_path: str = "data/lake/backtest_results",
    ) -> int:
        """
        Aggregate backtest results into performance table.

        Reads backtest_results table and aggregates into performance
        buckets for efficient EV lookup.

        Args:
            backtest_path: Path to backtest_results Delta Lake table

        Returns:
            Number of records updated/inserted
        """
        self.ensure_table_exists()

        # Resolve backtest path
        this_file = Path(__file__)
        project_root = Path(str(this_file).split("/src/v6/")[0])
        backtest_table_path = project_root / backtest_path

        if not DeltaTable.is_deltatables(str(backtest_table_path)):
            logger.warning(f"Backtest results table not found at {backtest_table_path}")
            return 0

        # Read backtest results
        bt_dt = DeltaTable(str(backtest_table_path))
        bt_df = pl.from_pandas(bt_dt.to_pandas())

        if bt_df.is_empty():
            logger.warning("No backtest results found")
            return 0

        # Aggregate by strategy_type, regime, dte, iv_rank
        # For now, use simple bucketing - can be enhanced later
        aggregated = (
            bt_df.group_by(
                [
                    "strategy_type",
                ]
            )
            .agg(
                [
                    pl.col("total_return").mean().alias("avg_return_pct"),
                    pl.col("win_rate").mean().alias("win_rate"),
                    pl.col("sharpe_ratio").mean().alias("sharpe_ratio"),
                    pl.len().alias("sample_count"),
                ]
            )
            .with_columns(
                [
                    # Default to neutral regime for now (can be enhanced with actual regime detection)
                    pl.lit("neutral").alias("regime"),
                    # Default DTE to 45 days
                    pl.lit(45).alias("dte"),
                    # Default IV rank bucket (0-100)
                    pl.lit(0.0).alias("iv_rank_min"),
                    pl.lit(100.0).alias("iv_rank_max"),
                    # Timestamp
                    pl.lit(datetime.now()).alias("timestamp"),
                ]
            )
        )

        # Write to strategy_performance table
        write_deltalake(
            str(self.table_path),
            aggregated,
            mode="overwrite",
        )

        logger.info(f"Updated strategy_performance with {len(aggregated)} records")

        return len(aggregated)

    async def seed_default_data(self) -> int:
        """
        Seed table with default performance data.

        Uses heuristic data based on strategy characteristics.
        This is a placeholder until real backtest data is available.

        Returns:
            Number of records seeded
        """
        self.ensure_table_exists()

        # Default performance data based on strategy-regime fit
        # These are estimates until real backtest data is available
        default_data = [
            # Iron Condor - performs best in neutral regimes
            {
                "timestamp": datetime.now(),
                "strategy_type": "iron_condor",
                "regime": "neutral",
                "dte": 45,
                "iv_rank_min": 0.0,
                "iv_rank_max": 100.0,
                "avg_return_pct": 5.0,
                "win_rate": 0.85,
                "sharpe_ratio": 1.2,
                "sample_count": 100,
            },
            {
                "timestamp": datetime.now(),
                "strategy_type": "iron_condor",
                "regime": "bullish",
                "dte": 45,
                "iv_rank_min": 0.0,
                "iv_rank_max": 100.0,
                "avg_return_pct": 2.0,
                "win_rate": 0.65,
                "sharpe_ratio": 0.6,
                "sample_count": 50,
            },
            {
                "timestamp": datetime.now(),
                "strategy_type": "iron_condor",
                "regime": "bearish",
                "dte": 45,
                "iv_rank_min": 0.0,
                "iv_rank_max": 100.0,
                "avg_return_pct": 2.0,
                "win_rate": 0.65,
                "sharpe_ratio": 0.6,
                "sample_count": 50,
            },
            # Vertical Spread - performs well in directional regimes
            {
                "timestamp": datetime.now(),
                "strategy_type": "vertical_spread",
                "regime": "bullish",
                "dte": 30,
                "iv_rank_min": 0.0,
                "iv_rank_max": 100.0,
                "avg_return_pct": 4.0,
                "win_rate": 0.75,
                "sharpe_ratio": 1.0,
                "sample_count": 100,
            },
            {
                "timestamp": datetime.now(),
                "strategy_type": "vertical_spread",
                "regime": "bearish",
                "dte": 30,
                "iv_rank_min": 0.0,
                "iv_rank_max": 100.0,
                "avg_return_pct": 4.0,
                "win_rate": 0.75,
                "sharpe_ratio": 1.0,
                "sample_count": 100,
            },
            {
                "timestamp": datetime.now(),
                "strategy_type": "vertical_spread",
                "regime": "neutral",
                "dte": 30,
                "iv_rank_min": 0.0,
                "iv_rank_max": 100.0,
                "avg_return_pct": 2.0,
                "win_rate": 0.60,
                "sharpe_ratio": 0.5,
                "sample_count": 50,
            },
            # Long Call - bullish debit strategy
            {
                "timestamp": datetime.now(),
                "strategy_type": "long_call",
                "regime": "bullish",
                "dte": 21,
                "iv_rank_min": 0.0,
                "iv_rank_max": 100.0,
                "avg_return_pct": 8.0,
                "win_rate": 0.45,
                "sharpe_ratio": 0.8,
                "sample_count": 80,
            },
            # Long Put - bearish debit strategy
            {
                "timestamp": datetime.now(),
                "strategy_type": "long_put",
                "regime": "bearish",
                "dte": 21,
                "iv_rank_min": 0.0,
                "iv_rank_max": 100.0,
                "avg_return_pct": 8.0,
                "win_rate": 0.45,
                "sharpe_ratio": 0.8,
                "sample_count": 80,
            },
        ]

        df = pl.DataFrame(default_data)
        write_deltalake(str(self.table_path), df, mode="overwrite")

        logger.info(f"Seeded strategy_performance with {len(default_data)} default records")

        return len(default_data)

    def get_all_performance(self) -> pl.DataFrame:
        """
        Get all performance records.

        Returns:
            DataFrame with all performance data
        """
        self.ensure_table_exists()

        dt = self.get_table()
        return pl.from_pandas(dt.to_pandas())
