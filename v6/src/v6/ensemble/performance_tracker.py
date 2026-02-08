"""
Ensemble Performance Tracker

This module provides performance tracking and comparison for ensemble models
vs individual models. Logs metrics to Delta Lake for historical tracking
and drift detection.

Key features:
- Compare models across multiple metrics (accuracy, precision, recall, F1, AUC)
- Track ensemble improvement vs best individual model
- Per-regime performance breakdown
- Feature importance extraction and comparison
- Delta Lake logging for historical tracking
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from deltalake import DeltaTable, write_deltalake
from loguru import logger
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


@dataclass
class ModelMetrics:
    """Metrics for a single model."""

    model_name: str
    accuracy: float
    precision: float
    recall: float
    f1: float
    auc: float
    regime: str = "neutral"
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


@dataclass
class EnsembleComparison:
    """Result of ensemble vs individual model comparison."""

    ensemble_metrics: ModelMetrics
    individual_metrics: List[ModelMetrics]
    improvement_pct: Dict[str, float]  # metric -> improvement percentage
    best_individual: str
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


class EnsemblePerformanceTracker:
    """
    Track and compare ensemble performance vs individual models.

    Usage:
        tracker = EnsemblePerformanceTracker()

        # Compare models
        results = tracker.compare_models(
            X_test=X_test,
            y_test=y_test,
            model_predictions={
                'ensemble': y_pred_ensemble,
                'model1': y_pred_1,
                'model2': y_pred_2,
            },
            model_proba={
                'ensemble': y_proba_ensemble,
                'model1': y_proba_1,
                'model2': y_proba_2,
            }
        )

        # Track improvement
        improvement = tracker.track_ensemble_improvement(results)
    """

    def __init__(
        self,
        performance_table_path: str = "data/lake/ensemble_performance",
        feature_importance_table_path: str = "data/lake/ensemble_feature_importance",
    ):
        """
        Initialize performance tracker.

        Args:
            performance_table_path: Path to Delta Lake table for performance metrics
            feature_importance_table_path: Path to Delta Lake table for feature importance
        """
        self.performance_table_path = Path(performance_table_path)
        self.feature_importance_table_path = Path(feature_importance_table_path)

        # Ensure tables exist
        self._ensure_performance_table()
        self._ensure_feature_importance_table()

        logger.info(
            f"EnsemblePerformanceTracker initialized: "
            f"performance={performance_table_path}, "
            f"feature_importance={feature_importance_table_path}"
        )

    def _ensure_performance_table(self) -> None:
        """Create Delta Lake table for performance metrics if it doesn't exist."""
        if DeltaTable.is_deltatable(str(self.performance_table_path)):
            return

        from datetime import datetime

        # Create a row with proper types instead of empty arrays
        schema_df = pd.DataFrame(
            {
                "timestamp": [datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
                "model_name": ["_placeholder"],
                "regime": ["neutral"],
                "accuracy": [0.0],
                "precision": [0.0],
                "recall": [0.0],
                "f1": [0.0],
                "auc": [0.0],
            }
        )

        write_deltalake(
            str(self.performance_table_path),
            schema_df,
            mode="overwrite",
        )

        # Remove the placeholder row
        table = DeltaTable(str(self.performance_table_path))
        table.delete()

        logger.info(f"Created performance table: {self.performance_table_path}")

    def _ensure_feature_importance_table(self) -> None:
        """Create Delta Lake table for feature importance if it doesn't exist."""
        if DeltaTable.is_deltatable(str(self.feature_importance_table_path)):
            return

        from datetime import datetime

        # Create a row with proper types instead of empty arrays
        schema_df = pd.DataFrame(
            {
                "timestamp": [datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
                "model_name": ["_placeholder"],
                "regime": ["neutral"],
                "feature_name": ["_feature"],
                "importance": [0.0],
                "rank": [0],
            }
        )

        write_deltalake(
            str(self.feature_importance_table_path),
            schema_df,
            mode="overwrite",
        )

        # Remove the placeholder row
        table = DeltaTable(str(self.feature_importance_table_path))
        table.delete()

        logger.info(f"Created feature importance table: {self.feature_importance_table_path}")

    def calculate_metrics(
        self,
        y_true: np.ndarray,
        y_pred: np.ndarray,
        y_proba: Optional[np.ndarray] = None,
    ) -> Dict[str, float]:
        """
        Calculate classification metrics for a model.

        Args:
            y_true: True labels
            y_pred: Predicted labels
            y_proba: Predicted probabilities (for AUC)

        Returns:
            Dictionary of metrics
        """
        metrics = {
            "accuracy": accuracy_score(y_true, y_pred),
            "precision": precision_score(y_true, y_pred, zero_division=0),
            "recall": recall_score(y_true, y_pred, zero_division=0),
            "f1": f1_score(y_true, y_pred, zero_division=0),
        }

        # Calculate AUC if probabilities provided
        if y_proba is not None:
            try:
                if y_proba.ndim == 1:
                    # Binary classification with single probability
                    metrics["auc"] = roc_auc_score(y_true, y_proba)
                elif y_proba.shape[1] == 2:
                    # Binary classification with both probabilities
                    metrics["auc"] = roc_auc_score(y_true, y_proba[:, 1])
                else:
                    # Multi-class
                    metrics["auc"] = roc_auc_score(
                        y_true, y_proba, multi_class="ovr", average="weighted"
                    )
            except Exception as e:
                logger.warning(f"Failed to calculate AUC: {e}")
                metrics["auc"] = 0.0
        else:
            metrics["auc"] = 0.0

        return metrics

    def compare_models(
        self,
        X_test: pd.DataFrame,
        y_test: pd.Series,
        model_predictions: Dict[str, np.ndarray],
        model_proba: Optional[Dict[str, np.ndarray]] = None,
        regime: str = "neutral",
    ) -> EnsembleComparison:
        """
        Compare ensemble vs individual models.

        Args:
            X_test: Test features (for feature importance extraction)
            y_test: True labels
            model_predictions: Dict of model_name -> predictions
            model_proba: Dict of model_name -> probabilities
            regime: Current market regime

        Returns:
            EnsembleComparison with results
        """
        if model_proba is None:
            model_proba = {}

        # Calculate metrics for each model
        individual_metrics = []
        ensemble_metrics = None

        for model_name, y_pred in model_predictions.items():
            y_proba = model_proba.get(model_name)
            metrics_dict = self.calculate_metrics(y_test.values, y_pred, y_proba)

            metrics = ModelMetrics(
                model_name=model_name,
                **metrics_dict,
                regime=regime,
            )

            if model_name.lower() in ("ensemble", "voting_ensemble"):
                ensemble_metrics = metrics
            else:
                individual_metrics.append(metrics)

        # Find best individual model
        if individual_metrics:
            best_individual = max(individual_metrics, key=lambda m: m.accuracy)
            best_individual_name = best_individual.model_name
        else:
            best_individual = None
            best_individual_name = "none"

        # Calculate improvement
        improvement_pct = {}
        if ensemble_metrics and best_individual:
            for metric in ["accuracy", "precision", "recall", "f1", "auc"]:
                individual_val = getattr(best_individual, metric)
                ensemble_val = getattr(ensemble_metrics, metric)
                if individual_val > 0:
                    improvement_pct[metric] = (
                        (ensemble_val - individual_val) / individual_val * 100
                    )
                else:
                    improvement_pct[metric] = 0.0

        result = EnsembleComparison(
            ensemble_metrics=ensemble_metrics,
            individual_metrics=individual_metrics,
            improvement_pct=improvement_pct,
            best_individual=best_individual_name,
        )

        # Log to Delta Lake
        self._log_performance(result)

        return result

    def _log_performance(self, comparison: EnsembleComparison) -> None:
        """
        Log performance metrics to Delta Lake.

        Args:
            comparison: EnsembleComparison result
        """
        try:
            rows = []

            if comparison.ensemble_metrics:
                m = comparison.ensemble_metrics
                rows.append(
                    {
                        "timestamp": m.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                        "model_name": m.model_name,
                        "regime": m.regime,
                        "accuracy": m.accuracy,
                        "precision": m.precision,
                        "recall": m.recall,
                        "f1": m.f1,
                        "auc": m.auc,
                    }
                )

            for m in comparison.individual_metrics:
                rows.append(
                    {
                        "timestamp": m.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                        "model_name": m.model_name,
                        "regime": m.regime,
                        "accuracy": m.accuracy,
                        "precision": m.precision,
                        "recall": m.recall,
                        "f1": m.f1,
                        "auc": m.auc,
                    }
                )

            if rows:
                df = pd.DataFrame(rows)
                write_deltalake(
                    str(self.performance_table_path),
                    df,
                    mode="append",
                )

                logger.info(f"Logged {len(rows)} model performance records")

        except Exception as e:
            logger.error(f"Failed to log performance to Delta Lake: {e}")

    def track_ensemble_improvement(
        self,
        comparison: EnsembleComparison,
    ) -> Dict[str, Any]:
        """
        Calculate ensemble improvement vs best individual model.

        Args:
            comparison: EnsembleComparison result

        Returns:
            Dict with improvement statistics
        """
        if not comparison.ensemble_metrics or not comparison.individual_metrics:
            return {
                "ensemble_improvement": 0.0,
                "ensemble_accuracy": 0.0,
                "best_individual_accuracy": 0.0,
                "ensemble_better": False,
            }

        ensemble_acc = comparison.ensemble_metrics.accuracy
        best_acc = max(m.accuracy for m in comparison.individual_metrics)

        improvement = (
            (ensemble_acc - best_acc) / best_acc * 100 if best_acc > 0 else 0.0
        )

        return {
            "ensemble_improvement": improvement,
            "ensemble_accuracy": ensemble_acc,
            "best_individual_accuracy": best_acc,
            "ensemble_better": ensemble_acc > best_acc,
            "improvement_by_metric": comparison.improvement_pct,
        }

    def extract_feature_importance(
        self,
        model: Any,
        model_name: str,
        feature_names: List[str],
        regime: str = "neutral",
        top_n: int = 20,
    ) -> pd.DataFrame:
        """
        Extract feature importance from a model.

        Args:
            model: Model with feature_importances_ attribute or Booster
            model_name: Name of the model
            feature_names: List of feature names
            regime: Current market regime
            top_n: Number of top features to return

        Returns:
            DataFrame with feature importance
        """
        try:
            # Handle XGBoost Booster
            if hasattr(model, "booster"):
                # XGBoostWrapper
                importance_dict = model.booster.get_score(
                    importance_type="weight"
                )
                importance = [
                    importance_dict.get(f"f{i}", 0) for i in range(len(feature_names))
                ]
            elif hasattr(model, "feature_importances_"):
                # Scikit-learn style
                importance = model.feature_importances_
            elif hasattr(model, "get_score"):
                # XGBoost Booster
                importance_dict = model.get_score(importance_type="weight")
                importance = [
                    importance_dict.get(f"f{i}", 0) for i in range(len(feature_names))
                ]
            else:
                logger.warning(f"Model {model_name} has no feature importance")
                return pd.DataFrame()

            # Create DataFrame
            df = pd.DataFrame(
                {
                    "feature_name": feature_names,
                    "importance": importance,
                    "rank": range(len(feature_names)),
                }
            )

            # Sort by importance and take top N
            df = df.sort_values("importance", ascending=False).head(top_n)
            df["rank"] = range(len(df))

            # Add metadata
            df["timestamp"] = datetime.now()
            df["model_name"] = model_name
            df["regime"] = regime

            # Reorder columns
            df = df[
                ["timestamp", "model_name", "regime", "feature_name", "importance", "rank"]
            ]

            # Log to Delta Lake (will handle timestamp conversion)
            self._log_feature_importance(df)

            return df

        except Exception as e:
            logger.error(f"Failed to extract feature importance from {model_name}: {e}")
            return pd.DataFrame()

    def _log_feature_importance(self, df: pd.DataFrame) -> None:
        """
        Log feature importance to Delta Lake.

        Args:
            df: DataFrame with feature importance
        """
        try:
            # Convert timestamp to string for Delta Lake compatibility
            df = df.copy()
            if "timestamp" in df.columns:
                df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")

            write_deltalake(
                str(self.feature_importance_table_path),
                df,
                mode="append",
            )
            logger.info(f"Logged {len(df)} feature importance records")
        except Exception as e:
            logger.error(f"Failed to log feature importance: {e}")

    def get_historical_performance(
        self,
        hours_back: int = 24,
        model_name: Optional[str] = None,
    ) -> pd.DataFrame:
        """
        Get historical performance data.

        Args:
            hours_back: Hours to look back
            model_name: Filter by model name (optional)

        Returns:
            DataFrame with historical performance
        """
        try:
            if not DeltaTable.is_deltatable(str(self.performance_table_path)):
                return pd.DataFrame()

            table = DeltaTable(str(self.performance_table_path))
            df = table.to_pandas()

            if df.empty:
                return pd.DataFrame()

            # Convert timestamp
            df["timestamp"] = pd.to_datetime(df["timestamp"])

            # Filter by time
            cutoff_time = datetime.now() - pd.Timedelta(hours=hours_back)
            df = df[df["timestamp"] >= cutoff_time]

            # Filter by model name
            if model_name:
                df = df[df["model_name"] == model_name]

            return df.sort_values("timestamp", ascending=False)

        except Exception as e:
            logger.error(f"Failed to load historical performance: {e}")
            return pd.DataFrame()

    def get_feature_importance_comparison(
        self,
        hours_back: int = 168,
    ) -> pd.DataFrame:
        """
        Get feature importance comparison across models.

        Args:
            hours_back: Hours to look back (default 168 = 1 week)

        Returns:
            DataFrame with feature importance by model
        """
        try:
            if not DeltaTable.is_deltatable(str(self.feature_importance_table_path)):
                return pd.DataFrame()

            table = DeltaTable(str(self.feature_importance_table_path))
            df = table.to_pandas()

            if df.empty:
                return pd.DataFrame()

            # Convert timestamp
            df["timestamp"] = pd.to_datetime(df["timestamp"])

            # Filter by time
            cutoff_time = datetime.now() - pd.Timedelta(hours=hours_back)
            df = df[df["timestamp"] >= cutoff_time]

            # Get most recent importance for each model-feature pair
            df = df.sort_values("timestamp", ascending=False).groupby(
                ["model_name", "feature_name"]
            ).first()

            return df.reset_index()

        except Exception as e:
            logger.error(f"Failed to load feature importance comparison: {e}")
            return pd.DataFrame()

    def get_per_regime_performance(self) -> pd.DataFrame:
        """
        Get performance breakdown by market regime.

        Returns:
            DataFrame with average metrics per regime
        """
        try:
            if not DeltaTable.is_deltatable(str(self.performance_table_path)):
                return pd.DataFrame()

            table = DeltaTable(str(self.performance_table_path))
            df = table.to_pandas()

            if df.empty:
                return pd.DataFrame()

            # Group by regime and model
            return df.groupby(["regime", "model_name"])[
                ["accuracy", "precision", "recall", "f1", "auc"]
            ].mean()

        except Exception as e:
            logger.error(f"Failed to load per-regime performance: {e}")
            return pd.DataFrame()

    def prepare_dashboard_data(
        self,
        hours_back: int = 24,
    ) -> Dict[str, Any]:
        """
        Prepare data for dashboard visualization.

        Args:
            hours_back: Hours of data to include

        Returns:
            Dict with data for different charts
        """
        historical = self.get_historical_performance(hours_back=hours_back)

        if historical.empty:
            return {
                "time_series": pd.DataFrame(),
                "model_comparison": pd.DataFrame(),
                "per_regime": pd.DataFrame(),
            }

        # Time series data
        time_series = historical.sort_values("timestamp")

        # Model comparison (latest only)
        latest = (
            historical.sort_values("timestamp")
            .groupby("model_name")
            .last()
            .reset_index()
        )

        # Per-regime performance
        per_regime = historical.groupby(["regime", "model_name"])[
            ["accuracy", "precision", "recall", "f1", "auc"]
        ].mean()

        return {
            "time_series": time_series,
            "model_comparison": latest,
            "per_regime": per_regime,
        }
