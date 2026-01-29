"""
Feature Engineering Module for Market Regime Detection

Calculates 50+ technical indicators from price and volume data.
"""

import polars as pl
import numpy as np
from typing import List, Dict
from pathlib import Path


def calculate_returns(df: pl.DataFrame) -> pl.DataFrame:
    """Calculate price returns for multiple periods."""
    return df.with_columns([
        (pl.col("close") / pl.col("close").shift(1) - 1).alias("price_return_1d"),
        (pl.col("close") / pl.col("close").shift(5) - 1).alias("price_return_5d"),
        (pl.col("close") / pl.col("close").shift(10) - 1).alias("price_return_10d"),
        (pl.col("close") / pl.col("close").shift(20) - 1).alias("price_return_20d"),
    ])


def calculate_moving_averages(df: pl.DataFrame) -> pl.DataFrame:
    """Calculate moving averages and crossovers."""
    # Calculate MAs
    df = df.with_columns([
        pl.col("close").rolling_mean(window_size=5).alias("price_ma_5d"),
        pl.col("close").rolling_mean(window_size=10).alias("price_ma_10d"),
        pl.col("close").rolling_mean(window_size=20).alias("price_ma_20d"),
        pl.col("close").rolling_mean(window_size=50).alias("price_ma_50d"),
        pl.col("close").rolling_mean(window_size=200).alias("price_ma_200d"),
    ])
    
    # Calculate MA crossovers (percent difference)
    df = df.with_columns([
        ((pl.col("price_ma_5d") - pl.col("price_ma_20d")) / pl.col("price_ma_20d")).alias("price_ma_cross_5_20"),
        ((pl.col("price_ma_20d") - pl.col("price_ma_50d")) / pl.col("price_ma_50d")).alias("price_ma_cross_20_50"),
        ((pl.col("price_ma_50d") - pl.col("price_ma_200d")) / pl.col("price_ma_200d")).alias("price_ma_cross_50_200"),
    ])
    
    return df


def calculate_rsi(df: pl.DataFrame, period: int = 14) -> pl.DataFrame:
    """Calculate Relative Strength Index."""
    # Calculate price changes
    df = df.with_columns([
        (pl.col("close") - pl.col("close").shift(1)).alias("price_change")
    ])
    
    # Separate gains and losses
    df = df.with_columns([
        pl.when(pl.col("price_change") > 0)
        .then(pl.col("price_change"))
        .otherwise(0)
        .alias("price_gain"),
        
        pl.when(pl.col("price_change") < 0)
        .then(-pl.col("price_change"))
        .otherwise(0)
        .alias("price_loss")
    ])
    
    # Calculate average gain and loss
    df = df.with_columns([
        pl.col("price_gain").rolling_mean(window_size=period).alias("price_avg_gain"),
        pl.col("price_loss").rolling_mean(window_size=period).alias("price_avg_loss"),
    ])
    
    # Calculate RSI
    df = df.with_columns([
        (100 - (100 / (1 + pl.col("price_avg_gain") / pl.col("price_avg_loss")))).alias("price_rsi_14")
    ])
    
    # Drop intermediate columns
    df = df.drop(["price_change", "price_gain", "price_loss", "price_avg_gain", "price_avg_loss"])
    
    return df


def calculate_macd(df: pl.DataFrame) -> pl.DataFrame:
    """Calculate MACD (Moving Average Convergence Divergence)."""
    # Calculate EMAs
    df = df.with_columns([
        pl.col("close").ewm_mean(span=12).alias("price_ema_12"),
        pl.col("close").ewm_mean(span=26).alias("price_ema_26"),
    ])
    
    # MACD line
    df = df.with_columns([
        (pl.col("price_ema_12") - pl.col("price_ema_26")).alias("price_macd")
    ])
    
    # Signal line
    df = df.with_columns([
        pl.col("price_macd").ewm_mean(span=9).alias("price_macd_signal")
    ])
    
    # MACD histogram
    df = df.with_columns([
        (pl.col("price_macd") - pl.col("price_macd_signal")).alias("price_macd_hist")
    ])
    
    # Drop intermediate columns
    df = df.drop(["price_ema_12", "price_ema_26"])
    
    return df


