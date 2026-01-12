#!/usr/bin/env python3
"""
V4 Database Feature Exploration

Explore and extract features from database views with rolling normalization.
This script helps you understand the available features BEFORE building models.

Features extracted from 4 main views:
- trades_indicators: 37 trading features
- bid_indicators: 35 bid features
- ask_indicators: 35 ask features
- iv_indicators: 50 IV features

Rolling normalization: Z-score over configurable window (default 20 days)

Usage:
    # Explore all features for all symbols
    python3 v4/scripts/explore_database_features.py

    # Specific symbols
    python3 v4/scripts/explore_database_features.py --symbols SPY QQQ

    # Different normalization window
    python3 v4/scripts/explore_database_features.py --window 10

    # Export to CSV for review
    python3 v4/scripts/explore_database_features.py --export
"""

import sys
import sqlite3
import argparse
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class DatabaseFeatureExplorer:
    """Explore and normalize features from database views."""

    def __init__(self, db_path='db/sentiment_data.db', window=20, export_dir='v4/data/exploration'):
        self.db_path = db_path
        self.window = window
        self.export_dir = Path(export_dir)
        self.export_dir.mkdir(exist_ok=True, parents=True)

        self.feature_views = {
            'trades_indicators': 'Trading indicators from market data',
            'bid_indicators': 'Bid-side strength and pressure',
            'ask_indicators': 'Ask-side strength and pressure',
            'iv_indicators': 'Implied volatility indicators'
        }

    def check_database(self):
        """Verify database exists and has views."""
        print(f"\n{'='*70}")
        print("STEP 0: Database Check")
        print(f"{'='*70}")

        if not Path(self.db_path).exists():
            print(f"✗ Database not found: {self.db_path}")
            return False

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Check for views
            cursor.execute("""
                SELECT name FROM sqlite_master
                WHERE type='view'
                ORDER BY name
            """)
            views = [row[0] for row in cursor.fetchall()]

            print(f"✓ Database: {self.db_path}")
            print(f"✓ Views found: {len(views)}")

            # Check our target views
            for view in self.feature_views.keys():
                if view in views:
                    cursor.execute(f"SELECT COUNT(*) FROM {view}")
                    count = cursor.fetchone()[0]
                    print(f"  ✓ {view}: {count:,} rows")
                else:
                    print(f"  ✗ {view}: NOT FOUND")

            conn.close()
            return True

        except Exception as e:
            print(f"✗ Error accessing database: {e}")
            return False

    def get_view_info(self, view_name):
        """Get column names and sample data from a view."""
        try:
            conn = sqlite3.connect(self.db_path)

            # Get columns
            cursor = conn.cursor()
            cursor.execute(f"PRAGMA table_info({view_name})")
            columns = [row[1] for row in cursor.fetchall()]

            # Get sample data
            query = f"SELECT * FROM {view_name} LIMIT 5"
            sample = pd.read_sql(query, conn)

            conn.close()

            return columns, sample

        except Exception as e:
            print(f"✗ Error reading {view_name}: {e}")
            return None, None

    def extract_features(self, symbol, view_name):
        """Extract features from a view for a symbol."""
        try:
            conn = sqlite3.connect(self.db_path)

            # Check if view has 'symbol' column
            cursor = conn.cursor()
            cursor.execute(f"PRAGMA table_info({view_name})")
            columns = [row[1] for row in cursor.fetchall()]

            if 'symbol' in columns:
                query = f"SELECT * FROM {view_name} WHERE symbol = ? ORDER BY date"
                df = pd.read_sql(query, conn, params=(symbol,))
            else:
                # Views like unified_spreads don't have symbol column
                query = f"SELECT * FROM {view_name} ORDER BY date"
                df_all = pd.read_sql(query, conn)

                # Filter for symbol-specific data
                symbol_cols = [col for col in df_all.columns if symbol in col.lower() or col in ['date']]
                if symbol_cols:
                    df = df_all[symbol_cols].copy()
                    # Rename symbol columns to remove symbol prefix
                    df.rename(columns={col: col.replace(symbol, '').replace('_', '').strip()
                                       for col in df.columns if col != 'date'}, inplace=True)
                else:
                    df = pd.DataFrame()

            conn.close()

            if df.empty:
                return None

            # Convert date
            df['date'] = pd.to_datetime(df['date'], errors='coerce')
            df = df[df['date'].notna()]
            df['date'] = df['date'].dt.tz_localize(None)
            df.set_index('date', inplace=True)

            # Remove duplicates
            df = df[~df.index.duplicated(keep='last')]
            df.sort_index(inplace=True)

            return df

        except Exception as e:
            print(f"✗ Error extracting from {view_name}: {e}")
            return None

    def normalize_features(self, df, feature_cols):
        """Apply rolling z-score normalization."""
        df_normalized = df.copy()

        # Filter out columns that are all NaN or have too many NaNs
        valid_cols = []
        for col in feature_cols:
            nan_pct = df[col].isna().sum() / len(df) * 100
            if nan_pct < 50:  # Keep columns with less than 50% NaN
                valid_cols.append(col)
            else:
                print(f"  ⚠ Excluding {col}: {nan_pct:.1f}% NaN")

        # Normalize valid columns only
        for col in valid_cols:
            rolling_mean = df[col].rolling(window=self.window).mean()
            rolling_std = df[col].rolling(window=self.window).std()

            # Z-score: (x - mean) / std
            df_normalized[f'{col}_z'] = (df[col] - rolling_mean) / rolling_std

        # Get normalized column names
        normalized_cols = [f'{col}_z' for col in valid_cols]

        # Drop rows with NaN in normalized columns (first window rows)
        df_normalized.dropna(subset=normalized_cols, inplace=True)

        return df_normalized, valid_cols

    def explore_symbol(self, symbol):
        """Explore all features for a symbol."""
        print(f"\n{'='*70}")
        print(f"EXPLORING {symbol}")
        print(f"{'='*70}")

        all_features = {}
        all_normalized = {}

        for view_name, description in self.feature_views.items():
            print(f"\n{view_name}")
            print(f"  {description}")

            # Extract features
            df = self.extract_features(symbol, view_name)

            if df is None or df.empty:
                print(f"  ✗ No data available")
                continue

            # Identify feature columns (exclude date, symbol if present)
            exclude_cols = ['date', 'symbol']
            feature_cols = [col for col in df.columns if col not in exclude_cols]

            print(f"  ✓ Raw data: {len(df)} rows, {len(feature_cols)} features")
            print(f"  ✓ Date range: {df.index[0]} to {df.index[-1]}")

            # Normalize
            df_norm, valid_cols = self.normalize_features(df, feature_cols)
            normalized_cols = [f'{col}_z' for col in valid_cols]

            print(f"  ✓ Normalized ({self.window}-day window): {len(df_norm)} rows")

            # Sample of normalized features
            print(f"\n  Sample (latest 5 normalized values):")
            for col in normalized_cols[:5]:  # Show first 5
                latest_vals = df_norm[col].tail(3).values
                print(f"    {col:30} {latest_vals}")

            # Statistics
            if len(normalized_cols) > 0:
                print(f"\n  Feature Statistics (normalized):")
                stats = df_norm[normalized_cols].describe()
                print(f"    Mean range: [{stats.loc['mean'].min():.3f}, {stats.loc['mean'].max():.3f}]")
                print(f"    Std range:  [{stats.loc['std'].min():.3f}, {stats.loc['std'].max():.3f}]")
                print(f"    Min range:  [{stats.loc['min'].min():.3f}, {stats.loc['min'].max():.3f}]")
                print(f"    Max range:  [{stats.loc['max'].min():.3f}, {stats.loc['max'].max():.3f}]")
            else:
                print(f"  ⚠ No valid features after filtering")

            all_features[view_name] = df
            all_normalized[view_name] = df_norm

        # Combine all normalized features
        if all_normalized:
            print(f"\n{'='*70}")
            print(f"COMBINED FEATURES - {symbol}")
            print(f"{'='*70}")

            # Merge all normalized DataFrames
            df_list = [all_normalized[view] for view in all_normalized.keys()]

            df_combined = pd.concat(df_list, axis=1)

            # Remove duplicate columns
            df_combined = df_combined.loc[:, ~df_combined.columns.duplicated()]

            print(f"✓ Total combined features: {df_combined.shape[1]}")
            print(f"✓ Total samples: {len(df_combined)}")
            print(f"✓ Date range: {df_combined.index[0]} to {df_combined.index[-1]}")

            # List all feature names
            print(f"\n  All feature names:")
            feature_names = [col for col in df_combined.columns if col.endswith('_z')]
            for i, feat in enumerate(feature_names, 1):
                print(f"    {i:3}. {feat}")

            return df_combined, all_features

        return None, all_features

    def export_features(self, symbol, df_combined):
        """Export features to CSV for review."""
        export_path = self.export_dir / f"{symbol}_normalized_features.csv"
        df_combined.to_csv(export_path)
        print(f"\n✓ Exported to: {export_path}")

    def explore_all(self, symbols=None, export=False):
        """Explore features for all symbols."""
        print("="*70)
        print("V4 DATABASE FEATURE EXPLORATION")
        print("="*70)
        print(f"Database: {self.db_path}")
        print(f"Normalization window: {self.window} days")
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        # Check database
        if not self.check_database():
            return False

        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM']

        # Explore each symbol
        results = {}
        for symbol in symbols:
            df_combined, all_features = self.explore_symbol(symbol)

            if df_combined is not None:
                results[symbol] = {
                    'combined': df_combined,
                    'raw': all_features
                }

                if export:
                    self.export_features(symbol, df_combined)

        # Summary
        print(f"\n{'='*70}")
        print("EXPLORATION SUMMARY")
        print(f"{'='*70}")

        for symbol, data in results.items():
            df = data['combined']
            print(f"\n{symbol}:")
            print(f"  Features: {df.shape[1]}")
            print(f"  Samples: {len(df)}")
            print(f"  Date range: {df.index[0]} to {df.index[-1]}")

        print(f"\n✓ Exploration complete!")
        print(f"\nNext steps:")
        print(f"  1. Review the features above")
        print(f"  2. Decide on target variable (y)")
        print(f"  3. Select which feature sets to use")
        print(f"  4. Run: python3 v4/scripts/train_proper_models.py")

        if export:
            print(f"\n✓ Exported files:")
            for symbol in results.keys():
                print(f"  - v4/data/exploration/{symbol}_normalized_features.csv")

        return True


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='V4 Database Feature Exploration - Explore and normalize features'
    )

    parser.add_argument(
        '--symbols',
        nargs='+',
        default=['SPY', 'QQQ', 'IWM'],
        help='Symbols to explore (default: SPY QQQ IWM)'
    )

    parser.add_argument(
        '--window',
        type=int,
        default=20,
        help='Rolling normalization window in days (default: 20)'
    )

    parser.add_argument(
        '--db-path',
        type=str,
        default='db/sentiment_data.db',
        help='Database path (default: db/sentiment_data.db)'
    )

    parser.add_argument(
        '--export',
        action='store_true',
        help='Export normalized features to CSV'
    )

    args = parser.parse_args()

    # Create explorer
    explorer = DatabaseFeatureExplorer(
        db_path=args.db_path,
        window=args.window
    )

    # Explore
    success = explorer.explore_all(
        symbols=args.symbols,
        export=args.export
    )

    if success:
        print("\n" + "="*70)
        print("✓ FEATURE EXPLORATION COMPLETE")
        print("="*70)
        sys.exit(0)
    else:
        print("\n✗ Exploration failed")
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
