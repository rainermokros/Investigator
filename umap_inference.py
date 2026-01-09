#!/usr/bin/env python3
"""
UMAP Production Inference Script

This script loads trained transformers and applies them to new data.
Use this in PRODUCTION when you don't have targets.
"""

import pandas as pd
import numpy as np
import joblib
import sys


def apply_umap_to_new_data(new_data_path, transformers_path='umap_transformers.pkl'):
    """
    Apply trained UMAP transformers to new data.

    Args:
        new_data_path: Path to new data (parquet file with features only)
        transformers_path: Path to saved transformers

    Returns:
        DataFrame with UMAP-reduced features
    """

    print("="*70)
    print("UMAP PRODUCTION INFERENCE")
    print("="*70)

    # 1. Load transformers
    print(f"\n1. Loading transformers from {transformers_path}...")
    transformers = joblib.load(transformers_path)
    imputer = transformers['imputer']
    scaler = transformers['scaler']
    umap = transformers['umap']
    metadata = transformers['metadata']

    print(f"   ✓ Loaded transformers:")
    print(f"     - n_components: {metadata['n_components']}")
    print(f"     - Training shape: {metadata['training_shape']}")
    print(f"     - Expected features: {len(metadata['feature_columns'])}")

    # 2. Load new data
    print(f"\n2. Loading new data from {new_data_path}...")
    df_new = pd.read_parquet(new_data_path)

    # Validate features
    missing_features = set(metadata['feature_columns']) - set(df_new.columns)
    if missing_features:
        raise ValueError(f"Missing features: {missing_features}")

    extra_features = set(df_new.columns) - set(metadata['feature_columns'])
    if extra_features:
        print(f"   ⚠ Warning: Extra columns will be ignored: {extra_features}")

    # Select only the feature columns used in training
    features_new = df_new[metadata['feature_columns']]
    print(f"   ✓ Loaded new data: {features_new.shape}")

    # 3. Apply transformations
    print(f"\n3. Applying transformations...")

    # Impute
    features_imputed = imputer.transform(features_new)
    print(f"   ✓ Imputation complete")

    # Scale
    features_scaled = scaler.transform(features_imputed)
    print(f"   ✓ Scaling complete")

    # UMAP
    umap_embedding = umap.transform(features_scaled)
    print(f"   ✓ UMAP transformation complete: {umap_embedding.shape}")

    # 4. Create output DataFrame
    umap_columns = [f'UMAP_{i+1}' for i in range(umap_embedding.shape[1])]
    df_umap = pd.DataFrame(
        umap_embedding,
        index=features_new.index,
        columns=umap_columns
    )

    print(f"\n4. Output shape: {df_umap.shape}")

    return df_umap


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python umap_inference.py <new_data.parquet> [output.parquet]")
        print("\nExample:")
        print("  python umap_inference.py new_features.parquet umap_new.parquet")
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) > 2 else 'umap_inferred_features.parquet'

    try:
        df_umap = apply_umap_to_new_data(input_path)
        df_umap.to_parquet(output_path)

        print(f"\n{'='*70}")
        print("✓ SUCCESS!")
        print("="*70)
        print(f"Output saved to: {output_path}")
        print(f"Shape: {df_umap.shape}")
        print("\nReady for HDBSCAN clustering!")

    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
