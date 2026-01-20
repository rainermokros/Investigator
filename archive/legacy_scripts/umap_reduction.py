#!/usr/bin/env python3
"""
UMAP Dimensionality Reduction for HDBSCAN Clustering

This script:
1. Loads the feature data
2. Applies UMAP with various parameters
3. Creates visualizations to help choose optimal components
4. Generates UMAP-reduced data ready for HDBSCAN
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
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


def create_umap_reduction(
    data_path='final_features_all_targets.parquet',
    n_components_list=[2, 3, 5, 10, 15, 20, 30, 50],
    n_neighbors_list=[5, 15, 30, 50],
    min_dist_list=[0.0, 0.1, 0.3, 0.5],
    metric='euclidean',
    random_state=42
):
    """
    Create UMAP dimensionality reduction with parameter exploration.

    Args:
        data_path: Path to parquet file
        n_components_list: List of component counts to test
        n_neighbors_list: List of n_neighbors parameters
        min_dist_list: List of min_dist parameters
        metric: Distance metric for UMAP
        random_state: Random seed

    Returns:
        dict with results and recommended parameters
    """

    print("="*60)
    print("UMAP DIMENSIONALITY REDUCTION")
    print("="*60)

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

    if df.index.name in ['date', 'target_date'] or isinstance(df.index, pd.DatetimeIndex):
        targets = df[target_cols].copy()
        features = df[feature_cols].copy()
    else:
        targets = df[[col for col in target_cols if col in df.columns]].copy()
        features = df[[col for col in feature_cols if col in df.columns]].copy()

    print(f"   ✓ Features: {features.shape}")
    print(f"   ✓ Targets: {targets.shape}")

    # 3. Handle missing values
    print("\n3. Handling missing values...")
    imputer = SimpleImputer(strategy='mean')
    features_imputed = imputer.fit_transform(features)
    print(f"   ✓ Imputed missing values with mean")

    # 4. Standardize features
    print("\n4. Standardizing features...")
    scaler = StandardScaler()
    features_scaled = scaler.fit_transform(features_imputed)
    print(f"   ✓ Standardized (mean=0, std=1)")

    # 5. Test different n_components values
    print(f"\n5. Testing UMAP with {len(n_components_list)} different component counts...")
    print(f"   n_neighbors: {n_neighbors_list[0]} (default)")
    print(f"   min_dist: {min_dist_list[1]} (default)")
    print()

    umap_results = {}
    default_n_neighbors = 15
    default_min_dist = 0.1

    for n_comp in n_components_list:
        print(f"   Testing {n_comp:3d} components...", end=' ', flush=True)
        try:
            reducer = umap.UMAP(
                n_components=n_comp,
                n_neighbors=default_n_neighbors,
                min_dist=default_min_dist,
                metric=metric,
                random_state=random_state,
                n_jobs=-1,  # Use all CPU cores
                verbose=False
            )
            embedding = reducer.fit_transform(features_scaled)

            # Calculate trustworthiness (measure of preservation)
            from sklearn.manifold import trustworthiness
            trust = trustworthiness(features_scaled, embedding, n_neighbors=5)

            umap_results[n_comp] = {
                'embedding': embedding,
                'trustworthiness': trust,
                'n_neighbors': default_n_neighbors,
                'min_dist': default_min_dist
            }
            print(f"✓ Trust: {trust:.4f}")

        except Exception as e:
            print(f"✗ Error: {e}")

    # 6. Test different n_neighbors values (with 10 components)
    print(f"\n6. Testing different n_neighbors values (with 10 components)...")
    n_neighbors_test = 10
    n_neighbors_results = {}

    for n_neigh in n_neighbors_list:
        print(f"   Testing n_neighbors={n_neigh:2d}...", end=' ', flush=True)
        try:
            reducer = umap.UMAP(
                n_components=n_neighbors_test,
                n_neighbors=n_neigh,
                min_dist=default_min_dist,
                metric=metric,
                random_state=random_state,
                n_jobs=-1,
                verbose=False
            )
            embedding = reducer.fit_transform(features_scaled)

            from sklearn.manifold import trustworthiness
            trust = trustworthiness(features_scaled, embedding, n_neighbors=5)

            n_neighbors_results[n_neigh] = {
                'trustworthiness': trust
            }
            print(f"✓ Trust: {trust:.4f}")

        except Exception as e:
            print(f"✗ Error: {e}")

    # 7. Test different min_dist values (with 10 components)
    print(f"\n7. Testing different min_dist values (with 10 components)...")
    min_dist_test = 10
    min_dist_results = {}

    for min_d in min_dist_list:
        print(f"   Testing min_dist={min_d:.1f}...", end=' ', flush=True)
        try:
            reducer = umap.UMAP(
                n_components=min_dist_test,
                n_neighbors=default_n_neighbors,
                min_dist=min_d,
                metric=metric,
                random_state=random_state,
                n_jobs=-1,
                verbose=False
            )
            embedding = reducer.fit_transform(features_scaled)

            from sklearn.manifold import trustworthiness
            trust = trustworthiness(features_scaled, embedding, n_neighbors=5)

            min_dist_results[min_d] = {
                'trustworthiness': trust
            }
            print(f"✓ Trust: {trust:.4f}")

        except Exception as e:
            print(f"✗ Error: {e}")

    # 8. Create visualizations
    print(f"\n8. Creating visualizations...")
    fig, axes = plt.subplots(2, 3, figsize=(18, 12))

    # Plot 1: Trustworthiness vs n_components
    n_comps = list(umap_results.keys())
    trusts = [umap_results[k]['trustworthiness'] for k in n_comps]
    axes[0, 0].plot(n_comps, trusts, 'bo-', linewidth=2, markersize=8)
    axes[0, 0].set_xlabel('Number of Components')
    axes[0, 0].set_ylabel('Trustworthiness')
    axes[0, 0].set_title('Trustworthiness vs Components\n(Higher is better)')
    axes[0, 0].grid(True, alpha=0.3)

    # Plot 2: 2D UMAP projection colored by target_event
    if 2 in umap_results:
        emb2d = umap_results[2]['embedding']
        scatter = axes[0, 1].scatter(
            emb2d[:, 0], emb2d[:, 1],
            c=targets['target_event'],
            cmap='viridis',
            alpha=0.6,
            s=10
        )
        axes[0, 1].set_xlabel('UMAP 1')
        axes[0, 1].set_ylabel('UMAP 2')
        axes[0, 1].set_title('2D UMAP Projection\n(colored by target_event)')
        plt.colorbar(scatter, ax=axes[0, 1])

    # Plot 3: Trustworthiness vs n_neighbors
    n_neighs = list(n_neighbors_results.keys())
    neigh_trusts = [n_neighbors_results[k]['trustworthiness'] for k in n_neighs]
    axes[0, 2].plot(n_neighs, neigh_trusts, 'go-', linewidth=2, markersize=8)
    axes[0, 2].set_xlabel('n_neighbors')
    axes[0, 2].set_ylabel('Trustworthiness')
    axes[0, 2].set_title('Trustworthiness vs n_neighbors\n(Higher is better)')
    axes[0, 2].grid(True, alpha=0.3)

    # Plot 4: 3D UMAP projection
    if 3 in umap_results:
        from mpl_toolkits.mplot3d import Axes3D
        emb3d = umap_results[3]['embedding']
        ax3d = fig.add_subplot(2, 3, 4, projection='3d')
        scatter = ax3d.scatter(
            emb3d[:, 0], emb3d[:, 1], emb3d[:, 2],
            c=targets['target_event'],
            cmap='viridis',
            alpha=0.6,
            s=10
        )
        ax3d.set_xlabel('UMAP 1')
        ax3d.set_ylabel('UMAP 2')
        ax3d.set_zlabel('UMAP 3')
        ax3d.set_title('3D UMAP Projection')

    # Plot 5: Trustworthiness vs min_dist
    min_dists = list(min_dist_results.keys())
    dist_trusts = [min_dist_results[k]['trustworthiness'] for k in min_dists]
    axes[1, 1].plot(min_dists, dist_trusts, 'mo-', linewidth=2, markersize=8)
    axes[1, 1].set_xlabel('min_dist')
    axes[1, 1].set_ylabel('Trustworthiness')
    axes[1, 1].set_title('Trustworthiness vs min_dist\n(Higher is better)')
    axes[1, 1].grid(True, alpha=0.3)

    # Plot 6: 2D projection density
    if 2 in umap_results:
        from scipy.stats import gaussian_kde
        emb2d = umap_results[2]['embedding']

        # Calculate density
        x = emb2d[:, 0]
        y = emb2d[:, 1]
        xy = np.vstack([x, y])
        z = gaussian_kde(xy)(xy)

        axes[1, 2].scatter(x, y, c=z, cmap='hot', s=10, alpha=0.6)
        axes[1, 2].set_xlabel('UMAP 1')
        axes[1, 2].set_ylabel('UMAP 2')
        axes[1, 2].set_title('2D UMAP Density')

    plt.tight_layout()

    # Save plot
    plot_path = 'umap_analysis.png'
    plt.savefig(plot_path, dpi=150, bbox_inches='tight')
    print(f"   ✓ Saved plot to {plot_path}")

    # 9. Choose optimal parameters
    print(f"\n9. Choosing optimal parameters...")

    # Best n_components (balance between performance and simplicity)
    best_n_comp = max(
        [k for k in umap_results.keys() if k >= 10 and k <= 20],
        default=10
    )
    best_trust = umap_results[best_n_comp]['trustworthiness']

    # Best n_neighbors
    best_n_neighbors = max(n_neighbors_results.keys(),
                          key=lambda k: n_neighbors_results[k]['trustworthiness'])

    # Best min_dist
    best_min_dist = max(min_dist_results.keys(),
                       key=lambda k: min_dist_results[k]['trustworthiness'])

    print(f"   ✓ Optimal n_components: {best_n_comp}")
    print(f"   ✓ Optimal n_neighbors: {best_n_neighbors}")
    print(f"   ✓ Optimal min_dist: {best_min_dist}")
    print(f"   ✓ Trustworthiness at {best_n_comp} components: {best_trust:.4f}")

    # 10. Create final UMAP reduction with optimal parameters
    print(f"\n10. Creating final UMAP reduction with optimal parameters...")
    print(f"    n_components={best_n_comp}, n_neighbors={best_n_neighbors}, min_dist={best_min_dist}")

    reducer = umap.UMAP(
        n_components=best_n_comp,
        n_neighbors=best_n_neighbors,
        min_dist=best_min_dist,
        metric=metric,
        random_state=random_state,
        n_jobs=-1,
        verbose=True
    )

    final_embedding = reducer.fit_transform(features_scaled)

    # Create output DataFrame
    umap_columns = [f'UMAP_{i+1}' for i in range(final_embedding.shape[1])]
    df_umap = pd.DataFrame(final_embedding, index=features.index, columns=umap_columns)

    # Add targets
    for col in targets.columns:
        df_umap[col] = targets[col].values

    # Save to parquet
    output_path = 'umap_features.parquet'
    df_umap.to_parquet(output_path)
    print(f"   ✓ Saved UMAP features to {output_path}")

    # 11. Summary
    print(f"\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    print(f"Original features: {features.shape[1]}")
    print(f"UMAP components: {best_n_comp}")
    print(f"Reduction: {100 * (1 - best_n_comp/features.shape[1]):.1f}%")
    print(f"Trustworthiness: {best_trust:.4f}")
    print(f"Output file: {output_path}")
    print(f"\nRecommended HDBSCAN parameters:")
    print(f"  - min_cluster_size: 50-100 (start with 50)")
    print(f"  - min_samples: 5-20 (start with 10)")
    print(f"  - metric: 'euclidean'")

    # 12. Save summary to file
    summary_path = 'umap_summary.txt'
    with open(summary_path, 'w') as f:
        f.write("UMAP DIMENSIONALITY REDUCTION SUMMARY\n")
        f.write("="*60 + "\n\n")
        f.write(f"Original features: {features.shape[1]}\n")
        f.write(f"UMAP components: {best_n_comp}\n")
        f.write(f"Reduction: {100 * (1 - best_n_comp/features.shape[1]):.1f}%\n")
        f.write(f"n_neighbors: {best_n_neighbors}\n")
        f.write(f"min_dist: {best_min_dist}\n")
        f.write(f"Trustworthiness: {best_trust:.4f}\n")
        f.write(f"\nOutput file: {output_path}\n")
        f.write(f"Shape: {df_umap.shape}\n")
        f.write(f"\nAll tested configurations:\n")
        f.write(f"\nn_components test:\n")
        for n_comp in n_comps:
            trust = umap_results[n_comp]['trustworthiness']
            f.write(f"  {n_comp:3d} components: trust={trust:.4f}\n")
        f.write(f"\nn_neighbors test:\n")
        for n_neigh in n_neighs:
            trust = n_neighbors_results[n_neigh]['trustworthiness']
            f.write(f"  n_neighbors={n_neigh:2d}: trust={trust:.4f}\n")
        f.write(f"\nmin_dist test:\n")
        for min_d in min_dists:
            trust = min_dist_results[min_d]['trustworthiness']
            f.write(f"  min_dist={min_d:.1f}: trust={trust:.4f}\n")

    print(f"\n✓ Saved summary to {summary_path}")

    return {
        'n_components': best_n_comp,
        'n_neighbors': best_n_neighbors,
        'min_dist': best_min_dist,
        'trustworthiness': best_trust,
        'output_path': output_path,
        'plot_path': plot_path,
        'summary_path': summary_path,
        'embedding': final_embedding,
        'dataframe': df_umap
    }


if __name__ == '__main__':
    import sys

    data_path = sys.argv[1] if len(sys.argv) > 1 else 'final_features_all_targets.parquet'

    results = create_umap_reduction(data_path=data_path)

    if results:
        print("\n" + "="*60)
        print("✓ UMAP REDUCTION COMPLETE!")
        print("="*60)
        print(f"\nGenerated files:")
        print(f"  1. {results['output_path']} - UMAP-reduced features for HDBSCAN")
        print(f"  2. {results['plot_path']} - Visualization and analysis")
        print(f"  3. {results['summary_path']} - Detailed summary")
        print(f"\nNext step: Run HDBSCAN clustering on {results['output_path']}")
    else:
        print("\n✗ UMAP reduction failed!")
