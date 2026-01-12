#!/usr/bin/env python3
"""
V4 Train Models with Selected Features

Trains XGBoost models using pre-selected top features.

This script:
1. Loads selected features from feature selection step
2. Applies rolling z-score normalization
3. Trains XGBoost classifier for each symbol
4. Saves models to v4/models/

Prerequisite: Run select_best_features.py first

Usage:
    # Train all models
    python3 v4/scripts/train_with_selected_features.py

    # Train specific symbols
    python3 v4/scripts/train_with_selected_features.py --symbols SPY QQQ
"""

import sys
import sqlite3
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


class SelectedFeatureModelTrainer:
    """Train models using pre-selected features."""

    def __init__(self, db_path='db/sentiment_data.db', model_dir='v4/models',
                 feature_dir='v4/data/feature_selection',
                 forward_days=5, return_threshold=0.0, norm_window=20):
        self.db_path = db_path
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(exist_ok=True, parents=True)
        self.feature_dir = Path(feature_dir)
        self.forward_days = forward_days
        self.return_threshold = return_threshold
        self.norm_window = norm_window

    def load_selected_features(self, symbol):
        """Load selected features from CSV."""
        feature_file = self.feature_dir / f"{symbol.lower()}_top_features.csv"

        if not feature_file.exists():
            print(f"✗ Feature file not found: {feature_file}")
            print(f"  Run: python3 v4/scripts/select_best_features.py")
            return None

        df_features = pd.read_csv(feature_file)
        feature_list = df_features['feature'].tolist()

        print(f"✓ Loaded {len(feature_list)} selected features")
        print(f"  From: {feature_file}")

        return feature_list

    def extract_features(self, symbol, feature_list):
        """Extract selected features from database."""
        print(f"\n{'='*70}")
        print(f"EXTRACTING SELECTED FEATURES FOR {symbol}")
        print(f"{'='*70}")

        # Determine which view each feature comes from
        feature_views = {
            'trades_indicators': [],
            'bid_indicators': [],
            'ask_indicators': []
        }

        # Simple heuristic: assign features to views
        for feat in feature_list:
            if 'Bid' in feat or 'Buyer' in feat:
                feature_views['bid_indicators'].append(feat)
            elif 'Ask' in feat:
                feature_views['ask_indicators'].append(feat)
            else:
                feature_views['trades_indicators'].append(feat)

        all_data = {}

        for view_name, features in feature_views.items():
            if not features:
                continue

            try:
                conn = sqlite3.connect(self.db_path)

                # Get all columns from view
                query = f"SELECT * FROM {view_name} WHERE symbol = ? ORDER BY date"
                df = pd.read_sql(query, conn, params=(symbol,))
                conn.close()

                if df.empty:
                    continue

                # Process dates
                df['date'] = pd.to_datetime(df['date'], errors='coerce')
                df = df[df['date'].notna()]
                df['date'] = df['date'].dt.tz_localize(None)
                df.set_index('date', inplace=True)
                df = df[~df.index.duplicated(keep='last')]
                df.sort_index(inplace=True)

                # Select only the features we need
                available_features = [f for f in features if f in df.columns]
                if available_features:
                    all_data[view_name] = df[available_features]
                    print(f"  ✓ {view_name}: {len(available_features)} features")

            except Exception as e:
                print(f"  ✗ Error in {view_name}: {e}")

        if not all_data:
            return None

        # Combine
        df_combined = pd.concat(all_data.values(), axis=1)
        df_combined = df_combined.loc[:, ~df_combined.columns.duplicated()]

        print(f"\n✓ Extracted features: {len(df_combined.columns)}")
        print(f"✓ Date range: {df_combined.index[0]} to {df_combined.index[-1]}")

        return df_combined

    def create_target(self, df_features, symbol):
        """Create binary target."""
        # Load close prices
        conn = sqlite3.connect(self.db_path)
        query = "SELECT date, close FROM market_data WHERE symbol = ? ORDER BY date"
        df_prices = pd.read_sql(query, conn, params=(symbol,))
        conn.close()

        df_prices['date'] = pd.to_datetime(df_prices['date'], errors='coerce')
        df_prices = df_prices[df_prices['date'].notna()]
        df_prices['date'] = df_prices['date'].dt.tz_localize(None)
        df_prices.set_index('date', inplace=True)
        df_prices = df_prices[~df_prices.index.duplicated(keep='last')]
        df_prices.sort_index(inplace=True)

        # Merge
        overlap_cols = [col for col in df_prices.columns if col in df_features.columns]
        df_features_clean = df_features.drop(columns=overlap_cols, errors='ignore')
        df = df_features_clean.join(df_prices, how='inner')

        # Calculate target
        df['Forward_Return'] = df['close'].shift(-self.forward_days) / df['close'] - 1
        df['Target'] = (df['Forward_Return'] > self.return_threshold).astype(int)
        df = df[df['Forward_Return'].notna()]

        # Show class distribution
        class_counts = df['Target'].value_counts()
        total = len(df)

        print(f"\n  Target Definition:")
        print(f"    Forward days: {self.forward_days}")
        print(f"    Return threshold: {self.return_threshold*100:.1f}%")

        print(f"\n  Class Distribution:")
        print(f"    DOWN (0): {class_counts[0]} ({class_counts[0]/total*100:.1f}%)")
        print(f"    UP (1):   {class_counts[1]} ({class_counts[1]/total*100:.1f}%)")

        return df

    def normalize_features(self, df, feature_cols):
        """Apply rolling z-score normalization."""
        print(f"\nApplying {self.norm_window}-day rolling z-score normalization...")

        for col in feature_cols:
            rolling_mean = df[col].rolling(window=self.norm_window).mean()
            rolling_std = df[col].rolling(window=self.norm_window).std()
            normalized = (df[col] - rolling_mean) / rolling_std
            normalized = normalized.replace([np.inf, -np.inf], np.nan)
            df[f'{col}_z'] = normalized

        normalized_cols = [f'{col}_z' for col in feature_cols]
        df_normalized = df.dropna(subset=normalized_cols)

        print(f"  ✓ Normalized samples: {len(df_normalized)}")
        print(f"  ✓ Data retention: {len(df_normalized)/len(df)*100:.1f}%")

        return df_normalized, normalized_cols

    def train_model(self, symbol):
        """Train model for a symbol."""
        print(f"\n{'='*70}")
        print(f"TRAINING MODEL FOR {symbol}")
        print(f"{'='*70}")

        # 1. Load selected features
        feature_list = self.load_selected_features(symbol)
        if feature_list is None:
            return False

        # 2. Extract features
        df_features = self.extract_features(symbol, feature_list)
        if df_features is None:
            return False

        # 3. Create target
        df = self.create_target(df_features, symbol)

        if len(df) < 500:
            print(f"\n✗ Insufficient data: {len(df)} < 500")
            return False

        # 4. Normalize features
        feature_cols = [col for col in df.columns if col not in ['close', 'Forward_Return', 'Target']]
        df_normalized, normalized_cols = self.normalize_features(df, feature_cols)

        if len(df_normalized) < 500:
            print(f"\n✗ Insufficient data after normalization: {len(df_normalized)} < 500")
            return False

        # 5. Prepare X and y
        X = df_normalized[normalized_cols].copy()
        y = df_normalized['Target'].copy()

        print(f"\n✓ Features: {X.shape[1]}")
        print(f"✓ Samples: {len(y)}")

        # 6. Time-series split
        split_idx = int(len(X) * 0.8)

        X_train = X.iloc[:split_idx]
        y_train = y.iloc[:split_idx]
        X_test = X.iloc[split_idx:]
        y_test = y.iloc[split_idx:]

        print(f"\n  Train: {len(X_train)} samples")
        print(f"  Test:  {len(X_test)} samples")

        # 7. Train model
        print(f"\nTraining XGBoost...")

        model = xgb.XGBClassifier(
            n_estimators=200,
            max_depth=3,
            learning_rate=0.05,
            min_child_weight=3,
            subsample=0.8,
            colsample_bytree=0.8,
            objective='binary:logistic',
            eval_metric='logloss',
            random_state=42,
            n_jobs=-1
        )

        model.fit(X_train, y_train)

        # 8. Evaluate
        y_pred = model.predict(X_test)
        y_prob = model.predict_proba(X_test)[:, 1]

        accuracy = accuracy_score(y_test, y_pred)

        print(f"\n✓ Test Accuracy: {accuracy*100:.1f}%")

        # Confusion matrix
        cm = confusion_matrix(y_test, y_pred)
        print(f"\n  Confusion Matrix:")
        print(f"    True Negatives (DOWN predicted correctly):  {cm[0,0]}")
        print(f"    False Positives (DOWN predicted as UP):     {cm[0,1]}")
        print(f"    False Negatives (UP predicted as DOWN):     {cm[1,0]}")
        print(f"    True Positives (UP predicted correctly):    {cm[1,1]}")

        # Feature importance
        importance = model.feature_importances_
        feature_importance = pd.DataFrame({
            'feature': normalized_cols,
            'importance': importance
        }).sort_values('importance', ascending=False)

        print(f"\n  Top 15 Features:")
        for idx, row in feature_importance.head(15).iterrows():
            print(f"    {row['feature']:40} {row['importance']:.4f}")

        # 9. Save model
        model_path = self.model_dir / f"{symbol.lower()}_binary_model.pkl"

        model_data = {
            'model': model,
            'feature_names': normalized_cols,
            'label_names': ['DOWN', 'UP'],
            'symbol': symbol,
            'trained_date': datetime.now().strftime('%Y-%m-%d'),
            'train_samples': len(X_train),
            'test_samples': len(X_test),
            'accuracy': accuracy,
            'feature_importance': feature_importance,
            'forward_days': self.forward_days,
            'return_threshold': self.return_threshold,
            'confusion_matrix': cm
        }

        joblib.dump(model_data, model_path)

        print(f"\n✓ Model saved: {model_path}")

        return True

    def train_all(self, symbols=None):
        """Train models for all symbols."""
        print("="*70)
        print("V4 BINARY MODEL TRAINING WITH SELECTED FEATURES")
        print("="*70)
        print(f"Symbols: {', '.join(symbols or ['SPY', 'QQQ', 'IWM'])}")
        print(f"Target: {self.forward_days}-day forward return")
        print(f"Threshold: {self.return_threshold*100:.1f}%")
        print(f"Normalization: {self.norm_window}-day rolling z-score")
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM']

        success_count = 0

        for symbol in symbols:
            if self.train_model(symbol):
                success_count += 1

        # Summary
        print("\n" + "="*70)
        print("TRAINING SUMMARY")
        print("="*70)
        print(f"Symbols: {len(symbols)}")
        print(f"Successful: {success_count}")
        print(f"Failed: {len(symbols) - success_count}")
        print(f"Completed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*70)

        return success_count == len(symbols)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='V4 Model Training with Selected Features'
    )

    parser.add_argument(
        '--symbols',
        nargs='+',
        default=['SPY', 'QQQ', 'IWM'],
        help='Symbols to train (default: SPY QQQ IWM)'
    )

    parser.add_argument(
        '--forward-days',
        type=int,
        default=5,
        help='Forward prediction days (default: 5)'
    )

    parser.add_argument(
        '--threshold',
        type=float,
        default=0.0,
        help='Return threshold (default: 0.0)'
    )

    parser.add_argument(
        '--norm-window',
        type=int,
        default=20,
        help='Normalization window (default: 20)'
    )

    parser.add_argument(
        '--db-path',
        type=str,
        default='db/sentiment_data.db',
        help='Database path'
    )

    args = parser.parse_args()

    # Create trainer
    trainer = SelectedFeatureModelTrainer(
        db_path=args.db_path,
        forward_days=args.forward_days,
        return_threshold=args.threshold,
        norm_window=args.norm_window
    )

    # Train models
    success = trainer.train_all(symbols=args.symbols)

    if success:
        print("\n✓ All models trained successfully!")
        print("\nReady to run predictions:")
        print("  python3 v4/scripts/run_model_predictions.py")
        sys.exit(0)
    else:
        print("\n⚠ Some models failed to train")
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
