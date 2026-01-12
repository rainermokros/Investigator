#!/usr/bin/env python3
"""
V4 Binary Model Training Script

Trains separate XGBoost binary prediction models for SPY, QQQ, and IWM.

This script:
1. Extracts market data for each symbol from sentiment_data.db
2. Calculates technical features (MA, RSI, Bollinger Bands, etc.)
3. Creates binary targets (UP=1, DOWN=0) based on forward returns
4. Trains XGBoost classifier for each symbol
5. Saves models to v4/models/

Usage:
    # Train models for all symbols
    python3 v4/scripts/train_binary_models.py

    # Train specific symbol only
    python3 v4/scripts/train_binary_models.py --symbols SPY QQQ

    # Use more data for training
    python3 v4/scripts/train_binary_models.py --min-samples 500
"""

import sys
import sqlite3
import argparse
import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score
import joblib
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class BinaryModelTrainer:
    """Train binary prediction models for SPY, QQQ, IWM."""

    def __init__(self, db_path='db/sentiment_data.db', model_dir='v4/models'):
        self.db_path = db_path
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(exist_ok=True, parents=True)

    def load_market_data(self, symbol):
        """Load OHLCV data for a symbol from database."""
        print(f"\n{'='*70}")
        print(f"LOADING DATA FOR {symbol}")
        print(f"{'='*70}")

        try:
            conn = sqlite3.connect(self.db_path)

            query = """
            SELECT date, open, high, low, close, volume
            FROM market_data
            WHERE symbol = ?
            ORDER BY date
            """

            df = pd.read_sql(query, conn, params=(symbol,))
            conn.close()

            if df.empty:
                print(f"✗ No data found for {symbol}")
                return None

            # Convert date column (handle mixed formats)
            df['date'] = pd.to_datetime(df['date'], errors='coerce')
            df = df[df['date'].notna()]  # Remove failed parses
            df['date'] = df['date'].dt.tz_localize(None)  # Remove timezone if present
            df.set_index('date', inplace=True)

            # Remove duplicates (keep last)
            df = df[~df.index.duplicated(keep='last')]

            # Sort by date
            df.sort_index(inplace=True)

            print(f"✓ Loaded {len(df)} rows")
            print(f"  Date range: {df.index[0]} to {df.index[-1]}")

            return df

        except Exception as e:
            print(f"✗ Error loading data: {e}")
            import traceback
            traceback.print_exc()
            return None

    def calculate_features(self, df):
        """Calculate technical features."""
        print(f"\nCalculating technical features...")

        # Price features
        df['Returns'] = df['close'].pct_change()
        df['Log_Returns'] = np.log(df['close'] / df['close'].shift(1))

        # Moving averages
        for window in [5, 10, 20, 50]:
            df[f'MA_{window}'] = df['close'].rolling(window=window).mean()
            df[f'MA_Ratio_{window}'] = df['close'] / df[f'MA_{window}']

        # Bollinger Bands
        df['BB_Middle'] = df['close'].rolling(window=20).mean()
        df['BB_Std'] = df['close'].rolling(window=20).std()
        df['BB_Upper'] = df['BB_Middle'] + (2 * df['BB_Std'])
        df['BB_Lower'] = df['BB_Middle'] - (2 * df['BB_Std'])
        df['BB_Width'] = (df['BB_Upper'] - df['BB_Lower']) / df['BB_Middle']
        df['BB_Position'] = (df['close'] - df['BB_Lower']) / (df['BB_Upper'] - df['BB_Lower'])

        # RSI
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df['RSI'] = 100 - (100 / (1 + rs))

        # Volatility
        df['Volatility_20'] = df['Returns'].rolling(window=20).std()
        df['Volatility_60'] = df['Returns'].rolling(window=60).std()

        # Volume features
        df['Volume_MA'] = df['volume'].rolling(window=20).mean()
        df['Volume_Ratio'] = df['volume'] / df['Volume_MA']

        # Price momentum
        for period in [1, 3, 5, 10]:
            df[f'Momentum_{period}'] = df['close'].pct_change(period)

        # High-Low range
        df['HL_Range'] = (df['high'] - df['low']) / df['close']

        # Open-Close gap
        df['OC_Gap'] = (df['close'] - df['open']) / df['open']

        # Drop NaN values
        df.dropna(inplace=True)

        print(f"✓ Calculated {len([c for c in df.columns if c.startswith(('MA_', 'BB_', 'RSI', 'Volatility', 'Volume_', 'Momentum', 'HL_', 'OC_'))])} features")
        print(f"✓ Final dataset: {len(df)} rows")

        return df

    def create_binary_target(self, df, forward_days=5, return_threshold=0.0):
        """
        Create binary target based on forward returns.

        Target = 1 (UP) if forward return > threshold
        Target = 0 (DOWN) if forward return <= threshold
        """
        print(f"\nCreating binary target...")
        print(f"  Forward days: {forward_days}")
        print(f"  Return threshold: {return_threshold*100:.1f}%")

        # Calculate forward return
        df['Forward_Return'] = df['close'].shift(-forward_days) / df['close'] - 1

        # Create binary target
        df['Target'] = (df['Forward_Return'] > return_threshold).astype(int)

        # Remove last N rows (no forward return)
        df.dropna(subset=['Forward_Return'], inplace=True)

        # Show class distribution
        class_counts = df['Target'].value_counts()
        total = len(df)

        print(f"\n  Class Distribution:")
        print(f"    DOWN (0): {class_counts[0]} ({class_counts[0]/total*100:.1f}%)")
        print(f"    UP (1):   {class_counts[1]} ({class_counts[1]/total*100:.1f}%)")

        return df

    def train_model(self, symbol, min_samples=500):
        """Train binary model for a symbol."""
        print(f"\n{'='*70}")
        print(f"TRAINING MODEL FOR {symbol}")
        print(f"{'='*70}")

        # 1. Load data
        df = self.load_market_data(symbol)
        if df is None or len(df) < min_samples:
            print(f"✗ Insufficient data: {len(df) if df is not None else 0} < {min_samples}")
            return False

        # 2. Calculate features
        df = self.calculate_features(df)

        # 3. Create target
        df = self.create_binary_target(df)

        # 4. Prepare features
        feature_cols = [c for c in df.columns if c not in ['open', 'high', 'low', 'close', 'volume', 'Returns', 'Log_Returns', 'Forward_Return', 'Target']]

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
        accuracy = accuracy_score(y_test, y_pred)

        print(f"\n✓ Test Accuracy: {accuracy*100:.1f}%")

        # Feature importance
        importance = model.feature_importances_
        feature_importance = pd.DataFrame({
            'feature': feature_cols,
            'importance': importance
        }).sort_values('importance', ascending=False)

        print(f"\n  Top 10 Features:")
        for idx, row in feature_importance.head(10).iterrows():
            print(f"    {row['feature']:30} {row['importance']:.4f}")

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
            'feature_importance': feature_importance
        }

        joblib.dump(model_data, model_path)

        print(f"\n✓ Model saved: {model_path}")

        return True

    def train_all(self, symbols=None, min_samples=500):
        """Train models for all symbols."""
        print("="*70)
        print("V4 BINARY MODEL TRAINING")
        print("="*70)
        print(f"Symbols: {', '.join(symbols or ['SPY', 'QQQ', 'IWM'])}")
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM']

        success_count = 0

        for symbol in symbols:
            if self.train_model(symbol, min_samples):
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
        description='V4 Binary Model Training - Train models for SPY, QQQ, IWM'
    )

    parser.add_argument(
        '--symbols',
        nargs='+',
        default=['SPY', 'QQQ', 'IWM'],
        help='Symbols to train (default: SPY QQQ IWM)'
    )

    parser.add_argument(
        '--min-samples',
        type=int,
        default=500,
        help='Minimum samples required for training (default: 500)'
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
    trainer = BinaryModelTrainer(
        db_path=args.db_path,
        model_dir=args.model_dir
    )

    # Train models
    success = trainer.train_all(
        symbols=args.symbols,
        min_samples=args.min_samples
    )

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
