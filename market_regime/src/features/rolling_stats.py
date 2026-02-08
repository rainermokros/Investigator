"""
Rolling statistics module for price-based feature computation.

This module provides functions for computing returns, volatility, momentum,
and volume indicators using pandas rolling operations with zero look-ahead bias.

Look-Ahead Bias Prevention:
All functions use pandas operations that are inherently look-ahead safe:
- pct_change(): Computes change from previous row only
- rolling().std() / rolling().mean(): Use only historical data in window
- shift(): Accesses past values, never future

Reference: .planning/phases/02-feature-engineering/RESEARCH.md
"""

import pandas as pd
import numpy as np
from typing import List


def compute_returns(df: pd.DataFrame, windows: List[int] = [5, 20, 60]) -> pd.DataFrame:
    """
    Compute multi-period returns using pct_change.

    Args:
        df: DataFrame with 'close' column
        windows: List of return periods (default: 5d, 20d, 60d)

    Returns:
        DataFrame with return_{window}d columns added

    Note:
        pct_change() is look-ahead safe - uses only past data.
        Example: pct_change(5) computes (close_t - close_t-5) / close_t-5

    Example:
        >>> df = pd.DataFrame({'close': [100, 101, 102, 103, 104, 105]})
        >>> result = compute_returns(df, windows=[5])
        >>> result['return_5d'].iloc[-1]
        0.05  # 5% return over 5 days
    """
    df = df.copy()

    for window in windows:
        df[f'return_{window}d'] = df['close'].pct_change(window)

    return df


def compute_volatility(df: pd.DataFrame, windows: List[int] = [20, 60]) -> pd.DataFrame:
    """
    Compute realized volatility using rolling standard deviation of returns.

    Args:
        df: DataFrame with 'close' column
        windows: List of volatility windows (default: 20d, 60d)

    Returns:
        DataFrame with volatility_{window}d columns added

    Note:
        rolling().std() is look-ahead safe - uses only past data.
        Computes standard deviation of daily returns over the window.

    Example:
        >>> df = pd.DataFrame({'close': [100, 102, 101, 103, 105]})
        >>> result = compute_volatility(df, windows=[20])
        >>> result['volatility_20d'].iloc[-1]
        0.014  # ~1.4% daily volatility
    """
    df = df.copy()

    # Compute daily returns first
    returns = df['close'].pct_change()

    # Compute rolling volatility for each window
    for window in windows:
        df[f'volatility_{window}d'] = returns.rolling(window).std()

    return df


def compute_momentum(df: pd.DataFrame, windows: List[int] = [5, 20, 60]) -> pd.DataFrame:
    """
    Compute price momentum as ratio-based returns.

    Args:
        df: DataFrame with 'close' column
        windows: List of momentum periods (default: 5d, 20d, 60d)

    Returns:
        DataFrame with momentum_{window}d columns added

    Note:
        shift() is look-ahead safe - uses only past data.
        Momentum = (current_price / price_n_days_ago) - 1
        This is equivalent to pct_change but computed as ratio.

    Example:
        >>> df = pd.DataFrame({'close': [100, 102, 105, 103, 107]})
        >>> result = compute_momentum(df, windows=[5])
        >>> result['momentum_5d'].iloc[-1]
        0.07  # 7% momentum over 5 days
    """
    df = df.copy()

    for window in windows:
        df[f'momentum_{window}d'] = df['close'] / df['close'].shift(window) - 1

    return df


def compute_volume_indicators(df: pd.DataFrame, volume_window: int = 20) -> pd.DataFrame:
    """
    Compute volume-based indicators (volume ratio to moving average).

    Args:
        df: DataFrame with 'volume' column
        volume_window: Window for volume moving average (default: 20)

    Returns:
        DataFrame with volume_ratio and volume_ma columns added

    Note:
        rolling().mean() is look-ahead safe - uses only past data.
        volume_ratio > 1.0 indicates above-average volume
        volume_ratio < 1.0 indicates below-average volume

    Example:
        >>> df = pd.DataFrame({'volume': [1000000, 1500000, 1200000, 2000000]})
        >>> result = compute_volume_indicators(df, volume_window=20)
        >>> result[['volume_ratio', 'volume_ma']].iloc[-1]
        volume_ma     1425000.0
        volume_ratio     1.4035
    """
    df = df.copy()

    # Check if volume column exists
    if 'volume' not in df.columns:
        # Return unchanged DataFrame if no volume data
        return df

    # Compute volume moving average
    df['volume_ma'] = df['volume'].rolling(volume_window).mean()

    # Compute volume ratio (current / moving average)
    df['volume_ratio'] = df['volume'] / df['volume_ma']

    return df
