#!/usr/bin/env python3
"""
V4 Daily Hierarchical Predictions

Runs the 2-tier prediction system to generate daily trading signals.

This script:
1. Loads latest data from database for SPY, QQQ, IWM
2. Generates regime predictions (6-class probabilities)
3. Generates strategy predictions (4-class probabilities) using regime probs
4. Outputs JSON with probabilities for each strategy

Usage:
    # Run daily predictions
    python3 v4/scripts/run_hierarchical_predictions.py

    # Specific symbols
    python3 v4/scripts/run_hierarchical_predictions.py --symbols SPY QQQ
"""

import sys
import sqlite3
import argparse
import pandas as pd
import numpy as np
import joblib
import json
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class HierarchicalPredictor:
    """Generate daily predictions using 2-tier model system."""

    def __init__(self, db_path='db/sentiment_data.db', model_dir='v4/models',
                 output_dir='v4/data/predictions'):
        self.db_path = db_path
        self.model_dir = Path(model_dir)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True, parents=True)

        # Constants
        self.bars_per_day = 6
        self.bars_6mo = 180 * self.bars_per_day
        self.bars_5d = 5 * self.bars_per_day

        self.regime_labels = ['Bull Calm', 'Bull Volatile', 'Bear Calm', 'Bear Volatile', 'Range Calm', 'Range Volatile']
        self.strategy_labels = ['PUT Spread', 'CALL Spread', 'Iron Condor', 'Wait']

    def load_model(self, symbol, model_type):
        """Load a trained model."""
        model_file = self.model_dir / f"{symbol.lower()}_{model_type}_model.pkl"

        if not model_file.exists():
            print(f"✗ Model not found: {model_file}")
            return None

        model_data = joblib.load(model_file)
        return model_data

    def load_latest_data(self, symbol):
        """Load latest data from database."""
        try:
            conn = sqlite3.connect(self.db_path)

            # Load indicator views
            views_data = {}
            for view_name in ['trades_indicators', 'bid_indicators', 'ask_indicators']:
                query = f"SELECT * FROM {view_name} WHERE symbol = ? ORDER BY date DESC LIMIT {self.bars_6mo + 100}"
                df = pd.read_sql(query, conn, params=(symbol,))

                if df.empty:
                    continue

                df['date'] = pd.to_datetime(df['date'], errors='coerce')
                df = df[df['date'].notna()]
                df['date'] = df['date'].dt.tz_localize(None)
                df.set_index('date', inplace=True)
                df = df[~df.index.duplicated(keep='last')]
                df.sort_index(inplace=True)

                views_data[view_name] = df

            # Load market data
            limit = self.bars_6mo + 100
            query = "SELECT date, close FROM market_data WHERE symbol = ? ORDER BY date DESC LIMIT ?"
            df_market = pd.read_sql(query, conn, params=(symbol, limit))
            conn.close()

            df_market['date'] = pd.to_datetime(df_market['date'], errors='coerce')
            df_market = df_market[df_market['date'].notna()]
            df_market['date'] = df_market['date'].dt.tz_localize(None)
            df_market.set_index('date', inplace=True)
            df_market = df_market[~df_market.index.duplicated(keep='last')]
            df_market.sort_index(inplace=True)

            # Combine
            df_list = [views_data[v] for v in ['trades_indicators', 'bid_indicators', 'ask_indicators']
                      if v in views_data]
            df_combined = pd.concat(df_list, axis=1)
            df_combined = df_combined.loc[:, ~df_combined.columns.duplicated()]

            if 'close' in df_combined.columns:
                df_combined = df_combined.drop(columns=['close'])
            df_combined = df_combined.join(df_market['close'], how='left')

            return df_combined

        except Exception as e:
            print(f"✗ Error loading data: {e}")
            return None

    def calculate_regime_features(self, df_history):
        """Calculate regime features from recent history."""
        # Exclude non-feature columns
        exclude_cols = [
            'close', 'symbol',
            'forward_close_5d', 'forward_return_5d',  # Target columns
            'close_6mo_ago', 'return_6m', 'volatility_6m',  # Target helper columns
            'returns'  # Target helper column
        ]

        feature_cols = [col for col in df_history.columns if col not in exclude_cols]

        regime_features = {}

        for col in feature_cols:
            if df_history[col].dtype in ['float64', 'int64']:
                regime_features[f'{col}_mean'] = df_history[col].mean()
                regime_features[f'{col}_std'] = df_history[col].std()
                regime_features[f'{col}_min'] = df_history[col].min()
                regime_features[f'{col}_max'] = df_history[col].max()

                if len(df_history) >= 10:
                    x = np.arange(len(df_history))
                    y = df_history[col].values
                    try:
                        slope = np.polyfit(x, y, 1)[0]
                        regime_features[f'{col}_trend'] = slope
                    except:
                        regime_features[f'{col}_trend'] = 0
                else:
                    regime_features[f'{col}_trend'] = 0

        return regime_features

    def calculate_shortterm_features(self, df_recent):
        """Calculate short-term features from recent history."""
        # Exclude non-feature columns
        exclude_cols = [
            'close', 'symbol',
            'forward_close_5d', 'forward_return_5d',  # Target columns
            'close_6mo_ago', 'return_6m', 'volatility_6m',  # Target helper columns
            'returns'  # Target helper column
        ]

        feature_cols = [col for col in df_recent.columns if col not in exclude_cols]

        shortterm_features = {}

        for col in feature_cols:
            if df_recent[col].dtype in ['float64', 'int64']:
                shortterm_features[f'{col}_latest'] = df_recent[col].iloc[-1]

                if len(df_recent) >= 5:
                    shortterm_features[f'{col}_momentum_5'] = (
                        df_recent[col].iloc[-1] - df_recent[col].iloc[-5]
                    )

                if len(df_recent) >= 10:
                    shortterm_features[f'{col}_momentum_10'] = (
                        df_recent[col].iloc[-1] - df_recent[col].iloc[-10]
                    )

        return shortterm_features

    def predict(self, symbol):
        """Generate predictions for a symbol."""
        print(f"\n{'='*70}")
        print(f"GENERATING PREDICTIONS FOR {symbol}")
        print(f"{'='*70}")

        # Load models
        regime_model_data = self.load_model(symbol, 'regime')
        strategy_model_data = self.load_model(symbol, 'strategy')

        if regime_model_data is None or strategy_model_data is None:
            return None

        # Load data
        df = self.load_latest_data(symbol)
        if df is None:
            return None

        if len(df) < self.bars_6mo:
            print(f"✗ Insufficient data: {len(df)} < {self.bars_6mo}")
            return None

        # Extract recent data
        df_6mo = df.iloc[-self.bars_6mo:]
        df_5d = df.iloc[-self.bars_5d:]

        # Calculate features
        regime_feats = self.calculate_regime_features(df_6mo)
        shortterm_feats = self.calculate_shortterm_features(df_5d)

        # Prepare regime features (only use features that exist)
        regime_feature_names = regime_model_data['feature_names']

        # Filter to only features we can actually calculate
        available_features = [f for f in regime_feature_names if f in regime_feats]
        missing_features = [f for f in regime_feature_names if f not in regime_feats]

        if missing_features:
            print(f"  Note: {len(missing_features)} features not available (target columns)")

        # Create DataFrame with available features only, add zeros for missing
        X_regime_dict = {}
        for feat in regime_feature_names:
            if feat in regime_feats:
                X_regime_dict[feat] = [regime_feats[feat]]
            else:
                X_regime_dict[feat] = [0]  # Fill missing with 0

        X_regime = pd.DataFrame(X_regime_dict)

        # Predict regime
        regime_probs = regime_model_data['model'].predict_proba(X_regime)[0]

        # Map back to 6 classes
        full_regime_probs = np.zeros(6)
        unique_classes = regime_model_data['unique_classes']
        for i, class_idx in enumerate(unique_classes):
            full_regime_probs[class_idx] = regime_probs[i]

        # Prepare short-term features (only use features that exist)
        shortterm_feature_names = strategy_model_data['feature_names']
        shortterm_feature_names = [f for f in shortterm_feature_names if not f.startswith('regime_prob_')]

        # Create DataFrame with available features only, add zeros for missing
        X_shortterm_dict = {}
        for feat in shortterm_feature_names:
            if feat in shortterm_feats:
                X_shortterm_dict[feat] = [shortterm_feats[feat]]
            else:
                X_shortterm_dict[feat] = [0]  # Fill missing with 0

        X_shortterm = pd.DataFrame(X_shortterm_dict)

        # Add regime probabilities
        regime_prob_df = pd.DataFrame([full_regime_probs], columns=[f'regime_prob_{i}' for i in range(6)])
        X_strategy = pd.concat([X_shortterm, regime_prob_df], axis=1)

        # Predict strategy
        strategy_probs = strategy_model_data['model'].predict_proba(X_strategy)[0]

        # Format results
        timestamp = df.index[-1]

        result = {
            'symbol': symbol,
            'timestamp': timestamp.strftime('%Y-%m-%d %H:%M:%S'),
            'regime': {
                self.regime_labels[i]: float(full_regime_probs[i])
                for i in range(6)
            },
            'strategy': {
                self.strategy_labels[i]: float(strategy_probs[i])
                for i in range(4)
            }
        }

        # Display results
        print(f"\nTimestamp: {timestamp}")
        print(f"\nRegime Probabilities:")
        for label, prob in result['regime'].items():
            bar = '█' * int(prob * 50)
            print(f"  {label:15} {prob:5.1%}  {bar}")

        print(f"\nStrategy Probabilities:")
        for label, prob in result['strategy'].items():
            bar = '█' * int(prob * 50)
            print(f"  {label:15} {prob:5.1%}  {bar}")

        # Warning for falling knife
        bear_volatile_prob = result['regime']['Bear Volatile']
        if bear_volatile_prob > 0.3:
            print(f"\n⚠️  WARNING: Bear Volatile regime ({bear_volatile_prob:.1%})")
            print(f"   Market may be falling - consider waiting")

        return result

    def predict_all(self, symbols=None):
        """Generate predictions for all symbols."""
        print("="*70)
        print("V4 DAILY HIERARCHICAL PREDICTIONS")
        print("="*70)
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM']

        results = {}
        successful = []

        for symbol in symbols:
            result = self.predict(symbol)
            if result is not None:
                results[symbol] = result
                successful.append(symbol)

        # Save to JSON
        if results:
            output_file = self.output_dir / f"predictions_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

            output_data = {
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'predictions': results
            }

            with open(output_file, 'w') as f:
                json.dump(output_data, f, indent=2)

            print(f"\n{'='*70}")
            print(f"✓ Saved: {output_file}")

        # Summary
        print(f"\n{'='*70}")
        print("PREDICTION SUMMARY")
        print(f"{'='*70}")
        print(f"Symbols: {len(symbols)}")
        print(f"Successful: {len(successful)}")
        print(f"Failed: {len(symbols) - len(successful)}")
        print(f"Completed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*70}")

        if results:
            print(f"\nTop Recommendations:")
            for symbol, result in results.items():
                # Find best strategy
                best_strategy = max(result['strategy'].items(), key=lambda x: x[1])
                print(f"  {symbol}: {best_strategy[0]} ({best_strategy[1]:.1%})")

        return len(successful) == len(symbols)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='V4 Daily Hierarchical Predictions'
    )

    parser.add_argument(
        '--symbols',
        nargs='+',
        default=['SPY', 'QQQ', 'IWM'],
        help='Symbols (default: SPY QQQ IWM)'
    )

    parser.add_argument(
        '--db-path',
        type=str,
        default='db/sentiment_data.db',
        help='Database path'
    )

    parser.add_argument(
        '--model-dir',
        type=str,
        default='v4/models',
        help='Model directory'
    )

    parser.add_argument(
        '--output-dir',
        type=str,
        default='v4/data/predictions',
        help='Output directory'
    )

    args = parser.parse_args()

    # Create predictor
    predictor = HierarchicalPredictor(
        db_path=args.db_path,
        model_dir=args.model_dir,
        output_dir=args.output_dir
    )

    # Generate predictions
    success = predictor.predict_all(symbols=args.symbols)

    if success:
        print("\n✓ All predictions generated successfully!")
        sys.exit(0)
    else:
        print("\n⚠ Some predictions failed")
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
