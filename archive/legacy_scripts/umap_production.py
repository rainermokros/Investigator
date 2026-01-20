#!/usr/bin/env python3
"""
UMAP Dimensionality Reduction - PRODUCTION READY VERSION

This script:
1. Trains UMAP on feature data ONLY (no targets)
2. Saves transformers (imputer, scaler, UMAP) for production
3. Creates production-ready features (without targets)
4. Creates analysis file (with targets) for visualization
5. Generates an inference script for production use
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
import joblib
import warnings
warnings.filterwarnings('ignore')

# UMAP imports
try:
    import umap
except ImportError:
    print("UMAP not installed. Installing...")
    import subprocess
    subprocess.check_call(['pip', 'install', 'umap-learn'])
    import umap


def create_production_umap(
    data_path='final_features_all_targets.parquet',
    n_components=20,
    n_neighbors=30,
    min_dist=0.5,
    metric='euclidean',
    random_state=42
):
    """
    Create UMAP reduction for PRODUCTION use.

    IMPORTANT: Targets are NOT used in UMAP transformation!
    They're only used for visualization/analysis, NOT for fitting.

    Returns:
        dict with transformers, file paths, and metadata
    """

    print("="*70)
    print("UMAP DIMENSIONALITY REDUCTION - PRODUCTION MODE")
    print("="*70)

    # 1. Load data
    print(f"\n1. Loading data from {data_path}...")
    try:
        df = pd.read_parquet(data_path)
        print(f"   ✓ Loaded: {df.shape[0]} rows × {df.shape[1]} columns")
    except Exception as e:
        print(f"   ✗ Error: {e}")
        return None

    # 2. Separate features and targets
    print("\n2. Separating features and targets...")
    target_cols = ['target_high', 'target_low', 'target_event']
    feature_cols = [col for col in df.columns if col not in target_cols]

    # Extract features ONLY (for UMAP fitting)
    if df.index.name in ['date', 'target_date'] or isinstance(df.index, pd.DatetimeIndex):
        targets = df[target_cols].copy()
        features = df[feature_cols].copy()
    else:
        targets = df[[col for col in target_cols if col in df.columns]].copy()
        features = df[[col for col in feature_cols if col in df.columns]].copy()

    print(f"   ✓ Features: {features.shape} (UMAP will use ONLY these)")
    print(f"   ✓ Targets: {targets.shape} (NOT used for UMAP fitting!)")

    # 3. Train preprocessing pipeline (FEATURES ONLY!)
    print("\n3. Training preprocessing pipeline on FEATURES only...")

    # Imputer
    print(f"   - Fitting imputer on {features.shape[1]} features...")
    imputer = SimpleImputer(strategy='mean')
    features_imputed = imputer.fit_transform(features)

    # Scaler
    print(f"   - Fitting scaler on {features_imputed.shape[1]} features...")
    scaler = StandardScaler()
    features_scaled = scaler.fit_transform(features_imputed)

    print(f"   ✓ Preprocessing pipeline trained")

    # 4. Train UMAP (FEATURES ONLY!)
    print(f"\n4. Training UMAP on {features_scaled.shape} ONLY...")
    print(f"   Parameters:")
    print(f"   - n_components: {n_components}")
    print(f"   - n_neighbors: {n_neighbors}")
    print(f"   - min_dist: {min_dist}")
    print(f"   - metric: {metric}")

    reducer = umap.UMAP(
        n_components=n_components,
        n_neighbors=n_neighbors,
        min_dist=min_dist,
        metric=metric,
        random_state=random_state,
        n_jobs=-1,
        verbose=True
    )

    umap_embedding = reducer.fit_transform(features_scaled)
    print(f"   ✓ UMAP fitted: {umap_embedding.shape}")

    # 5. Save transformers for PRODUCTION
    print(f"\n5. Saving transformers for PRODUCTION...")

    transformers = {
        'imputer': imputer,
        'scaler': scaler,
        'umap': reducer,
        'metadata': {
            'n_components': n_components,
            'n_neighbors': n_neighbors,
            'min_dist': min_dist,
            'metric': metric,
            'random_state': random_state,
            'feature_columns': list(features.columns),
            'target_columns': list(targets.columns),
            'training_shape': features.shape,
            'umap_shape': umap_embedding.shape
        }
    }

    transformers_path = 'umap_transformers.pkl'
    joblib.dump(transformers, transformers_path)
    print(f"   ✓ Saved transformers to {transformers_path}")

    # 6. Create PRODUCTION file (NO TARGETS!)
    print(f"\n6. Creating PRODUCTION file (features only, NO targets)...")

    umap_columns = [f'UMAP_{i+1}' for i in range(umap_embedding.shape[1])]
    df_production = pd.DataFrame(
        umap_embedding,
        index=features.index,
        columns=umap_columns
    )

    production_path = 'umap_features_production.parquet'
    df_production.to_parquet(production_path)
    print(f"   ✓ Saved production features to {production_path}")
    print(f"     Shape: {df_production.shape} (NO targets!)")

    # 7. Create ANALYSIS file (WITH targets for visualization)
    print(f"\n7. Creating ANALYSIS file (with targets for visualization)...")

    df_analysis = df_production.copy()
    for col in targets.columns:
        df_analysis[col] = targets[col].values

    analysis_path = 'umap_features_analysis.parquet'
    df_analysis.to_parquet(analysis_path)
    print(f"   ✓ Saved analysis file to {analysis_path}")
    print(f"     Shape: {df_analysis.shape} (includes targets)")

    # 8. Create visualizations (using analysis file with targets)
    print(f"\n8. Creating visualizations...")

    fig, axes = plt.subplots(2, 2, figsize=(16, 12))

    # 2D projection colored by target_event
    if n_components >= 2:
        scatter = axes[0, 0].scatter(
            umap_embedding[:, 0], umap_embedding[:, 1],
            c=targets['target_event'],
            cmap='viridis',
            alpha=0.6,
            s=10
        )
        axes[0, 0].set_xlabel('UMAP_1')
        axes[0, 0].set_ylabel('UMAP_2')
        axes[0, 0].set_title('2D UMAP Colored by Target Event')
        plt.colorbar(scatter, ax=axes[0, 0])

    # 2D projection colored by target_high
    if n_components >= 2:
        scatter = axes[0, 1].scatter(
            umap_embedding[:, 0], umap_embedding[:, 1],
            c=targets['target_high'],
            cmap='plasma',
            alpha=0.6,
            s=10
        )
        axes[0, 1].set_xlabel('UMAP_1')
        axes[0, 1].set_ylabel('UMAP_2')
        axes[0, 1].set_title('2D UMAP Colored by Target High')
        plt.colorbar(scatter, ax=axes[0, 1])

    # 2D projection colored by target_low
    if n_components >= 2:
        scatter = axes[1, 0].scatter(
            umap_embedding[:, 0], umap_embedding[:, 1],
            c=targets['target_low'],
            cmap='coolwarm',
            alpha=0.6,
            s=10
        )
        axes[1, 0].set_xlabel('UMAP_1')
        axes[1, 0].set_ylabel('UMAP_2')
        axes[1, 0].set_title('2D UMAP Colored by Target Low')
        plt.colorbar(scatter, ax=axes[1, 0])

    # UMAP component distributions
    if n_components >= 2:
        axes[1, 1].hist(umap_embedding[:, 0], bins=50, alpha=0.5, label='UMAP_1')
        axes[1, 1].hist(umap_embedding[:, 1], bins=50, alpha=0.5, label='UMAP_2')
        axes[1, 1].set_xlabel('Value')
        axes[1, 1].set_ylabel('Frequency')
        axes[1, 1].set_title('UMAP Component Distributions')
        axes[1, 1].legend()

    plt.tight_layout()

    plot_path = 'umap_production_analysis.png'
    plt.savefig(plot_path, dpi=150, bbox_inches='tight')
    print(f"   ✓ Saved visualization to {plot_path}")

    # 9. Create production inference script
    print(f"\n9. Creating production inference script...")

    inference_script = '''#!/usr/bin/env python3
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
    print(f"\\n1. Loading transformers from {transformers_path}...")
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
    print(f"\\n2. Loading new data from {new_data_path}...")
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
    print(f"\\n3. Applying transformations...")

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

    print(f"\\n4. Output shape: {df_umap.shape}")

    return df_umap


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python umap_inference.py <new_data.parquet> [output.parquet]")
        print("\\nExample:")
        print("  python umap_inference.py new_features.parquet umap_new.parquet")
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) > 2 else 'umap_inferred_features.parquet'

    try:
        df_umap = apply_umap_to_new_data(input_path)
        df_umap.to_parquet(output_path)

        print(f"\\n{'='*70}")
        print("✓ SUCCESS!")
        print("="*70)
        print(f"Output saved to: {output_path}")
        print(f"Shape: {df_umap.shape}")
        print("\\nReady for HDBSCAN clustering!")

    except Exception as e:
        print(f"\\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
'''

    inference_path = 'umap_inference.py'
    with open(inference_path, 'w') as f:
        f.write(inference_script)

    print(f"   ✓ Created production inference script: {inference_path}")

    # 10. Summary
    print(f"\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print(f"\n📊 Files Created:")
    print(f"  1. {transformers_path}")
    print(f"     - Contains: imputer, scaler, UMAP model")
    print(f"     - Use this in production to transform new data")
    print(f"\n  2. {production_path}")
    print(f"     - UMAP-reduced features (NO targets)")
    print(f"     - Use this for HDBSCAN clustering")
    print(f"     - Shape: {df_production.shape}")
    print(f"\n  3. {analysis_path}")
    print(f"     - UMAP features WITH targets")
    print(f"     - Use for analysis and visualization only")
    print(f"     - Shape: {df_analysis.shape}")
    print(f"\n  4. {plot_path}")
    print(f"     - Visualization and analysis plots")
    print(f"\n  5. {inference_path}")
    print(f"     - Production inference script")
    print(f"     - Apply trained UMAP to new data")

    print(f"\n🔧 Usage:")
    print(f"  TRAINING: Run this script once to train UMAP")
    print(f"  PRODUCTION: Use {inference_path} to transform new data")
    print(f"\n📝 Example Production Usage:")
    print(f"  python {inference_path} new_data.parquet output.umap.parquet")

    # 11. Save summary to file
    summary_path = 'umap_production_summary.txt'
    with open(summary_path, 'w') as f:
        f.write("UMAP PRODUCTION DEPLOYMENT SUMMARY\n")
        f.write("="*70 + "\n\n")
        f.write(f"Original features: {features.shape[1]}\n")
        f.write(f"UMAP components: {n_components}\n")
        f.write(f"Reduction: {100 * (1 - n_components/features.shape[1]):.1f}%\n")
        f.write(f"\nTransformers saved to: {transformers_path}\n")
        f.write(f"Production features: {production_path}\n")
        f.write(f"Analysis features: {analysis_path}\n")
        f.write(f"Visualization: {plot_path}\n")
        f.write(f"Inference script: {inference_path}\n")
        f.write(f"\nUMAP Parameters:\n")
        f.write(f"  n_components: {n_components}\n")
        f.write(f"  n_neighbors: {n_neighbors}\n")
        f.write(f"  min_dist: {min_dist}\n")
        f.write(f"  metric: {metric}\n")
        f.write(f"  random_state: {random_state}\n")
        f.write(f"\nShapes:\n")
        f.write(f"  Input features: {features.shape}\n")
        f.write(f"  UMAP output: {umap_embedding.shape}\n")
        f.write(f"\nProduction usage:\n")
        f.write(f"  python {inference_path} <new_data.parquet> <output.parquet>\n")

    print(f"\n✓ Saved summary to {summary_path}")

    return {
        'transformers_path': transformers_path,
        'production_path': production_path,
        'analysis_path': analysis_path,
        'plot_path': plot_path,
        'inference_script': inference_path,
        'summary_path': summary_path,
        'n_components': n_components,
        'embedding': umap_embedding,
        'dataframe_production': df_production,
        'dataframe_analysis': df_analysis
    }


if __name__ == '__main__':
    import sys

    data_path = sys.argv[1] if len(sys.argv) > 1 else 'final_features_all_targets.parquet'

    results = create_production_umap(data_path=data_path)

    if results:
        print("\n" + "="*70)
        print("✓ UMAP PRODUCTION SETUP COMPLETE!")
        print("="*70)
        print(f"\n🎯 Next Steps:")
        print(f"  1. Use {results['production_path']} for HDBSCAN clustering")
        print(f"  2. Use {results['inference_script']} for production inference")
        print(f"  3. Review {results['plot_path']} for visualization")
    else:
        print("\n✗ UMAP production setup failed!")
