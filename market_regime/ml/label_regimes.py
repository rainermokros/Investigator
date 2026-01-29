"""
Regime Labeling Module for Market Regime Detection

Labels each time period with market regime (bullish/bearish/neutral).
"""

import polars as pl
from typing import Literal


def label_regimes(
    df: pl.DataFrame,
    ma_period: int = 20
) -> pl.DataFrame:
    """
    Label each row with market regime (bullish/bearish/neutral).

    Rules:
    - Bullish (0): Price > MA and positive momentum (20d return > 0)
    - Bearish (1): Price < MA and negative momentum (20d return < 0)
    - Neutral (2): Otherwise

    Args:
        df: DataFrame with price data and features
        ma_period: Moving average period (default 20)

    Returns:
        DataFrame with regime_class column added (0, 1, or 2)
    """
    print(f"Labeling regimes with MA period {ma_period}...")
    
    # Calculate MA if not already present
    ma_col = f"price_ma_{ma_period}d"
    if ma_col not in df.columns:
        df = df.with_columns([
            pl.col("close").rolling_mean(window_size=ma_period).alias(ma_col)
        ])
    
    # Calculate 20d return if not present
    if "price_return_20d" not in df.columns:
        df = df.with_columns([
            (pl.col("close") / pl.col("close").shift(20) - 1).alias("price_return_20d")
        ])
    
    # Apply regime rules
    df = df.with_columns([
        pl.when(
            (pl.col("close") > pl.col(ma_col)) & (pl.col("price_return_20d") > 0)
        )
        .then(0)  # Bullish
        .when(
            (pl.col("close") < pl.col(ma_col)) & (pl.col("price_return_20d") < 0)
        )
        .then(1)  # Bearish
        .otherwise(2)  # Neutral
        .alias("regime_class")
    ])
    
    # Add regime name
    df = df.with_columns([
        pl.when(pl.col("regime_class") == 0)
        .then(pl.lit("bullish"))
        .when(pl.col("regime_class") == 1)
        .then(pl.lit("bearish"))
        .otherwise(pl.lit("neutral"))
        .alias("regime_name")
    ])
    
    # Print distribution
    regime_counts = df.group_by("regime_name").count().sort("regime_name")
    print(f"  ✓ Regime distribution:")
    for row in regime_counts.iter_rows(named=True):
        print(f"    - {row['regime_name']}: {row['count']} ({row['count']/len(df)*100:.1f}%)")
    
    return df


if __name__ == "__main__":
    # Test the module
    import polars as pl
    from market_regime.ml.feature_engineering import engineer_features
    
    test_data = pl.DataFrame({
        "date": ["2024-01-01", "2024-01-02", "2024-01-03"],
        "open": [100.0, 101.0, 102.0],
        "high": [102.0, 103.0, 104.0],
        "low": [99.0, 100.0, 101.0],
        "close": [101.0, 102.0, 103.0],
        "volume": [1000000, 1100000, 1200000],
    })
    
    result = engineer_features(test_data, "TEST")
    result = label_regimes(result)
    
    print(f"\nTest result shape: {result.shape}")
    print(f"Regime distribution: {result.groupby('regime_name').count()}")
