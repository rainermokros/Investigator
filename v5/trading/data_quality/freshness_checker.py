"""Freshness checker for market data.

Ensures data is current before trading decisions.
"""

from datetime import datetime, timedelta
from typing import Dict, Optional

try:
    from pyspark.sql import SparkSession
    from pyspark.sql.functions import col, max as spark_max
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False


class FreshnessChecker:
    """
    Checks market data freshness to prevent trading on stale data.

    Stale data leads to incorrect pricing and bad trading decisions.
    Always verify freshness before strategy selection.
    """

    def __init__(self, max_age_seconds: int = 60):
        """
        Initialize freshness checker.

        Args:
            max_age_seconds: Maximum allowable data age in seconds
        """
        self.max_age_seconds = max_age_seconds

    def check_freshness(
        self,
        spark: SparkSession,
        symbol: str,
        data_path: str = '/data/lake/market_data/options'
    ) -> Dict:
        """
        Check if market data is fresh enough for trading.

        Args:
            spark: PySpark session
            symbol: Underlying symbol
            data_path: Delta Lake path

        Returns:
            Dict with 'is_fresh' (bool), 'age_seconds', 'latest_timestamp'
        """
        if not SPARK_AVAILABLE:
            return {
                'is_fresh': False,
                'age_seconds': float('inf'),
                'latest_timestamp': None,
                'error': 'PySpark not available'
            }

        try:
            df = spark.read.format('delta') \
                .load(data_path) \
                .filter(col('symbol') == symbol)

            # Get latest timestamp
            latest_ts = df.agg(spark_max('timestamp')).collect()[0][0]

            if latest_ts is None:
                return {
                    'is_fresh': False,
                    'age_seconds': float('inf'),
                    'latest_timestamp': None,
                    'error': 'No timestamp data found'
                }

            # Calculate age
            age_seconds = (datetime.now() - latest_ts).total_seconds()
            is_fresh = age_seconds <= self.max_age_seconds

            return {
                'is_fresh': is_fresh,
                'age_seconds': age_seconds,
                'latest_timestamp': latest_ts.isoformat(),
                'max_age_seconds': self.max_age_seconds
            }

        except Exception as e:
            return {
                'is_fresh': False,
                'age_seconds': float('inf'),
                'latest_timestamp': None,
                'error': str(e)
            }

    def assert_fresh(
        self,
        spark: SparkSession,
        symbol: str,
        data_path: str = '/data/lake/market_data/options'
    ) -> Dict:
        """
        Assert data is fresh. Raise exception if not.

        Args:
            spark: PySpark session
            symbol: Underlying symbol
            data_path: Delta Lake path

        Returns:
            Freshness dict if fresh

        Raises:
            Exception: If data is not fresh
        """
        result = self.check_freshness(spark, symbol, data_path)

        if not result['is_fresh']:
            age_str = f"{result['age_seconds']:.0f}s" if result['age_seconds'] != float('inf') else "unknown"
            raise Exception(
                f"Data too old for {symbol}: {age_str} (max {self.max_age_seconds}s)"
            )

        return result
