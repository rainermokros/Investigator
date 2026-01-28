"""Anomaly detector for market data.

Identifies outliers and suspicious data points.
"""

from typing import Dict, List, Optional
import warnings

try:
    from pyspark.sql import SparkSession
    from pyspark.sql.functions import (
        col, stddev, avg, abs as spark_abs
    )
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False
    warnings.warn("PySpark not available. AnomalyDetector will be limited.")


class AnomalyDetector:
    """
    Detects anomalies in market data that could indicate bad data.

    Uses statistical methods to identify outliers:
    - Prices beyond 3 standard deviations
    - IV values beyond reasonable ranges
    - Zero or negative Greeks where unexpected
    """

    def __init__(self, std_threshold: float = 3.0):
        """
        Initialize anomaly detector.

        Args:
            std_threshold: Number of standard deviations for outlier detection
        """
        self.std_threshold = std_threshold

    def detect_price_anomalies(
        self,
        spark: SparkSession,
        symbol: str,
        data_path: str = '/data/lake/market_data/options'
    ) -> Dict:
        """
        Detect price anomalies using z-score method.

        Args:
            spark: PySpark session
            symbol: Underlying symbol
            data_path: Delta Lake path

        Returns:
            Dict with 'has_anomalies' (bool), 'anomaly_count', 'anomalies' (list)
        """
        if not SPARK_AVAILABLE:
            return {
                'has_anomalies': False,
                'anomaly_count': 0,
                'anomalies': [],
                'error': 'PySpark not available'
            }

        try:
            df = spark.read.format('delta') \
                .load(data_path) \
                .filter(col('symbol') == symbol)

            # Calculate statistics for bid-ask midpoint
            df_with_mid = df.withColumn(
                'mid_price',
                (col('bid') + col('ask')) / 2
            )

            stats = df_with_mid.agg(
                avg('mid_price').alias('mean_price'),
                stddev('mid_price').alias('std_price')
            ).collect()[0]

            mean_price = stats['mean_price']
            std_price = stats['std_price']

            if mean_price is None or std_price is None or std_price == 0:
                return {
                    'has_anomalies': False,
                    'anomaly_count': 0,
                    'anomalies': [],
                    'error': 'Insufficient data for anomaly detection'
                }

            # Find outliers beyond threshold
            outliers = df_with_mid.filter(
                spark_abs(col('mid_price') - mean_price) > (self.std_threshold * std_price)
            )

            anomaly_count = outliers.count()

            return {
                'has_anomalies': anomaly_count > 0,
                'anomaly_count': anomaly_count,
                'mean_price': float(mean_price),
                'std_price': float(std_price),
                'threshold': float(self.std_threshold * std_price),
                'anomalies': []
            }

        except Exception as e:
            return {
                'has_anomalies': False,
                'anomaly_count': 0,
                'anomalies': [],
                'error': str(e)
            }

    def detect_iv_anomalies(
        self,
        spark: SparkSession,
        symbol: str,
        data_path: str = '/data/lake/market_data/options',
        min_iv: float = 0.05,
        max_iv: float = 3.0
    ) -> Dict:
        """
        Detect IV values outside reasonable ranges.

        Args:
            spark: PySpark session
            symbol: Underlying symbol
            data_path: Delta Lake path
            min_iv: Minimum reasonable IV (5%)
            max_iv: Maximum reasonable IV (300%)

        Returns:
            Dict with anomaly information
        """
        if not SPARK_AVAILABLE:
            return {
                'has_anomalies': False,
                'anomaly_count': 0,
                'anomalies': [],
                'error': 'PySpark not available'
            }

        try:
            df = spark.read.format('delta') \
                .load(data_path) \
                .filter(col('symbol') == symbol)

            # Find IV outside range
            outliers = df.filter(
                (col('iv') < min_iv) | (col('iv') > max_iv)
            )

            anomaly_count = outliers.count()

            return {
                'has_anomalies': anomaly_count > 0,
                'anomaly_count': anomaly_count,
                'min_iv_threshold': min_iv,
                'max_iv_threshold': max_iv,
                'anomalies': []
            }

        except Exception as e:
            return {
                'has_anomalies': False,
                'anomaly_count': 0,
                'anomalies': [],
                'error': str(e)
            }

    def detect_greek_anomalies(
        self,
        spark: SparkSession,
        symbol: str,
        data_path: str = '/data/lake/market_data/options'
    ) -> Dict:
        """
        Detect Greek values that are likely incorrect.

        Checks:
        - Delta exactly 0 or 100 (rounding errors)
        - Gamma exactly 0 (should rarely happen)
        - Theta exactly 0 (should never happen for non-expired options)

        Args:
            spark: PySpark session
            symbol: Underlying symbol
            data_path: Delta Lake path

        Returns:
            Dict with anomaly information
        """
        if not SPARK_AVAILABLE:
            return {
                'has_anomalies': False,
                'anomaly_count': 0,
                'anomalies': [],
                'error': 'PySpark not available'
            }

        try:
            df = spark.read.format('delta') \
                .load(data_path) \
                .filter(col('symbol') == symbol)

            anomalies = []

            # Delta exactly 0 or 100
            delta_edge = df.filter(
                (col('delta') == 0) | (col('delta') == 100) | (col('delta') == -100)
            ).count()
            if delta_edge > 0:
                anomalies.append(f"{delta_edge} records with delta at edge values (0, ±100)")

            # Gamma exactly 0
            gamma_zero = df.filter(col('gamma') == 0).count()
            if gamma_zero > 0:
                anomalies.append(f"{gamma_zero} records with gamma exactly 0")

            # Theta exactly 0
            theta_zero = df.filter(col('theta') == 0).count()
            if theta_zero > 0:
                anomalies.append(f"{theta_zero} records with theta exactly 0")

            return {
                'has_anomalies': len(anomalies) > 0,
                'anomaly_count': len(anomalies),
                'anomalies': anomalies
            }

        except Exception as e:
            return {
                'has_anomalies': False,
                'anomaly_count': 0,
                'anomalies': [],
                'error': str(e)
            }
