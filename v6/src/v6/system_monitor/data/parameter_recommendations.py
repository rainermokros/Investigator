"""
Parameter Recommendations Table - Store and retrieve parameter tuning history.

This module provides the ParameterRecommendationsTable class for storing
and retrieving historical parameter tuning results. Used for tracking
parameter evolution and detecting significant changes.

Key features:
- Store parameter recommendations with timestamps
- Query recommendations by symbol/date
- Compare current vs previous recommendations
- Detect significant parameter changes

Usage:
    from v6.system_monitor.data.parameter_recommendations import ParameterRecommendationsTable

    table = ParameterRecommendationsTable()

    # Store recommendation
    table.store_recommendation(
        symbol="SPY",
        tolerance=0.15,
        min_fill_rate=0.85,
        metadata={"fill_rate": 0.95, "avg_slippage": 0.12}
    )

    # Get latest recommendation
    latest = table.get_latest_recommendation("SPY")
    print(f"Latest tolerance: {latest['tolerance']:.2%}")
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger


@dataclass
class ParameterRecommendation:
    """
    Parameter tuning recommendation record.

    Attributes:
        recommendation_id: Unique identifier
        timestamp: When recommendation was generated
        symbol: Underlying symbol
        strategy_type: Strategy type (optional, "ALL" if not specified)

        Tuning parameters:
        - limit_tolerance: Recommended limit price offset % from mid
        - min_fill_rate: Recommended minimum fill rate threshold
        - order_timeout: Recommended order timeout in seconds

        Statistics used for tuning:
        - sample_count: Number of executions in sample
        - fill_rate: Historical fill rate
        - avg_slippage_pct: Average slippage vs mid
        - p90_slippage_pct: 90th percentile slippage

        Metadata:
        - lookback_days: Days of historical data analyzed
        - generated_by: What system generated the recommendation
    """
    recommendation_id: str
    timestamp: datetime
    symbol: str
    strategy_type: str

    # Tuning parameters
    limit_tolerance: float
    min_fill_rate: float
    order_timeout: float

    # Statistics used
    sample_count: int
    fill_rate: float
    avg_slippage_pct: float
    p90_slippage_pct: float

    # Metadata
    lookback_days: int
    generated_by: str


class ParameterRecommendationsTable:
    """
    Table for storing and retrieving parameter tuning recommendations.

    Provides methods for:
    - Storing recommendations
    - Querying latest recommendations by symbol
    - Comparing current vs previous recommendations
    - Detecting significant parameter changes

    Attributes:
        table_path: Path to Delta Lake table
    """

    def __init__(self, table_path: str = "data/lake/parameter_recommendations"):
        """
        Initialize parameter recommendations table.

        Args:
            table_path: Path to Delta Lake table
        """
        self.table_path = Path(table_path)
        self._ensure_table_exists()
        self.logger = logger.bind(component="ParameterRecommendationsTable")

    def _ensure_table_exists(self) -> None:
        """Create table if it doesn't exist."""
        if DeltaTable.is_deltatable(str(self.table_path)):
            return

        # Schema for parameter recommendations
        schema = pl.Schema({
            'recommendation_id': pl.String,
            'timestamp': pl.Datetime("us"),
            'symbol': pl.String,
            'strategy_type': pl.String,

            # Tuning parameters
            'limit_tolerance': pl.Float64,
            'min_fill_rate': pl.Float64,
            'order_timeout': pl.Float64,

            # Statistics used
            'sample_count': pl.Int64,
            'fill_rate': pl.Float64,
            'avg_slippage_pct': pl.Float64,
            'p90_slippage_pct': pl.Float64,

            # Metadata
            'lookback_days': pl.Int64,
            'generated_by': pl.String,

            # Partitioning
            'date': pl.Date,
        })

        # Create empty table
        empty_df = pl.DataFrame(schema=schema)
        write_deltalake(
            str(self.table_path),
            empty_df.limit(0),
            mode="overwrite",
        )

        logger.info(f"Created parameter_recommendations Delta Lake table: {self.table_path}")

    def get_table(self) -> DeltaTable:
        """Get DeltaTable instance."""
        return DeltaTable(str(self.table_path))

    def store_recommendation(
        self,
        symbol: str,
        limit_tolerance: float,
        min_fill_rate: float,
        order_timeout: float,
        sample_count: int,
        fill_rate: float,
        avg_slippage_pct: float,
        p90_slippage_pct: float,
        strategy_type: str = "ALL",
        lookback_days: int = 30,
        generated_by: str = "ParameterTuner",
    ) -> str:
        """
        Store parameter recommendation to Delta Lake.

        Args:
            symbol: Underlying symbol
            limit_tolerance: Recommended limit tolerance
            min_fill_rate: Recommended minimum fill rate
            order_timeout: Recommended order timeout
            sample_count: Number of executions in sample
            fill_rate: Historical fill rate
            avg_slippage_pct: Average slippage
            p90_slippage_pct: 90th percentile slippage
            strategy_type: Strategy type (default: "ALL")
            lookback_days: Lookback period used
            generated_by: What generated this recommendation

        Returns:
            recommendation_id: Unique identifier for stored recommendation
        """
        import uuid

        recommendation_id = str(uuid.uuid4())
        timestamp = datetime.now()

        df = pl.DataFrame([{
            "recommendation_id": recommendation_id,
            "timestamp": timestamp,
            "symbol": symbol,
            "strategy_type": strategy_type,

            # Tuning parameters
            "limit_tolerance": limit_tolerance,
            "min_fill_rate": min_fill_rate,
            "order_timeout": order_timeout,

            # Statistics used
            "sample_count": sample_count,
            "fill_rate": fill_rate,
            "avg_slippage_pct": avg_slippage_pct,
            "p90_slippage_pct": p90_slippage_pct,

            # Metadata
            "lookback_days": lookback_days,
            "generated_by": generated_by,

            # Partitioning
            "date": timestamp.date(),
        }])

        write_deltalake(self.table_path, df, mode="append")
        logger.info(
            f"Stored parameter recommendation: {symbol} "
            f"(tolerance={limit_tolerance:.2%}, fill_rate={min_fill_rate:.1%})"
        )

        return recommendation_id

    def get_latest_recommendation(
        self,
        symbol: str,
        strategy_type: str = "ALL",
    ) -> Optional[dict]:
        """
        Get latest parameter recommendation for a symbol.

        Args:
            symbol: Underlying symbol
            strategy_type: Strategy type filter (default: "ALL")

        Returns:
            Dict with latest recommendation or None if not found
        """
        dt = self.get_table()
        df = pl.from_pandas(dt.to_pandas())

        if df.is_empty():
            return None

        # Apply filters
        df = df.filter(pl.col("symbol") == symbol)
        df = df.filter(pl.col("strategy_type") == strategy_type)

        if df.is_empty():
            return None

        # Sort by timestamp descending and get first
        df = df.sort("timestamp", descending=True).head(1)

        row = df.row(0, named=True)
        return {
            "recommendation_id": row["recommendation_id"],
            "timestamp": row["timestamp"],
            "symbol": row["symbol"],
            "strategy_type": row["strategy_type"],
            "limit_tolerance": row["limit_tolerance"],
            "min_fill_rate": row["min_fill_rate"],
            "order_timeout": row["order_timeout"],
            "sample_count": row["sample_count"],
            "fill_rate": row["fill_rate"],
            "avg_slippage_pct": row["avg_slippage_pct"],
            "p90_slippage_pct": row["p90_slippage_pct"],
            "lookback_days": row["lookback_days"],
            "generated_by": row["generated_by"],
        }

    def get_previous_recommendation(
        self,
        symbol: str,
        strategy_type: str = "ALL",
        hours_ago: int = 168,  # Default: 1 week
    ) -> Optional[dict]:
        """
        Get previous recommendation for comparison.

        Returns the recommendation from `hours_ago` ago, or the most
        recent one before that time window.

        Args:
            symbol: Underlying symbol
            strategy_type: Strategy type filter (default: "ALL")
            hours_ago: Hours to look back for previous recommendation

        Returns:
            Dict with previous recommendation or None if not found
        """
        dt = self.get_table()
        df = pl.from_pandas(dt.to_pandas())

        if df.is_empty():
            return None

        # Apply filters
        df = df.filter(pl.col("symbol") == symbol)
        df = df.filter(pl.col("strategy_type") == strategy_type)

        # Filter to time window
        cutoff_time = datetime.now() - timedelta(hours=hours_ago)
        df = df.filter(pl.col("timestamp") < cutoff_time)

        if df.is_empty():
            return None

        # Get most recent in that window
        df = df.sort("timestamp", descending=True).head(1)

        row = df.row(0, named=True)
        return {
            "recommendation_id": row["recommendation_id"],
            "timestamp": row["timestamp"],
            "symbol": row["symbol"],
            "strategy_type": row["strategy_type"],
            "limit_tolerance": row["limit_tolerance"],
            "min_fill_rate": row["min_fill_rate"],
            "order_timeout": row["order_timeout"],
            "sample_count": row["sample_count"],
            "fill_rate": row["fill_rate"],
            "avg_slippage_pct": row["avg_slippage_pct"],
            "p90_slippage_pct": row["p90_slippage_pct"],
            "lookback_days": row["lookback_days"],
            "generated_by": row["generated_by"],
        }

    def detect_significant_change(
        self,
        symbol: str,
        current_tolerance: float,
        threshold: float = 0.20,  # 20% change
        strategy_type: str = "ALL",
    ) -> tuple[bool, Optional[dict], Optional[float]]:
        """
        Detect if current recommendation differs significantly from previous.

        Args:
            symbol: Underlying symbol
            current_tolerance: Current recommended tolerance
            threshold: Change threshold (percentage, 0.20 = 20%)
            strategy_type: Strategy type filter

        Returns:
            Tuple of (is_significant, previous_recommendation, change_pct)
        """
        previous = self.get_previous_recommendation(symbol, strategy_type)

        if previous is None:
            return False, None, 0.0

        prev_tolerance = previous["limit_tolerance"]

        if prev_tolerance == 0:
            return False, previous, 0.0

        change_pct = abs(current_tolerance - prev_tolerance) / prev_tolerance
        is_significant = change_pct > threshold

        return is_significant, previous, change_pct

    def get_recommendation_history(
        self,
        symbol: str,
        days: int = 30,
        strategy_type: str = "ALL",
    ) -> list[dict]:
        """
        Get recommendation history for a symbol.

        Args:
            symbol: Underlying symbol
            days: Number of days to look back
            strategy_type: Strategy type filter

        Returns:
            List of recommendation dicts, sorted by timestamp descending
        """
        dt = self.get_table()
        df = pl.from_pandas(dt.to_pandas())

        if df.is_empty():
            return []

        # Apply filters
        df = df.filter(pl.col("symbol") == symbol)
        df = df.filter(pl.col("strategy_type") == strategy_type)

        # Filter by date
        cutoff_date = datetime.now().date() - timedelta(days=days)
        df = df.filter(pl.col("date") >= cutoff_date)

        if df.is_empty():
            return []

        # Sort by timestamp descending
        df = df.sort("timestamp", descending=True)

        return [
            {
                "recommendation_id": row["recommendation_id"],
                "timestamp": row["timestamp"],
                "symbol": row["symbol"],
                "strategy_type": row["strategy_type"],
                "limit_tolerance": row["limit_tolerance"],
                "min_fill_rate": row["min_fill_rate"],
                "order_timeout": row["order_timeout"],
                "sample_count": row["sample_count"],
                "fill_rate": row["fill_rate"],
                "avg_slippage_pct": row["avg_slippage_pct"],
                "p90_slippage_pct": row["p90_slippage_pct"],
                "lookback_days": row["lookback_days"],
                "generated_by": row["generated_by"],
            }
            for row in df.iter_rows(named=True)
        ]
