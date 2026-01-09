#!/usr/bin/env python3
"""
UMAP Dimensionality Reduction for Wheel Strategy Target

This script:
1. Trains UMAP on wheel strategy features (NO targets in transformation)
2. Saves transformers for production use
3. Creates production file (no targets) and analysis file (with wheel_target)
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


def create_wheel_umap(
    data_path='features_with_wheel_targets.parquet',
    n_components=20,
    n_neighbors=30,
    min_dist=0.5,
    metric='euclidean',
    random_state=42
):
    """
    Create UMAP reduction for wheel strategy.

    IMPORTANT: wheel_target is NOT used in UMAP transformation!

    Returns:
        dict with transformers, file paths, and metadata
    """

    print("="*70)
    print("UMAP DIMENSIONALITY REDUCTION - WHEEL STRATEGY")
    print("="*70)

    # 1. Load data
    print(f"\n1. Loading data from {data_path}...")
    try:
        df = pd.read_parquet(data_path)
        print(f"   ✓ Loaded: {df.shape[0]} rows × {df.shape[1]} columns")
    except Exception as e:
        print(f"   ✗ Error: {e}")
        return None

    # 2. Separate features and target
    print("\n2. Separating features and target...")
    target_col = 'wheel_target'
    feature_cols = [col for col in df.columns if col != target_col]

    # Extract features ONLY (for UMAP fitting)
    features = df[feature_cols].copy()
    target = df[target_col].copy()

    print(f"   ✓ Features: {features.shape} (UMAP will use ONLY these)")
    print(f"   ✓ Target: {target.shape} (NOT used for UMAP fitting!)")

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
            'target_column': target_col,
            'training_shape': features.shape,
            'umap_shape': umap_embedding.shape
        }
    }

    transformers_path = 'umap_wheel_transformers.pkl'
    joblib.dump(transformers, transformers_path)
    print(f"   ✓ Saved transformers to {transformers_path}")

    # 6. Create PRODUCTION file (NO TARGET!)
    print(f"\n6. Creating PRODUCTION file (features only, NO target)...")

    umap_columns = [f'UMAP_{i+1}' for i in range(umap_embedding.shape[1])]
    df_production = pd.DataFrame(
        umap_embedding,
        index=features.index,
        columns=umap_columns
    )

    production_path = 'umap_wheel_production.parquet'
    df_production.to_parquet(production_path)
    print(f"   ✓ Saved production features to {production_path}")
    print(f"     Shape: {df_production.shape} (NO target!)")

    # 7. Create ANALYSIS file (WITH target for visualization)
    print(f"\n7. Creating ANALYSIS file (with wheel_target for visualization)...")

    df_analysis = df_production.copy()
    df_analysis['wheel_target'] = target.values

    analysis_path = 'umap_wheel_analysis.parquet'
    df_analysis.to_parquet(analysis_path)
    print(f"   ✓ Saved analysis file to {analysis_path}")
    print(f"     Shape: {df_analysis.shape} (includes wheel_target)")

    # 8. Create visualizations (using analysis file with target)
    print(f"\n8. Creating visualizations...")

    fig, axes = plt.subplots(2, 2, figsize=(16, 12))

    # 2D projection colored by wheel_target
    if n_components >= 2:
        scatter = axes[0, 0].scatter(
            umap_embedding[:, 0], umap_embedding[:, 1],
            c=target,
            cmap='RdYlBu_r',
            alpha=0.6,
            s=20
        )
        axes[0, 0].set_xlabel('UMAP_1')
        axes[0, 0].set_ylabel('UMAP_2')
        axes[0, 0].set_title('2D UMAP Colored by Wheel Target')
        cbar = plt.colorbar(scatter, ax=axes[0, 0])
        cbar.set_label('Wheel Target')
        cbar.set_ticks([-1, 0, 1])
        cbar.set_ticklabels(['UP (PUT)', 'SIDEWAYS (IC)', 'DOWN (CALL)'])

    # 2D projection with class labels
    if n_components >= 2:
        colors = ['green', 'gray', 'red']
        labels = ['UP (PUT)', 'SIDEWAYS (IC)', 'DOWN (CALL)']
        for i, (label, color) in enumerate(zip(labels, colors)):
            class_id = i - 1  # -1, 0, 1
            mask = target == class_id
            axes[0, 1].scatter(
                umap_embedding[mask, 0],
                umap_embedding[mask, 1],
                c=color,
                label=label,
                alpha=0.6,
                s=20
            )
        axes[0, 1].set_xlabel('UMAP_1')
        axes[0, 1].set_ylabel('UMAP_2')
        axes[0, 1].set_title('2D UMAP by Wheel Class')
        axes[0, 1].legend()

    # UMAP component distributions
    if n_components >= 2:
        axes[1, 0].hist(umap_embedding[:, 0], bins=50, alpha=0.5, label='UMAP_1', color='blue')
        axes[1, 0].hist(umap_embedding[:, 1], bins=50, alpha=0.5, label='UMAP_2', color='orange')
        axes[1, 0].set_xlabel('Value')
        axes[1, 0].set_ylabel('Frequency')
        axes[1, 0].set_title('UMAP Component Distributions')
        axes[1, 0].legend()

    # Class distribution
    class_counts = target.value_counts().sort_index()
    classes = ['Class -1\n(UP)', 'Class 0\n(SIDEWAYS)', 'Class 1\n(DOWN)']
    colors = ['green', 'gray', 'red']
    axes[1, 1].bar(classes, [class_counts.get(-1, 0), class_counts.get(0, 0), class_counts.get(1, 0)],
                   color=colors, alpha=0.7)
    axes[1, 1].set_ylabel('Count')
    axes[1, 1].set_title('Wheel Target Class Distribution')
    axes[1, 1].grid(True, alpha=0.3, axis='y')

    plt.tight_layout()

    plot_path = 'umap_wheel_analysis.png'
    plt.savefig(plot_path, dpi=150, bbox_inches='tight')
    print(f"   ✓ Saved visualization to {plot_path}")

    # 9. Summary
    print(f"\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print(f"\n📊 Files Created:")
    print(f"  1. {transformers_path}")
    print(f"     - Contains: imputer, scaler, UMAP model")
    print(f"     - Use this in production to transform new data")
    print(f"\n  2. {production_path}")
    print(f"     - UMAP-reduced features (NO target)")
    print(f"     - Use this for HDBSCAN clustering")
    print(f"     - Shape: {df_production.shape}")
    print(f"\n  3. {analysis_path}")
    print(f"     - UMAP features WITH wheel_target")
    print(f"     - Use for analysis and visualization only")
    print(f"     - Shape: {df_analysis.shape}")
    print(f"\n  4. {plot_path}")
    print(f"     - Visualization and analysis plots")

    print(f"\n🔧 Usage:")
    print(f"  TRAINING: Run this script once to train UMAP")
    print(f"  CLUSTERING: Use {production_path} for HDBSCAN")

    # 10. Save summary to file
    summary_path = 'umap_wheel_summary.txt'
    with open(summary_path, 'w') as f:
        f.write("UMAP WHEEL STRATEGY SUMMARY\n")
        f.write("="*70 + "\n\n")
        f.write(f"Original features: {features.shape[1]}\n")
        f.write(f"UMAP components: {n_components}\n")
        f.write(f"Reduction: {100 * (1 - n_components/features.shape[1]):.1f}%\n")
        f.write(f"\nTransformers saved to: {transformers_path}\n")
        f.write(f"Production features: {production_path}\n")
        f.write(f"Analysis features: {analysis_path}\n")
        f.write(f"Visualization: {plot_path}\n")
        f.write(f"\nUMAP Parameters:\n")
        f.write(f"  n_components: {n_components}\n")
        f.write(f"  n_neighbors: {n_neighbors}\n")
        f.write(f"  min_dist: {min_dist}\n")
        f.write(f"  metric: {metric}\n")
        f.write(f"  random_state: {random_state}\n")
        f.write(f"\nShapes:\n")
        f.write(f"  Input features: {features.shape}\n")
        f.write(f"  UMAP output: {umap_embedding.shape}\n")
        f.write(f"\nWheel Target Distribution:\n")
        f.write(f"  Class -1 (UP):       {class_counts.get(-1, 0)} ({class_counts.get(-1, 0)/len(target)*100:.1f}%)\n")
        f.write(f"  Class 0 (SIDEWAYS):  {class_counts.get(0, 0)} ({class_counts.get(0, 0)/len(target)*100:.1f}%)\n")
        f.write(f"  Class 1 (DOWN):      {class_counts.get(1, 0)} ({class_counts.get(1, 0)/len(target)*100:.1f}%)\n")

    print(f"\n✓ Saved summary to {summary_path}")

    return {
        'transformers_path': transformers_path,
        'production_path': production_path,
        'analysis_path': analysis_path,
        'plot_path': plot_path,
        'summary_path': summary_path,
        'n_components': n_components,
        'embedding': umap_embedding,
        'dataframe_production': df_production,
        'dataframe_analysis': df_analysis
    }


if __name__ == '__main__':
    import sys

    data_path = sys.argv[1] if len(sys.argv) > 1 else 'features_with_wheel_targets.parquet'

    results = create_wheel_umap(data_path=data_path)

    if results:
        print("\n" + "="*70)
        print("✓ UMAP WHEEL STRATEGY SETUP COMPLETE!")
        print("="*70)
        print(f"\n🎯 Next Step:")
        print(f"  Run HDBSCAN clustering on {results['production_path']}")
    else:
        print("\n✗ UMAP wheel strategy setup failed!")