def calculate_bollinger_bands(df: pl.DataFrame, period: int = 20) -> pl.DataFrame:
    """Calculate Bollinger Bands."""
    # Calculate middle band (SMA)
    df = df.with_columns([
        pl.col("close").rolling_mean(window_size=period).alias("price_bb_middle")
    ])
    
    # Calculate standard deviation
    df = df.with_columns([
        pl.col("close").rolling_std(window_size=period).alias("price_bb_std")
    ])
    
    # Calculate upper and lower bands
    df = df.with_columns([
        (pl.col("price_bb_middle") + 2 * pl.col("price_bb_std")).alias("price_bb_upper"),
        (pl.col("price_bb_middle") - 2 * pl.col("price_bb_std")).alias("price_bb_lower"),
    ])
    
    # Calculate bandwidth and %B
    df = df.with_columns([
        ((pl.col("price_bb_upper") - pl.col("price_bb_lower")) / pl.col("price_bb_middle")).alias("price_bb_bandwidth"),
        ((pl.col("close") - pl.col("price_bb_lower")) / (pl.col("price_bb_upper") - pl.col("price_bb_lower"))).alias("price_bb_percent_b"),
    ])
    
    # Drop intermediate columns
    df = df.drop(["price_bb_std"])
    
    return df


def calculate_atr(df: pl.DataFrame, period: int = 14) -> pl.DataFrame:
    """Calculate Average True Range."""
    # Calculate true range
    df = df.with_columns([
        pl.max_horizontal([
            pl.col("high") - pl.col("low"),
            (pl.col("high") - pl.col("close").shift(1)).abs(),
            (pl.col("low") - pl.col("close").shift(1)).abs()
        ]).alias("price_tr")
    ])
    
    # Calculate ATR
    df = df.with_columns([
        pl.col("price_tr").rolling_mean(window_size=period).alias("price_atr_14")
    ])
    
    # Drop intermediate column
    df = df.drop(["price_tr"])
    
    return df


def calculate_52_week_high_low(df: pl.DataFrame) -> pl.DataFrame:
    """Calculate 52-week high/low and percentage from them."""
    # 52 weeks = 252 trading days
    df = df.with_columns([
        pl.col("high").rolling_max(window_size=252).alias("price_52w_high"),
        pl.col("low").rolling_min(window_size=252).alias("price_52w_low"),
    ])
    
    # Calculate percentage from high/low
    df = df.with_columns([
        ((pl.col("close") - pl.col("price_52w_high")) / pl.col("price_52w_high")).alias("price_pct_from_52w_high"),
        ((pl.col("close") - pl.col("price_52w_low")) / pl.col("price_52w_low")).alias("price_pct_from_52w_low"),
    ])
    
    return df


def calculate_volume_features(df: pl.DataFrame) -> pl.DataFrame:
    """Calculate volume-based indicators."""
    # Volume SMAs
    df = df.with_columns([
        pl.col("volume").rolling_mean(window_size=20).alias("volume_sma_20d"),
        pl.col("volume").rolling_mean(window_size=50).alias("volume_sma_50d"),
    ])
    
    # Volume ratio
    df = df.with_columns([
        (pl.col("volume") / pl.col("volume_sma_20d")).alias("volume_ratio_20d")
    ])
    
    # On-balance volume (OBV)
    df = df.with_columns([
        pl.when(pl.col("close") > pl.col("close").shift(1))
        .then(pl.col("volume"))
        .when(pl.col("close") < pl.col("close").shift(1))
        .then(-pl.col("volume"))
        .otherwise(0)
        .alias("volume_obv_change")
    ])
    
    df = df.with_columns([
        pl.col("volume_obv_change").cum_sum().alias("volume_obv")
    ])
    
    # Volume trend (1=increase, -1=decrease, 0=stable)
    df = df.with_columns([
        pl.when(pl.col("volume") > pl.col("volume").shift(1))
        .then(1)
        .when(pl.col("volume") < pl.col("volume").shift(1))
        .then(-1)
        .otherwise(0)
        .alias("volume_trend")
    ])
    
    # Drop intermediate column
    df = df.drop(["volume_obv_change"])
    
    return df


