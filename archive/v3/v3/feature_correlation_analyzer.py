#!/usr/bin/env python3
"""
V3 Feature Correlation Analyzer

Analyzes feature correlations to identify redundancy.
Suggests features to remove to reduce multicollinearity.

Features:
- Correlation matrix calculation
- High correlation detection
- Feature importance vs correlation analysis
- Redundancy removal suggestions
- Feature clustering analysis

Usage:
    from v3.feature_correlation_analyzer import FeatureCorrelationAnalyzer

    analyzer = FeatureCorrelationAnalyzer()
    high_corr_features = analyzer.find_high_correlations(features_df, threshold=0.90)
    suggestions = analyzer.suggest_feature_removals(features_df, feature_importance)
"""

import logging
import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from scipy.cluster.hierarchy import linkage, dendrogram, fcluster
from scipy.spatial.distance import squareform
import json

logger = logging.getLogger(__name__)


class FeatureCorrelationAnalyzer:
    """
    Analyzes feature correlations and suggests removals.
    """

    def __init__(
        self,
        correlation_threshold: float = 0.90,
        feature_count_threshold: int = 100,
        importance_weight: float = 0.6,  # Weight for feature importance
        correlation_weight: float = 0.4    # Weight for correlation score
    ):
        """
        Initialize feature correlation analyzer.

        Args:
            correlation_threshold: Correlation threshold for high correlation
            feature_count_threshold: Target feature count
            importance_weight: Weight for feature importance in scoring
            correlation_weight: Weight for correlation in scoring
        """
        self.correlation_threshold = correlation_threshold
        self.feature_count_threshold = feature_count_threshold
        self.importance_weight = importance_weight
        self.correlation_weight = correlation_weight

    def calculate_correlation_matrix(
        self,
        features_df: pd.DataFrame,
        method: str = 'pearson'
    ) -> pd.DataFrame:
        """
        Calculate correlation matrix for features.

        Args:
            features_df: Features dataframe (samples x features)
            method: Correlation method ('pearson', 'spearman', 'kendall')

        Returns:
            Correlation matrix
        """
        logger.info(f"Calculating {method} correlation matrix...")

        try:
            # Calculate correlation
            corr_matrix = features_df.corr(method=method)

            # Handle NaN values
            corr_matrix = corr_matrix.fillna(0)

            logger.info(f"Correlation matrix: {corr_matrix.shape}")
            return corr_matrix

        except Exception as e:
            logger.error(f"Error calculating correlation matrix: {e}")
            return pd.DataFrame()

    def find_high_correlations(
        self,
        features_df: pd.DataFrame,
        threshold: float = None
    ) -> List[Tuple[str, str, float]]:
        """
        Find feature pairs with high correlation.

        Args:
            features_df: Features dataframe
            threshold: Correlation threshold (default: use self.correlation_threshold)

        Returns:
            List of (feature1, feature2, correlation) tuples
        """
        threshold = threshold or self.correlation_threshold

        corr_matrix = self.calculate_correlation_matrix(features_df)

        if corr_matrix.empty:
            return []

        # Find high correlations (excluding diagonal)
        high_corr_pairs = []

        for i in range(len(corr_matrix.columns)):
            for j in range(i + 1, len(corr_matrix.columns)):
                feat1 = corr_matrix.columns[i]
                feat2 = corr_matrix.columns[j]
                corr = corr_matrix.iloc[i, j]

                if abs(corr) >= threshold:
                    high_corr_pairs.append((feat1, feat2, abs(corr)))

        # Sort by correlation (descending)
        high_corr_pairs.sort(key=lambda x: x[2], reverse=True)

        logger.info(f"Found {len(high_corr_pairs)} feature pairs with correlation ≥ {threshold:.2f}")

        return high_corr_pairs

    def cluster_features(
        self,
        features_df: pd.DataFrame,
        n_clusters: int = 20
    ) -> Dict:
        """
        Cluster features based on correlation.

        Args:
            features_df: Features dataframe
            n_clusters: Number of clusters to create

        Returns:
            Dict mapping cluster_id to list of features
        """
        corr_matrix = self.calculate_correlation_matrix(features_df)

        if corr_matrix.empty:
            return {}

        # Convert correlation to distance
        distance_matrix = 1 - abs(corr_matrix)

        # Hierarchical clustering
        linkage_matrix = linkage(squareform(distance_matrix), method='average')

        # Cut tree to get clusters
        clusters = fcluster(linkage_matrix, n_clusters, criterion='maxclust')

        # Group features by cluster
        feature_clusters = {}
        for feat, cluster_id in zip(features_df.columns, clusters):
            if cluster_id not in feature_clusters:
                feature_clusters[cluster_id] = []
            feature_clusters[cluster_id].append(feat)

        logger.info(f"Clustered {len(features_df.columns)} features into {len(feature_clusters)} clusters")

        return feature_clusters

    def suggest_feature_removals(
        self,
        features_df: pd.DataFrame,
        feature_importance: Dict[str, float],
        target_count: int = None
    ) -> List[Dict]:
        """
        Suggest features to remove based on correlation and importance.

        Args:
            features_df: Features dataframe
            feature_importance: Dict mapping feature name to importance score
            target_count: Target feature count (default: use threshold)

        Returns:
            List of removal suggestions with reasons
        """
        target_count = target_count or self.feature_count_threshold

        current_count = len(features_df.columns)

        if current_count <= target_count:
            logger.info(f"Already at or below target count: {current_count}")
            return []

        suggestions = []

        # Find high correlations
        high_corr_pairs = self.find_high_correlations(features_df)

        # Create removal score for each feature
        removal_scores = {}

        for feat1, feat2, corr in high_corr_pairs:
            # Skip if both already scored
            if feat1 in removal_scores and feat2 in removal_scores:
                continue

            # Get importance
            imp1 = feature_importance.get(feat1, 0.5)
            imp2 = feature_importance.get(feat2, 0.5)

            # Suggest removing lower importance feature
            if imp1 < imp2:
                feature_to_remove = feat1
                feature_to_keep = feat2
                remove_imp = imp1
                keep_imp = imp2
            else:
                feature_to_remove = feat2
                feature_to_keep = feat1
                remove_imp = imp2
                keep_imp = imp1

            # Calculate removal score (higher = better to remove)
            # High score = low importance + high correlation
            score = (
                (1 - remove_imp) * self.importance_weight +
                corr * self.correlation_weight
            )

            if feature_to_remove not in removal_scores:
                removal_scores[feature_to_remove] = {
                    'feature': feature_to_remove,
                    'score': score,
                    'importance': remove_imp,
                    'correlated_with': feature_to_keep,
                    'correlation': corr,
                    'correlation_partner_importance': keep_imp
                }

        # Sort by score (descending)
        sorted_removals = sorted(
            removal_scores.values(),
            key=lambda x: x['score'],
            reverse=True
        )

        # Take top N to reach target count
        num_to_remove = current_count - target_count
        top_removals = sorted_removals[:num_to_remove]

        for i, removal in enumerate(top_removals, 1):
            suggestions.append({
                'rank': i,
                'feature': removal['feature'],
                'reason': f"Highly correlated ({removal['correlation']:.2%}) with {removal['correlated_with']}",
                'importance': removal['importance'],
                'score': removal['score'],
                'keep_alternative': removal['correlated_with']
            })

        logger.info(f"Suggested removing {len(suggestions)} features to reach {target_count}")

        return suggestions

    def analyze_feature_stability(
        self,
        features_df: pd.DataFrame,
        time_column: str = None
    ) -> Dict:
        """
        Analyze feature stability over time.

        Args:
            features_df: Features dataframe with optional time index
            time_column: Name of time column (if index is not time)

        Returns:
            Dict with stability metrics for each feature
        """
        stability_metrics = {}

        # Set time index if provided
        if time_column and time_column in features_df.columns:
            features_df = features_df.set_index(time_column)

        # Calculate rolling statistics for each feature
        window = min(30, len(features_df) // 10)  # 30 samples or 10% of data

        for feature in features_df.columns:
            try:
                series = features_df[feature].dropna()

                if len(series) < window:
                    stability_metrics[feature] = {
                        'stability_score': 0.5,
                        'volatility': np.nan,
                        'trend_strength': 0.0
                    }
                    continue

                # Rolling mean
                rolling_mean = series.rolling(window=window).mean()

                # Volatility (coefficient of variation)
                cv = series.std() / series.mean() if series.mean() != 0 else np.inf

                # Trend strength (linear regression)
                x = np.arange(len(series))
                z = np.polyfit(x, series.values, 1)
                p = np.poly1d(z)
                trend_strength = abs(z[0]) / (series.std() if series.std() > 0 else 1)

                # Stability score (1 - cv) normalized
                stability_score = max(0, min(1, 1 - min(cv, 1)))

                stability_metrics[feature] = {
                    'stability_score': stability_score,
                    'volatility': cv,
                    'trend_strength': trend_strength
                }

            except Exception as e:
                logger.error(f"Error analyzing stability for {feature}: {e}")
                stability_metrics[feature] = {
                    'stability_score': 0.5,
                    'volatility': np.nan,
                    'trend_strength': 0.0
                }

        return stability_metrics

    def print_correlation_analysis(
        self,
        features_df: pd.DataFrame,
        feature_importance: Dict[str, float] = None,
        show_top_n: int = 20
    ):
        """Print formatted correlation analysis."""
        print("\n" + "=" * 70)
        print("FEATURE CORRELATION ANALYSIS".center(70))
        print("=" * 70)

        print(f"\nTotal Features: {len(features_df.columns)}")

        # High correlations
        high_corr = self.find_high_correlations(features_df, self.correlation_threshold)

        if high_corr:
            print(f"\n⚠ High Correlations (≥{self.correlation_threshold:.0%}): {len(high_corr)} pairs")
            print("\nTop correlations:")
            for feat1, feat2, corr in high_corr[:show_top_n]:
                imp1 = feature_importance.get(feat1, 'N/A') if feature_importance else 'N/A'
                imp2 = feature_importance.get(feat2, 'N/A') if feature_importance else 'N/A'
                print(f"  {feat1} <-> {feat2}: {corr:.2%} (importance: {imp1}, {imp2})")
        else:
            print(f"\n✓ No high correlations (≥{self.correlation_threshold:.0%})")

        # Clusters
        clusters = self.cluster_features(features_df, n_clusters=10)

        print(f"\n📊 Feature Clusters: {len(clusters)} clusters")
        for cluster_id, features in sorted(clusters.items()):
            print(f"\n  Cluster {cluster_id} ({len(features)} features):")
            for feat in features[:5]:  # Show first 5
                print(f"    - {feat}")
            if len(features) > 5:
                print(f"    ... and {len(features) - 5} more")

        # Removal suggestions
        if feature_importance:
            suggestions = self.suggest_feature_removals(
                features_df,
                feature_importance,
                target_count=self.feature_count_threshold
            )

            if suggestions:
                print(f"\n✂ Suggested Removals (Top {len(suggestions)}):")
                for suggestion in suggestions[:show_top_n]:
                    print(
                        f"  {suggestion['rank']}. {suggestion['feature']}\n"
                        f"     Reason: {suggestion['reason']}\n"
                        f"     Importance: {suggestion['importance']:.3f}, "
                        f"Score: {suggestion['score']:.3f}\n"
                        f"     Keep instead: {suggestion['keep_alternative']}"
                    )

        print("\n" + "=" * 70)

    def export_analysis_report(
        self,
        features_df: pd.DataFrame,
        feature_importance: Dict[str, float],
        output_file: str = 'v3/logs/correlation_analysis_report.json'
    ):
        """Export correlation analysis report to JSON."""
        report = {
            'timestamp': pd.Timestamp.now().isoformat(),
            'total_features': len(features_df.columns),
            'correlation_threshold': self.correlation_threshold,
            'high_correlation_pairs': self.find_high_correlations(features_df),
            'feature_clusters': self.cluster_features(features_df),
            'removal_suggestions': self.suggest_feature_removals(
                features_df, feature_importance
            ),
            'stability_metrics': self.analyze_feature_stability(features_df)
        }

        # Create directory if needed
        from pathlib import Path
        Path(output_file).parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, 'w') as f:
            json.dump(report, f, indent=2, default=str)

        logger.info(f"Exported correlation analysis report to {output_file}")


