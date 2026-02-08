"""Feature engineering modules for market regime prediction."""

from .rolling_stats import (
    compute_returns,
    compute_volatility,
    compute_momentum,
    compute_volume_indicators,
)

from .normalization import (
    compute_normalization_params,
    apply_zscore_normalization,
    normalize_features,
)

from .exogenous import (
    compute_vix_features,
    compute_gld_features,
    compute_cross_asset_features,
)

from .feature_store import (
    save_features,
    load_features,
    save_metadata,
    load_metadata,
)

__all__ = [
    # Rolling stats
    "compute_returns",
    "compute_volatility",
    "compute_momentum",
    "compute_volume_indicators",
    # Normalization
    "compute_normalization_params",
    "apply_zscore_normalization",
    "normalize_features",
    # Exogenous
    "compute_vix_features",
    "compute_gld_features",
    "compute_cross_asset_features",
    # Feature store
    "save_features",
    "load_features",
    "save_metadata",
    "load_metadata",
]
