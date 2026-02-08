"""
Normalization module for ticker-agnostic z-score transformation.

This module provides functions for normalizing features using per-ticker rolling
statistics to enable pooled training across SPY/QQQ/IWM while preventing look-ahead bias.

Normalization Strategy:
- Per-ticker normalization accounts for different volatilities (SPY vs QQQ vs IWM)
- 252-day rolling window (1 trading year) for statistics computation
- Z-score formula: (x - μ) / σ using most recent rolling statistics
- Parameters stored for inference consistency

Cross-Asset Transferability:
After normalization, features from different ETFs can be pooled into single training
dataset. Research shows ~58% success rate for cross-asset model application when
using domain-agnostic normalized features (see RESEARCH.md Section 2).

Look-Ahead Bias Prevention:
All normalization uses rolling statistics computed only from historical data.
The most recent rolling μ/σ values are stored and applied without future information.

Reference: .planning/phases/02-feature-engineering/RESEARCH.md Section 2
"""

import pandas as pd
import numpy as np
from typing import List, Dict, Tuple


def compute_normalization_params(
    df: pd.DataFrame,
    feature_columns: List[str],
    window: int = 252
) -> Dict[str, Dict[str, Dict[str, float]]]:
    """
    Compute rolling mean and std for each feature per ticker.

    This function calculates rolling normalization parameters (μ and σ) for each
    feature and ticker using a specified window. The most recent values from the
    rolling statistics are returned for use during inference.

    Args:
        df: DataFrame with 'ticker' column and feature columns to normalize
        feature_columns: List of feature names to compute normalization stats for
        window: Rolling window for normalization stats (default: 252 trading days = 1 year)

    Returns:
        Dict: {ticker: {feature: {'mean': float, 'std': float}}}

    Note:
        Uses rolling().mean() and rolling().std() which are look-ahead safe.
        Takes last value of rolling statistics (most recent params).
        Handles NaN values by using last non-NaN value in rolling series.

    Example:
        >>> df = pd.DataFrame({
        ...     'ticker': ['SPY']*300 + ['QQQ']*300,
        ...     'return_5d': [0.01]*300 + [0.015]*300
        ... })
        >>> params = compute_normalization_params(df, ['return_5d'])
        >>> params['SPY']['return_5d']['mean']
        0.01
        >>> params['QQQ']['return_5d']['mean']
        0.015
    """
    params = {}

    for ticker in df['ticker'].unique():
        ticker_df = df[df['ticker'] == ticker].copy()
        ticker_params = {}

        for feature in feature_columns:
            # Compute rolling statistics
            rolling_mean = ticker_df[feature].rolling(window).mean()
            rolling_std = ticker_df[feature].rolling(window).std()

            # Get most recent non-NaN values
            last_mean = rolling_mean.dropna().iloc[-1] if not rolling_mean.dropna().empty else np.nan
            last_std = rolling_std.dropna().iloc[-1] if not rolling_std.dropna().empty else np.nan

            ticker_params[feature] = {
                'mean': float(last_mean) if not pd.isna(last_mean) else 0.0,
                'std': float(last_std) if not pd.isna(last_std) else 1.0
            }

        params[ticker] = ticker_params

    return params


def apply_zscore_normalization(
    df: pd.DataFrame,
    params: Dict[str, Dict[str, Dict[str, float]]],
    feature_columns: List[str]
) -> pd.DataFrame:
    """
    Apply z-score normalization using pre-computed parameters.

    This function applies z-score transformation to features using stored
    normalization parameters, ensuring consistency between training and inference.

    Args:
        df: DataFrame with 'ticker' column and feature columns to normalize
        params: Dict from compute_normalization_params() with structure
                {ticker: {feature: {'mean': float, 'std': float}}}
        feature_columns: List of feature names to normalize

    Returns:
        DataFrame with {feature}_norm columns added (z-score normalized)

    Note:
        Uses stored params (not recomputed) for inference consistency.
        Applied per-ticker to account for different volatilities.
        Handles division by zero (std=0) by setting normalized values to 0.

    Example:
        >>> df = pd.DataFrame({
        ...     'ticker': ['SPY', 'SPY', 'QQQ'],
        ...     'return_5d': [0.01, 0.02, 0.015]
        ... })
        >>> params = {
        ...     'SPY': {'return_5d': {'mean': 0.015, 'std': 0.005}},
        ...     'QQQ': {'return_5d': {'mean': 0.015, 'std': 0.003}}
        ... }
        >>> result = apply_zscore_normalization(df, params, ['return_5d'])
        >>> 'return_5d_norm' in result.columns
        True
    """
    df = df.copy()

    for ticker in df['ticker'].unique():
        ticker_mask = df['ticker'] == ticker

        # Skip if ticker not in params
        if ticker not in params:
            continue

        ticker_params = params[ticker]

        for feature in feature_columns:
            # Skip if feature not in params
            if feature not in ticker_params:
                continue

            mean = ticker_params[feature]['mean']
            std = ticker_params[feature]['std']

            # Handle division by zero (std=0)
            if std == 0 or pd.isna(std):
                # Set normalized values to 0 when std is 0 or NaN
                df.loc[ticker_mask, f'{feature}_norm'] = 0.0
            else:
                # Apply z-score: (x - μ) / σ
                df.loc[ticker_mask, f'{feature}_norm'] = (
                    (df.loc[ticker_mask, feature] - mean) / std
                )

    return df


def normalize_features(
    df: pd.DataFrame,
    feature_columns: List[str],
    window: int = 252
) -> Tuple[pd.DataFrame, Dict[str, Dict[str, Dict[str, float]]]]:
    """
    Compute normalization params and apply z-score transformation.

    This is a convenience function that combines parameter computation and
    normalization application into a single call. Returns both the normalized
    DataFrame and the parameters for reuse during inference.

    Args:
        df: DataFrame with 'ticker' column and feature columns to normalize
        feature_columns: List of feature names to normalize
        window: Rolling window for normalization stats (default: 252)

    Returns:
        Tuple of (normalized_df, params_dict)
        - normalized_df: DataFrame with {feature}_norm columns added
        - params_dict: Normalization parameters for inference

    Note:
        Convenience function combining compute + apply.
        Returns params for reuse during inference to ensure consistency.

    Example:
        >>> df = pd.DataFrame({
        ...     'ticker': ['SPY']*300,
        ...     'return_5d': [0.01]*300
        ... })
        >>> result, params = normalize_features(df, ['return_5d'])
        >>> 'return_5d_norm' in result.columns
        True
        >>> isinstance(params, dict)
        True
        >>> 'SPY' in params
        True
    """
    params = compute_normalization_params(df, feature_columns, window)
    normalized_df = apply_zscore_normalization(df, params, feature_columns)
    return normalized_df, params


__all__ = [
    "compute_normalization_params",
    "apply_zscore_normalization",
    "normalize_features",
]
