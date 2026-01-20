#!/usr/bin/env python3
"""
Find optimal number of PCA components using the elbow method.

This script:
1. Loads the feature data
2. Applies PCA with varying numbers of components
3. Plots the explained variance ratio curve
4. Identifies the "elbow" where the curve flattens
5. Suggests the optimal number of components
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
import warnings
warnings.filterwarnings('ignore')


def find_optimal_components(data_path='final_features_all_targets.parquet',
                           max_components=200,
                           variance_threshold=0.95):
    """
    Find optimal number of PCA components using elbow method.

    Args:
        data_path: Path to parquet file with features
        max_components: Maximum number of components to test
        variance_threshold: Minimum cumulative variance to achieve

    Returns:
        dict with results including optimal_components, plot_path
    """

    print("="*60)
    print("PCA COMPONENT OPTIMIZATION")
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

    if df.index.name in ['date', 'target_date']:
        targets = df[target_cols]
        features = df[feature_cols]
    else:
        targets = df[[col for col in target_cols if col in df.columns]]
        features = df[[col for col in feature_cols if col in df.columns]]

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

    # 5. Find maximum possible components
    min_dim = min(features_scaled.shape)
    max_possible = min(min_dim, max_components)
    print(f"\n5. Testing PCA components from 1 to {max_possible}...")

    # 6. Test PCA with different numbers of components
    explained_variances = []
    cumulative_variances = []
    component_counts = list(range(1, max_possible + 1))

    for n_comp in component_counts:
        pca = PCA(n_components=n_comp)
        pca.fit_transform(features_scaled)

        explained_variances.append(pca.explained_variance_ratio_[-1])
        cumulative_variances.append(pca.explained_variance_ratio_.sum())

        if n_comp % 20 == 0 or n_comp == max_possible:
            print(f"   Tested {n_comp:3d} components: "
                  f"cumulative variance = {cumulative_variances[-1]:.4f}")

    # 7. Find elbow using kneedle algorithm
    print("\n6. Finding optimal number of components...")
    optimal_components = find_elbow_point(cumulative_variances)

    # Find variance threshold
    variance_threshold_components = next(
        (i for i, v in enumerate(cumulative_variances) if v >= variance_threshold),
        len(cumulative_variances)
    ) + 1

    print(f"   ✓ Elbow point (curve flattens): {optimal_components} components")
    print(f"   ✓ Variance threshold {variance_threshold*100}%: {variance_threshold_components} components")

    # 8. Create visualization
    print("\n7. Creating visualization...")
    fig, axes = plt.subplots(2, 2, figsize=(15, 12))

    # Plot 1: Explained variance per component
    axes[0, 0].bar(component_counts[:50], explained_variances[:50], alpha=0.7)
    axes[0, 0].axvline(x=optimal_components, color='red', linestyle='--',
                       label=f'Optimal: {optimal_components}')
    axes[0, 0].set_xlabel('Number of Components')
    axes[0, 0].set_ylabel('Explained Variance Ratio')
    axes[0, 0].set_title('Individual Explained Variance (First 50)')
    axes[0, 0].legend()
    axes[0, 0].grid(True, alpha=0.3)

    # Plot 2: Cumulative explained variance
    axes[0, 1].plot(component_counts, cumulative_variances, 'b-', linewidth=2)
    axes[0, 1].axvline(x=optimal_components, color='red', linestyle='--',
                       label=f'Elbow: {optimal_components}')
    axes[0, 1].axhline(y=variance_threshold, color='green', linestyle='--',
                       label=f'{variance_threshold*100}% Threshold')
    axes[0, 1].axvline(x=variance_threshold_components, color='green', linestyle='--',
                       alpha=0.5)
    axes[0, 1].set_xlabel('Number of Components')
    axes[0, 1].set_ylabel('Cumulative Explained Variance')
    axes[0, 1].set_title('Cumulative Explained Variance')
    axes[0, 1].legend()
    axes[0, 1].grid(True, alpha=0.3)

    # Plot 3: Zoomed in on first 50 components
    axes[1, 0].plot(component_counts[:50], cumulative_variances[:50],
                    'b-o', linewidth=2, markersize=4)
    axes[1, 0].axvline(x=optimal_components, color='red', linestyle='--',
                       label=f'Elbow: {optimal_components}')
    axes[1, 0].axhline(y=variance_threshold, color='green', linestyle='--',
                       label=f'{variance_threshold*100}%')
    axes[1, 0].set_xlabel('Number of Components')
    axes[1, 0].set_ylabel('Cumulative Explained Variance')
    axes[1, 0].set_title('Zoom: First 50 Components')
    axes[1, 0].legend()
    axes[1, 0].grid(True, alpha=0.3)

    # Plot 4: Scree plot (first 30 components)
    axes[1, 1].bar(range(1, 31), explained_variances[:30], alpha=0.7,
                   color='steelblue')
    axes[1, 1].axvline(x=optimal_components, color='red', linestyle='--',
                       label=f'Elbow: {optimal_components}')
    axes[1, 1].set_xlabel('Principal Component')
    axes[1, 1].set_ylabel('Explained Variance Ratio')
    axes[1, 1].set_title('Scree Plot (First 30 Components)')
    axes[1, 1].legend()
    axes[1, 1].grid(True, alpha=0.3)

    plt.tight_layout()

    # Save plot
    plot_path = 'pca_optimization.png'
    plt.savefig(plot_path, dpi=150, bbox_inches='tight')
    print(f"   ✓ Saved plot to {plot_path}")

    # 9. Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    print(f"Original features: {features.shape[1]}")
    print(f"Optimal components (elbow method): {optimal_components}")
    print(f"Components for {variance_threshold*100}% variance: {variance_threshold_components}")
    print(f"Variance at {optimal_components} components: {cumulative_variances[optimal_components-1]:.4f}")
    print(f"Variance at {variance_threshold_components} components: {cumulative_variances[variance_threshold_components-1]:.4f}")

    # Recommendation
    recommended = max(optimal_components, variance_threshold_components)
    print(f"\n💡 RECOMMENDED: {recommended} components")
    print(f"   - Balances dimensionality reduction with variance retention")
    print(f"   - Reduces features from {features.shape[1]} to {recommended} "
          f"({((1 - recommended/features.shape[1]) * 100):.1f}% reduction)")

    # 10. Save summary to file
    summary_path = 'pca_optimization_summary.txt'
    with open(summary_path, 'w') as f:
        f.write("PCA OPTIMIZATION SUMMARY\n")
        f.write("="*60 + "\n\n")
        f.write(f"Original features: {features.shape[1]}\n")
        f.write(f"Optimal components (elbow): {optimal_components}\n")
        f.write(f"Components for 95% variance: {variance_threshold_components}\n")
        f.write(f"Variance at {optimal_components} components: {cumulative_variances[optimal_components-1]:.4f}\n")
        f.write(f"Variance at {variance_threshold_components} components: {cumulative_variances[variance_threshold_components-1]:.4f}\n")
        f.write(f"\nRECOMMENDED: {recommended} components\n")
        f.write(f"Reduction: {features.shape[1]} → {recommended} ({((1 - recommended/features.shape[1]) * 100):.1f}%)\n")
        f.write(f"\nComponent variance breakdown:\n")
        for i in range(min(20, len(explained_variances))):
            f.write(f"  PC{i+1:2d}: {explained_variances[i]:.6f} (cumulative: {cumulative_variances[i]:.4f})\n")

    print(f"\n✓ Saved summary to {summary_path}")

    return {
        'optimal_components': optimal_components,
        'variance_threshold_components': variance_threshold_components,
        'recommended': recommended,
        'explained_variances': explained_variances,
        'cumulative_variances': cumulative_variances,
        'plot_path': plot_path,
        'summary_path': summary_path
    }


def find_elbow_point(variances):
    """
    Find the elbow point in a curve using the kneedle algorithm.

    The elbow is where the curve transitions from steep to flat.
    """
    n_points = len(variances)
    if n_points < 3:
        return 1

    # Normalize the curve to 0-1 range
    x = np.arange(n_points)
    y = np.array(variances)

    # Calculate first derivative (slope)
    dy = np.diff(y)

    # Calculate second derivative (curvature)
    d2y = np.diff(dy)

    # Find point of maximum curvature (minimum second derivative)
    # Add 1 because diff reduces length by 1
    elbow_idx = np.argmin(d2y) + 2

    # Ensure it's within bounds
    elbow_idx = max(1, min(elbow_idx, n_points))

    return elbow_idx


if __name__ == '__main__':
    import sys

    data_path = sys.argv[1] if len(sys.argv) > 1 else 'final_features_all_targets.parquet'
    max_comp = int(sys.argv[2]) if len(sys.argv) > 2 else 200

    results = find_optimal_components(
        data_path=data_path,
        max_components=max_comp,
        variance_threshold=0.95
    )

    if results:
        print("\n✓ Analysis complete!")
        print(f"Next steps:")
        print(f"  1. Review the plot: {results['plot_path']}")
        print(f"  2. Check the summary: {results['summary_path']}")
        print(f"  3. Update create_pca_features_all_targets.py to use {results['recommended']} components")
    else:
        print("\n✗ Analysis failed!")
