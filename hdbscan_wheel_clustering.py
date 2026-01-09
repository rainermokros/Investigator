#!/usr/bin/env python3
"""
HDBSCAN Clustering Analysis for Wheel Strategy

This script:
1. Loads UMAP-reduced features (production file without targets)
2. Applies HDBSCAN clustering
3. Analyzes how 3-class wheel_target distributes across clusters
4. Tests different parameters to find optimal clustering
5. Creates comprehensive visualizations
6. Generates cluster → wheel outcome mapping
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.metrics import silhouette_score, davies_bouldin_score, calinski_harabasz_score
import hdbscan
import warnings
warnings.filterwarnings('ignore')


def analyze_hdbscan_wheel_clustering(
    features_path='umap_wheel_production.parquet',
    analysis_path='umap_wheel_analysis.parquet',
    min_cluster_size_range=[30, 50, 100, 150, 200],
    min_samples_range=[5, 10, 20, 30],
    metric='euclidean'
):
    """
    Perform HDBSCAN clustering and analyze wheel target distribution.

    Args:
        features_path: Path to UMAP features (NO targets)
        analysis_path: Path to UMAP features WITH wheel_target for analysis
        min_cluster_size_range: Range of min_cluster_size to test
        min_samples_range: Range of min_samples to test
        metric: Distance metric

    Returns:
        dict with clustering results and analysis
    """

    print("="*70)
    print("HDBSCAN CLUSTERING ANALYSIS - WHEEL STRATEGY")
    print("="*70)

    # 1. Load data
    print(f"\n1. Loading data...")
    try:
        df_features = pd.read_parquet(features_path)
        df_analysis = pd.read_parquet(analysis_path)

        print(f"   ✓ Production features: {df_features.shape}")
        print(f"   ✓ Analysis features: {df_analysis.shape}")
    except Exception as e:
        print(f"   ✗ Error: {e}")
        return None

    # Extract UMAP columns
    umap_columns = [col for col in df_features.columns if col.startswith('UMAP_')]
    X = df_features[umap_columns].values
    y = df_analysis['wheel_target'].values if 'wheel_target' in df_analysis.columns else None

    print(f"   ✓ Features shape: {X.shape}")
    if y is not None:
        class_counts = np.bincount((y + 1).astype(int))  # Shift -1,0,1 to 0,1,2 for bincount
        print(f"   ✓ Target distribution:")
        print(f"     Class -1 (UP):       {class_counts[0]:4} ({class_counts[0]/len(y)*100:.1f}%)")
        print(f"     Class 0 (SIDEWAYS):  {class_counts[1]:4} ({class_counts[1]/len(y)*100:.1f}%)")
        print(f"     Class 1 (DOWN):      {class_counts[2]:4} ({class_counts[2]/len(y)*100:.1f}%)")

    # 2. Test different parameters
    print(f"\n2. Testing HDBSCAN with different parameters...")

    results = []
    best_score = -1
    best_params = None
    best_labels = None

    for min_size in min_cluster_size_range:
        for min_samp in min_samples_range:
            print(f"\n   Testing min_cluster_size={min_size}, min_samples={min_samp}...", end=' ', flush=True)

            try:
                clusterer = hdbscan.HDBSCAN(
                    min_cluster_size=min_size,
                    min_samples=min_samp,
                    metric=metric,
                    prediction_data=True,
                    gen_min_span_tree=True
                )

                labels = clusterer.fit_predict(X)

                # Calculate metrics (only if we have more than 1 cluster and not all noise)
                n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
                n_noise = list(labels).count(-1)

                if n_clusters > 1 and n_noise < len(X) - n_clusters:
                    sil_score = silhouette_score(X, labels)
                    db_score = davies_bouldin_score(X, labels)
                    ch_score = calinski_harabasz_score(X, labels)

                    result = {
                        'min_cluster_size': min_size,
                        'min_samples': min_samp,
                        'n_clusters': n_clusters,
                        'n_noise': n_noise,
                        'silhouette': sil_score,
                        'davies_bouldin': db_score,
                        'calinski_harabasz': ch_score,
                        'labels': labels
                    }

                    results.append(result)

                    # Combined score (higher is better)
                    combined_score = sil_score - db_score/10 + ch_score/1000

                    if combined_score > best_score:
                        best_score = combined_score
                        best_params = {
                            'min_cluster_size': min_size,
                            'min_samples': min_samp,
                            'n_clusters': n_clusters
                        }
                        best_labels = labels

                    print(f"✓ {n_clusters} clusters, {n_noise} noise")
                    print(f"     Silhouette: {sil_score:.3f}, DB: {db_score:.3f}, CH: {ch_score:.1f}")

                else:
                    print(f"✗ {n_clusters} clusters, {n_noise} noise (skipped)")

            except Exception as e:
                print(f"✗ Error: {e}")

    if not results:
        print("\n   ✗ No valid clusterings found!")
        return None

    print(f"\n   ✓ Tested {len(results)} parameter combinations")
    print(f"   ✓ Best parameters: {best_params}")

    # 3. Apply best clustering
    print(f"\n3. Applying best clustering...")
    print(f"   Parameters: min_cluster_size={best_params['min_cluster_size']}, min_samples={best_params['min_samples']}")

    clusterer = hdbscan.HDBSCAN(
        min_cluster_size=best_params['min_cluster_size'],
        min_samples=best_params['min_samples'],
        metric=metric,
        prediction_data=True,
        gen_min_span_tree=True
    )

    labels = clusterer.fit_predict(X)
    probabilities = clusterer.probabilities_

    print(f"   ✓ Clustered into {len(set(labels)) - (1 if -1 in labels else 0)} clusters")
    print(f"   ✓ Noise points: {list(labels).count(-1)} ({list(labels).count(-1)/len(labels)*100:.1f}%)")

    # 4. Analyze wheel_target distribution by cluster
    print(f"\n4. Analyzing wheel_target distribution by cluster...")

    df_clustered = df_features.copy()
    df_clustered['cluster'] = labels
    df_clustered['probability'] = probabilities
    df_clustered['wheel_target'] = y

    # Calculate cluster statistics
    cluster_stats = []
    for cluster_id in sorted(set(labels)):
        cluster_data = df_clustered[df_clustered['cluster'] == cluster_id]

        if cluster_id == -1:
            cluster_name = "Noise"
        else:
            cluster_name = f"Cluster_{cluster_id}"

        n_points = len(cluster_data)

        # Count each class (-1, 0, 1)
        n_up = int((cluster_data['wheel_target'] == -1).sum())
        n_sideways = int((cluster_data['wheel_target'] == 0).sum())
        n_down = int((cluster_data['wheel_target'] == 1).sum())

        p_up = n_up / n_points if n_points > 0 else 0
        p_sideways = n_sideways / n_points if n_points > 0 else 0
        p_down = n_down / n_points if n_points > 0 else 0

        # Determine dominant class
        class_probs = {-1: p_up, 0: p_sideways, 1: p_down}
        dominant_class = max(class_probs, key=class_probs.get)

        if dominant_class == -1:
            dominant_name = "UP (PUT)"
        elif dominant_class == 0:
            dominant_name = "SIDEWAYS (IC)"
        else:
            dominant_name = "DOWN (CALL)"

        cluster_stats.append({
            'cluster': cluster_name,
            'cluster_id': cluster_id,
            'n_points': n_points,
            'n_up': n_up,
            'n_sideways': n_sideways,
            'n_down': n_down,
            'p_up': p_up,
            'p_sideways': p_sideways,
            'p_down': p_down,
            'dominant_class': dominant_class,
            'dominant_name': dominant_name,
            'dominant_prob': class_probs[dominant_class],
            'avg_probability': cluster_data['probability'].mean()
        })

        print(f"   {cluster_name:12} | {n_points:5} pts | "
              f"UP:{p_up*100:5.1f}% SIDEWAYS:{p_sideways*100:5.1f}% DOWN:{p_down*100:5.1f}% | "
              f"→ {dominant_name}")

    df_stats = pd.DataFrame(cluster_stats)

    # 5. Create visualizations
    print(f"\n5. Creating visualizations...")

    fig = plt.figure(figsize=(20, 16))

    # Plot 1: 2D UMAP colored by cluster
    if len(umap_columns) >= 2:
        ax1 = plt.subplot(3, 3, 1)
        scatter = ax1.scatter(
            X[:, 0], X[:, 1],
            c=labels,
            cmap='Spectral',
            alpha=0.6,
            s=20
        )
        ax1.set_xlabel('UMAP_1')
        ax1.set_ylabel('UMAP_2')
        ax1.set_title(f'UMAP Clusters (k={len(set(labels))-1})')
        plt.colorbar(scatter, ax=ax1, label='Cluster')

    # Plot 2: 2D UMAP colored by wheel_target
    if len(umap_columns) >= 2:
        ax2 = plt.subplot(3, 3, 2)
        scatter = ax2.scatter(
            X[:, 0], X[:, 1],
            c=y,
            cmap='RdYlBu_r',
            alpha=0.6,
            s=20
        )
        ax2.set_xlabel('UMAP_1')
        ax2.set_ylabel('UMAP_2')
        ax2.set_title('UMAP Colored by Wheel Target')
        cbar = plt.colorbar(scatter, ax=ax2, label='Wheel Class')
        cbar.set_ticks([-1, 0, 1])
        cbar.set_ticklabels(['UP', 'SIDEWAYS', 'DOWN'])

    # Plot 3: Cluster size distribution
    ax3 = plt.subplot(3, 3, 3)
    cluster_sizes = df_stats[df_stats['cluster_id'] != -1]['n_points'].values
    ax3.bar(range(len(cluster_sizes)), cluster_sizes, color='steelblue', alpha=0.7)
    ax3.set_xlabel('Cluster Index')
    ax3.set_ylabel('Number of Points')
    ax3.set_title('Cluster Size Distribution')
    ax3.grid(True, alpha=0.3)

    # Plot 4: Stacked bar of class distribution by cluster
    ax4 = plt.subplot(3, 3, 4)
    df_no_noise = df_stats[df_stats['cluster_id'] != -1]
    x_pos = range(len(df_no_noise))
    ax4.bar(x_pos, df_no_noise['n_down'], label='DOWN (CALL)', color='red', alpha=0.7)
    ax4.bar(x_pos, df_no_noise['n_sideways'], bottom=df_no_noise['n_down'],
           label='SIDEWAYS (IC)', color='gray', alpha=0.7)
    ax4.bar(x_pos, df_no_noise['n_up'], bottom=df_no_noise['n_down'] + df_no_noise['n_sideways'],
           label='UP (PUT)', color='green', alpha=0.7)
    ax4.set_xticks(x_pos)
    ax4.set_xticklabels(df_no_noise['cluster'], rotation=45, ha='right')
    ax4.set_ylabel('Number of Points')
    ax4.set_title('Wheel Class Distribution by Cluster')
    ax4.legend()
    ax4.grid(True, alpha=0.3, axis='y')

    # Plot 5: Dominant class probability by cluster
    ax5 = plt.subplot(3, 3, 5)
    df_sorted = df_no_noise.sort_values('dominant_prob', ascending=False)
    colors = ['green' if c == -1 else 'gray' if c == 0 else 'red' for c in df_sorted['dominant_class']]
    ax5.barh(range(len(df_sorted)), df_sorted['dominant_prob'], color=colors, alpha=0.7)
    ax5.set_yticks(range(len(df_sorted)))
    ax5.set_yticklabels(df_sorted['cluster'])
    ax5.set_xlabel('Dominant Class Probability')
    ax5.set_title('Cluster Purity (Dominant Class %)')
    ax5.axvline(0.5, color='black', linestyle='--', label='50% Threshold')
    ax5.legend()
    ax5.grid(True, alpha=0.3)

    # Plot 6: Probability distribution
    ax6 = plt.subplot(3, 3, 6)
    ax6.hist(probabilities, bins=50, color='purple', alpha=0.7, edgecolor='black')
    ax6.set_xlabel('Cluster Membership Probability')
    ax6.set_ylabel('Frequency')
    ax6.set_title('Cluster Probability Distribution')
    ax6.axvline(0.5, color='red', linestyle='--', label='0.5 Threshold')
    ax6.legend()
    ax6.grid(True, alpha=0.3)

    # Plot 7: 3-way confusion matrix (cluster × wheel_class)
    ax7 = plt.subplot(3, 3, 7)
    df_no_noise = df_stats[df_stats['cluster_id'] != -1]

    # Create matrix
    confusion_matrix = np.zeros((len(df_no_noise), 3))
    for i, row in df_no_noise.iterrows():
        idx = list(df_no_noise.index).index(i)
        confusion_matrix[idx, 0] = row['n_up']
        confusion_matrix[idx, 1] = row['n_sideways']
        confusion_matrix[idx, 2] = row['n_down']

    # Normalize by row
    confusion_matrix_norm = confusion_matrix / confusion_matrix.sum(axis=1, keepdims=True)

    im = ax7.imshow(confusion_matrix_norm, cmap='RdYlGn', vmin=0, vmax=1)
    ax7.set_xticks([0, 1, 2])
    ax7.set_xticklabels(['UP (PUT)', 'SIDEWAYS (IC)', 'DOWN (CALL)'])
    ax7.set_yticks(range(len(df_no_noise)))
    ax7.set_yticklabels(df_no_noise['cluster'])
    ax7.set_title('Cluster → Wheel Class Probability')
    plt.colorbar(im, ax=ax7, label='Probability')

    # Plot 8: Cluster statistics table
    ax8 = plt.subplot(3, 3, 8)
    ax8.axis('off')
    table_data = []
    for _, row in df_stats.iterrows():
        if row['cluster_id'] != -1:
            table_data.append([
                row['cluster'],
                f"{row['n_points']}",
                f"{row['dominant_name']}",
                f"{row['dominant_prob']*100:.0f}%",
                f"{row['p_up']*100:.0f}%",
                f"{row['p_sideways']*100:.0f}%",
                f"{row['p_down']*100:.0f}%"
            ])

    table = ax8.table(cellText=table_data,
                      colLabels=['Cluster', 'Size', 'Dominant', 'Dom%', 'UP%', 'SW%', 'DN%'],
                      cellLoc='center',
                      loc='center')
    table.auto_set_font_size(False)
    table.set_fontsize(8)
    table.scale(1, 2)
    ax8.set_title('Cluster Statistics', pad=20)

    # Plot 9: 3D UMAP if available
    if len(umap_columns) >= 3:
        ax9 = plt.subplot(3, 3, 9, projection='3d')
        scatter = ax9.scatter(
            X[:, 0], X[:, 1], X[:, 2],
            c=labels,
            cmap='Spectral',
            alpha=0.6,
            s=20
        )
        ax9.set_xlabel('UMAP_1')
        ax9.set_ylabel('UMAP_2')
        ax9.set_zlabel('UMAP_3')
        ax9.set_title('3D UMAP Clusters')

    plt.tight_layout()

    plot_path = 'hdbscan_wheel_clustering_analysis.png'
    plt.savefig(plot_path, dpi=150, bbox_inches='tight')
    print(f"   ✓ Saved visualization to {plot_path}")

    # 6. Create detailed cluster analysis
    print(f"\n6. Creating detailed cluster analysis...")

    global_dist = {
        -1: np.mean(y == -1),
        0: np.mean(y == 0),
        1: np.mean(y == 1)
    }

    # Find pure clusters (dominant_prob > 0.6)
    pure_clusters = df_stats[
        (df_stats['cluster_id'] != -1) &
        (df_stats['dominant_prob'] > 0.6)
    ]

    # Find mixed clusters
    mixed_clusters = df_stats[
        (df_stats['cluster_id'] != -1) &
        (df_stats['dominant_prob'] <= 0.6)
    ]

    print(f"\n   Cluster Purity Analysis:")
    print(f"   Global distribution: UP={global_dist[-1]*100:.1f}%, SIDEWAYS={global_dist[0]*100:.1f}%, DOWN={global_dist[1]*100:.1f}%")
    print(f"   Pure clusters (>60% dominant): {len(pure_clusters)}")
    print(f"   Mixed clusters (≤60% dominant): {len(mixed_clusters)}")

    if len(pure_clusters) > 0:
        print(f"\n   Pure Clusters (Actionable):")
        for _, row in pure_clusters.iterrows():
            print(f"     {row['cluster']:12} | {row['dominant_prob']*100:5.1f}% | {row['dominant_name']:15} | "
                  f"UP:{row['p_up']*100:4.0f}% SW:{row['p_sideways']*100:4.0f}% DN:{row['p_down']*100:4.0f}%")

    # 7. Save clustered data
    print(f"\n7. Saving clustered data...")

    output_path = 'hdbscan_wheel_clustered.parquet'
    df_clustered.to_parquet(output_path)
    print(f"   ✓ Saved to {output_path}")

    # 8. Save cluster → wheel mapping
    print(f"\n8. Saving cluster → wheel mapping...")

    mapping_path = 'cluster_wheel_mapping.txt'
    with open(mapping_path, 'w') as f:
        f.write("CLUSTER → WHEEL OUTCOME MAPPING\n")
        f.write("="*70 + "\n\n")
        f.write(f"Best Parameters:\n")
        f.write(f"  min_cluster_size: {best_params['min_cluster_size']}\n")
        f.write(f"  min_samples: {best_params['min_samples']}\n")
        f.write(f"  n_clusters: {best_params['n_clusters']}\n\n")

        f.write(f"Global Distribution:\n")
        f.write(f"  UP (PUT):       {global_dist[-1]*100:.1f}%\n")
        f.write(f"  SIDEWAYS (IC):  {global_dist[0]*100:.1f}%\n")
        f.write(f"  DOWN (CALL):    {global_dist[1]*100:.1f}%\n\n")

        f.write(f"Pure Clusters (>60% dominant):\n")
        f.write(f"{'Cluster':<15} {'Action':<20} {'Prob':<6} {'UP%':<6} {'SW%':<6} {'DN%':<6}\n")
        f.write("-"*70 + "\n")
        for _, row in pure_clusters.iterrows():
            f.write(f"{row['cluster']:<15} {row['dominant_name']:<20} {row['dominant_prob']*100:>5.1f}% "
                   f"{row['p_up']*100:>5.1f}% {row['p_sideways']*100:>5.1f}% {row['p_down']*100:>5.1f}%\n")

        f.write(f"\nMixed Clusters (≤60% dominant):\n")
        for _, row in mixed_clusters.iterrows():
            f.write(f"{row['cluster']:<15} {row['dominant_name']:<20} {row['dominant_prob']*100:>5.1f}% "
                   f"{row['p_up']*100:>5.1f}% {row['p_sideways']*100:>5.1f}% {row['p_down']*100:>5.1f}%\n")

        f.write(f"\nNoise:\n")
        noise_row = df_stats[df_stats['cluster_id'] == -1].iloc[0]
        f.write(f"  Points: {noise_row['n_points']}\n")
        f.write(f"  UP: {noise_row['p_up']*100:.1f}%, SIDEWAYS: {noise_row['p_sideways']*100:.1f}%, DOWN: {noise_row['p_down']*100:.1f}%\n")

    print(f"   ✓ Saved mapping to {mapping_path}")

    # 9. Final summary
    print(f"\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print(f"\n✓ Found {best_params['n_clusters']} clusters + noise")
    print(f"✓ Noise points: {list(labels).count(-1)} ({list(labels).count(-1)/len(labels)*100:.1f}%)")
    print(f"✓ Pure clusters (>60%): {len(pure_clusters)}")
    print(f"✓ Mixed clusters (≤60%): {len(mixed_clusters)}")
    print(f"\nFiles created:")
    print(f"  1. {output_path} - Clustered features with labels")
    print(f"  2. {plot_path} - Visualization")
    print(f"  3. {mapping_path} - Cluster → wheel mapping")

    return {
        'clusterer': clusterer,
        'labels': labels,
        'probabilities': probabilities,
        'df_clustered': df_clustered,
        'df_stats': df_stats,
        'best_params': best_params,
        'pure_clusters': pure_clusters,
        'mixed_clusters': mixed_clusters,
        'output_path': output_path,
        'plot_path': plot_path,
        'mapping_path': mapping_path
    }


if __name__ == '__main__':
    import sys

    features_path = sys.argv[1] if len(sys.argv) > 1 else 'umap_wheel_production.parquet'
    analysis_path = sys.argv[2] if len(sys.argv) > 2 else 'umap_wheel_analysis.parquet'

    results = analyze_hdbscan_wheel_clustering(
        features_path=features_path,
        analysis_path=analysis_path
    )

    if results:
        print("\n" + "="*70)
        print("✓ HDBSCAN WHEEL CLUSTERING COMPLETE!")
        print("="*70)
        print(f"\n📊 Key Insights:")
        print(f"  - {results['best_params']['n_clusters']} distinct clusters found")
        print(f"  - {len(results['pure_clusters'])} pure clusters (>60% dominant class)")
        print(f"  - Use {results['mapping_path']} for strategy rules")
        print(f"  - Check {results['plot_path']} for visualizations")
    else:
        print("\n✗ Clustering failed!")
