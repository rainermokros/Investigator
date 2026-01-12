#!/usr/bin/env python3
"""
V4 Model Evaluation and Backtesting Metrics

Comprehensive evaluation of the hierarchical prediction models including:
- Accuracy, Precision, Recall, F1-score
- Confusion matrices with detailed analysis
- Per-class performance metrics
- Feature importance

Usage:
    # Evaluate all models
    python3 v4/scripts/evaluate_models.py

    # Specific symbols
    python3 v4/scripts/evaluate_models.py --symbols SPY QQQ
"""

import sys
import argparse
import pandas as pd
import numpy as np
import joblib
from pathlib import Path
from datetime import datetime
from sklearn.metrics import (
    classification_report, confusion_matrix,
    accuracy_score, precision_score, recall_score, f1_score
)
import warnings
warnings.filterwarnings('ignore')

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class ModelEvaluator:
    """Evaluate trained models with comprehensive metrics."""

    def __init__(self, model_dir='v4/models', feature_dir='v4/data/hierarchical',
                 output_dir='v4/data/evaluation'):
        self.model_dir = Path(model_dir)
        self.feature_dir = Path(feature_dir)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True, parents=True)

    def load_model_and_data(self, symbol):
        """Load model and test data."""
        # Load regime model
        regime_model_file = self.model_dir / f"{symbol.lower()}_regime_model.pkl"
        strategy_model_file = self.model_dir / f"{symbol.lower()}_strategy_model.pkl"

        if not regime_model_file.exists() or not strategy_model_file.exists():
            return None, None, None

        regime_model_data = joblib.load(regime_model_file)
        strategy_model_data = joblib.load(strategy_model_file)

        # Load test data
        feature_file = self.feature_dir / f"{symbol.lower()}_hierarchical_features.parquet"
        if not feature_file.exists():
            return regime_model_data, strategy_model_data, None

        df = pd.read_parquet(feature_file)

        return regime_model_data, strategy_model_data, df

    def evaluate_regime_model(self, symbol, regime_model_data, df):
        """Evaluate regime classification model."""
        print(f"\n{'='*70}")
        print(f"REGIME MODEL EVALUATION - {symbol}")
        print(f"{'='*70}")

        # Prepare data
        regime_cols = [col for col in df.columns if col.endswith('_mean') or col.endswith('_std')
                      or col.endswith('_min') or col.endswith('_max') or col.endswith('_trend')]

        X = df[regime_cols].copy()
        y = df['regime_target'].copy()

        # Remove NaN
        valid_idx = X.notna().all(axis=1)
        X = X[valid_idx]
        y = y[valid_idx]

        # Time-series split (use last 20% for testing)
        split_idx = int(len(X) * 0.8)
        X_test = X.iloc[split_idx:]
        y_test = y.iloc[split_idx:]

        # Get label info
        unique_classes = regime_model_data['unique_classes']
        label_map = regime_model_data['label_map']

        # Remap test labels
        y_test_remapped = y_test.map(label_map)

        # Predict
        model = regime_model_data['model']
        y_pred_remapped = model.predict(X_test)

        # Remap predictions back
        reverse_map = regime_model_data['reverse_map']
        y_pred = pd.Series(y_pred_remapped).map(reverse_map).values

        # Calculate metrics
        accuracy = accuracy_score(y_test, y_pred)

        print(f"\nTest Set Size: {len(y_test)}")
        print(f"Accuracy: {accuracy*100:.1f}%")

        # Per-class metrics
        print(f"\nPer-Class Metrics:")
        print(f"{'Regime':<15} {'Precision':>10} {'Recall':>10} {'F1-Score':>10} {'Support':>10}")
        print("-" * 60)

        report = classification_report(y_test, y_pred, output_dict=True, zero_division=0)

        for i, label in enumerate(regime_model_data['label_names']):
            if label in report:
                metrics = report[label]
                precision = metrics.get('precision', 0)
                recall = metrics.get('recall', 0)
                f1 = metrics.get('f1-score', 0)
                support = metrics.get('support', 0)

                print(f"{label:<15} {precision:>10.3f} {recall:>10.3f} {f1:>10.3f} {support:>10.0f}")

        # Macro averages
        macro_avg = report['macro avg']
        print(f"\nMacro Average:  {macro_avg['precision']:.3f}    {macro_avg['recall']:.3f}    {macro_avg['f1-score']:.3f}")

        # Weighted averages
        weighted_avg = report['weighted avg']
        print(f"Weighted Avg:   {weighted_avg['precision']:.3f}    {weighted_avg['recall']:.3f}    {weighted_avg['f1-score']:.3f}")

        # Confusion matrix
        cm = confusion_matrix(y_test, y_pred, labels=unique_classes)

        print(f"\nConfusion Matrix:")
        print(f"Actual \\ Predicted  {'   '.join([l[:3] for l in [regime_model_data['label_names'][i] for i in unique_classes]])}")
        for idx, i in enumerate(unique_classes):
            label = regime_model_data['label_names'][i]
            row = cm[idx]
            print(f"{label:<15}  {' '.join([f'{x:4}' for x in row])}")

        return {
            'accuracy': accuracy,
            'report': report,
            'confusion_matrix': cm
        }

    def evaluate_strategy_model(self, symbol, strategy_model_data, df):
        """Evaluate strategy prediction model."""
        print(f"\n{'='*70}")
        print(f"STRATEGY MODEL EVALUATION - {symbol}")
        print(f"{'='*70}")

        # Prepare data
        shortterm_cols = [col for col in df.columns if col.endswith('_latest') or col.endswith('_momentum_5')
                         or col.endswith('_momentum_10')]

        regime_cols = [col for col in df.columns if col.endswith('_mean') or col.endswith('_std')
                      or col.endswith('_min') or col.endswith('_max') or col.endswith('_trend')]

        X_regime = df[regime_cols].copy()
        X_shortterm = df[shortterm_cols].copy()
        y = df['strategy_target'].copy()

        # Generate regime probabilities
        regime_model_data = joblib.load(self.model_dir / f"{symbol.lower()}_regime_model.pkl")
        regime_model = regime_model_data['model']
        unique_classes = regime_model_data['unique_classes']

        regime_probs = regime_model.predict_proba(X_regime.fillna(0))

        # Map to 6-class probs
        full_probs = np.zeros((len(df), 6))
        for i, class_idx in enumerate(unique_classes):
            full_probs[:, class_idx] = regime_probs[:, i]

        regime_prob_df = pd.DataFrame(full_probs, columns=[f'regime_prob_{i}' for i in range(6)], index=df.index)

        # Combine features
        X = pd.concat([X_shortterm, regime_prob_df], axis=1)

        # Remove NaN
        valid_idx = X.notna().all(axis=1)
        X = X[valid_idx]
        y = y[valid_idx]

        # Time-series split
        split_idx = int(len(X) * 0.8)
        X_test = X.iloc[split_idx:]
        y_test = y.iloc[split_idx:]

        # Predict
        model = strategy_model_data['model']
        y_pred = model.predict(X_test)

        # Calculate metrics
        accuracy = accuracy_score(y_test, y_pred)
        precision = precision_score(y_test, y_pred, average='weighted', zero_division=0)
        recall = recall_score(y_test, y_pred, average='weighted', zero_division=0)
        f1 = f1_score(y_test, y_pred, average='weighted', zero_division=0)

        print(f"\nTest Set Size: {len(y_test)}")
        print(f"Accuracy: {accuracy*100:.1f}%")
        print(f"Precision (weighted): {precision:.3f}")
        print(f"Recall (weighted): {recall:.3f}")
        print(f"F1-Score (weighted): {f1:.3f}")

        # Per-class metrics
        print(f"\nPer-Class Metrics:")
        print(f"{'Strategy':<15} {'Precision':>10} {'Recall':>10} {'F1-Score':>10} {'Support':>10}")
        print("-" * 60)

        report = classification_report(y_test, y_pred, output_dict=True, zero_division=0)

        for label in strategy_model_data['label_names']:
            if label in report:
                metrics = report[label]
                precision = metrics.get('precision', 0)
                recall = metrics.get('recall', 0)
                f1 = metrics.get('f1-score', 0)
                support = metrics.get('support', 0)

                print(f"{label:<15} {precision:>10.3f} {recall:>10.3f} {f1:>10.3f} {support:>10.0f}")

        # Confusion matrix
        cm = confusion_matrix(y_test, y_pred)

        print(f"\nConfusion Matrix:")
        print(f"Actual \\ Predicted  {'   '.join([l[:3] for l in strategy_model_data['label_names']])}")
        for idx, label in enumerate(strategy_model_data['label_names']):
            print(f"{label:<15}  {' '.join([f'{x:4}' for x in cm[idx]])}")

        # Feature importance
        importance = strategy_model_data['feature_importance']
        regime_features = [f for f in importance['feature'].values if f.startswith('regime_prob_')]

        print(f"\nRegime Feature Importance:")
        for feat in regime_features:
            imp = importance[importance['feature'] == feat]['importance'].values[0]
            if imp > 0:
                print(f"  {feat}: {imp:.4f}")

        return {
            'accuracy': accuracy,
            'precision': precision,
            'recall': recall,
            'f1_score': f1,
            'report': report,
            'confusion_matrix': cm
        }

    def evaluate_all(self, symbols=None):
        """Evaluate all models."""
        print("="*70)
        print("V4 MODEL EVALUATION AND BACKTESTING METRICS")
        print("="*70)
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM']

        results = {}

        for symbol in symbols:
            print(f"\n\n{'#'*70}")
            print(f"# {symbol}")
            print(f"{'#'*70}")

            regime_model_data, strategy_model_data, df = self.load_model_and_data(symbol)

            if df is None:
                print(f"✗ No data found for {symbol}")
                continue

            # Evaluate regime model
            regime_metrics = self.evaluate_regime_model(symbol, regime_model_data, df)

            # Evaluate strategy model
            strategy_metrics = self.evaluate_strategy_model(symbol, strategy_model_data, df)

            results[symbol] = {
                'regime': regime_metrics,
                'strategy': strategy_metrics
            }

        # Summary comparison
        self.print_summary(results)

        # Save results
        self.save_results(results)

        return results

    def print_summary(self, results):
        """Print summary comparison across symbols."""
        print(f"\n\n{'='*70}")
        print("SUMMARY COMPARISON")
        print(f"{'='*70}")

        print(f"\nRegime Model Accuracy:")
        print(f"{'Symbol':<10} {'Accuracy':>12} {'Test Samples':>15}")
        print("-" * 40)
        for symbol, data in results.items():
            acc = data['regime']['accuracy']
            samples = data['regime']['report']['macro avg']['support']
            print(f"{symbol:<10} {acc*100:>11.1f}% {samples:>15.0f}")

        print(f"\nStrategy Model Accuracy:")
        print(f"{'Symbol':<10} {'Accuracy':>12} {'Precision':>12} {'Recall':>12} {'F1-Score':>12}")
        print("-" * 60)
        for symbol, data in results.items():
            acc = data['strategy']['accuracy']
            prec = data['strategy']['precision']
            rec = data['strategy']['recall']
            f1 = data['strategy']['f1_score']
            print(f"{symbol:<10} {acc*100:>11.1f}% {prec:>12.3f} {rec:>12.3f} {f1:>12.3f}")

    def save_results(self, results):
        """Save evaluation results to file."""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_file = self.output_dir / f"evaluation_{timestamp}.txt"

        with open(output_file, 'w') as f:
            f.write("V4 MODEL EVALUATION RESULTS\n")
            f.write("="*70 + "\n")
            f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

            for symbol, data in results.items():
                f.write(f"\n{symbol}\n")
                f.write("-"*70 + "\n")

                f.write("\nREGIME MODEL:\n")
                f.write(f"  Accuracy: {data['regime']['accuracy']*100:.1f}%\n")

                f.write("\nSTRATEGY MODEL:\n")
                f.write(f"  Accuracy: {data['strategy']['accuracy']*100:.1f}%\n")
                f.write(f"  Precision: {data['strategy']['precision']:.3f}\n")
                f.write(f"  Recall: {data['strategy']['recall']:.3f}\n")
                f.write(f"  F1-Score: {data['strategy']['f1_score']:.3f}\n")

        print(f"\n✓ Results saved: {output_file}")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='V4 Model Evaluation and Backtesting Metrics'
    )

    parser.add_argument(
        '--symbols',
        nargs='+',
        default=['SPY', 'QQQ', 'IWM'],
        help='Symbols to evaluate (default: SPY QQQ IWM)'
    )

    parser.add_argument(
        '--model-dir',
        type=str,
        default='v4/models',
        help='Model directory'
    )

    parser.add_argument(
        '--feature-dir',
        type=str,
        default='v4/data/hierarchical',
        help='Feature directory'
    )

    args = parser.parse_args()

    # Create evaluator
    evaluator = ModelEvaluator(
        model_dir=args.model_dir,
        feature_dir=args.feature_dir
    )

    # Evaluate
    results = evaluator.evaluate_all(symbols=args.symbols)

    if results:
        print("\n" + "="*70)
        print("✓ EVALUATION COMPLETE")
        print("="*70)
        sys.exit(0)
    else:
        print("\n✗ Evaluation failed")
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
