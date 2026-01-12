#!/usr/bin/env python3
"""
V4 Feature Selection

Selects the best N features for each symbol before training.

This script:
1. Extracts all features from database views
2. Calculates feature quality scores (NaN count, correlation with target, mutual information)
3. Selects top N features for each symbol
4. Saves feature lists for training

Usage:
    # Select top 50 features for all symbols
    python3 v4/scripts/select_best_features.py

    # Select different number of features
    python3 v4/scripts/select_best_features.py --top-features 30
"""

import sys
import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
from sklearn.feature_selection import mutual_info_classif
import warnings
warnings.filterwarnings('ignore')

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class FeatureSelector:
    """Select best features for binary prediction."""

    def __init__(self, db_path='db/sentiment_data.db', top_features=50,
                 forward_days=5, return_threshold=0.0):
        self.db_path = db_path
        self.top_features = top_features
        self.forward_days = forward_days
        self.return_threshold = return_threshold

        self.feature_views = {
            'trades_indicators': 'Trading indicators',
            'bid_indicators': 'Bid-side indicators',
            'ask_indicators': 'Ask-side indicators'
        }

    def extract_all_features(self, symbol):
        """Extract all features from database views."""
        print(f"\n{'='*70}")
        print(f"EXTRACTING FEATURES FOR {symbol}")
        print(f"{'='*70}")

        all_features = {}

        for view_name in self.feature_views.keys():
            try:
                conn = sqlite3.connect(self.db_path)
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

                all_features[view_name] = df

            except Exception as e:
                print(f"  ✗ Error in {view_name}: {e}")

        if not all_features:
            return None

        # Combine
        df_list = list(all_features.values())
        df_combined = pd.concat(df_list, axis=1)
        df_combined = df_combined.loc[:, ~df_combined.columns.duplicated()]

        print(f"✓ Raw features: {df_combined.shape[1]}")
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
        df_features_clean = df_features.drop(columns=overlap_cols)
        df = df_features_clean.join(df_prices, how='inner')

        # Calculate target
        df['Forward_Return'] = df['close'].shift(-self.forward_days) / df['close'] - 1
        df['Target'] = (df['Forward_Return'] > self.return_threshold).astype(int)
        df = df[df['Forward_Return'].notna()]

        return df

    def score_features(self, df, feature_cols):
        """Score features by multiple criteria."""
        print(f"\nScoring {len(feature_cols)} features...")

        y = df['Target'].copy()
        scores = []

        for col in feature_cols:
            feature_data = df[col].copy()

            # Skip if all NaN or constant
            if feature_data.isna().all():
                continue

            if feature_data.std() == 0:
                continue

            # Score criteria
            scores_dict = {}

            # 1. Data availability (lower NaN = better)
            nan_pct = feature_data.isna().sum() / len(feature_data) * 100
            scores_dict['nan_score'] = 100 - nan_pct  # Higher is better

            # 2. Absolute correlation with target (higher = better)
            valid_idx = feature_data.notna()
            if valid_idx.sum() > 100:
                corr = feature_data[valid_idx].corr(y[valid_idx])
                scores_dict['correlation_score'] = abs(corr) * 100 if not np.isnan(corr) else 0
            else:
                scores_dict['correlation_score'] = 0

            # 3. Mutual information (higher = better)
            if valid_idx.sum() > 100:
                try:
                    mi = mutual_info_classif(
                        feature_data[valid_idx].values.reshape(-1, 1),
                        y[valid_idx],
                        random_state=42
                    )[0]
                    scores_dict['mi_score'] = mi * 100
                except:
                    scores_dict['mi_score'] = 0
            else:
                scores_dict['mi_score'] = 0

            # 4. Variance (higher = more information)
            scores_dict['variance_score'] = min(feature_data.var() * 100, 100)

            # Combined score (weighted average)
            scores_dict['total_score'] = (
                scores_dict['nan_score'] * 0.3 +
                scores_dict['correlation_score'] * 0.3 +
                scores_dict['mi_score'] * 0.3 +
                scores_dict['variance_score'] * 0.1
            )

            scores.append({
                'feature': col,
                **scores_dict
            })

        df_scores = pd.DataFrame(scores)
        df_scores = df_scores.sort_values('total_score', ascending=False)

        return df_scores

    def select_features(self, symbol):
        """Select top features for a symbol."""
        print(f"\n{'='*70}")
        print(f"SELECTING FEATURES FOR {symbol}")
        print(f"{'='*70}")

        # 1. Extract all features
        df_features = self.extract_all_features(symbol)
        if df_features is None:
            return None

        # 2. Create target
        df = self.create_target(df_features, symbol)

        print(f"\n✓ Samples with target: {len(df)}")

        # 3. Get feature columns
        exclude_cols = ['date', 'symbol', 'close', 'Forward_Return', 'Target']
        feature_cols = [col for col in df.columns if col not in exclude_cols]

        print(f"✓ Candidate features: {len(feature_cols)}")

        # 4. Score features
        df_scores = self.score_features(df, feature_cols)

        # 5. Select top N
        top_features = df_scores.head(self.top_features)

        print(f"\n{'='*70}")
        print(f"TOP {self.top_features} FEATURES FOR {symbol}")
        print(f"{'='*70}")

        print(f"\n{'Feature':40} {'Score':>6} {'NaN%':>6} {'Corr':>6} {'MI':>6}")
        print("-" * 70)
        for idx, row in top_features.iterrows():
            nan_pct = 100 - row['nan_score']
            print(f"{row['feature']:40} {row['total_score']:6.1f} {nan_pct:5.1f}% "
                  f"{row['correlation_score']:6.1f} {row['mi_score']:6.1f}")

        # 6. Check data availability with top features
        df_top = df[top_features['feature'].tolist() + ['Target']].copy()
        df_top = df_top.dropna()

        print(f"\n✓ Data with top {self.top_features} features: {len(df_top)} samples")
        print(f"✓ Data retention: {len(df_top)/len(df)*100:.1f}%")

        return top_features, df_top

    def select_all(self, symbols=None):
        """Select features for all symbols."""
        print("="*70)
        print("V4 FEATURE SELECTION")
        print("="*70)
        print(f"Target: Top {self.top_features} features per symbol")
        print(f"Target: {self.forward_days}-day forward return")
        print(f"Threshold: {self.return_threshold*100:.1f}%")
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM']

        results = {}

        for symbol in symbols:
            try:
                top_features, df_top = self.select_features(symbol)
                results[symbol] = {
                    'features': top_features,
                    'data': df_top
                }
            except Exception as e:
                print(f"\n✗ Failed for {symbol}: {e}")
                import traceback
                traceback.print_exc()

        # Summary
        print(f"\n{'='*70}")
        print("FEATURE SELECTION SUMMARY")
        print(f"{'='*70}")

        for symbol, data in results.items():
            print(f"\n{symbol}:")
            print(f"  Features: {len(data['features'])}")
            print(f"  Samples: {len(data['data'])}")

        print(f"\n✓ Feature selection complete!")
        print(f"\nNext step: Train models with selected features")
        print(f"  python3 v4/scripts/train_with_selected_features.py")

        return results


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description='V4 Feature Selection - Select best features for training'
    )

    parser.add_argument(
        '--top-features',
        type=int,
        default=50,
        help='Number of top features to select (default: 50)'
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

    args = parser.parse_args()

    selector = FeatureSelector(
        db_path=args.db_path,
        top_features=args.top_features
    )

    results = selector.select_all(symbols=args.symbols)

    if results:
        # Save feature lists
        output_dir = Path('v4/data/feature_selection')
        output_dir.mkdir(exist_ok=True, parents=True)

        for symbol, data in results.items():
            feature_file = output_dir / f"{symbol.lower()}_top_features.csv"
            data['features'].to_csv(feature_file, index=False)
            print(f"\n✓ Saved: {feature_file}")

        print("\n" + "="*70)
        print("✓ FEATURE SELECTION COMPLETE")
        print("="*70)
        sys.exit(0)
    else:
        print("\n✗ Feature selection failed")
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
