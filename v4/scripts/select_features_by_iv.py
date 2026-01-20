#!/usr/bin/env python3
"""
V4 Feature Selection by Information Value (IV)

Selects top 400-500 features for EACH target symbol (SPY, QQQ, IWM).
Each target gets its own ranked list of features from ALL 73 sources.

Output: selected_features table
- SPY: Top 400 features ranked by IV
- QQQ: Top 400 features ranked by IV
- IWM: Top 400 features ranked by IV

These selected feature names are the INPUT for the ML models.
"""

import sys
import sqlite3
import pandas as pd
from pathlib import Path
from datetime import datetime

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def select_features_for_target(conn, target_symbol: str, top_n: int = 400) -> pd.DataFrame:
    """
    Select top N features for a target symbol based on IV.

    Args:
        conn: Database connection
        target_symbol: SPY, QQQ, or IWM
        top_n: Number of top features to select (default: 400)

    Returns:
        DataFrame with selected features ranked by IV
    """
    print(f"\n{'='*70}")
    print(f"Selecting top {top_n} features for {target_symbol}")
    print(f"{'='*70}")

    # Load all WoE transformers for this target symbol
    query = """
        SELECT
            symbol,
            feature_name,
            iv,
            n_bins
        FROM woe_bins
        WHERE symbol = ?
        AND iv IS NOT NULL
        ORDER BY iv DESC
    """

    df = pd.read_sql_query(query, conn, params=(target_symbol,))

    if len(df) == 0:
        print(f"  ✗ No WoE transformers found for {target_symbol}")
        return None

    print(f"  Total WoE transformers: {len(df):,}")

    # Select top N
    df_selected = df.head(top_n).copy()
    df_selected['rank'] = range(1, len(df_selected) + 1)

    print(f"  Selected: {len(df_selected):,}")
    print(f"  Min IV (selected): {df_selected['iv'].min():.4f}")
    print(f"  Max IV (selected): {df_selected['iv'].max():.4f}")
    print(f"  Average IV (selected): {df_selected['iv'].mean():.4f}")

    # Show sample top features
    print(f"\n  Top 10 features:")
    for _, row in df_selected.head(10).iterrows():
        print(f"    {row['rank']:3d}. {row['feature_name']:50s} IV={row['iv']:.4f}")

    return df_selected


def save_selected_features(conn, df_selected: pd.DataFrame, target_symbol: str):
    """
    Save selected features to database.
    """
    # Clear old entries for this symbol
    conn.execute("DELETE FROM selected_features WHERE symbol = ?", (target_symbol,))

    # Insert new entries
    for _, row in df_selected.iterrows():
        query = """
            INSERT INTO selected_features (symbol, feature_name, rank, iv)
            VALUES (?, ?, ?, ?)
        """
        conn.execute(query, [
            target_symbol,
            row['feature_name'],
            row['rank'],
            row['iv']
        ])

    conn.commit()
    print(f"  ✓ Saved to selected_features table")


def main():
    db_path = "db/sentiment_data.db"
    top_n = 400  # Top 400 features per target

    print("="*70)
    print("V4 FEATURE SELECTION BY INFORMATION VALUE")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"\nConfiguration:")
    print(f"  - Select top {top_n} features per target symbol")
    print(f"  - Target symbols: SPY, QQQ, IWM")
    print(f"  - Total output: {top_n * 3:,} features")

    conn = sqlite3.connect(db_path)

    try:
        # Check if WoE bins are populated
        query = "SELECT COUNT(*) as count FROM woe_bins"
        df = pd.read_sql_query(query, conn)
        total_woe = df['count'].iloc[0]

        if total_woe < 1000:
            print(f"\n⚠️  WARNING: Only {total_woe} WoE transformers found!")
            print(f"Expected: ~16,423 (3 targets × 73 sources × 77 features)")
            print(f"\nFeature selection will use available data only.")
            print(f"Run 'fit_woe_all_features.py' first to fit all transformers.")

        target_symbols = ['SPY', 'QQQ', 'IWM']
        all_selected = []

        for target_symbol in target_symbols:
            df_selected = select_features_for_target(conn, target_symbol, top_n)

            if df_selected is not None and len(df_selected) > 0:
                save_selected_features(conn, df_selected, target_symbol)
                all_selected.append(df_selected)

        if all_selected:
            print("\n" + "="*70)
            print("FEATURE SELECTION COMPLETE")
            print("="*70)

            # Summary
            query = """
                SELECT
                    symbol,
                    COUNT(*) as count,
                    MIN(iv) as min_iv,
                    MAX(iv) as max_iv,
                    AVG(iv) as avg_iv
                FROM selected_features
                GROUP BY symbol
                ORDER BY symbol
            """
            df_summary = pd.read_sql_query(query, conn)

            print(f"\nPer-target summary:")
            for _, row in df_summary.iterrows():
                print(f"  {row['symbol']}:")
                print(f"    Features: {row['count']:,}")
                print(f"    IV range: {row['min_iv']:.4f} - {row['max_iv']:.4f}")
                print(f"    Average IV: {row['avg_iv']:.4f}")

            print(f"\n✓ Selected features saved to database")
            print(f"✓ These are the INPUT feature names for ML models")
            print(f"✓ Each target symbol has its own top {top_n} features")
            print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

            # Export to CSV for reference
            df_all = pd.concat(all_selected, ignore_index=False)
            output_file = "v4/data/selected_features.csv"
            Path(output_file).parent.mkdir(parents=True, exist_ok=True)
            df_all.to_csv(output_file, index=False)
            print(f"\n✓ Exported to {output_file}")

        else:
            print("\n✗ No features selected - check WoE transformers")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
