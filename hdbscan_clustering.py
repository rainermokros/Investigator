#!/usr/bin/env python3
"""
HDBSCAN Clustering Analysis with Target Variable Distribution

This script:
1. Loads UMAP-reduced features (production file without targets)
2. Applies HDBSCAN clustering
3. Analyzes how binary target 'target_event' distributes across clusters
4. Tests different parameters to find optimal clustering
5. Creates comprehensive visualizations
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.metrics import silhouette_score, davies_bouldin_score, calinski_harabasz_score
import hdbscan
import warnings
warnings.filterwarnings('ignore')


def analyze_hdbscan_clustering(
    features_path='umap_features_production.parquet',
    analysis_path='umap_features_analysis.parquet',
    min_cluster_size_range=[30, 50, 100, 150, 200],
    min_samples_range=[5, 10, 20, 30],
    metric='euclidean'
):
    """
    Perform HDBSCAN clustering and analyze target distribution.

    Args:
        features_path: Path to UMAP features (NO targets)
        analysis_path: Path to UMAP features WITH targets for analysis
        min_cluster_size_range: Range of min_cluster_size to test
        min_samples_range: Range of min_samples to test
        metric: Distance metric

    Returns:
        dict with clustering results and analysis
    """

    print("="*70)
    print("HDBSCAN CLUSTERING ANALYSIS")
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
    y = df_analysis['target_event'].values if 'target_event' in df_analysis.columns else None

    print(f"   ✓ Features shape: {X.shape}")
    print(f"   ✓ Target distribution: {np.bincount(y.astype(int))} ({np.mean(y)*100:.1f}% positive)")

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

    # 4. Analyze target distribution by cluster
    print(f"\n4. Analyzing target_event distribution by cluster...")

    df_clustered = df_features.copy()
    df_clustered['cluster'] = labels
    df_clustered['probability'] = probabilities
    df_clustered['target_event'] = y

    # Calculate cluster statistics
    cluster_stats = []
    for cluster_id in sorted(set(labels)):
        cluster_data = df_clustered[df_clustered['cluster'] == cluster_id]

        if cluster_id == -1:
            cluster_name = "Noise"
        else:
            cluster_name = f"Cluster_{cluster_id}"

        n_points = len(cluster_data)
        n_positive = int(cluster_data['target_event'].sum())
        n_negative = n_points - n_positive
        pos_rate = n_positive / n_points if n_points > 0 else 0

        cluster_stats.append({
            'cluster': cluster_name,
            'cluster_id': cluster_id,
            'n_points': n_points,
            'n_positive': n_positive,
            'n_negative': n_negative,
            'positive_rate': pos_rate,
            'avg_probability': cluster_data['probability'].mean()
        })

        print(f"   {cluster_name:12} | {n_points:5} points | "
              f"{n_positive:4} pos ({pos_rate*100:5.1f}%) | "
              f"{n_negative:4} neg ({(1-pos_rate)*100:5.1f}%)")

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

    # Plot 2: 2D UMAP colored by target_event
    if len(umap_columns) >= 2:
        ax2 = plt.subplot(3, 3, 2)
        scatter = ax2.scatter(
            X[:, 0], X[:, 1],
            c=y,
            cmap='RdYlBu',
            alpha=0.6,
            s=20
        )
        ax2.set_xlabel('UMAP_1')
        ax2.set_ylabel('UMAP_2')
        ax2.set_title('UMAP Colored by Target Event')
        plt.colorbar(scatter, ax=ax2, label='Target Event')

    # Plot 3: Cluster size distribution
    ax3 = plt.subplot(3, 3, 3)
    cluster_sizes = df_stats[df_stats['cluster_id'] != -1]['n_points'].values
    ax3.bar(range(len(cluster_sizes)), cluster_sizes, color='steelblue', alpha=0.7)
    ax3.set_xlabel('Cluster Index')
    ax3.set_ylabel('Number of Points')
    ax3.set_title('Cluster Size Distribution')
    ax3.grid(True, alpha=0.3)

    # Plot 4: Positive rate by cluster (excluding noise)
    ax4 = plt.subplot(3, 3, 4)
    df_no_noise = df_stats[df_stats['cluster_id'] != -1].sort_values('positive_rate')
    ax4.barh(range(len(df_no_noise)), df_no_noise['positive_rate'], color='coral', alpha=0.7)
    ax4.set_yticks(range(len(df_no_noise)))
    ax4.set_yticklabels(df_no_noise['cluster'])
    ax4.set_xlabel('Positive Rate')
    ax4.set_title('Target Event Positive Rate by Cluster')
    ax4.axvline(np.mean(y), color='red', linestyle='--', label=f'Global Mean ({np.mean(y)*100:.1f}%)')
    ax4.legend()
    ax4.grid(True, alpha=0.3)

    # Plot 5: Cluster points (stacked bar: positive vs negative)
    ax5 = plt.subplot(3, 3, 5)
    df_no_noise = df_stats[df_stats['cluster_id'] != -1]
    x_pos = range(len(df_no_noise))
    ax5.bar(x_pos, df_no_noise['n_negative'], label='Negative', color='lightblue', alpha=0.7)
    ax5.bar(x_pos, df_no_noise['n_positive'], bottom=df_no_noise['n_negative'],
           label='Positive', color='coral', alpha=0.7)
    ax5.set_xticks(x_pos)
    ax5.set_xticklabels(df_no_noise['cluster'], rotation=45, ha='right')
    ax5.set_ylabel('Number of Points')
    ax5.set_title('Cluster Composition (Pos/Neg)')
    ax5.legend()
    ax5.grid(True, alpha=0.3, axis='y')

    # Plot 6: Probability distribution
    ax6 = plt.subplot(3, 3, 6)
    ax6.hist(probabilities, bins=50, color='purple', alpha=0.7, edgecolor='black')
    ax6.set_xlabel('Cluster Membership Probability')
    ax6.set_ylabel('Frequency')
    ax6.set_title('Cluster Probability Distribution')
    ax6.axvline(0.5, color='red', linestyle='--', label='0.5 Threshold')
    ax6.legend()
    ax6.grid(True, alpha=0.3)

    # Plot 7: Parameter comparison heatmap
    ax7 = plt.subplot(3, 3, 7)
    if len(results) > 1:
        pivot_data = []
        for r in results:
            pivot_data.append({
                'min_cluster_size': r['min_cluster_size'],
                'min_samples': r['min_samples'],
                'silhouette': r['silhouette']
            })
        df_pivot = pd.DataFrame(pivot_data)
        pivot_table = df_pivot.pivot(index='min_cluster_size', columns='min_samples', values='silhouette')

        sns.heatmap(pivot_table, annot=True, fmt='.3f', cmap='RdYlGn', ax=ax7,
                   cbar_kws={'label': 'Silhouette Score'})
        ax7.set_title('Silhouette Score by Parameters')

    # Plot 8: Cluster statistics table
    ax8 = plt.subplot(3, 3, 8)
    ax8.axis('off')
    table_data = []
    for _, row in df_stats.iterrows():
        if row['cluster_id'] != -1:
            table_data.append([
                row['cluster'],
                f"{row['n_points']}",
                f"{row['positive_rate']*100:.1f}%",
                f"{row['avg_probability']:.3f}"
            ])

    table = ax8.table(cellText=table_data,
                      colLabels=['Cluster', 'Size', 'Pos %', 'Prob'],
                      cellLoc='center',
                      loc='center')
    table.auto_set_font_size(False)
    table.set_fontsize(9)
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

    plot_path = 'hdbscan_clustering_analysis.png'
    plt.savefig(plot_path, dpi=150, bbox_inches='tight')
    print(f"   ✓ Saved visualization to {plot_path}")

    # 6. Create detailed cluster analysis
    print(f"\n6. Creating detailed cluster analysis...")

    # Calculate separation metrics
    global_positive_rate = np.mean(y)

    pure_clusters = df_stats[
        (df_stats['cluster_id'] != -1) &
        ((df_stats['positive_rate'] > 0.7) | (df_stats['positive_rate'] < 0.3))
    ]

    mixed_clusters = df_stats[
        (df_stats['cluster_id'] != -1) &
        (df_stats['positive_rate'] >= 0.3) &
        (df_stats['positive_rate'] <= 0.7)
    ]

    print(f"\n   Cluster Purity Analysis:")
    print(f"   Global positive rate: {global_positive_rate*100:.1f}%")
    print(f"   Pure clusters (>70% or <30%): {len(pure_clusters)}")
    print(f"   Mixed clusters (30-70%): {len(mixed_clusters)}")

    if len(pure_clusters) > 0:
        print(f"\n   Pure Clusters:")
        for _, row in pure_clusters.iterrows():
            direction = "POSITIVE" if row['positive_rate'] > 0.5 else "NEGATIVE"
            print(f"     {row['cluster']:12} | {row['positive_rate']*100:5.1f}% | {direction}")

    # 7. Save clustered data
    print(f"\n7. Saving clustered data...")

    output_path = 'hdbscan_clustered_features.parquet'
    df_clustered.to_parquet(output_path)
    print(f"   ✓ Saved to {output_path}")

    # 8. Save summary to file
    summary_path = 'hdbscan_clustering_summary.txt'
    with open(summary_path, 'w') as f:
        f.write("HDBSCAN CLUSTERING ANALYSIS SUMMARY\n")
        f.write("="*70 + "\n\n")
        f.write(f"Data shape: {X.shape}\n")
        f.write(f"Target distribution: {np.bincount(y.astype(int))} ({np.mean(y)*100:.1f}% positive)\n\n")
        f.write(f"Best Parameters:\n")
        f.write(f"  min_cluster_size: {best_params['min_cluster_size']}\n")
        f.write(f"  min_samples: {best_params['min_samples']}\n")
        f.write(f"  n_clusters: {best_params['n_clusters']}\n\n")
        f.write(f"Cluster Statistics:\n")
        for _, row in df_stats.iterrows():
            f.write(f"\n{row['cluster']}:\n")
            f.write(f"  Points: {row['n_points']}\n")
            f.write(f"  Positive: {row['n_positive']} ({row['positive_rate']*100:.1f}%)\n")
            f.write(f"  Negative: {row['n_negative']} ({(1-row['positive_rate'])*100:.1f}%)\n")
            f.write(f"  Avg probability: {row['avg_probability']:.3f}\n")
        f.write(f"\nOutput file: {output_path}\n")
        f.write(f"Visualization: {plot_path}\n")

    print(f"   ✓ Saved summary to {summary_path}")

    # 9. Final summary
    print(f"\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print(f"\n✓ Found {best_params['n_clusters']} clusters + noise")
    print(f"✓ Noise points: {list(labels).count(-1)} ({list(labels).count(-1)/len(labels)*100:.1f}%)")
    print(f"✓ Pure clusters: {len(pure_clusters)}")
    print(f"✓ Mixed clusters: {len(mixed_clusters)}")
    print(f"\nFiles created:")
    print(f"  1. {output_path} - Clustered features with labels")
    print(f"  2. {plot_path} - Visualization")
    print(f"  3. {summary_path} - Detailed summary")

    return {
        'clusterer': clusterer,
        'labels': labels,
        'probabilities': probabilities,
        'df_clustered': df_clustered,
        'df_stats': df_stats,
        'best_params': best_params,
        'output_path': output_path,
        'plot_path': plot_path,
        'summary_path': summary_path
    }


if __name__ == '__main__':
    import sys

    features_path = sys.argv[1] if len(sys.argv) > 1 else 'umap_features_production.parquet'
    analysis_path = sys.argv[2] if len(sys.argv) > 2 else 'umap_features_analysis.parquet'

    results = analyze_hdbscan_clustering(
        features_path=features_path,
        analysis_path=analysis_path
    )

    if results:
        print("\n" + "="*70)
        print("✓ HDBSCAN CLUSTERING COMPLETE!")
        print("="*70)
        print(f"\n📊 Key Insights:")
        print(f"  - {results['best_params']['n_clusters']} distinct clusters found")
        print(f"  - Use {results['output_path']} for further analysis")
        print(f"  - Check {results['plot_path']} for visualizations")
    else:
        print("\n✗ Clustering failed!")
