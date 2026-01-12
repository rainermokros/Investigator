#!/usr/bin/env python3
"""
V4 Proper Binary Model Training

Trains XGBoost binary prediction models using database features.

This script:
1. Extracts normalized features from database views (trades, bid, ask indicators)
2. Creates binary target: 5-day forward price return (UP=1, DOWN=0)
3. Trains XGBoost classifier for each symbol (SPY, QQQ, IWM)
4. Saves models to v4/models/

Target Definition:
    Target = 1 if price shifts UP in 5 days (>0% return)
    Target = 0 if price shifts DOWN in 5 days (<=0% return)

Trading Logic:
    P(UP) ≥ 70% → SELL_PUT (high confidence price stays up/flat)
    P(UP) ≤ 30% → WAIT or HEDGE
    30% < P(UP) < 70% → NO TRADE

Usage:
    # Train models for all symbols
    python3 v4/scripts/train_proper_models.py

    # Train specific symbol only
    python3 v4/scripts/train_proper_models.py --symbols SPY QQQ

    # Use different target parameters
    python3 v4/scripts/train_proper_models.py --forward-days 10 --threshold 0.005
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


class ProperBinaryModelTrainer:
    """Train proper binary models using database features."""

    def __init__(self, db_path='db/sentiment_data.db', model_dir='v4/models',
                 forward_days=5, return_threshold=0.0):
        self.db_path = db_path
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(exist_ok=True, parents=True)
        self.forward_days = forward_days
        self.return_threshold = return_threshold

        self.feature_views = {
            'trades_indicators': 'Trading indicators from market data',
            'bid_indicators': 'Bid-side strength and pressure',
            'ask_indicators': 'Ask-side strength and pressure'
        }

    def extract_features(self, symbol):
        """Extract features from database views."""
        print(f"\n{'='*70}")
        print(f"EXTRACTING FEATURES FOR {symbol}")
        print(f"{'='*70}")

        all_features = {}

        for view_name, description in self.feature_views.items():
            print(f"\n{view_name}")
            print(f"  {description}")

            try:
                conn = sqlite3.connect(self.db_path)

                query = f"SELECT * FROM {view_name} WHERE symbol = ? ORDER BY date"
                df = pd.read_sql(query, conn, params=(symbol,))
                conn.close()

                if df.empty:
                    print(f"  ✗ No data available")
                    continue

                # Convert date
                df['date'] = pd.to_datetime(df['date'], errors='coerce')
                df = df[df['date'].notna()]
                df['date'] = df['date'].dt.tz_localize(None)
                df.set_index('date', inplace=True)

                # Remove duplicates
                df = df[~df.index.duplicated(keep='last')]
                df.sort_index(inplace=True)

                # Identify feature columns
                exclude_cols = ['date', 'symbol']
                feature_cols = [col for col in df.columns if col not in exclude_cols]

                print(f"  ✓ Raw data: {len(df)} rows, {len(feature_cols)} features")

                all_features[view_name] = df

            except Exception as e:
                print(f"  ✗ Error: {e}")

        # Combine all features
        if not all_features:
            print(f"\n✗ No features extracted for {symbol}")
            return None

        df_list = [all_features[view] for view in all_features.keys()]
        df_combined = pd.concat(df_list, axis=1)

        # Remove duplicate columns
        df_combined = df_combined.loc[:, ~df_combined.columns.duplicated()]

        print(f"\n✓ Combined features: {df_combined.shape[1]}")
        print(f"✓ Date range: {df_combined.index[0]} to {df_combined.index[-1]}")

        return df_combined

    def normalize_features(self, df, window=20):
        """Apply rolling z-score normalization."""
        print(f"\nApplying {window}-day rolling z-score normalization...")

        exclude_cols = ['date', 'symbol']
        feature_cols = [col for col in df.columns if col not in exclude_cols]

        # Filter out columns with too many NaNs
        valid_cols = []
        for col in feature_cols:
            nan_pct = df[col].isna().sum() / len(df) * 100
            # More aggressive filtering - skip features with >10% NaN
            if nan_pct < 10:
                valid_cols.append(col)
            else:
                print(f"  ⚠ Excluding {col}: {nan_pct:.1f}% NaN")

        print(f"  Valid features: {len(valid_cols)} / {len(feature_cols)}")

        # Normalize
        for col in valid_cols:
            rolling_mean = df[col].rolling(window=window).mean()
            rolling_std = df[col].rolling(window=window).std()

            # Z-score: (x - mean) / std
            # Handle division by zero (replace inf with NaN)
            normalized = (df[col] - rolling_mean) / rolling_std
            normalized = normalized.replace([np.inf, -np.inf], np.nan)
            df[f'{col}_z'] = normalized

        # Get normalized columns
        normalized_cols = [f'{col}_z' for col in valid_cols]

        # Drop rows with NaN in normalized columns
        df_normalized = df.dropna(subset=normalized_cols)

        print(f"  ✓ Normalized samples: {len(df_normalized)}")

        return df_normalized, normalized_cols

    def create_target(self, df_features):
        """Create binary target from market data."""
        print(f"\nCreating binary target...")

        # Load close prices
        symbol = self._infer_symbol(df_features)
        conn = sqlite3.connect(self.db_path)

        query = """
        SELECT date, close
        FROM market_data
        WHERE symbol = ?
        ORDER BY date
        """
        df_prices = pd.read_sql(query, conn, params=(symbol,))
        conn.close()

        df_prices['date'] = pd.to_datetime(df_prices['date'], errors='coerce')
        df_prices = df_prices[df_prices['date'].notna()]
        df_prices['date'] = df_prices['date'].dt.tz_localize(None)
        df_prices.set_index('date', inplace=True)
        df_prices = df_prices[~df_prices.index.duplicated(keep='last')]
        df_prices.sort_index(inplace=True)

        # Merge with features (drop overlapping columns from features first)
        overlap_cols = [col for col in df_prices.columns if col in df_features.columns]
        df_features_clean = df_features.drop(columns=overlap_cols)
        df = df_features_clean.join(df_prices, how='inner')

        # Calculate forward return
        df['Forward_Return'] = df['close'].shift(-self.forward_days) / df['close'] - 1

        # Create binary target
        df['Target'] = (df['Forward_Return'] > self.return_threshold).astype(int)

        # Remove last N rows (no forward return)
        df = df[df['Forward_Return'].notna()]

        # Show class distribution
        class_counts = df['Target'].value_counts()
        total = len(df)

        print(f"\n  Target Definition:")
        print(f"    Forward days: {self.forward_days}")
        print(f"    Return threshold: {self.return_threshold*100:.1f}%")
        print(f"    Target = 1 if return > {self.return_threshold*100:.1f}% (UP)")
        print(f"    Target = 0 if return <= {self.return_threshold*100:.1f}% (DOWN)")

        print(f"\n  Class Distribution:")
        print(f"    DOWN (0): {class_counts[0]} ({class_counts[0]/total*100:.1f}%)")
        print(f"    UP (1):   {class_counts[1]} ({class_counts[1]/total*100:.1f}%)")

        return df

    def _infer_symbol(self, df):
        """Infer symbol from feature names."""
        for symbol in ['SPY', 'QQQ', 'IWM']:
            if any(symbol.lower() in str(col).lower() for col in df.columns):
                return symbol
        return 'SPY'  # Default

    def train_model(self, symbol):
        """Train model for a symbol."""
        print(f"\n{'='*70}")
        print(f"TRAINING MODEL FOR {symbol}")
        print(f"{'='*70}")

        # 1. Extract features
        df_features = self.extract_features(symbol)
        if df_features is None:
            return False

        # 2. Normalize features
        df_normalized, feature_cols = self.normalize_features(df_features)

        # 3. Create target
        df = self.create_target(df_normalized)

        if len(df) < 500:
            print(f"\n✗ Insufficient data: {len(df)} < 500")
            return False

        # 4. Prepare X and y
        X = df[feature_cols].copy()
        y = df['Target'].copy()

        print(f"\n✓ Features: {X.shape[1]}")
        print(f"✓ Samples: {len(y)}")

        # 5. Time-series split
        split_idx = int(len(X) * 0.8)

        X_train = X.iloc[:split_idx]
        y_train = y.iloc[:split_idx]
        X_test = X.iloc[split_idx:]
        y_test = y.iloc[split_idx:]

        print(f"\n  Train: {len(X_train)} samples")
        print(f"  Test:  {len(X_test)} samples")

        # 6. Train model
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

        # 7. Evaluate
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
            'feature': feature_cols,
            'importance': importance
        }).sort_values('importance', ascending=False)

        print(f"\n  Top 15 Features:")
        for idx, row in feature_importance.head(15).iterrows():
            print(f"    {row['feature']:40} {row['importance']:.4f}")

        # 8. Save model
        model_path = self.model_dir / f"{symbol.lower()}_binary_model.pkl"

        model_data = {
            'model': model,
            'feature_names': feature_cols,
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
        print("V4 PROPER BINARY MODEL TRAINING")
        print("="*70)
        print(f"Symbols: {', '.join(symbols or ['SPY', 'QQQ', 'IWM'])}")
        print(f"Target: {self.forward_days}-day forward return")
        print(f"Threshold: {self.return_threshold*100:.1f}%")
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
        description='V4 Proper Binary Model Training - Train models using database features'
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
        help='Return threshold for binary target (default: 0.0)'
    )

    parser.add_argument(
        '--db-path',
        type=str,
        default='db/sentiment_data.db',
        help='Database path (default: db/sentiment_data.db)'
    )

    parser.add_argument(
        '--model-dir',
        type=str,
        default='v4/models',
        help='Model directory (default: v4/models)'
    )

    args = parser.parse_args()

    # Create trainer
    trainer = ProperBinaryModelTrainer(
        db_path=args.db_path,
        model_dir=args.model_dir,
        forward_days=args.forward_days,
        return_threshold=args.threshold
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
