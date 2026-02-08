"""
Feature Store Module

This module provides storage and versioning functionality for feature matrices
and metadata, enabling reproducible training and consistent inference.

Storage Pattern:
    - Feature Matrices: Parquet format (efficient, columnar storage)
      Location: data/features/{symbol}_features_{version}.parquet
      Example: data/features/SPY_features_v1.parquet

    - Metadata: JSON format (readable, version-controlled)
      Location: data/features/metadata_{version}.json
      Example: data/features/metadata_v1.json

Versioning Strategy:
    - Breaking changes (feature schema changes): v1, v2, v3, ...
    - Patches (bug fixes, param updates): v1.1, v1.2, ...

Metadata Schema:
    {
        'version': 'v1',
        'created_at': '2026-01-29',
        'feature_definitions': {
            'return_5d': {'type': 'rolling_return', 'params': {'window': 5}},
            'volatility_20d': {'type': 'rolling_volatility', 'params': {'window': 20}},
            # ... all features documented
        },
        'normalization_params': {
            'SPY': {'return_5d': {'mean': 0.001, 'std': 0.02}},
            'QQQ': {'return_5d': {'mean': 0.0012, 'std': 0.025}},
            'IWM': {'return_5d': {'mean': 0.0008, 'std': 0.018}}
        }
    }
"""

from pathlib import Path
from typing import Dict

import pandas as pd


def save_features(
    df: pd.DataFrame,
    symbol: str,
    version: str = 'v1',
    output_dir: str = 'data/features'
) -> str:
    """
    Save feature DataFrame to Parquet file.

    Args:
        df: DataFrame with features (including 'date' column)
        symbol: Ticker symbol (e.g., 'SPY', 'QQQ', 'IWM')
        version: Feature version (default: 'v1')
        output_dir: Output directory (default: 'data/features')

    Returns:
        Path to saved Parquet file

    Raises:
        ValueError: If DataFrame is empty

    Note:
        Uses Parquet format for efficient columnar storage.
        File name: {symbol}_features_{version}.parquet
    """
    if df.empty:
        raise ValueError(f"Cannot save empty DataFrame for symbol {symbol}")

    # Create output directory if needed
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # Build file path
    filename = f'{symbol}_features_{version}.parquet'
    filepath = Path(output_dir) / filename

    # Save to Parquet
    df.to_parquet(filepath, index=False)

    return str(filepath)


def load_features(
    symbol: str,
    version: str = 'v1',
    input_dir: str = 'data/features'
) -> pd.DataFrame:
    """
    Load feature DataFrame from Parquet file.

    Args:
        symbol: Ticker symbol (e.g., 'SPY', 'QQQ', 'IWM')
        version: Feature version (default: 'v1')
        input_dir: Input directory (default: 'data/features')

    Returns:
        DataFrame with features

    Raises:
        FileNotFoundError: If Parquet file doesn't exist
    """
    # Build file path
    filename = f'{symbol}_features_{version}.parquet'
    filepath = Path(input_dir) / filename

    # Check existence
    if not filepath.exists():
        raise FileNotFoundError(f'Feature file not found: {filepath}')

    # Load from Parquet
    df = pd.read_parquet(filepath)

    return df


def save_metadata(
    metadata: Dict,
    version: str = 'v1',
    output_dir: str = 'data/features'
) -> str:
    """
    Save feature metadata to JSON file.

    Args:
        metadata: Dict with version, feature_definitions, normalization_params
        version: Feature version (default: 'v1')
        output_dir: Output directory (default: 'data/features')

    Returns:
        Path to saved JSON file

    Raises:
        ValueError: If metadata is empty

    Note:
        Metadata includes feature definitions, normalization params,
        and version info for reproducibility.
        File name: metadata_{version}.json
    """
    if not metadata:
        raise ValueError("Cannot save empty metadata dict")

    import json
    from datetime import datetime

    # Add timestamp if not present
    if 'created_at' not in metadata:
        metadata['created_at'] = datetime.now().strftime('%Y-%m-%d')

    # Create output directory if needed
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # Build file path
    filename = f'metadata_{version}.json'
    filepath = Path(output_dir) / filename

    # Save to JSON
    with open(filepath, 'w') as f:
        json.dump(metadata, f, indent=2)

    return str(filepath)


def load_metadata(
    version: str = 'v1',
    input_dir: str = 'data/features'
) -> Dict:
    """
    Load feature metadata from JSON file.

    Args:
        version: Feature version (default: 'v1')
        input_dir: Input directory (default: 'data/features')

    Returns:
        Dict with version, feature_definitions, normalization_params

    Raises:
        FileNotFoundError: If JSON file doesn't exist
    """
    import json
    from pathlib import Path

    # Build file path
    filename = f'metadata_{version}.json'
    filepath = Path(input_dir) / filename

    # Check existence
    if not filepath.exists():
        raise FileNotFoundError(f'Metadata file not found: {filepath}')

    # Load from JSON
    with open(filepath, 'r') as f:
        metadata = json.load(f)

    return metadata
