#!/usr/bin/env python3
"""
V4 Model Prediction Script

Runs the 3 binary prediction models (SPY, QQQ, IWM) on refreshed data.
This should be run after refresh_market_data.py at 8:35 AM ET.

Usage:
    # Run predictions for all models
    python3 v4/scripts/run_model_predictions.py

    # Run specific model only
    python3 v4/scripts/run_model_predictions.py --symbol SPY

    # Verbose output
    python3 v4/scripts/run_model_predictions.py --verbose

This script:
1. Loads the latest market features
2. Runs binary prediction models for each ETF
3. Determines trading zone and action
4. Saves predictions to file
5. Displays recommendations
"""

import sys
import os
import joblib
import argparse
import pandas as pd
import numpy as np
from datetime import datetime
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class ModelPredictor:
    """Run binary prediction models for SPY, QQQ, IWM."""

    def __init__(self, data_dir='v4/data', model_dir='v4/models', symbols=None):
        self.data_dir = Path(data_dir)
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(exist_ok=True)

        self.symbols = symbols or ['SPY', 'QQQ', 'IWM']
        self.predictions = {}

    def load_model(self, symbol):
        """
        Load trained model for a symbol.

        Args:
            symbol: Stock symbol (SPY, QQQ, IWM)

        Returns:
            Dictionary with model, feature_names, label_names
        """
        model_path = self.model_dir / f"{symbol.lower()}_binary_model.pkl"

        if not model_path.exists():
            print(f"  ⚠ Model not found: {model_path}")
            return None

        try:
            model_data = joblib.load(model_path)
            print(f"  ✓ Model loaded: {model_path}")
            return model_data

        except Exception as e:
            print(f"  ✗ Error loading model: {e}")
            return None

    def load_features(self, symbol):
        """
        Load latest features for a symbol.

        Args:
            symbol: Stock symbol

        Returns:
            DataFrame with latest features
        """
        feature_path = self.data_dir / f"{symbol}_features_latest.parquet"

        if not feature_path.exists():
            print(f"  ⚠ Features not found: {feature_path}")
            print(f"    Run: python3 v4/scripts/refresh_market_data.py --symbol {symbol}")
            return None

        try:
            df = pd.read_parquet(feature_path)
            print(f"  ✓ Features loaded: {len(df)} rows")
            return df

        except Exception as e:
            print(f"  ✗ Error loading features: {e}")
            return None

    def prepare_features(self, df, model_data):
        """
        Align features with model requirements.

        Args:
            df: DataFrame with all features
            model_data: Model data with feature_names

        Returns:
            DataFrame with aligned features
        """
        feature_names = model_data['feature_names']

        # Check for missing features
        missing_features = set(feature_names) - set(df.columns)
        if missing_features:
            print(f"  ⚠ Missing {len(missing_features)} features, filling with 0")
            for feat in missing_features:
                df[feat] = 0.0

        # Check for extra features
        extra_features = set(df.columns) - set(feature_names)
        if extra_features:
            print(f"  ⚠ Ignoring {len(extra_features)} extra features")

        # Select and order features
        X = df[feature_names].iloc[[-1]]  # Most recent row

        print(f"  ✓ Feature shape: {X.shape}")
        return X

    def make_prediction(self, symbol, verbose=False):
        """
        Make prediction for a symbol.

        Args:
            symbol: Stock symbol
            verbose: Show detailed output

        Returns:
            Dictionary with prediction results
        """
        print("\n" + "="*70)
        print(f"MODEL PREDICTION - {symbol}")
        print("="*70)

        # Load model
        model_data = self.load_model(symbol)

        if model_data is None:
            return {
                'symbol': symbol,
                'success': False,
                'error': 'Model not found'
            }

        model = model_data['model']
        label_names = model_data['label_names']

        if verbose:
            print(f"\nModel Info:")
            print(f"  Type: {type(model).__name__}")
            print(f"  Classes: {label_names}")

        # Load features
        df = self.load_features(symbol)

        if df is None:
            return {
                'symbol': symbol,
                'success': False,
                'error': 'Features not found'
            }

        # Prepare features
        X = self.prepare_features(df, model_data)

        # Make prediction
        print(f"\nMaking prediction...")

        try:
            y_pred = model.predict(X)[0]
            y_proba = model.predict_proba(X)[0]

            prob_down = y_proba[0]
            prob_up = y_proba[1]

            print(f"  ✓ Prediction complete")
            print(f"  P(DOWN) = {prob_down*100:.1f}%")
            print(f"  P(UP) = {prob_up*100:.1f}%")

        except Exception as e:
            print(f"  ✗ Prediction error: {e}")
            return {
                'symbol': symbol,
                'success': False,
                'error': str(e)
            }

        # Determine zone and action
        result = self._determine_zone(symbol, prob_up, y_pred, label_names)

        # Add prediction data
        result.update({
            'success': True,
            'prob_down': prob_down,
            'prob_up': prob_up,
            'prediction': y_pred,
            'prediction_label': label_names[y_pred] if y_pred < len(label_names) else 'UNKNOWN',
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'data_date': df.index[-1].strftime('%Y-%m-%d')
        })

        return result

    def _determine_zone(self, symbol, prob_up, y_pred, label_names):
        """
        Determine trading zone and recommended action.

        Args:
            symbol: Stock symbol
            prob_up: Probability of UP movement
            y_pred: Predicted class
            label_names: Model label names

        Returns:
            Dictionary with zone, action, confidence, reason
        """
        print(f"\nDetermining trading zone...")

        if prob_up <= 0.3:
            zone = "STRONG_DOWN"
            action = "SELL_CALL"
            confidence = "HIGH"
            reason = f"Strong DOWN signal: UP probability {prob_up*100:.1f}% ≤ 30%"
            should_trade = True

        elif prob_up >= 0.7:
            zone = "STRONG_UP"
            action = "SELL_PUT"
            confidence = "HIGH"
            reason = f"Strong UP signal: UP probability {prob_up*100:.1f}% ≥ 70%"
            should_trade = True

        elif 0.4 <= prob_up <= 0.6:
            zone = "SIDEWAYS"
            action = "IRON_CONDOR"
            confidence = "HIGH"
            reason = f"SIDEWAYS zone: UP probability {prob_up*100:.1f}% in [40%, 60%]"
            should_trade = True

        else:
            # Low accuracy zones
            if 0.3 < prob_up < 0.4:
                zone = "WEAK_DOWN"
                confidence = "LOW"
                reason = f"Weak DOWN zone: UP probability {prob_up*100:.1f}% in (30%, 40%)"
            elif 0.6 < prob_up < 0.7:
                zone = "WEAK_UP"
                confidence = "LOW"
                reason = f"Weak UP zone: UP probability {prob_up*100:.1f}% in (60%, 70%)"

            action = "WAIT"
            should_trade = False

        print(f"  Zone: {zone}")
        print(f"  Action: {action}")
        print(f"  Confidence: {confidence}")
        print(f"  Trade: {'YES' if should_trade else 'NO'}")
        print(f"  Reason: {reason}")

        return {
            'symbol': symbol,
            'zone': zone,
            'action': action,
            'confidence': confidence,
            'should_trade': should_trade,
            'reason': reason
        }

    def predict_all(self, verbose=False):
        """
        Run predictions for all symbols.

        Args:
            verbose: Show detailed output

        Returns:
            Dictionary with all predictions
        """
        print("="*70)
        print("V4 MODEL PREDICTIONS")
        print("="*70)
        print(f"Symbols: {', '.join(self.symbols)}")
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        results = {}

        for symbol in self.symbols:
            result = self.make_prediction(symbol, verbose=verbose)
            results[symbol] = result

        # Summary
        self._print_summary(results)

        # Save predictions
        self._save_predictions(results)

        return results

    def _print_summary(self, results):
        """Print prediction summary."""
        print("\n" + "="*70)
        print("PREDICTION SUMMARY")
        print("="*70)

        tradable = [r for r in results.values() if r.get('should_trade', False)]
        not_tradable = [r for r in results.values() if not r.get('should_trade', False)]
        failed = [r for r in results.values() if not r.get('success', True)]

        print(f"\nTotal Symbols: {len(results)}")
        print(f"Trading Signals: {len(tradable)}")
        print(f"No Trade: {len(not_tradable)}")
        print(f"Failed: {len(failed)}")

        if tradable:
            print(f"\n✓ TRADABLE SIGNALS:")
            for r in tradable:
                print(f"  {r['symbol']}: {r['action']} ({r['confidence']})")
                print(f"    Zone: {r['zone']}")
                print(f"    P(UP): {r['prob_up']*100:.1f}%")

        if not_tradable:
            print(f"\n⚠ NO TRADE:")
            for r in not_tradable:
                if r.get('success'):
                    print(f"  {r['symbol']}: {r['zone']} zone ({r['confidence']})")

        if failed:
            print(f"\n✗ FAILED:")
            for r in failed:
                print(f"  {r['symbol']}: {r.get('error', 'Unknown error')}")

        print("\n" + "="*70)

    def _save_predictions(self, results):
        """Save predictions to file."""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = self.data_dir / f"predictions_{timestamp}.json"

        try:
            import json

            # Convert for JSON serialization
            results_json = {}
            for symbol, result in results.items():
                results_json[symbol] = {
                    k: v if not isinstance(v, (np.integer, np.floating))
                    else float(v)
                    for k, v in result.items()
                }

            with open(filename, 'w') as f:
                json.dump(results_json, f, indent=2)

            print(f"✓ Predictions saved: {filename}")

        except Exception as e:
            print(f"✗ Error saving predictions: {e}")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='V4 Model Predictions - Run binary models for SPY, QQQ, IWM'
    )

    parser.add_argument(
        '--symbols',
        nargs='+',
        default=['SPY', 'QQQ', 'IWM'],
        help='Symbols to predict (default: SPY QQQ IWM)'
    )

    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Show detailed output'
    )

    parser.add_argument(
        '--data-dir',
        type=str,
        default='v4/data',
        help='Data directory (default: v4/data)'
    )

    parser.add_argument(
        '--model-dir',
        type=str,
        default='v4/models',
        help='Model directory (default: v4/models)'
    )

    args = parser.parse_args()

    # Create predictor
    predictor = ModelPredictor(
        data_dir=args.data_dir,
        model_dir=args.model_dir,
        symbols=args.symbols
    )

    # Run predictions
    results = predictor.predict_all(verbose=args.verbose)

    # Exit with appropriate code
    success_count = sum(1 for r in results.values() if r.get('success', False))
    if success_count == len(results):
        print("\n✓ All predictions successful")
        sys.exit(0)
    elif success_count > 0:
        print(f"\n⚠ {success_count}/{len(results)} predictions successful")
        sys.exit(1)
    else:
        print("\n✗ All predictions failed")
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
