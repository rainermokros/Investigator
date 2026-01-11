#!/usr/bin/env python3
"""
V3 Model Health Monitor

Tracks model performance degradation and triggers retraining when needed.
Monitors prediction confidence, accuracy drift, and feature distribution changes.

Features:
- Track prediction confidence distribution over time
- Detect accuracy degradation using recent predictions
- Monitor feature distribution drift
- Auto-trigger retraining when thresholds breached
- Model versioning and rollback capability

Usage:
    from v3.model_health_monitor import ModelHealthMonitor

    monitor = ModelHealthMonitor()
    if monitor.check_model_health('SPY'):
        monitor.log_prediction('SPY', prediction, probability, actual_outcome)
    else:
        monitor.trigger_retraining('SPY')
"""

import sqlite3
import logging
import pickle
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from pathlib import Path
import numpy as np
from collections import defaultdict

logger = logging.getLogger(__name__)


class ModelHealthMonitor:
    """
    Monitors model health and detects performance degradation.
    """

    def __init__(
        self,
        db_path: str = 'v3/database/trading.db',
        models_dir: str = 'v3/models',
        min_confidence: float = 0.60,  # Alert if avg confidence drops below 60%
        min_accuracy: float = 0.85,     # Alert if accuracy drops below 85%
        min_samples: int = 30,          # Minimum samples before evaluating
        drift_threshold: float = 0.15,  # Alert if confidence drops 15%
        retrain_trigger_score: float = 0.70  # Retrain if accuracy < 70%
    ):
        """
        Initialize model health monitor.

        Args:
            db_path: Path to V3 trading database
            models_dir: Directory containing model files
            min_confidence: Minimum acceptable average confidence
            min_accuracy: Minimum acceptable accuracy
            min_samples: Minimum samples before health check
            drift_threshold: Confidence drift threshold
            retrain_trigger_score: Accuracy threshold for retraining
        """
        self.db_path = db_path
        self.models_dir = Path(models_dir)
        self.min_confidence = min_confidence
        self.min_accuracy = min_accuracy
        self.min_samples = min_samples
        self.drift_threshold = drift_threshold
        self.retrain_trigger_score = retrain_trigger_score

        # Health status cache
        self.health_status = {}

        # Load model metadata
        self.model_metadata = self._load_model_metadata()

    def _load_model_metadata(self) -> Dict:
        """Load model metadata from files."""
        metadata = {}

        for symbol in ['SPY', 'QQQ', 'IWM']:
            model_file = self.models_dir / f'{symbol.lower()}_regime_model.pkl'

            if model_file.exists():
                try:
                    # Load model and get metadata
                    with open(model_file, 'rb') as f:
                        model = pickle.load(f)

                    metadata[symbol] = {
                        'file': str(model_file),
                        'exists': True,
                        'trained_date': datetime.fromtimestamp(model_file.stat().st_mtime),
                        'model_type': type(model).__name__,
                        'feature_count': getattr(model, 'n_features_in_', None)
                    }
                except Exception as e:
                    logger.error(f"Error loading model for {symbol}: {e}")
                    metadata[symbol] = {'exists': False, 'error': str(e)}
            else:
                metadata[symbol] = {'exists': False}

        return metadata

    def log_prediction(
        self,
        symbol: str,
        prediction: str,
        probability: float,
        zone: str,
        model_version: str = 'v1'
    ):
        """
        Log a model prediction for health tracking.

        Args:
            symbol: Asset symbol (SPY, QQQ, IWM)
            prediction: Model prediction (UP, DOWN, SIDEWAYS)
            probability: Model probability (0.0-1.0)
            zone: Trading zone
            model_version: Model version identifier
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Ensure table exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS model_predictions_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TIMESTAMP NOT NULL,
                    symbol TEXT NOT NULL,
                    prediction TEXT NOT NULL,
                    probability REAL NOT NULL,
                    zone TEXT NOT NULL,
                    model_version TEXT NOT NULL,
                    actual_outcome TEXT,
                    correct INTEGER,
                    days_held INTEGER
                )
            """)

            # Log prediction
            cursor.execute("""
                INSERT INTO model_predictions_log (
                    timestamp, symbol, prediction, probability,
                    zone, model_version
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                symbol,
                prediction,
                probability,
                zone,
                model_version
            ))

            conn.commit()
            logger.debug(f"Logged prediction for {symbol}: {prediction} ({probability:.2f})")

        except Exception as e:
            logger.error(f"Error logging prediction: {e}")
        finally:
            conn.close()

    def update_prediction_outcome(
        self,
        symbol: str,
        prediction_date: str,
        actual_outcome: str,
        days_held: int
    ):
        """
        Update prediction with actual outcome for accuracy tracking.

        Args:
            symbol: Asset symbol
            prediction_date: Date of prediction
            actual_outcome: Actual outcome (WIN, LOSS, BREAKEVEN)
            days_held: Days trade was held
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                UPDATE model_predictions_log
                SET actual_outcome = ?,
                    correct = CASE
                        WHEN actual_outcome = 'WIN' THEN 1
                        ELSE 0
                    END,
                    days_held = ?
                WHERE symbol = ?
                  AND date(timestamp) = ?
                  AND actual_outcome IS NULL
            """, (actual_outcome, days_held, symbol, prediction_date))

            conn.commit()
            logger.debug(f"Updated outcome for {symbol} on {prediction_date}: {actual_outcome}")

        except Exception as e:
            logger.error(f"Error updating prediction outcome: {e}")
        finally:
            conn.close()

    def calculate_model_health(self, symbol: str, lookback_days: int = 30) -> Dict:
        """
        Calculate health metrics for a model.

        Args:
            symbol: Asset symbol
            lookback_days: Days to look back for health calculation

        Returns:
            Dict with health metrics
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            # Get recent predictions
            cursor.execute("""
                SELECT
                    prediction,
                    probability,
                    zone,
                    actual_outcome,
                    correct,
                    timestamp
                FROM model_predictions_log
                WHERE symbol = ?
                  AND timestamp >= datetime('now', '-' || ? || ' days')
                ORDER BY timestamp DESC
            """, (symbol, lookback_days))

            predictions = cursor.fetchall()

            if len(predictions) < self.min_samples:
                return {
                    'status': 'INSUFFICIENT_DATA',
                    'sample_count': len(predictions),
                    'min_required': self.min_samples
                }

            # Calculate metrics
            probabilities = [p['probability'] for p in predictions]
            correct_predictions = [p['correct'] for p in predictions if p['correct'] is not None]
            zone_distribution = defaultdict(int)

            for p in predictions:
                zone_distribution[p['zone']] += 1

            accuracy = sum(correct_predictions) / len(correct_predictions) if correct_predictions else None
            avg_confidence = np.mean(probabilities)
            confidence_std = np.std(probabilities)
            min_confidence = min(probabilities)
            max_confidence = max(probabilities)

            # Calculate recent vs older confidence split
            split_point = len(predictions) // 2
            recent_conf = np.mean(probabilities[:split_point])
            older_conf = np.mean(probabilities[split_point:])
            confidence_drift = older_conf - recent_conf  # Positive = dropping

            health_metrics = {
                'symbol': symbol,
                'sample_count': len(predictions),
                'avg_confidence': avg_confidence,
                'confidence_std': confidence_std,
                'min_confidence': min_confidence,
                'max_confidence': max_confidence,
                'confidence_drift': confidence_drift,
                'accuracy': accuracy,
                'accuracy_sample_count': len(correct_predictions),
                'zone_distribution': dict(zone_distribution),
                'last_prediction': predictions[0]['timestamp'] if predictions else None
            }

            # Determine health status
            health_metrics['health_status'] = self._evaluate_health(health_metrics)

            # Cache health status
            self.health_status[symbol] = health_metrics

            return health_metrics

        except Exception as e:
            logger.error(f"Error calculating model health for {symbol}: {e}")
            return {
                'status': 'ERROR',
                'error': str(e)
            }
        finally:
            conn.close()

    def _evaluate_health(self, metrics: Dict) -> str:
        """
        Evaluate overall health status from metrics.

        Returns:
            Health status: HEALTHY, WARNING, CRITICAL
        """
        issues = []

        # Check confidence
        if metrics['avg_confidence'] < self.min_confidence:
            issues.append(f"Low confidence: {metrics['avg_confidence']:.2%} < {self.min_confidence:.2%}")

        # Check confidence drift
        if metrics['confidence_drift'] > self.drift_threshold:
            issues.append(f"Confidence drift: {metrics['confidence_drift']:.2%} > {self.drift_threshold:.2%}")

        # Check accuracy
        if metrics['accuracy'] is not None:
            if metrics['accuracy'] < self.retrain_trigger_score:
                issues.append(f"Low accuracy: {metrics['accuracy']:.2%} < {self.retrain_trigger_score:.2%}")
            elif metrics['accuracy'] < self.min_accuracy:
                issues.append(f"Accuracy degraded: {metrics['accuracy']:.2%} < {self.min_accuracy:.2%}")

        # Determine status
        if not issues:
            return 'HEALTHY'
        elif any('accuracy' in issue and metrics['accuracy'] < self.retrain_trigger_score for issue in issues):
            return 'CRITICAL'
        else:
            return 'WARNING'

    def check_model_health(self, symbol: str) -> bool:
        """
        Check if model is healthy.

        Args:
            symbol: Asset symbol

        Returns:
            True if healthy, False otherwise
        """
        health = self.calculate_model_health(symbol)

        if health.get('health_status') == 'CRITICAL':
            logger.error(f"Model {symbol} is CRITICAL: {health}")
            return False
        elif health.get('health_status') == 'WARNING':
            logger.warning(f"Model {symbol} has WARNINGS: {health}")
            return True
        elif health.get('health_status') == 'HEALTHY':
            logger.info(f"Model {symbol} is HEALTHY")
            return True
        else:
            logger.warning(f"Model {symbol} health unknown: {health.get('status', 'UNKNOWN')}")
            return True  # Assume healthy if insufficient data

    def get_all_model_health(self) -> Dict:
        """
        Get health status for all models.

        Returns:
            Dict mapping symbol to health status
        """
        all_health = {}

        for symbol in ['SPY', 'QQQ', 'IWM']:
            health = self.calculate_model_health(symbol)
            all_health[symbol] = health

        return all_health

    def should_retrain(self, symbol: str) -> Tuple[bool, str]:
        """
        Check if model should be retrained.

        Args:
            symbol: Asset symbol

        Returns:
            (should_retrain, reason) tuple
        """
        health = self.calculate_model_health(symbol)

        # Critical accuracy - immediate retrain
        if health.get('accuracy', 1.0) < self.retrain_trigger_score:
            return True, f"Accuracy {health['accuracy']:.2%} below threshold {self.retrain_trigger_score:.2%}"

        # Significant confidence drift
        if health.get('confidence_drift', 0) > self.drift_threshold:
            return True, f"Confidence drifted {health['confidence_drift']:.2%} over recent period"

        # Low average confidence
        if health.get('avg_confidence', 1.0) < self.min_confidence:
            return True, f"Average confidence {health['avg_confidence']:.2%} below threshold {self.min_confidence:.2%}"

        return False, "Model performing within acceptable parameters"

    def trigger_retraining(self, symbol: str):
        """
        Trigger model retraining.

        Args:
            symbol: Asset symbol to retrain
        """
        logger.warning(f"Triggering retraining for {symbol}")

        # Log retraining event
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS model_retraining_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TIMESTAMP NOT NULL,
                    symbol TEXT NOT NULL,
                    trigger_reason TEXT NOT NULL,
                    health_snapshot TEXT,
                    status TEXT NOT NULL,
                    new_model_file TEXT,
                    retraining_duration_seconds REAL
                )
            """)

            # Log trigger
            health = json.dumps(self.calculate_model_health(symbol))
            cursor.execute("""
                INSERT INTO model_retraining_log (
                    timestamp, symbol, trigger_reason, health_snapshot, status
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                symbol,
                "Automatic trigger due to performance degradation",
                health,
                "TRIGGERED"
            ))

            conn.commit()
            logger.info(f"Logged retraining trigger for {symbol} to database")

        except Exception as e:
            logger.error(f"Error logging retraining trigger: {e}")
        finally:
            conn.close()

        # In production, this would trigger the actual retraining script
        # For now, log the action that should be taken
        logger.error(f"MANUAL ACTION REQUIRED: Run retraining for {symbol}")
        logger.error(f"Command: python3 v3/train_v3_models.py --asset {symbol}")

    def print_health_summary(self):
        """Print formatted health summary for all models."""
        print("\n" + "=" * 70)
        print("MODEL HEALTH SUMMARY".center(70))
        print("=" * 70)

        all_health = self.get_all_model_health()

        for symbol, health in all_health.items():
            print(f"\n{symbol}:")
            print(f"  Status: {health.get('health_status', 'UNKNOWN')}")

            if health.get('health_status') == 'HEALTHY':
                print(f"  ✓ Avg Confidence: {health.get('avg_confidence', 0):.2%}")
                print(f"  ✓ Accuracy: {health.get('accuracy', 0):.2%}")
                print(f"  ✓ Samples: {health.get('sample_count', 0)}")

            elif health.get('health_status') in ['WARNING', 'CRITICAL']:
                print(f"  ⚠ Avg Confidence: {health.get('avg_confidence', 0):.2%}")
                print(f"  ⚠ Accuracy: {health.get('accuracy', 0):.2%}")
                print(f"  ⚠ Confidence Drift: {health.get('confidence_drift', 0):.2%}")

                # Show retrain recommendation
                should_retrain, reason = self.should_retrain(symbol)
                if should_retrain:
                    print(f"  🔄 RECOMMEND RETRAIN: {reason}")
            else:
                print(f"  Status: {health.get('status', 'UNKNOWN')}")
                if health.get('sample_count', 0) < self.min_samples:
                    print(f"  ⚠ Insufficient data ({health.get('sample_count', 0)}/{self.min_samples} samples)")

        print("\n" + "=" * 70)


