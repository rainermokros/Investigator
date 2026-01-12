#!/usr/bin/env python3
"""
V4 Hierarchical Model Training

Trains the 2-tier prediction system:
1. Regime Classifier: Predicts market regime (6 classes)
2. Strategy Predictor: Predicts best strategy (4 classes) using regime probabilities

This script:
1. Loads hierarchical features from build_hierarchical_features.py
2. Trains regime classifier (6 classes)
3. Generates regime probabilities for each sample
4. Trains strategy predictor with regime probs as features (4 classes)
5. Saves both models

Usage:
    # Train all models
    python3 v4/scripts/train_hierarchical_models.py

    # Train specific symbol
    python3 v4/scripts/train_hierarchical_models.py --symbols SPY QQQ
"""

import sys
import argparse
import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score, confusion_matrix
import joblib
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class HierarchicalModelTrainer:
    """Train 2-tier prediction system."""

    def __init__(self, feature_dir='v4/data/hierarchical', model_dir='v4/models'):
        self.feature_dir = Path(feature_dir)
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(exist_ok=True, parents=True)

        self.regime_labels = ['Bull Calm', 'Bull Volatile', 'Bear Calm', 'Bear Volatile', 'Range Calm', 'Range Volatile']
        self.strategy_labels = ['PUT Spread', 'CALL Spread', 'Iron Condor', 'Wait']

    def load_features(self, symbol):
        """Load hierarchical features for a symbol."""
        feature_file = self.feature_dir / f"{symbol.lower()}_hierarchical_features.parquet"

        if not feature_file.exists():
            print(f"✗ Feature file not found: {feature_file}")
            return None

        df = pd.read_parquet(feature_file)
        print(f"✓ Loaded features: {len(df)} samples, {df.shape[1]} columns")

        return df

    def prepare_regime_data(self, df):
        """Prepare data for regime classification."""
        # Separate regime features and targets
        regime_cols = [col for col in df.columns if col.endswith('_mean') or col.endswith('_std')
                      or col.endswith('_min') or col.endswith('_max') or col.endswith('_trend')]

        X = df[regime_cols].copy()
        y = df['regime_target'].copy()

        # Remove NaN values
        valid_idx = X.notna().all(axis=1)
        X = X[valid_idx]
        y = y[valid_idx]

        print(f"\nRegime features: {X.shape[1]}")
        print(f"Valid samples: {len(X)}")

        return X, y

    def prepare_strategy_data(self, df, regime_model_data):
        """Prepare data for strategy prediction with regime probabilities."""
        # Short-term features
        shortterm_cols = [col for col in df.columns if col.endswith('_latest') or col.endswith('_momentum_5')
                         or col.endswith('_momentum_10')]

        # Get regime features to predict regime probabilities
        regime_cols = [col for col in df.columns if col.endswith('_mean') or col.endswith('_std')
                      or col.endswith('_min') or col.endswith('_max') or col.endswith('_trend')]

        X_regime = df[regime_cols].copy()
        X_shortterm = df[shortterm_cols].copy()
        y = df['strategy_target'].copy()

        # Get regime model and metadata
        regime_model = regime_model_data['model']
        unique_classes = regime_model_data['unique_classes']
        reverse_map = regime_model_data['reverse_map']

        # Predict regime probabilities
        print("\nGenerating regime probabilities...")
        regime_probs = regime_model.predict_proba(X_regime.fillna(0))

        # Map probabilities back to original 6-class labels
        # Create 6-column array (for 6 regimes) filled with zeros
        full_probs = np.zeros((len(df), 6))

        # Fill in probabilities for classes that exist
        for i, class_idx in enumerate(unique_classes):
            full_probs[:, class_idx] = regime_probs[:, i]

        # Create regime probability features
        regime_prob_cols = [f'regime_prob_{i}' for i in range(6)]
        df_regime_probs = pd.DataFrame(full_probs, columns=regime_prob_cols, index=df.index)

        # Combine short-term features with regime probabilities
        X = pd.concat([X_shortterm, df_regime_probs], axis=1)

        # Remove NaN values
        valid_idx = X.notna().all(axis=1)
        X = X[valid_idx]
        y = y[valid_idx]

        print(f"Short-term features: {len(shortterm_cols)}")
        print(f"Regime probability features: 6")
        print(f"Total features: {X.shape[1]}")
        print(f"Valid samples: {len(X)}")

        return X, y

    def train_regime_model(self, symbol):
        """Train regime classifier."""
        print(f"\n{'='*70}")
        print(f"TRAINING REGIME MODEL FOR {symbol}")
        print(f"{'='*70}")

        # Load features
        df = self.load_features(symbol)
        if df is None:
            return None

        # Prepare data
        X, y = self.prepare_regime_data(df)

        if len(X) < 500:
            print(f"✗ Insufficient data: {len(X)} < 500")
            return None

        # Time-series split
        split_idx = int(len(X) * 0.8)

        X_train = X.iloc[:split_idx]
        y_train = y.iloc[:split_idx]
        X_test = X.iloc[split_idx:]
        y_test = y.iloc[split_idx:]

        print(f"\nTrain: {len(X_train)} samples")
        print(f"Test: {len(X_test)} samples")

        # Show class distribution
        print(f"\nTraining class distribution:")
        for i, label in enumerate(self.regime_labels):
            count = (y_train == i).sum()
            pct = count / len(y_train) * 100
            print(f"  {label:15} {count:5} ({pct:5.1f}%)")

        # Train model
        print(f"\nTraining XGBoost...")

        # Get actual classes present in data
        unique_classes = sorted(y_train.unique())
        num_classes = len(unique_classes)

        print(f"Classes present: {[self.regime_labels[i] for i in unique_classes]}")

        model = xgb.XGBClassifier(
            n_estimators=200,
            max_depth=4,
            learning_rate=0.05,
            min_child_weight=3,
            subsample=0.8,
            colsample_bytree=0.8,
            objective='multi:softprob',
            eval_metric='mlogloss',
            num_class=num_classes,
            random_state=42,
            n_jobs=-1
        )

        # Remap labels to consecutive integers
        label_map = {old: new for new, old in enumerate(unique_classes)}
        y_train_remapped = y_train.map(label_map)
        y_test_remapped = y_test.map(label_map)

        model.fit(X_train, y_train_remapped)
        y_pred_remapped = model.predict(X_test)

        # Remap predictions back to original labels
        reverse_map = {new: old for old, new in label_map.items()}
        y_pred = pd.Series(y_pred_remapped).map(reverse_map).values

        # Evaluate
        accuracy = accuracy_score(y_test, y_pred)

        print(f"\n✓ Test Accuracy: {accuracy*100:.1f}%")
        print(f"  Random baseline: {100/6:.1f}%")

        # Confusion matrix
        cm = confusion_matrix(y_test, y_pred, labels=unique_classes)
        print(f"\nConfusion Matrix:")
        print("                  Predicted ->")
        print(f"Actual            {'   '.join([self.regime_labels[i][:2] for i in unique_classes])}")
        for idx, i in enumerate(unique_classes):
            print(f"{self.regime_labels[i]:15}  {cm[idx]}")

        # Feature importance
        importance = model.feature_importances_
        feature_importance = pd.DataFrame({
            'feature': X.columns,
            'importance': importance
        }).sort_values('importance', ascending=False)

        print(f"\nTop 15 Features:")
        for idx, row in feature_importance.head(15).iterrows():
            print(f"  {row['feature']:40} {row['importance']:.4f}")

        # Save model
        model_path = self.model_dir / f"{symbol.lower()}_regime_model.pkl"

        model_data = {
            'model': model,
            'feature_names': X.columns.tolist(),
            'label_names': self.regime_labels,
            'label_map': label_map,  # Save mapping for inference
            'reverse_map': reverse_map,
            'unique_classes': unique_classes,
            'symbol': symbol,
            'trained_date': datetime.now().strftime('%Y-%m-%d'),
            'train_samples': len(X_train),
            'test_samples': len(X_test),
            'accuracy': accuracy,
            'feature_importance': feature_importance,
            'confusion_matrix': cm
        }

        joblib.dump(model_data, model_path)
        print(f"\n✓ Model saved: {model_path}")

        return model_data  # Return full model_data for strategy model

    def train_strategy_model(self, symbol, regime_model):
        """Train strategy predictor with regime probabilities."""
        print(f"\n{'='*70}")
        print(f"TRAINING STRATEGY MODEL FOR {symbol}")
        print(f"{'='*70}")

        # Load features
        df = self.load_features(symbol)
        if df is None:
            return None

        # Prepare data with regime probabilities
        X, y = self.prepare_strategy_data(df, regime_model)

        if len(X) < 500:
            print(f"✗ Insufficient data: {len(X)} < 500")
            return None

        # Time-series split
        split_idx = int(len(X) * 0.8)

        X_train = X.iloc[:split_idx]
        y_train = y.iloc[:split_idx]
        X_test = X.iloc[split_idx:]
        y_test = y.iloc[split_idx:]

        print(f"\nTrain: {len(X_train)} samples")
        print(f"Test: {len(X_test)} samples")

        # Show class distribution
        print(f"\nTraining class distribution:")
        for i, label in enumerate(self.strategy_labels):
            count = (y_train == i).sum()
            pct = count / len(y_train) * 100
            print(f"  {label:15} {count:5} ({pct:5.1f}%)")

        # Train model
        print(f"\nTraining XGBoost...")

        model = xgb.XGBClassifier(
            n_estimators=200,
            max_depth=4,
            learning_rate=0.05,
            min_child_weight=3,
            subsample=0.8,
            colsample_bytree=0.8,
            objective='multi:softprob',
            eval_metric='mlogloss',
            num_class=4,
            random_state=42,
            n_jobs=-1
        )

        model.fit(X_train, y_train)

        # Evaluate
        y_pred = model.predict(X_test)
        accuracy = accuracy_score(y_test, y_pred)

        print(f"\n✓ Test Accuracy: {accuracy*100:.1f}%")
        print(f"  Random baseline: {100/4:.1f}%")

        # Confusion matrix
        cm = confusion_matrix(y_test, y_pred)
        print(f"\nConfusion Matrix:")
        print("                  Predicted ->")
        print("Actual            PUT   CALL   IC   Wait")
        for i, label in enumerate(self.strategy_labels):
            print(f"{label:15}  {cm[i]}")

        # Feature importance
        importance = model.feature_importances_
        feature_importance = pd.DataFrame({
            'feature': X.columns,
            'importance': importance
        }).sort_values('importance', ascending=False)

        print(f"\nTop 15 Features:")
        for idx, row in feature_importance.head(15).iterrows():
            print(f"  {row['feature']:40} {row['importance']:.4f}")

        # Check regime features
        regime_features = [col for col in X.columns if col.startswith('regime_prob_')]
        print(f"\nRegime probability feature importance:")
        for feat in regime_features:
            imp = feature_importance[feature_importance['feature'] == feat]['importance'].values
            if len(imp) > 0:
                print(f"  {feat:40} {imp[0]:.4f}")

        # Save model
        model_path = self.model_dir / f"{symbol.lower()}_strategy_model.pkl"

        model_data = {
            'model': model,
            'feature_names': X.columns.tolist(),
            'label_names': self.strategy_labels,
            'symbol': symbol,
            'trained_date': datetime.now().strftime('%Y-%m-%d'),
            'train_samples': len(X_train),
            'test_samples': len(X_test),
            'accuracy': accuracy,
            'feature_importance': feature_importance,
            'confusion_matrix': cm
        }

        joblib.dump(model_data, model_path)
        print(f"\n✓ Model saved: {model_path}")

        return model

    def train_all(self, symbols=None):
        """Train both models for all symbols."""
        print("="*70)
        print("V4 HIERARCHICAL MODEL TRAINING")
        print("="*70)
        print(f"Symbols: {', '.join(symbols or ['SPY', 'QQQ', 'IWM'])}")
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM']

        results = {}

        for symbol in symbols:
            print(f"\n\n{'#'*70}")
            print(f"# {symbol}")
            print(f"{'#'*70}")

            # Train regime model
            regime_model = self.train_regime_model(symbol)

            if regime_model is None:
                results[symbol] = {'success': False}
                continue

            # Train strategy model
            strategy_model = self.train_strategy_model(symbol, regime_model)

            if strategy_model is None:
                results[symbol] = {'success': False}
                continue

            results[symbol] = {
                'success': True,
                'regime_model': regime_model,
                'strategy_model': strategy_model
            }

        # Summary
        print("\n\n" + "="*70)
        print("TRAINING SUMMARY")
        print("="*70)
        success_count = sum(1 for r in results.values() if r['success'])
        print(f"Symbols: {len(symbols)}")
        print(f"Successful: {success_count}")
        print(f"Failed: {len(symbols) - success_count}")
        print(f"Completed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*70)

        return success_count == len(symbols)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='V4 Hierarchical Model Training'
    )

    parser.add_argument(
        '--symbols',
        nargs='+',
        default=['SPY', 'QQQ', 'IWM'],
        help='Symbols to train (default: SPY QQQ IWM)'
    )

    parser.add_argument(
        '--feature-dir',
        type=str,
        default='v4/data/hierarchical',
        help='Feature directory'
    )

    parser.add_argument(
        '--model-dir',
        type=str,
        default='v4/models',
        help='Model directory'
    )

    args = parser.parse_args()

    # Create trainer
    trainer = HierarchicalModelTrainer(
        feature_dir=args.feature_dir,
        model_dir=args.model_dir
    )

    # Train models
    success = trainer.train_all(symbols=args.symbols)

    if success:
        print("\n✓ All models trained successfully!")
        print("\nNext step: Run daily predictions")
        print("  python3 v4/scripts/run_hierarchical_predictions.py")
        sys.exit(0)
    else:
        print("\n✗ Some models failed to train")
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
