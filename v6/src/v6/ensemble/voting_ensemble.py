"""
Voting Ensemble for XGBoost Models

This module provides soft voting ensemble functionality for combining predictions
from multiple XGBoost models to improve overall accuracy.

Key features:
- Soft voting: average probability predictions from all models
- Regime-specific weights: adjust ensemble weights based on market regime
- Model loading from XGBoost Booster format
- Batch prediction support for efficiency
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, List, Optional

import numpy as np
import pandas as pd
from loguru import logger


@dataclass
class EnsembleConfig:
    """Configuration for ensemble weights by regime."""

    # Regime-specific weights for [bull_model, bear_model, neutral_model]
    bull_market_weights: List[float] = None  # [0.6, 0.2, 0.2]
    bear_market_weights: List[float] = None  # [0.2, 0.6, 0.2]
    neutral_weights: List[float] = None      # [0.33, 0.33, 0.33]

    def __post_init__(self):
        """Set default weights if not provided."""
        if self.bull_market_weights is None:
            self.bull_market_weights = [0.6, 0.2, 0.2]
        if self.bear_market_weights is None:
            self.bear_market_weights = [0.2, 0.6, 0.2]
        if self.neutral_weights is None:
            self.neutral_weights = [0.33, 0.33, 0.33]


class VotingEnsemble:
    """
    Soft voting ensemble for XGBoost model combination.

    Combines predictions from multiple models by averaging their probability
    predictions. Supports regime-specific weight adjustment for improved
    accuracy in different market conditions.

    Usage:
        ensemble = VotingEnsemble(
            models=[model1, model2, model3],
            weights=[0.5, 0.3, 0.2]
        )
        predictions = ensemble.predict(X_test)
        probabilities = ensemble.predict_proba(X_test)

        # Adjust weights based on regime
        ensemble.set_regime_weights('bull')
    """

    # Regime detection cache duration (5 minutes)
    REGIME_CACHE_DURATION = timedelta(minutes=5)

    def __init__(
        self,
        models: Optional[List[Any]] = None,
        weights: Optional[List[float]] = None,
        model_names: Optional[List[str]] = None,
        config: Optional[EnsembleConfig] = None,
    ):
        """
        Initialize voting ensemble.

        Args:
            models: List of XGBoost models or compatible predictors
            weights: List of weights for each model (default: uniform)
            model_names: List of model names for logging/tracking
            config: EnsembleConfig with regime-specific weights
        """
        self.models = models or []
        self.model_names = model_names or [f"model_{i}" for i in range(len(self.models))]
        self.config = config or EnsembleConfig()

        # Default weights: uniform if not specified
        if weights is None:
            n_models = len(self.models)
            self.weights = [1.0 / n_models] * n_models if n_models > 0 else []
        else:
            # Normalize weights to sum to 1
            total = sum(weights)
            self.weights = [w / total for w in weights]

        # Validate inputs
        if len(self.models) != len(self.weights):
            raise ValueError(
                f"Number of models ({len(self.models)}) must match "
                f"number of weights ({len(self.weights)})"
            )

        # Regime detection cache
        self._cached_regime: Optional[str] = None
        self._regime_cache_time: Optional[datetime] = None

        logger.info(
            f"VotingEnsemble initialized with {len(self.models)} models, "
            f"weights={self.weights}"
        )

    @classmethod
    def from_model_directory(
        cls,
        model_dir: Path,
        model_patterns: List[str] = None,
        config: EnsembleConfig = None,
    ) -> "VotingEnsemble":
        """
        Create ensemble by loading models from directory.

        Args:
            model_dir: Directory containing model files
            model_patterns: List of glob patterns to find model files
            config: EnsembleConfig with regime-specific weights

        Returns:
            VotingEnsemble instance with loaded models
        """
        model_dir = Path(model_dir)

        if model_patterns is None:
            model_patterns = ["*.json", "*.pkl", "*.model"]

        models = []
        model_names = []
        weights = []

        for pattern in model_patterns:
            for model_path in model_dir.glob(pattern):
                try:
                    model = cls._load_model(model_path)
                    if model is not None:
                        models.append(model)
                        model_names.append(model_path.stem)
                        weights.append(1.0)  # Default uniform weight
                        logger.info(f"Loaded model: {model_path}")
                except Exception as e:
                    logger.warning(f"Failed to load model {model_path}: {e}")

        if not models:
            logger.warning(f"No models found in {model_dir}")

        return cls(models=models, weights=weights, model_names=model_names, config=config)

    @staticmethod
    def _load_model(model_path: Path) -> Optional[Any]:
        """
        Load XGBoost model from file.

        Args:
            model_path: Path to model file

        Returns:
            Loaded model or None if loading failed
        """
        try:
            import xgboost as xgb

            # Try loading as XGBoost Booster
            if model_path.suffix == ".json":
                model = xgb.Booster()
                model.load_model(str(model_path))
                # Wrap for predict_proba compatibility
                return XGBoostWrapper(model)
            elif model_path.suffix == ".pkl":
                import pickle

                with open(model_path, "rb") as f:
                    return pickle.load(f)
            else:
                # Try loading as XGBoost anyway
                model = xgb.Booster()
                model.load_model(str(model_path))
                return XGBoostWrapper(model)

        except Exception as e:
            logger.warning(f"Failed to load model {model_path}: {e}")
            return None

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        """
        Generate weighted average probability predictions.

        Args:
            X: Feature DataFrame

        Returns:
            Array of probability predictions with shape (n_samples, n_classes)
        """
        if not self.models:
            raise ValueError("No models in ensemble")

        all_probas = []

        for model, weight, name in zip(self.models, self.weights, self.model_names):
            try:
                # Get probability predictions
                if hasattr(model, "predict_proba"):
                    proba = model.predict_proba(X)
                elif hasattr(model, "predict"):
                    # XGBoost Booster returns raw scores
                    pred = model.predict(X)
                    # Convert to probabilities if needed
                    if pred.ndim == 1:
                        # Binary classification: convert to probability
                        proba = np.column_stack([1 - pred, pred])
                    else:
                        proba = pred
                else:
                    logger.warning(f"Model {name} has no predict method")
                    continue

                # Apply weight
                weighted_proba = proba * weight
                all_probas.append(weighted_proba)

            except Exception as e:
                logger.warning(f"Error predicting with model {name}: {e}")
                continue

        if not all_probas:
            raise ValueError("No models produced valid predictions")

        # Sum weighted probabilities (already weighted above)
        ensemble_proba = np.sum(all_probas, axis=0)

        return ensemble_proba

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """
        Generate class predictions using probability voting.

        Args:
            X: Feature DataFrame

        Returns:
            Array of class predictions
        """
        proba = self.predict_proba(X)

        # Return class with highest probability
        return np.argmax(proba, axis=1)

    def set_regime_weights(self, regime: str) -> None:
        """
        Adjust ensemble weights based on market regime.

        Args:
            regime: One of 'bull', 'bear', 'neutral'
        """
        if not self.models or len(self.models) < 3:
            logger.warning("Need at least 3 models for regime-specific weights")
            return

        regime = regime.lower()

        if regime == "bull":
            self.weights = self.config.bull_market_weights[: len(self.models)]
        elif regime == "bear":
            self.weights = self.config.bear_market_weights[: len(self.models)]
        else:  # neutral
            self.weights = self.config.neutral_weights[: len(self.models)]

        # Normalize to ensure sum = 1
        total = sum(self.weights)
        self.weights = [w / total for w in self.weights]

        logger.info(f"Updated ensemble weights for {regime} regime: {self.weights}")

    def detect_regime(self, market_data: Optional[pd.DataFrame] = None) -> str:
        """
        Detect current market regime based on market data.

        Args:
            market_data: DataFrame with market indicators (VIX, MA, etc.)

        Returns:
            Regime string: 'bull', 'bear', or 'neutral'
        """
        # Check cache first
        now = datetime.now()
        if (
            self._cached_regime is not None
            and self._regime_cache_time is not None
            and now - self._regime_cache_time < self.REGIME_CACHE_DURATION
        ):
            return self._cached_regime

        # Default regime detection (can be extended)
        if market_data is not None:
            # Try to detect from VIX if available
            if "vix" in market_data.columns:
                vix = market_data["vix"].iloc[-1]
                if vix < 15:
                    regime = "bull"
                elif vix > 25:
                    regime = "bear"
                else:
                    regime = "neutral"
            # Try to detect from 50-day MA
            elif "close" in market_data.columns and "ma_50" in market_data.columns:
                close = market_data["close"].iloc[-1]
                ma_50 = market_data["ma_50"].iloc[-1]
                pct_diff = (close - ma_50) / ma_50

                if pct_diff > 0.02:  # 2% above MA
                    regime = "bull"
                elif pct_diff < -0.02:  # 2% below MA
                    regime = "bear"
                else:
                    regime = "neutral"
            else:
                regime = "neutral"
        else:
            # Default to neutral if no market data
            regime = "neutral"

        # Update cache
        self._cached_regime = regime
        self._regime_cache_time = now

        return regime

    def auto_adjust_weights(self, market_data: pd.DataFrame) -> str:
        """
        Automatically adjust weights based on detected regime.

        Args:
            market_data: DataFrame with market indicators

        Returns:
            Detected regime string
        """
        regime = self.detect_regime(market_data)
        self.set_regime_weights(regime)
        return regime


class XGBoostWrapper:
    """
    Wrapper for XGBoost Booster to provide scikit-learn compatible API.

    XGBoost Booster.predict() returns raw scores, not probabilities.
    This wrapper converts to probabilities and provides predict_proba().
    """

    def __init__(self, booster: Any):
        """
        Initialize wrapper with XGBoost Booster.

        Args:
            booster: XGBoost Booster instance
        """
        self.booster = booster

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """
        Get class predictions.

        Args:
            X: Feature DataFrame (may be DMatrix)

        Returns:
            Array of class predictions
        """
        import xgboost as xgb

        if isinstance(X, pd.DataFrame):
            X = xgb.DMatrix(X)

        raw_predictions = self.booster.predict(X)

        # Convert to binary class predictions
        if raw_predictions.ndim == 1:
            return (raw_predictions > 0.5).astype(int)
        else:
            return np.argmax(raw_predictions, axis=1)

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        """
        Get probability predictions.

        Args:
            X: Feature DataFrame (may be DMatrix)

        Returns:
            Array of probabilities with shape (n_samples, n_classes)
        """
        import xgboost as xgb

        if isinstance(X, pd.DataFrame):
            X = xgb.DMatrix(X)

        raw_predictions = self.booster.predict(X)

        # Convert to probabilities
        if raw_predictions.ndim == 1:
            # Binary classification
            proba_class_1 = raw_predictions
            proba_class_0 = 1 - raw_predictions
            return np.column_stack([proba_class_0, proba_class_1])
        else:
            # Multi-class: apply softmax
            exp_scores = np.exp(raw_predictions - np.max(raw_predictions, axis=1, keepdims=True))
            return exp_scores / exp_scores.sum(axis=1, keepdims=True)