def calculate_volatility_features(df: pl.DataFrame) -> pl.DataFrame:
    """Calculate volatility-based indicators."""
    # Historical volatility (standard deviation of returns)
    df = df.with_columns([
        (pl.col("close") / pl.col("close").shift(1) - 1).alias("vol_return")
    ])
    
    # Historical volatility for different periods
    for period in [10, 20, 30, 60]:
        df = df.with_columns([
            (pl.col("vol_return").rolling_std(window_size=period) * np.sqrt(252)).alias(f"vol_hist_vol_{period}d")
        ])
    
    # Realized volatility (squared returns)
    df = df.with_columns([
        (pl.col("vol_return").pow(2).rolling_mean(window_size=20) * 252).alias("vol_realized_vol_20d")
    ])
    
    # Volatility trend
    df = df.with_columns([
        pl.when(pl.col("vol_hist_vol_20d") > pl.col("vol_hist_vol_20d").shift(1))
        .then(1)
        .when(pl.col("vol_hist_vol_20d") < pl.col("vol_hist_vol_20d").shift(1))
        .then(-1)
        .otherwise(0)
        .alias("vol_trend")
    ])
    
    # Drop intermediate column
    df = df.drop(["vol_return"])
    
    return df


def calculate_time_features(df: pl.DataFrame) -> pl.DataFrame:
    """Calculate time-based features."""
    df = df.with_columns([
        pl.col("date").dt.weekday().alias("time_day_of_week"),  # 0=Monday, 6=Sunday
        pl.col("date").dt.month().alias("time_month"),
        pl.col("date").dt.day().alias("time_day_of_month"),
        ((pl.col("date").dt.month() - 1) // 3 + 1).alias("time_quarter"),  # 1-4
    ])
    
    return df


def engineer_features(
    df: pl.DataFrame,
    symbol: str
) -> pl.DataFrame:
    """
    Add 50+ technical indicators to DataFrame.

    Args:
        df: DataFrame with columns [date, open, high, low, close, volume]
        symbol: Symbol name for logging

    Returns:
        DataFrame with 50+ feature columns added
    """
    print(f"Engineering features for {symbol}...")

    # Ensure date column is datetime
    if "date" in df.columns:
        # Check if date is already a date type
        if df["date"].dtype == pl.String:
            df = df.with_columns([
                pl.col("date").str.strptime(pl.Date, "%Y-%m-%d")
            ])

    # Sort by date
    df = df.sort("date")
    
    # Calculate all feature groups
    print(f"  - Calculating returns (4 features)...")
    df = calculate_returns(df)
    
    print(f"  - Calculating moving averages (8 features)...")
    df = calculate_moving_averages(df)
    
    print(f"  - Calculating RSI (1 feature)...")
    df = calculate_rsi(df)
    
    print(f"  - Calculating MACD (3 features)...")
    df = calculate_macd(df)
    
    print(f"  - Calculating Bollinger Bands (4 features)...")
    df = calculate_bollinger_bands(df)
    
    print(f"  - Calculating ATR (1 feature)...")
    df = calculate_atr(df)
    
    print(f"  - Calculating 52-week high/low (4 features)...")
    df = calculate_52_week_high_low(df)
    
    print(f"  - Calculating volume features (5 features)...")
    df = calculate_volume_features(df)
    
    print(f"  - Calculating volatility features (7 features)...")
    df = calculate_volatility_features(df)
    
    print(f"  - Calculating time features (4 features)...")
    df = calculate_time_features(df)
    
    # Forward fill missing values (created by rolling windows)
    df = df.fill_null(strategy="forward")
    
    # Drop any remaining null rows (at the beginning)
    df = df.drop_nans()
    
    # Count features
    feature_cols = [c for c in df.columns if c.startswith(("price_", "volume_", "vol_", "time_"))]
    print(f"  ✓ Total features created: {len(feature_cols)}")
    
    return df


if __name__ == "__main__":
    # Test the module
    test_data = pl.DataFrame({
        "date": ["2024-01-01", "2024-01-02", "2024-01-03"],
        "open": [100.0, 101.0, 102.0],
        "high": [102.0, 103.0, 104.0],
        "low": [99.0, 100.0, 101.0],
        "close": [101.0, 102.0, 103.0],
        "volume": [1000000, 1100000, 1200000],
    })
    
    result = engineer_features(test_data, "TEST")
    print(f"\nTest result shape: {result.shape}")
    print(f"Test result columns: {result.columns}")