# Convenience functions

def analyze_feature_correlations(
    features_df: pd.DataFrame,
    feature_importance: Dict[str, float] = None,
    threshold: float = 0.90
) -> List[Tuple[str, str, float]]:
    """
    Find highly correlated feature pairs.

    Args:
        features_df: Features dataframe
        feature_importance: Feature importance dict (optional)
        threshold: Correlation threshold

    Returns:
        List of (feat1, feat2, correlation) tuples
    """
    analyzer = FeatureCorrelationAnalyzer(correlation_threshold=threshold)
    return analyzer.find_high_correlations(features_df, threshold)


def get_feature_removal_suggestions(
    features_df: pd.DataFrame,
    feature_importance: Dict[str, float],
    target_count: int = 100
) -> List[Dict]:
    """
    Get suggestions for which features to remove.

    Args:
        features_df: Features dataframe
        feature_importance: Feature importance dict
        target_count: Target number of features

    Returns:
        List of removal suggestions
    """
    analyzer = FeatureCorrelationAnalyzer(feature_count_threshold=target_count)
    return analyzer.suggest_feature_removals(features_df, feature_importance, target_count)


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    analyzer = FeatureCorrelationAnalyzer()

    # Test with sample data
    if len(sys.argv) > 1 and sys.argv[1] == '--test':
        print("Testing Feature Correlation Analyzer")
        print("=" * 70)

        # Create sample features
        np.random.seed(42)
        n_samples = 1000

        features_df = pd.DataFrame({
            'feature_1': np.random.randn(n_samples),
            'feature_2': np.random.randn(n_samples) * 0.95 + np.random.randn(n_samples) * 0.05,  # 95% correlated
            'feature_3': np.random.randn(n_samples),
            'feature_4': np.random.randn(n_samples) * 0.5 + np.random.randn(n_samples) * 0.5,  # 50% correlated
            'feature_5': np.random.randn(n_samples),
        })

        # Make feature_2 highly correlated with feature_1
        features_df['feature_2'] = features_df['feature_1'] * 0.95 + np.random.randn(n_samples) * 0.05

        # Sample feature importance
        feature_importance = {
            'feature_1': 0.95,
            'feature_2': 0.03,  # Low importance, highly correlated
            'feature_3': 0.85,
            'feature_4': 0.60,
            'feature_5': 0.45
        }

        print("\nFeature Importance:")
        for feat, imp in sorted(feature_importance.items(), key=lambda x: x[1], reverse=True):
            print(f"  {feat}: {imp:.3f}")

        # Run analysis
        analyzer.print_correlation_analysis(features_df, feature_importance, show_top_n=10)

        # Export report
        analyzer.export_analysis_report(features_df, feature_importance)
        print("\n✓ Report exported to v3/logs/correlation_analysis_report.json")

    else:
        print("Usage:")
        print("  python3 feature_correlation_analyzer.py --test    # Test with sample data")
        print("\nTo analyze actual features:")
        print("  from v3.feature_correlation_analyzer import FeatureCorrelationAnalyzer")
        print("  import pandas as pd")
        print("  ")
        print("  df = pd.read_parquet('final_features_all_targets.parquet')")
        print("  analyzer = FeatureCorrelationAnalyzer()")
        print("  analyzer.print_correlation_analysis(df)")
