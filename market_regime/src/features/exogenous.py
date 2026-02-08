"""
Exogenous feature engineering for VIX and GLD.

This module implements features for cross-asset signals that capture volatility
regimes, safe-haven demand, and risk-off sentiment. These features provide broader
market context beyond SPY/QQQ/IWM price action alone.

VIX Features:
- Volatility regimes using dynamic thresholds (percentiles, not static levels)
- VIX momentum and "vol of vol" measures
- High volatility regime detection (top quartile of historical distribution)

GLD Features:
- Safe-haven demand signals through GLD momentum
- GLD/SPY ratio captures risk-off vs risk-on sentiment
- Z-score normalized GLD strength

Cross-Asset Features:
- VIX-GLD correlation regimes
- Risk-off signal detection (high VIX + strong GLD)

Research Basis:
- VIX dynamic thresholds: Section 3 of RESEARCH.md
- GLD safe-haven properties: Section 3 of RESEARCH.md
- Cross-asset interactions: Section 3 of RESEARCH.md

All features use rolling window operations to prevent look-ahead bias.
"""

import pandas as pd
from typing import List


def compute_vix_features(
    vix_df: pd.DataFrame,
    windows: List[int] = [5, 20, 252]
) -> pd.DataFrame:
    """
    Compute VIX-based features with dynamic regime detection.

    VIX features capture volatility regimes and fear/greed sentiment.
    Uses dynamic thresholds (percentiles) rather than static levels like
    "VIX > 20" to adapt to changing market conditions.

    Args:
        vix_df: DataFrame with 'close' column (VIX daily bars)
        windows: List of windows for features [short, medium, long]

    Returns:
        DataFrame with VIX features added

    Features:
        - vix_level: Raw VIX close price
        - vix_change_Nd: VIX momentum over N days (N from windows)
        - vix_volatility: Volatility of VIX (20-day std of returns)
        - vix_percentile: Rolling percentile rank (252-day window)
        - vix_high_vol_regime: Binary flag (1 if percentile > 0.75, else 0)

    Note:
        Uses dynamic thresholds (percentiles) not static levels.
        All rolling operations are look-ahead safe.

    Example:
        >>> vix_data = pd.DataFrame({'close': [20, 22, 25, 18, 15, 30, 28, 26]})
        >>> features = compute_vix_features(vix_data)
        >>> 'vix_level' in features.columns
        True
    """
    df = vix_df[['close']].copy()
    df = df.rename(columns={'close': 'vix_level'})

    # VIX momentum (short and medium term)
    for window in [5, 20]:
        if window in windows:
            df[f'vix_change_{window}d'] = df['vix_level'].pct_change(window)

    # VIX volatility (vol of vol)
    df['vix_volatility'] = df['vix_level'].pct_change().rolling(20).std()

    # VIX percentile regime (dynamic threshold)
    df['vix_percentile'] = (
        df['vix_level'].rolling(252).rank(pct=True)
    )
    df['vix_high_vol_regime'] = (
        (df['vix_percentile'] > 0.75).astype(int)
    )

    return df


