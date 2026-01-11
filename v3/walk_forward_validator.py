#!/usr/bin/env python3
"""
V3 Walk-Forward Validation

Tests model stability using walk-forward (rolling) validation.
Rolls training window forward through time to test model consistency.

Method:
1. Train: [start, train_end]
2. Validate: [train_end, val_end]
3. Test: [val_end, test_end]
4. Roll forward by step_size days

Features:
- Detects model performance degradation over time
- Identifies unstable models with high variance
- Validates model robustness across market regimes
- Provides confidence intervals for performance metrics

Usage:
    from v3.walk_forward_validator import WalkForwardValidator

    validator = WalkForwardValidator()
    results = validator.run_walk_forward('SPY')
    validator.print_results(results)
"""

import sqlite3
import logging
import pickle
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from pathlib import Path
from collections import defaultdict
import json

# Try to import XGBoost
try:
    from xgboost import XGBClassifier
    XGBOOST_AVAILABLE = True
except ImportError:
    XGBOOST_AVAILABLE = False
    logging.warning("XGBoost not available. Install with: pip install xgboost")

logger = logging.getLogger(__name__)


class WalkForwardValidator:
    """
    Performs walk-forward validation on V3 models.

    Tests model stability across different time periods.
    """

    def __init__(
        self,
        db_path: str = '../db/sentiment_data.db',
        features_path: str = '../pca_features_all_targets.parquet',
        models_dir: str = 'v3/models',
        train_window_days: int = 252,      # 1 year training
        val_window_days: int = 30,         # 1 month validation
        test_window_days: int = 30,        # 1 month testing
        step_size_days: int = 30,          # Roll forward by 1 month
        min_accuracy: float = 0.80,        # Minimum acceptable accuracy
        max_variance: float = 0.10         # Maximum allowed variance
    ):
        """
        Initialize walk-forward validator.

        Args:
            db_path: Path to V2 database
            features_path: Path to features parquet file
            models_dir: Directory to save/load models
            train_window_days: Training window size
            val_window_days: Validation window size
            test_window_days: Test window size
            step_size_days: Step size for rolling forward
            min_accuracy: Minimum accuracy threshold
            max_variance: Maximum variance across windows
        """
        self.db_path = db_path
        self.features_path = Path(features_path)
        self.models_dir = Path(models_dir)
        self.train_window_days = train_window_days
        self.val_window_days = val_window_days
        self.test_window_days = test_window_days
        self.step_size_days = step_size_days
        self.min_accuracy = min_accuracy
        self.max_variance = max_variance

        # Ensure models directory exists
        self.models_dir.mkdir(parents=True, exist_ok=True)

    def load_features(self) -> pd.DataFrame:
        """Load features from parquet file."""
        try:
            logger.info(f"Loading features from {self.features_path}")
            df = pd.read_parquet(self.features_path)
            logger.info(f"Loaded {len(df)} rows with {len(df.columns)} columns")
            return df
        except Exception as e:
            logger.error(f"Error loading features: {e}")
            raise

    def generate_targets(self, df: pd.DataFrame, symbol: str) -> pd.Series:
        """
        Generate binary targets for walk-forward validation.

        Uses the same logic as V3 target generation.

        Args:
            df: Features dataframe
            symbol: Target symbol

        Returns:
            Series of binary targets (0 or 1, with NaN for neutral)
        """
        try:
            # Get price data for symbol
            conn = sqlite3.connect(self.db_path)

            # Get prices from database
            prices_df = pd.read_sql_query(f"""
                SELECT date, close
                FROM market_data
                WHERE symbol = '{symbol}'
                ORDER BY date
            """, conn)

            conn.close()

            if len(prices_df) < self.train_window_days:
                logger.error(f"Insufficient data for {symbol}: {len(prices_df)} days")
                return pd.Series([np.nan] * len(df))

            # Calculate rolling metrics
            prices_df['close'] = pd.to_numeric(prices_df['close'])
            prices_df['z_score_126'] = (
                (prices_df['close'] - prices_df['close'].rolling(126).mean()) /
                prices_df['close'].rolling(126).std()
            )

            # Calculate 24-day slope
            def calculate_slope(prices, window=24):
                slopes = []
                for i in range(len(prices)):
                    if i < window - 1:
                        slopes.append(np.nan)
                    else:
                        window_prices = prices.iloc[i-window+1:i+1].values
                        x = np.arange(window)
                        y = window_prices
                        slope = np.polyfit(x, y, 1)[0]
                        # Normalize slope by price
                        slopes.append(slope / prices.iloc[i])
                return slopes

            prices_df['slope_24'] = calculate_slope(prices_df['close'])

            # Generate targets
            targets = []
            for _, row in df.iterrows():
                date = row.name if isinstance(row.name, pd.Timestamp) else row.get('date')

                if date not in prices_df['date'].values:
                    targets.append(np.nan)
                    continue

                price_row = prices_df[prices_df['date'] == date].iloc[0]
                z_score = price_row['z_score_126']
                slope = price_row['slope_24']

                # Skip if NaN
                if pd.isna(z_score) or pd.isna(slope):
                    targets.append(np.nan)
                    continue

                # Binary target generation
                if z_score > 1.0 and slope > 0:
                    targets.append(1)  # Bullish
                elif z_score < -1.0 and slope < 0:
                    targets.append(0)  # Bearish
                else:
                    targets.append(np.nan)  # Neutral

            return pd.Series(targets, index=df.index)

        except Exception as e:
            logger.error(f"Error generating targets: {e}")
            return pd.Series([np.nan] * len(df))

    def prepare_data_for_window(
        self,
        df: pd.DataFrame,
        start_idx: int,
        end_idx: int,
        symbol: str
    ) -> Tuple[pd.DataFrame, pd.Series]:
        """
        Prepare data for a specific time window.

        Args:
            df: Full features dataframe
            start_idx: Start index
            end_idx: End index
            symbol: Target symbol

        Returns:
            (X, y) tuple
        """
        window_df = df.iloc[start_idx:end_idx].copy()

        # Generate targets
        targets = self.generate_targets(window_df, symbol)

        # Remove NaN targets
        valid_mask = ~targets.isna()
        X = window_df[valid_mask]
        y = targets[valid_mask]

        return X, y

    def train_model(self, X_train: pd.DataFrame, y_train: pd.Series) -> Optional[XGBClassifier]:
        """
        Train XGBoost model on training data.

        Args:
            X_train: Training features
            y_train: Training targets

        Returns:
            Trained model or None
        """
        if not XGBOOST_AVAILABLE:
            logger.error("XGBoost not available")
            return None

        try:
            model = XGBClassifier(
                max_depth=3,
                min_child_weight=5,
                gamma=0.1,
                subsample=0.8,
                colsample_bytree=0.8,
                learning_rate=0.02,
                n_estimators=100,
                random_state=42
            )

            model.fit(X_train, y_train)
            return model

        except Exception as e:
            logger.error(f"Error training model: {e}")
            return None

    def evaluate_model(
        self,
        model: XGBClassifier,
        X_test: pd.DataFrame,
        y_test: pd.Series
    ) -> Dict:
        """
        Evaluate model on test data.

        Args:
            model: Trained model
            X_test: Test features
            y_test: Test targets

        Returns:
            Dict with evaluation metrics
        """
        try:
            y_pred = model.predict(X_test)
            y_prob = model.predict_proba(X_test)[:, 1]

            accuracy = np.mean(y_pred == y_test.values)

            # Calculate confidence metrics
            avg_confidence = np.mean(np.max(y_prob, axis=1))
            confidence_std = np.std(np.max(y_prob, axis=1))

            return {
                'accuracy': accuracy,
                'avg_confidence': avg_confidence,
                'confidence_std': confidence_std,
                'n_samples': len(y_test)
            }

        except Exception as e:
            logger.error(f"Error evaluating model: {e}")
            return {
                'accuracy': 0.0,
                'avg_confidence': 0.0,
                'confidence_std': 0.0,
                'n_samples': 0
            }

    def run_walk_forward(
        self,
        symbol: str,
        max_windows: int = 10
    ) -> Dict:
        """
        Run walk-forward validation for a symbol.

        Args:
            symbol: Asset symbol
            max_windows: Maximum number of windows to test

        Returns:
            Dict with walk-forward results
        """
        logger.info(f"Starting walk-forward validation for {symbol}")

        # Load features
        df = self.load_features()

        # Check if we have enough data
        total_days = len(df)
        required_days = self.train_window_days + self.val_window_days + self.test_window_days

        if total_days < required_days:
            logger.error(
                f"Insufficient data: {total_days} days, "
                f"need {required_days} days"
            )
            return {
                'symbol': symbol,
                'status': 'INSUFFICIENT_DATA',
                'total_days': total_days,
                'required_days': required_days
            }

        # Run walk-forward windows
        results = []

        start_idx = 0
        window_num = 0

        while window_num < max_windows:
            # Calculate window boundaries
            train_end = start_idx + self.train_window_days
            val_end = train_end + self.val_window_days
            test_end = val_end + self.test_window_days

            # Check if we have enough data
            if test_end > len(df):
                logger.info(f"Window {window_num + 1}: Not enough data, stopping")
                break

            # Prepare data
            X_train, y_train = self.prepare_data_for_window(df, start_idx, train_end, symbol)
            X_val, y_val = self.prepare_data_for_window(df, train_end, val_end, symbol)
            X_test, y_test = self.prepare_data_for_window(df, val_end, test_end, symbol)

            # Skip if insufficient data
            if len(X_train) < 100 or len(X_test) < 20:
                logger.warning(f"Window {window_num + 1}: Insufficient samples, skipping")
                start_idx += self.step_size_days
                window_num += 1
                continue

            # Train model
            logger.info(f"Window {window_num + 1}: Training on {len(X_train)} samples")
            model = self.train_model(X_train, y_train)

            if model is None:
                logger.error(f"Window {window_num + 1}: Failed to train model")
                start_idx += self.step_size_days
                window_num += 1
                continue

            # Evaluate on validation set
            val_metrics = self.evaluate_model(model, X_val, y_val)

            # Evaluate on test set
            test_metrics = self.evaluate_model(model, X_test, y_test)

            # Store results
            window_result = {
                'window': window_num + 1,
                'train_start': start_idx,
                'test_end': test_end,
                'val_accuracy': val_metrics['accuracy'],
                'test_accuracy': test_metrics['accuracy'],
                'avg_confidence': test_metrics['avg_confidence'],
                'confidence_std': test_metrics['confidence_std'],
                'n_train_samples': len(X_train),
                'n_test_samples': len(X_test)
            }

            results.append(window_result)

            logger.info(
                f"Window {window_num + 1}: "
                f"Val Acc={val_metrics['accuracy']:.3f}, "
                f"Test Acc={test_metrics['accuracy']:.3f}"
            )

            # Roll forward
            start_idx += self.step_size_days
            window_num += 1

        if not results:
            return {
                'symbol': symbol,
                'status': 'NO_VALID_WINDOWS',
                'total_days': total_days
            }

        # Analyze results
        analysis = self._analyze_walk_forward_results(results)

        return {
            'symbol': symbol,
            'status': 'COMPLETE',
            'total_windows': len(results),
            'windows': results,
            'analysis': analysis
        }

    def _analyze_walk_forward_results(self, results: List[Dict]) -> Dict:
        """
        Analyze walk-forward results for stability.

        Args:
            results: List of window results

        Returns:
            Analysis dict
        """
        test_accuracies = [r['test_accuracy'] for r in results]
        confidences = [r['avg_confidence'] for r in results]

        # Calculate statistics
        mean_accuracy = np.mean(test_accuracies)
        std_accuracy = np.std(test_accuracies)
        min_accuracy = np.min(test_accuracies)
        max_accuracy = np.max(test_accuracies)

        mean_confidence = np.mean(confidences)
        std_confidence = np.std(confidences)

        # Determine stability
        is_stable = std_accuracy < self.max_variance
        all_above_threshold = all(acc >= self.min_accuracy for acc in test_accuracies)

        stability_status = 'STABLE' if (is_stable and all_above_threshold) else 'UNSTABLE'

        # Warnings
        warnings = []

        if not is_stable:
            warnings.append(
                f"High variance: {std_accuracy:.3f} > {self.max_variance}"
            )

        if not all_above_threshold:
            below_threshold = sum(1 for acc in test_accuracies if acc < self.min_accuracy)
            warnings.append(
                f"{below_threshold} windows below accuracy threshold ({self.min_accuracy:.2f})"
            )

        if std_confidence > 0.15:
            warnings.append(
                f"High confidence variance: {std_confidence:.3f}"
            )

        return {
            'mean_accuracy': mean_accuracy,
            'std_accuracy': std_accuracy,
            'min_accuracy': min_accuracy,
            'max_accuracy': max_accuracy,
            'mean_confidence': mean_confidence,
            'std_confidence': std_confidence,
            'is_stable': is_stable,
            'all_above_threshold': all_above_threshold,
            'stability_status': stability_status,
            'warnings': warnings
        }

    def print_results(self, results: Dict):
        """Print formatted walk-forward results."""
        print("\n" + "=" * 70)
        print(f"WALK-FORWARD VALIDATION RESULTS: {results['symbol']}".center(70))
        print("=" * 70)

        if results['status'] == 'INSUFFICIENT_DATA':
            print(f"\n✗ Insufficient data:")
            print(f"  Available: {results['total_days']} days")
            print(f"  Required: {results['required_days']} days")
            return

        if results['status'] == 'NO_VALID_WINDOWS':
            print(f"\n✗ No valid windows found")
            return

        print(f"\nStatus: {results['analysis']['stability_status']}")
        print(f"Total Windows: {results['total_windows']}")

        # Analysis
        analysis = results['analysis']
        print("\n--- Overall Performance ---")
        print(f"Mean Accuracy:    {analysis['mean_accuracy']:.3f}")
        print(f"Std Accuracy:     {analysis['std_accuracy']:.3f}")
        print(f"Min Accuracy:     {analysis['min_accuracy']:.3f}")
        print(f"Max Accuracy:     {analysis['max_accuracy']:.3f}")
        print(f"Mean Confidence:  {analysis['mean_confidence']:.3f}")
        print(f"Std Confidence:   {analysis['std_confidence']:.3f}")

        # Warnings
        if analysis['warnings']:
            print("\n--- Warnings ---")
            for warning in analysis['warnings']:
                print(f"  ⚠ {warning}")
        else:
            print("\n✓ No warnings - Model is stable!")

        # Individual windows
        print("\n--- Individual Windows ---")
        print(f"{'Window':<8} {'Test Acc':<10} {'Confidence':<12} {'Train Samples':<15}")
        print("-" * 70)

        for window in results['windows']:
            print(
                f"{window['window']:<8} "
                f"{window['test_accuracy']:<10.3f} "
                f"{window['avg_confidence']:<12.3f} "
                f"{window['n_train_samples']:<15}"
            )

        print("\n" + "=" * 70)


# Convenience functions

def run_walk_forward_validation(
    symbol: str,
    max_windows: int = 10
) -> Dict:
    """
    Run walk-forward validation for a symbol.

    Args:
        symbol: Asset symbol
        max_windows: Maximum windows to test

    Returns:
        Validation results
    """
    validator = WalkForwardValidator()
    return validator.run_walk_forward(symbol, max_windows)


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    validator = WalkForwardValidator()

    # Run validation
    if len(sys.argv) > 1:
        symbol = sys.argv[1].upper()

        if symbol not in ['SPY', 'QQQ', 'IWM']:
            print("Usage: python3 walk_forward_validator.py [SPY|QQQ|IWM]")
            sys.exit(1)

        max_windows = int(sys.argv[2]) if len(sys.argv) > 2 else 10

        print(f"Running walk-forward validation for {symbol}...")
        results = validator.run_walk_forward(symbol, max_windows)
        validator.print_results(results)

        # Exit with error if unstable
        if results.get('analysis', {}).get('stability_status') == 'UNSTABLE':
            sys.exit(1)
        else:
            sys.exit(0)

    else:
        print("Usage: python3 walk_forward_validator.py [SPY|QQQ|IWM] [max_windows]")
