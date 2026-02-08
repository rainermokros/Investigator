"""
Slippage Analyzer Module

Provides slippage tracking and analysis for order execution.
Calculates execution costs and identifies high-slippage periods.

Key features:
- Calculate slippage from executed orders
- Track slippage by strategy, symbol, and time period
- Identify high-slippage periods for optimization
- Store slippage metrics to Delta Lake

Usage:
    from v6.execution.slippage_analyzer import SlippageAnalyzer

    analyzer = SlippageAnalyzer(delta_lake_path='v6/data/lake')

    # Calculate slippage for a single order
    slippage = analyzer.calculate_slippage(executed_order, expected_price=2.00)

    # Track slippage by strategy
    metrics = analyzer.track_slippage_by_strategy('iron_condor')

    # Analyze slippage by time of day
    time_analysis = analyzer.analyze_slippage_by_time()

    # Identify high slippage periods
    high_slippage = analyzer.identify_high_slippage_periods(threshold_pct=1.0)
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd


logger = logging.getLogger(__name__)


@dataclass
class SlippageMetrics:
    """
    Slippage metrics data container.

    Attributes:
        avg_slippage_pct: Average slippage percentage
        max_slippage_pct: Maximum slippage percentage
        min_slippage_pct: Minimum slippage percentage
        std_slippage_pct: Standard deviation of slippage
        avg_slippage_dollars: Average slippage in dollars per contract
        total_slippage_dollars: Total slippage in dollars
        trade_count: Number of trades analyzed
    """

    avg_slippage_pct: float
    max_slippage_pct: float
    min_slippage_pct: float
    std_slippage_pct: float
    avg_slippage_dollars: float
    total_slippage_dollars: float
    trade_count: int

    def __repr__(self) -> str:
        return (
            f"SlippageMetrics(avg={self.avg_slippage_pct:.2f}%, "
            f"max={self.max_slippage_pct:.2f}%, n={self.trade_count})"
        )


@dataclass
class SlippageRecord:
    """
    Single slippage record for persistence.

    Attributes:
        timestamp: Order execution timestamp
        strategy: Strategy type
        symbol: Underlying symbol
        expected_price: Expected price (midpoint at signal time)
        execution_price: Actual execution price
        slippage_pct: Slippage as percentage
        slippage_dollars: Slippage in dollars per contract
        quantity: Number of contracts
        order_type: Order type (LIMIT, MARKET, etc.)
        time_of_day: Hour of day (0-23)
        day_of_week: Day of week (0=Monday, 6=Sunday)
    """

    timestamp: datetime
    strategy: str
    symbol: str
    expected_price: float
    execution_price: float
    slippage_pct: float
    slippage_dollars: float
    quantity: int
    order_type: str
    time_of_day: int
    day_of_week: int


class SlippageAnalyzer:
    """
    Track and analyze slippage from executed orders.

    Calculates slippage as the difference between expected price
    (midpoint at signal time) and actual execution price.

    Attributes:
        delta_lake_path: Path to Delta Lake root directory
        slippage_table_name: Name of slippage table (default: execution_slippage)
    """

    DEFAULT_THRESHOLD_PCT = 0.5  # 0.5% slippage threshold for "high slippage"

    def __init__(
        self,
        delta_lake_path: str = "v6/data/lake",
        slippage_table_name: str = "execution_slippage",
    ):
        """
        Initialize slippage analyzer.

        Args:
            delta_lake_path: Path to Delta Lake root
            slippage_table_name: Name of slippage metrics table
        """
        self.delta_lake_path = Path(delta_lake_path)
        self.slippage_table_path = self.delta_lake_path / slippage_table_name

        logger.info(
            f"SlippageAnalyzer initialized: path={self.slippage_table_path}"
        )

    def calculate_slippage(
        self,
        expected_price: float,
        execution_price: float,
        quantity: int = 1,
    ) -> float:
        """
        Calculate slippage percentage.

        Formula: (execution_price - expected_price) / expected_price * 100

        Args:
            expected_price: Expected price (midpoint of bid-ask at signal time)
            execution_price: Actual execution price
            quantity: Number of contracts (for dollar calculation)

        Returns:
            Slippage percentage (positive = worse execution, negative = better)

        Raises:
            ValueError: If expected_price is zero or negative
        """
        if expected_price <= 0:
            raise ValueError(
                f"Expected price must be positive, got {expected_price}"
            )

        slippage_pct = ((execution_price - expected_price) / expected_price) * 100

        logger.debug(
            f"Slippage calculated: expected=${expected_price:.2f}, "
            f"execution=${execution_price:.2f}, slippage={slippage_pct:.2f}%"
        )

        return slippage_pct

    def calculate_slippage_dollars(
        self,
        expected_price: float,
        execution_price: float,
        quantity: int = 1,
    ) -> float:
        """
        Calculate slippage in dollars per contract.

        Args:
            expected_price: Expected price
            execution_price: Actual execution price
            quantity: Number of contracts

        Returns:
            Slippage in dollars (positive = cost, negative = savings)
        """
        slippage_per_contract = execution_price - expected_price
        total_slippage = slippage_per_contract * quantity

        return total_slippage

    def track_slippage_by_strategy(
        self,
        strategy: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> SlippageMetrics:
        """
        Calculate slippage metrics for a specific strategy.

        Args:
            strategy: Strategy type (iron_condor, put_spread, etc.)
            start_date: Start date for analysis (default: 30 days ago)
            end_date: End date for analysis (default: now)

        Returns:
            SlippageMetrics with aggregated statistics
        """
        # Default to last 30 days
        if end_date is None:
            end_date = datetime.now()
        if start_date is None:
            start_date = end_date - timedelta(days=30)

        # Try to load from Delta Lake, otherwise return empty metrics
        try:
            df = self._load_slippage_data(
                strategy=strategy,
                start_date=start_date,
                end_date=end_date,
            )

            if df.empty:
                logger.warning(f"No slippage data found for strategy: {strategy}")
                return self._empty_metrics()

            # Calculate metrics
            slippage_pcts = df["slippage_pct"].values
            slippage_dollars = df["slippage_dollars"].values

            return SlippageMetrics(
                avg_slippage_pct=float(np.mean(slippage_pcts)),
                max_slippage_pct=float(np.max(slippage_pcts)),
                min_slippage_pct=float(np.min(slippage_pcts)),
                std_slippage_pct=float(np.std(slippage_pcts)),
                avg_slippage_dollars=float(np.mean(slippage_dollars)),
                total_slippage_dollars=float(np.sum(slippage_dollars)),
                trade_count=len(df),
            )

        except Exception as e:
            logger.error(f"Error loading slippage data: {e}")
            return self._empty_metrics()

    def analyze_slippage_by_time(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Analyze slippage by hour of day.

        Args:
            start_date: Start date for analysis
            end_date: End date for analysis

        Returns:
            DataFrame with columns: hour, avg_slippage_pct, trade_count
        """
        if end_date is None:
            end_date = datetime.now()
        if start_date is None:
            start_date = end_date - timedelta(days=30)

        try:
            df = self._load_slippage_data(
                start_date=start_date,
                end_date=end_date,
            )

            if df.empty:
                logger.warning("No slippage data available for time analysis")
                return pd.DataFrame()

            # Group by hour
            hourly = (
                df.groupby("time_of_day")
                .agg({
                    "slippage_pct": ["mean", "count"],
                    "slippage_dollars": "mean",
                })
                .reset_index()
            )

            hourly.columns = ["hour", "avg_slippage_pct", "trade_count", "avg_slippage_dollars"]

            logger.info(f"Time-based slippage analysis: {len(hourly)} hours analyzed")

            return hourly

        except Exception as e:
            logger.error(f"Error in time-based analysis: {e}")
            return pd.DataFrame()

    def identify_high_slippage_periods(
        self,
        threshold_pct: float = DEFAULT_THRESHOLD_PCT,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """
        Identify periods with excessive slippage.

        Args:
            threshold_pct: Slippage threshold percentage (default: 0.5%)
            start_date: Start date for analysis
            end_date: End date for analysis

        Returns:
            List of dicts with high slippage period details
        """
        if end_date is None:
            end_date = datetime.now()
        if start_date is None:
            start_date = end_date - timedelta(days=30)

        try:
            df = self._load_slippage_data(
                start_date=start_date,
                end_date=end_date,
            )

            if df.empty:
                return []

            # Filter for high slippage
            high_slippage = df[df["slippage_pct"].abs() > threshold_pct]

            if high_slippage.empty:
                logger.info(f"No slippage exceeding threshold ({threshold_pct}%) found")
                return []

            # Group by strategy and hour
            periods = (
                high_slippage.groupby(["strategy", "time_of_day"])
                .agg({
                    "slippage_pct": ["mean", "max", "count"],
                    "slippage_dollars": "sum",
                })
                .reset_index()
            )

            periods.columns = ["strategy", "hour", "avg_slippage", "max_slippage", "count", "total_cost"]

            # Convert to list of dicts
            result = periods.to_dict("records")

            logger.info(
                f"Found {len(result)} high-slippage periods "
                f"(threshold: {threshold_pct}%)"
            )

            return result

        except Exception as e:
            logger.error(f"Error identifying high slippage periods: {e}")
            return []

    def analyze_slippage_by_day_of_week(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Analyze slippage by day of week.

        Args:
            start_date: Start date for analysis
            end_date: End date for analysis

        Returns:
            DataFrame with columns: day, day_name, avg_slippage_pct, trade_count
        """
        if end_date is None:
            end_date = datetime.now()
        if start_date is None:
            start_date = end_date - timedelta(days=30)

        try:
            df = self._load_slippage_data(
                start_date=start_date,
                end_date=end_date,
            )

            if df.empty:
                return pd.DataFrame()

            # Day names
            day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

            # Group by day of week
            daily = (
                df.groupby("day_of_week")
                .agg({
                    "slippage_pct": ["mean", "count"],
                    "slippage_dollars": "mean",
                })
                .reset_index()
            )

            daily.columns = ["day", "avg_slippage_pct", "trade_count", "avg_slippage_dollars"]
            daily["day_name"] = daily["day"].map(lambda x: day_names[x])

            return daily[["day", "day_name", "avg_slippage_pct", "trade_count", "avg_slippage_dollars"]]

        except Exception as e:
            logger.error(f"Error in day-of-week analysis: {e}")
            return pd.DataFrame()

    def record_slippage(
        self,
        record: SlippageRecord,
    ) -> bool:
        """
        Record a slippage measurement to Delta Lake.

        Args:
            record: SlippageRecord to persist

        Returns:
            True if successful, False otherwise
        """
        try:
            # Convert to DataFrame
            df = pd.DataFrame([{
                "timestamp": record.timestamp,
                "strategy": record.strategy,
                "symbol": record.symbol,
                "expected_price": record.expected_price,
                "execution_price": record.execution_price,
                "slippage_pct": record.slippage_pct,
                "slippage_dollars": record.slippage_dollars,
                "quantity": record.quantity,
                "order_type": record.order_type,
                "time_of_day": record.time_of_day,
                "day_of_week": record.day_of_week,
            }])

            # Ensure table directory exists
            self.slippage_table_path.mkdir(parents=True, exist_ok=True)

            # Write to Delta Lake (using parquet for simplicity)
            # In production, would use delta-rs or similar
            file_path = self.slippage_table_path / f"slippage_{record.timestamp.strftime('%Y%m%d_%H%M%S')}.parquet"

            # Use pandas to write parquet if pyarrow is available
            try:
                df.to_parquet(file_path, index=False)
                logger.info(f"Slippage record saved: {file_path}")
                return True
            except ImportError:
                # Fall back to CSV if parquet not available
                csv_path = file_path.with_suffix(".csv")
                df.to_csv(csv_path, index=False)
                logger.info(f"Slippage record saved (CSV): {csv_path}")
                return True

        except Exception as e:
            logger.error(f"Failed to record slippage: {e}")
            return False

    def _load_slippage_data(
        self,
        strategy: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Load slippage data from Delta Lake.

        Args:
            strategy: Optional strategy filter
            start_date: Start date filter
            end_date: End date filter

        Returns:
            DataFrame with slippage records
        """
        # Check if table exists
        if not self.slippage_table_path.exists():
            logger.warning(f"Slippage table does not exist: {self.slippage_table_path}")
            return pd.DataFrame()

        # Load all parquet/CSV files in the table directory
        dfs = []

        for file_path in self.slippage_table_path.glob("*.parquet"):
            try:
                df = pd.read_parquet(file_path)
                dfs.append(df)
            except Exception:
                continue

        for file_path in self.slippage_table_path.glob("*.csv"):
            try:
                df = pd.read_csv(file_path, parse_dates=["timestamp"])
                dfs.append(df)
            except Exception:
                continue

        if not dfs:
            return pd.DataFrame()

        # Combine all dataframes
        combined = pd.concat(dfs, ignore_index=True)

        # Apply filters
        if strategy:
            combined = combined[combined["strategy"] == strategy]

        if start_date:
            combined = combined[combined["timestamp"] >= start_date]

        if end_date:
            combined = combined[combined["timestamp"] <= end_date]

        return combined

    def _empty_metrics(self) -> SlippageMetrics:
        """Return empty SlippageMetrics."""
        return SlippageMetrics(
            avg_slippage_pct=0.0,
            max_slippage_pct=0.0,
            min_slippage_pct=0.0,
            std_slippage_pct=0.0,
            avg_slippage_dollars=0.0,
            total_slippage_dollars=0.0,
            trade_count=0,
        )

    def get_baseline_slippage(
        self,
        strategy: Optional[str] = None,
        days: int = 30,
    ) -> float:
        """
        Get baseline average slippage for comparison.

        Useful for measuring optimization effectiveness (before vs after).

        Args:
            strategy: Optional strategy filter
            days: Number of days to look back (default: 30)

        Returns:
            Average slippage percentage
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)

        metrics = self.track_slippage_by_strategy(
            strategy=strategy or "all",
            start_date=start_date,
            end_date=end_date,
        )

        return metrics.avg_slippage_pct


def calculate_slippage(
    expected_price: float,
    execution_price: float,
    quantity: int = 1,
) -> float:
    """
    Convenience function for calculating slippage percentage.

    Args:
        expected_price: Expected price
        execution_price: Actual execution price
        quantity: Number of contracts

    Returns:
        Slippage percentage
    """
    analyzer = SlippageAnalyzer()
    return analyzer.calculate_slippage(expected_price, execution_price, quantity)