def compute_gld_features(
    gld_df: pd.DataFrame,
    spy_df: pd.DataFrame,
    windows: List[int] = [5, 20]
) -> pd.DataFrame:
    """
    Compute GLD-based features and GLD/SPY ratio.

    GLD features capture safe-haven demand and risk-off sentiment.
    The GLD/SPY ratio is particularly important - when gold outperforms
    equities (ratio rising), it suggests risk-off sentiment.

    Args:
        gld_df: DataFrame with 'date' and 'close' columns (GLD daily bars)
        spy_df: DataFrame with 'date' and 'close' columns (SPY daily bars)
        windows: List of windows for return calculations

    Returns:
        DataFrame with GLD features and 'date' column

    Features:
        - gld_return_Nd: GLD momentum over N days (N from windows)
        - gld_spy_ratio: GLD price / SPY price (risk-off signal)
        - gld_spy_ratio_change: Change in ratio (5-day momentum)
        - gld_norm: Z-score normalized GLD price (252-day rolling)

    Note:
        GLD/SPY ratio > 1 suggests risk-off (gold outperforming equities).
        All rolling operations are look-ahead safe.

    Example:
        >>> gld_data = pd.DataFrame({
        ...     'date': pd.date_range('2024-01-01', periods=10),
        ...     'close': [180, 182, 185, 183, 181, 188, 190, 189, 187, 191]
        ... })
        >>> spy_data = pd.DataFrame({
        ...     'date': pd.date_range('2024-01-01', periods=10),
        ...     'close': [470, 475, 480, 478, 472, 485, 490, 488, 485, 492]
        ... })
        >>> features = compute_gld_features(gld_data, spy_data)
        >>> 'gld_spy_ratio' in features.columns
        True
    """
    # Merge on date (inner join to ensure alignment)
    df = pd.merge(
        gld_df[['date', 'close']].rename(columns={'close': 'gld_close'}),
        spy_df[['date', 'close']].rename(columns={'close': 'spy_close'}),
        on='date',
        how='inner'
    )

    # GLD returns
    for window in windows:
        df[f'gld_return_{window}d'] = df['gld_close'].pct_change(window)

    # GLD/SPY ratio (risk-off signal)
    df['gld_spy_ratio'] = df['gld_close'] / df['spy_close']
    df['gld_spy_ratio_change'] = df['gld_spy_ratio'].pct_change(5)

    # GLD normalized strength (252-day rolling z-score)
    df['gld_norm'] = (
        (df['gld_close'] - df['gld_close'].rolling(252).mean()) /
        df['gld_close'].rolling(252).std()
    )

    # Drop intermediate columns, keep only features and date
    df = df.drop(columns=['gld_close', 'spy_close'])

    return df


def compute_cross_asset_features(
    vix_df: pd.DataFrame,
    gld_df: pd.DataFrame,
    window: int = 20
) -> pd.DataFrame:
    """
    Compute cross-asset interaction features (VIX-GLD correlation, risk-off signals).

    Cross-asset features capture the relationship between volatility and safe-haven
    demand. When VIX and GLD are both strong, it suggests a risk-off regime.

    Args:
        vix_df: DataFrame from compute_vix_features() with 'vix_level' column
        gld_df: DataFrame from compute_gld_features() with GLD features
        window: Rolling window for correlation (default: 20 days)

    Returns:
        DataFrame with cross-asset features

    Features:
        - vix_gld_corr: Rolling correlation between VIX changes and GLD returns
        - risk_off_signal: Binary (high VIX percentile AND strong GLD)

    Note:
        Correlation breakdowns signal unusual market conditions.
        All rolling operations are look-ahead safe.

    Example:
        >>> vix_features = pd.DataFrame({'vix_level': [20, 22, 25]})
        >>> gld_features = pd.DataFrame({'gld_return_5d': [0.01, 0.02, 0.03]})
        >>> features = compute_cross_asset_features(vix_features, gld_features)
        >>> isinstance(features, pd.DataFrame)
        True
    """
    # Create result DataFrame with index from vix_df
    df = pd.DataFrame(index=vix_df.index)

    # Merge VIX and GLD data for correlation calculation
    # Need to handle both DataFrames potentially having different column structures
    if 'vix_level' in vix_df.columns:
        # Calculate VIX changes
        vix_changes = vix_df['vix_level'].pct_change()

        # Try to get GLD returns from gld_df
        if 'gld_return_5d' in gld_df.columns:
            # Merge on index for correlation calculation
            merged = pd.DataFrame({
                'vix_changes': vix_changes,
                'gld_returns': gld_df['gld_return_5d']
            })

            # Rolling correlation between VIX changes and GLD returns
            df['vix_gld_corr'] = merged['vix_changes'].rolling(window).corr(
                merged['gld_returns']
            )
        else:
            # If GLD returns not available, create NaN column
            df['vix_gld_corr'] = float('nan')
    else:
        df['vix_gld_corr'] = float('nan')

    # Risk-off signal: high VIX percentile AND strong GLD
    if 'vix_percentile' in vix_df.columns and 'gld_norm' in gld_df.columns:
        # Merge on index
        merged = pd.DataFrame({
            'vix_percentile': vix_df['vix_percentile'],
            'gld_norm': gld_df['gld_norm']
        })

        # Risk-off = VIX in top quartile AND GLD positive (above mean)
        df['risk_off_signal'] = (
            (merged['vix_percentile'] > 0.75) &
            (merged['gld_norm'] > 0)
        ).astype(int)
    else:
        # If required features not available, create NaN column
        df['risk_off_signal'] = 0

    return df


__all__ = [
    "compute_vix_features",
    "compute_gld_features",
    "compute_cross_asset_features",
]
