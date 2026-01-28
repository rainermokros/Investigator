"""Data quality assessor for trading decisions.

Implements comprehensive validation before strategy selection:
- Freshness check: Data age < 60 seconds (configurable)
- Completeness check: All required fields present
- Accuracy check: Values in valid ranges
- Consistency check: Call delta >= 0, Put delta <= 0
- Coverage check: >=5 OTM calls, >=5 OTM puts, >=3 expirations
- Uniqueness check: No duplicate records

Pattern reference: RESEARCH.md "Pattern 5: Data Quality Assessment (CRITICAL)"
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional
import warnings

try:
    from pyspark.sql import SparkSession
    from pyspark.sql.functions import (
        col, count, when, isnan, isnull, abs as spark_abs,
        min as spark_min, max as spark_max, avg
    )
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False
    warnings.warn("PySpark not available. DataQualityAssessor will be limited.")


class DataQualityException(Exception):
    """Raised when data quality checks fail."""

    pass


class DataQualityAssessor:
    """
    Validates Delta Lake data quality before strategy execution.

    CRITICAL: Do NOT proceed with trading if any check fails.
    Bad data causes financial losses.

    Example:
        >>> assessor = DataQualityAssessor(max_data_age_seconds=60)
        >>> try:
        ...     assessor.assess_market_data_quality(spark, 'SPY', '/data/lake/market_data/options')
        ...     print("Data quality passed - safe to trade")
        ... except DataQualityException as e:
        ...     print(f"BLOCKED: {e}")
    """

    REQUIRED_FIELDS = [
        'timestamp', 'symbol', 'strike', 'expiration',
        'option_type', 'bid', 'ask', 'delta', 'gamma',
        'theta', 'vega', 'iv', 'volume', 'open_interest'
    ]

    def __init__(
        self,
        max_data_age_seconds: int = 60,
        min_otm_calls: int = 5,
        min_otm_puts: int = 5,
        min_expirations: int = 3
    ):
        """
        Initialize data quality assessor.

        Args:
            max_data_age_seconds: Maximum allowable data age (default: 60s)
            min_otm_calls: Minimum OTM calls required for delta selection
            min_otm_puts: Minimum OTM puts required for delta selection
            min_expirations: Minimum expiration dates required
        """
        self.max_data_age_seconds = max_data_age_seconds
        self.min_otm_calls = min_otm_calls
        self.min_otm_puts = min_otm_puts
        self.min_expirations = min_expirations

    def assess_market_data_quality(
        self,
        spark: SparkSession,
        symbol: str,
        data_path: str = '/data/lake/market_data/options'
    ) -> Dict:
        """
        Run comprehensive data quality checks on market data.

        Args:
            spark: PySpark session
            symbol: Underlying symbol to check
            data_path: Delta Lake path for options data

        Returns:
            Dict with 'passed' (bool), 'issues' (list of str), and metrics

        Raises:
            DataQualityException: If PySpark not available
        """
        if not SPARK_AVAILABLE:
            raise DataQualityException(
                "PySpark not available - cannot assess data quality. "
                "Install: pip install pyspark delta-spark"
            )

        issues = []
        metrics = {}

        try:
            # Read latest market data from Delta Lake
            df = spark.read.format('delta') \
                .load(data_path) \
                .filter(col('symbol') == symbol)

            # Check if data exists
            total_records = df.count()
            if total_records == 0:
                issues.append(f"NO_DATA: No records found for {symbol}")
                return {
                    'passed': False,
                    'issues': issues,
                    'timestamp': datetime.now().isoformat(),
                    'total_records': 0
                }

            metrics['total_records'] = total_records

            # Check 1: Freshness - Data must be recent
            latest_timestamp = df.agg({'timestamp': 'max'}).collect()[0][0]
            if latest_timestamp:
                age_seconds = (datetime.now() - latest_timestamp).total_seconds()
                metrics['data_age_seconds'] = age_seconds
                metrics['latest_timestamp'] = latest_timestamp.isoformat()

                if age_seconds > self.max_data_age_seconds:
                    issues.append(
                        f"STALE: Data is {age_seconds:.0f}s old "
                        f"(max {self.max_data_age_seconds}s)"
                    )
            else:
                issues.append("MISSING: No timestamp data found")

            # Check 2: Completeness - Required fields present
            for field in self.REQUIRED_FIELDS:
                null_count = df.filter(col(field).isNull()).count()
                if null_count > 0:
                    pct = (null_count / total_records) * 100
                    issues.append(
                        f"MISSING: {null_count:,} ({pct:.1f}%) records have NULL {field}"
                    )

            # Check 3: Accuracy - Values in valid ranges
            # Bid/ask should be positive
            invalid_bid = df.filter(col('bid') <= 0).count()
            if invalid_bid > 0:
                issues.append(f"INVALID: {invalid_bid:,} records have non-positive bid")

            invalid_ask = df.filter(col('ask') <= 0).count()
            if invalid_ask > 0:
                issues.append(f"INVALID: {invalid_ask:,} records have non-positive ask")

            # Ask should be >= bid
            bad_ba_spread = df.filter(col('ask') < col('bid')).count()
            if bad_ba_spread > 0:
                issues.append(
                    f"INCONSISTENT: {bad_ba_spread:,} records have ask < bid"
                )

            # Delta should be between -100 and +100
            invalid_delta = df.filter(
                (col('delta') < -100) | (col('delta') > 100)
            ).count()
            if invalid_delta > 0:
                issues.append(
                    f"INVALID: {invalid_delta:,} records have delta outside [-100, 100]"
                )

            # IV should be positive and reasonable (typically 0.05 to 5.0)
            invalid_iv = df.filter(
                (col('iv') <= 0) | (col('iv') > 5.0)
            ).count()
            if invalid_iv > 0:
                issues.append(
                    f"INVALID: {invalid_iv:,} records have IV outside (0, 5.0]"
                )

            # Check 4: Consistency - Call delta >= 0, Put delta <= 0
            call_delta_negative = df.filter(
                (col('option_type') == 'call') & (col('delta') < 0)
            ).count()
            if call_delta_negative > 0:
                issues.append(
                    f"INCONSISTENT: {call_delta_negative:,} calls have negative delta"
                )

            put_delta_positive = df.filter(
                (col('option_type') == 'put') & (col('delta') > 0)
            ).count()
            if put_delta_positive > 0:
                issues.append(
                    f"INCONSISTENT: {put_delta_positive:,} puts have positive delta"
                )

            # Check 5: Coverage - OTM calls and puts for delta selection
            otm_calls = df.filter(
                (col('option_type') == 'call') &
                (col('delta') >= 0) &
                (col('delta') <= 50)
            ).count()
            metrics['otm_calls'] = otm_calls

            if otm_calls < self.min_otm_calls:
                issues.append(
                    f"INSUFFICIENT: Only {otm_calls} OTM calls "
                    f"(need >={self.min_otm_calls} for delta selection)"
                )

            otm_puts = df.filter(
                (col('option_type') == 'put') &
                (col('delta') >= -50) &
                (col('delta') <= 0)
            ).count()
            metrics['otm_puts'] = otm_puts

            if otm_puts < self.min_otm_puts:
                issues.append(
                    f"INSUFFICIENT: Only {otm_puts} OTM puts "
                    f"(need >={self.min_otm_puts} for delta selection)"
                )

            # Check 6: Expiration coverage
            num_expirations = df.select('expiration').distinct().count()
            metrics['num_expirations'] = num_expirations

            if num_expirations < self.min_expirations:
                issues.append(
                    f"INSUFFICIENT: Only {num_expirations} expirations "
                    f"(need >={self.min_expirations})"
                )

            # Check 7: Uniqueness - No duplicate records
            # Group by unique key and count duplicates
            duplicates = df.groupBy(
                'symbol', 'strike', 'expiration', 'option_type', 'timestamp'
            ).agg(count('*').alias('cnt')) \
                .filter(col('cnt') > 1) \
                .count()

            if duplicates > 0:
                issues.append(f"DUPLICATES: {duplicates:,} duplicate records found")

            # Final assessment
            passed = len(issues) == 0

            return {
                'passed': passed,
                'issues': issues,
                'timestamp': datetime.now().isoformat(),
                **metrics
            }

        except Exception as e:
            # Handle case where Delta Lake path doesn't exist yet
            if "Path does not exist" in str(e) or "does not exist" in str(e):
                issues.append(
                    f"NO_DATA_PATH: Delta Lake path {data_path} does not exist. "
                    "Run data collection first."
                )
                return {
                    'passed': False,
                    'issues': issues,
                    'timestamp': datetime.now().isoformat(),
                    'total_records': 0
                }
            else:
                raise DataQualityException(f"Error assessing data quality: {str(e)}")

    def assert_data_quality(
        self,
        spark: SparkSession,
        symbol: str,
        data_path: str = '/data/lake/market_data/options'
    ) -> Dict:
        """
        Assert data quality is acceptable. Raise exception if not.

        Use this before strategy selection to prevent bad trades.

        Args:
            spark: PySpark session
            symbol: Underlying symbol
            data_path: Delta Lake path

        Returns:
            Assessment dict if passed

        Raises:
            DataQualityException: If quality checks fail
        """
        assessment = self.assess_market_data_quality(spark, symbol, data_path)

        if not assessment['passed']:
            error_msg = f"Data quality check FAILED for {symbol}:\n"
            error_msg += "\n".join([f"  - {issue}" for issue in assessment['issues']])
            raise DataQualityException(error_msg)

        # If passed, return metrics
        return assessment
