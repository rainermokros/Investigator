"""IV rank calculator for regime detection.

Computes IV Rank and IV Percentile to classify market volatility regimes.
IV Rank determines whether to use premium-selling or premium-buying strategies.
"""

from typing import Dict, Optional
import warnings
import pandas as pd

try:
    from pyspark.sql import SparkSession
    from pyspark.sql.functions import col, min as spark_min, max as spark_max
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False
    warnings.warn("PySpark not available. IVRankCalculator will be limited.")


class IVRankCalculator:
    """
    Calculates IV Rank and IV Percentile for regime detection.

    IV Rank formula: ((current_IV - 1yr_min_IV) / (1yr_max_IV - 1yr_min_IV)) * 100

    Regime classification:
    - High IV: IV Rank > 50 (favor premium-selling strategies)
    - Low IV: IV Rank <= 50 (favor premium-buying strategies)

    Example:
        >>> calculator = IVRankCalculator()
        >>> result = calculator.calculate_iv_rank(spark, 'SPY', lookback_days=252)
        >>> print(f"IV Rank: {result['iv_rank']:.1f}, Regime: {result['iv_regime']}")
        IV Rank: 65.2, Regime: high
    """

    def __init__(self, high_iv_threshold: float = 50.0):
        """
        Initialize IV rank calculator.

        Args:
            high_iv_threshold: IV rank threshold for 'high' regime (default: 50)
        """
        self.high_iv_threshold = high_iv_threshold

    def calculate_iv_rank(
        self,
        spark: SparkSession,
        symbol: str,
        data_path: str = '/data/lake/market_data/options',
        lookback_days: int = 252,
        use_atm_iv: bool = True
    ) -> Dict:
        """
        Calculate IV Rank for a symbol.

        Args:
            spark: PySpark session
            symbol: Underlying symbol
            data_path: Delta Lake path for options data
            lookback_days: Lookback period for min/max IV (default: 252 = 1 year)
            use_atm_iv: If True, use ATM option IV; if False, use mean of all IVs

        Returns:
            Dict with keys:
                - iv_rank (float): IV Rank 0-100
                - iv_percentile (float): Same as iv_rank (historical terminology)
                - iv_regime (str): 'high' or 'low'
                - min_iv (float): Minimum IV over lookback
                - max_iv (float): Maximum IV over lookback
                - current_iv (float): Current IV value
                - lookback_days (int): Lookback period used
                - data_points (int): Number of data points in lookback

        Raises:
            ValueError: If insufficient data or PySpark not available
        """
        if not SPARK_AVAILABLE:
            raise ValueError(
                "PySpark not available - cannot calculate IV Rank. "
                "Install: pip install pyspark delta-spark"
            )

        try:
            # Read option chain data from Delta Lake
            df = spark.read.format('delta') \
                .load(data_path) \
                .filter(col('symbol') == symbol)

            total_records = df.count()

            if total_records == 0:
                raise ValueError(f"No data found for {symbol} in {data_path}")

            # Get unique IV values per timestamp
            # Use ATM option IV or mean of all IVs
            if use_atm_iv:
                # For ATM, find option with delta closest to 50 (call) or -50 (put)
                # Simplified: use mean of calls with delta between 40-60
                iv_df = df.filter(
                    (col('option_type') == 'call') &
                    (col('delta') >= 40) &
                    (col('delta') <= 60)
                ).groupBy('timestamp').agg({'iv': 'mean'})
            else:
                # Use mean of all IVs
                iv_df = df.groupBy('timestamp').agg({'iv': 'mean'})

            # Convert to pandas for easier calculation
            iv_pd = iv_df.toPandas()
            iv_pd.columns = ['timestamp', 'iv']

            if len(iv_pd) < 2:
                raise ValueError(
                    f"Insufficient IV history for {symbol}: "
                    f"only {len(iv_pd)} data points"
                )

            # Sort by timestamp
            iv_pd = iv_pd.sort_values('timestamp')

            # Get current IV (most recent)
            current_iv = iv_pd.iloc[-1]['iv']

            # Calculate min/max IV over lookback period
            # Use last lookback_days data points
            lookback_data = iv_pd.tail(min(lookback_days, len(iv_pd)))
            min_iv = lookback_data['iv'].min()
            max_iv = lookback_data['iv'].max()

            # Calculate IV Rank
            if max_iv == min_iv:
                # Avoid division by zero
                iv_rank = 50.0
            else:
                iv_rank = ((current_iv - min_iv) / (max_iv - min_iv)) * 100

            # Classify regime
            iv_regime = 'high' if iv_rank > self.high_iv_threshold else 'low'

            return {
                'iv_rank': round(iv_rank, 2),
                'iv_percentile': round(iv_rank, 2),  # Same metric, different name
                'iv_regime': iv_regime,
                'min_iv': round(min_iv, 4),
                'max_iv': round(max_iv, 4),
                'current_iv': round(current_iv, 4),
                'lookback_days': lookback_days,
                'data_points': len(lookback_data)
            }

        except Exception as e:
            if "Path does not exist" in str(e) or "does not exist" in str(e):
                raise ValueError(
                    f"Delta Lake path {data_path} does not exist. "
                    "Run data collection first."
                )
            else:
                raise

    def calculate_iv_rank_pandas(
        self,
        iv_history: pd.DataFrame,
        lookback_days: int = 252
    ) -> Dict:
        """
        Calculate IV Rank from pandas DataFrame.

        Useful for testing or when Delta Lake not available.

        Args:
            iv_history: DataFrame with columns [timestamp, iv]
            lookback_days: Lookback period

        Returns:
            Dict with IV rank information
        """
        if iv_history is None or len(iv_history) == 0:
            raise ValueError("IV history is empty")

        # Ensure required columns
        if 'iv' not in iv_history.columns:
            raise ValueError("iv_history must have 'iv' column")

        # Sort by timestamp if available
        if 'timestamp' in iv_history.columns:
            iv_history = iv_history.sort_values('timestamp')

        # Get current IV
        current_iv = iv_history.iloc[-1]['iv']

        # Calculate min/max over lookback
        lookback_data = iv_history.tail(min(lookback_days, len(iv_history)))
        min_iv = lookback_data['iv'].min()
        max_iv = lookback_data['iv'].max()

        # Calculate IV Rank
        if max_iv == min_iv:
            iv_rank = 50.0
        else:
            iv_rank = ((current_iv - min_iv) / (max_iv - min_iv)) * 100

        # Classify regime
        iv_regime = 'high' if iv_rank > self.high_iv_threshold else 'low'

        return {
            'iv_rank': round(iv_rank, 2),
            'iv_percentile': round(iv_rank, 2),
            'iv_regime': iv_regime,
            'min_iv': round(min_iv, 4),
            'max_iv': round(max_iv, 4),
            'current_iv': round(current_iv, 4),
            'lookback_days': lookback_days,
            'data_points': len(lookback_data)
        }

    def get_strategy_recommendation(self, iv_rank: float, market_regime: str) -> str:
        """
        Get strategy recommendation based on IV rank and market regime.

        Args:
            iv_rank: Current IV rank (0-100)
            market_regime: Market regime ('bullish', 'bearish', 'neutral')

        Returns:
            Strategy type recommendation
        """
        iv_regime = 'high' if iv_rank > self.high_iv_threshold else 'low'

        # 6-condition matrix
        matrix = {
            ('bullish', 'high'): 'bull_put_spread',
            ('bullish', 'low'): 'bull_call_spread',
            ('bearish', 'high'): 'bear_call_spread',
            ('bearish', 'low'): 'bear_put_spread',
            ('neutral', 'high'): 'iron_condor',
            ('neutral', 'low'): 'iron_butterfly'  # or iron_condor as fallback
        }

        return matrix.get((market_regime, iv_regime), 'iron_condor')
