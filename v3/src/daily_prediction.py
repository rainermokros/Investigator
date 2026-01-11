#!/usr/bin/env python3
"""
V3 Daily Prediction Script

Generates daily predictions for all assets using V3 trained models.
Saves predictions to V3 database for tracking and trading decisions.

Usage:
    python3 v3/src/daily_prediction.py
    python3 v3/src/daily_prediction.py --asset QQQ
"""

import argparse
import logging
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
import pandas as pd

# Add v3/src to path
sys.path.insert(0, str(Path(__file__).parent))

from model_engine import load_v3_models, predict_v3, get_latest_features

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class DailyPrediction:
    """
    Daily prediction generator for V3 trading system.
    """

    def __init__(self, db_path='v3/database/trading.db'):
        """
        Initialize daily prediction system.

        Args:
            db_path: Path to V3 database
        """
        self.db_path = db_path

        logger.info("="*70)
        logger.info("V3 Daily Prediction System")
        logger.info("="*70)
        logger.info(f"Database: {self.db_path}")
        logger.info(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    def load_models(self):
        """
        Load V3 models for all assets.

        Returns:
            Dictionary of model data
        """
        logger.info("\nLoading V3 models...")
        models = load_v3_models()

        loaded = [k for k, v in models.items() if v is not None]
        if loaded:
            logger.info(f"✓ Loaded models: {', '.join(loaded)}")
        else:
            logger.error("✗ No models loaded!")

        return models

    def get_features(self):
        """
        Load latest features for prediction.

        Returns:
            DataFrame with latest features
        """
        logger.info("\nLoading latest features...")
        features = get_latest_features()

        if features is not None:
            logger.info(f"✓ Features loaded from {features.index[0]}")
        else:
            logger.error("✗ Failed to load features")

        return features

    def generate_predictions(self, assets, features, models):
        """
        Generate predictions for specified assets.

        Args:
            assets: List of assets to predict
            features: Feature DataFrame
            models: Loaded V3 models

        Returns:
            Dictionary of predictions
        """
        logger.info("\nGenerating predictions...")

        predictions = {}
        for asset in assets:
            asset = asset.upper()
            if asset not in models or models[asset] is None:
                logger.warning(f"✗ No model for {asset}, skipping")
                continue

            prediction = predict_v3(asset, features, models)
            if prediction:
                predictions[asset] = prediction
                logger.info(f"✓ {asset}: {prediction['zone']} ({prediction['prob_up']:.3f})")

        return predictions

    def save_predictions(self, predictions):
        """
        Save predictions to V3 database.

        Args:
            predictions: Dictionary of predictions

        Returns:
            True if successful
        """
        logger.info("\nSaving predictions to database...")

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Get current date/time
            prediction_date = datetime.now().strftime('%Y-%m-%d')
            prediction_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

            for asset, pred in predictions.items():
                # Map to existing schema (include asset in notes field)
                cursor.execute('''
                    INSERT INTO model_predictions
                    (timestamp, date, zone, action, probability, confidence,
                     primary_model_used, final_prediction, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    prediction_time,
                    prediction_date,
                    pred['zone'],
                    pred['action'],
                    pred['prob_up'],  # probability of UP
                    pred['model_accuracy'],  # use model accuracy as confidence
                    f"{asset}_regime_model",
                    pred['prediction_name'],  # UP/DOWN
                    f"asset={asset}, should_trade={pred['should_trade']}, prob_down={pred['prob_down']:.3f}"
                ))

            conn.commit()
            conn.close()

            logger.info(f"✓ Saved {len(predictions)} predictions to database")
            return True

        except Exception as e:
            logger.error(f"✗ Error saving predictions: {e}")
            return False

    def print_summary(self, predictions):
        """
        Print summary of predictions.

        Args:
            predictions: Dictionary of predictions
        """
        logger.info("\n" + "="*70)
        logger.info("PREDICTION SUMMARY")
        logger.info("="*70)

        for asset, pred in predictions.items():
            trade_status = "TRADE" if pred['should_trade'] else "NO TRADE"
            logger.info(f"\n{asset}:")
            logger.info(f"  Zone: {pred['zone']}")
            logger.info(f"  Action: {pred['action']}")
            logger.info(f"  Probability: UP={pred['prob_up']:.1%} DOWN={pred['prob_down']:.1%}")
            logger.info(f"  Status: {trade_status}")
            logger.info(f"  Model Accuracy: {pred['model_accuracy']:.1%}")

        logger.info("\n" + "="*70)

    def run(self, assets=None):
        """
        Run complete daily prediction workflow.

        Args:
            assets: List of assets to predict (default: all SPY, QQQ, IWM)

        Returns:
            Dictionary of predictions or None if failed
        """
        if assets is None:
            assets = ['SPY', 'QQQ', 'IWM']

        try:
            # 1. Load models
            models = self.load_models()
            if not any(models.values()):
                logger.error("✗ No models available")
                return None

            # 2. Load features
            features = self.get_features()
            if features is None:
                logger.error("✗ No features available")
                return None

            # 3. Generate predictions
            predictions = self.generate_predictions(assets, features, models)
            if not predictions:
                logger.error("✗ No predictions generated")
                return None

            # 4. Save to database
            self.save_predictions(predictions)

            # 5. Print summary
            self.print_summary(predictions)

            logger.info("\n✓ Daily prediction complete")
            return predictions

        except Exception as e:
            logger.error(f"✗ Daily prediction failed: {e}")
            import traceback
            traceback.print_exc()
            return None


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Generate daily V3 predictions'
    )
    parser.add_argument(
        '--asset',
        type=str,
        choices=['SPY', 'QQQ', 'IWM'],
        help='Predict specific asset (default: all)'
    )
    parser.add_argument(
        '--db-path',
        type=str,
        default='v3/database/trading.db',
        help='Path to V3 database'
    )

    args = parser.parse_args()

    # Determine which assets to predict
    assets = [args.asset] if args.asset else ['SPY', 'QQQ', 'IWM']

    # Run prediction
    predictor = DailyPrediction(db_path=args.db_path)
    predictions = predictor.run(assets)

    if predictions:
        logger.info(f"\n✓ Success: {len(predictions)} predictions generated")
        return 0
    else:
        logger.error(f"\n✗ Failed: No predictions generated")
        return 1


if __name__ == '__main__':
    sys.exit(main())