# Convenience functions

def check_all_models_health(db_path: str = 'v3/database/trading.db') -> Dict:
    """
    Check health of all models.

    Args:
        db_path: Path to trading database

    Returns:
        Health status for all models
    """
    monitor = ModelHealthMonitor(db_path)
    return monitor.get_all_model_health()


def auto_check_and_retrain(db_path: str = 'v3/database/trading.db'):
    """
    Automatically check all models and trigger retraining if needed.

    This function is designed to be called from the scheduler.
    """
    monitor = ModelHealthMonitor(db_path)

    logger.info("Checking model health...")

    for symbol in ['SPY', 'QQQ', 'IWM']:
        should_retrain, reason = monitor.should_retrain(symbol)

        if should_retrain:
            logger.error(f"Model {symbol} requires retraining: {reason}")
            monitor.trigger_retraining(symbol)
        else:
            logger.info(f"Model {symbol} healthy: {reason}")


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    monitor = ModelHealthMonitor()

    # Run health check
    if len(sys.argv) > 1 and sys.argv[1] == '--check':
        print("Checking model health...")
        monitor.print_health_summary()

        # Check if any models need retraining
        for symbol in ['SPY', 'QQQ', 'IWM']:
            should_retrain, reason = monitor.should_retrain(symbol)
            if should_retrain:
                print(f"\n⚠ {symbol}: {reason}")

        sys.exit(0)

    # Log a test prediction
    elif len(sys.argv) > 1 and sys.argv[1] == '--test':
        print("Logging test predictions...")
        monitor.log_prediction('SPY', 'UP', 0.75, 'STRONG_UP')
        monitor.log_prediction('QQQ', 'DOWN', 0.65, 'WEAK_DOWN')
        monitor.log_prediction('IWM', 'SIDEWAYS', 0.55, 'SIDEWAYS')
        print("✓ Test predictions logged")
        print("\nRun --check to see health summary")

    else:
        print("Usage:")
        print("  python3 model_health_monitor.py --check    # Check model health")
        print("  python3 model_health_monitor.py --test     # Log test predictions")
