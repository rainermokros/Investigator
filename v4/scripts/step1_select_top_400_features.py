#!/usr/bin/env python3
"""
Step 1: Select Top 400 Features by IV

After WoE fitting completes, select top 400 features per target symbol based on IV scores.
Saves feature names for continuous WoE fitting in Step 2.
"""

import sys
import sqlite3
import pandas as pd
from pathlib import Path
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def main():
    db_path = "db/sentiment_data.db"
    top_n = 400

    print("="*70)
    print("STEP 1: SELECT TOP 400 FEATURES BY IV")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Features per target: {top_n}")

    conn = sqlite3.connect(db_path)

    try:
        # Create selected_features table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS selected_features (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                feature_name TEXT NOT NULL,
                rank INTEGER NOT NULL,
                iv REAL NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, feature_name)
            )
        """)
        conn.commit()

        # Check if WoE fitting is complete
        query = "SELECT COUNT(*) as count FROM woe_bins"
        df = pd.read_sql_query(query, conn)
        total_woe = df['count'].iloc[0]

        if total_woe < 10000:
            print(f"\n⚠️  WARNING: Only {total_woe:,} WoE transformers found!")
            print(f"Expected: ~27,156 (3 targets × 73 sources × 124 features)")
            print(f"Waiting for WoE fitting to complete...")
            print(f"Run: select_top_400_features.py after fit_woe_all_features.py completes")
            return

        print(f"\n✓ WoE transformers found: {total_woe:,}")

        target_symbols = ['SPY', 'QQQ', 'IWM']
        all_selected = []

        for target_symbol in target_symbols:
            print(f"\n{'='*70}")
            print(f"Processing {target_symbol}...")
            print(f"{'='*70}")

            # Select top N features by IV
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
                LIMIT ?
            """

            df = pd.read_sql_query(query, conn, params=(target_symbol, top_n))
            df['rank'] = range(1, len(df) + 1)

            print(f"  Selected: {len(df)} features")
            print(f"  Min IV: {df['iv'].min():.4f}")
            print(f"  Max IV: {df['iv'].max():.4f}")
            print(f"  Mean IV: {df['iv'].mean():.4f}")

            # Save to database
            conn.execute("DELETE FROM selected_features WHERE symbol = ?", (target_symbol,))

            for _, row in df.iterrows():
                conn.execute("""
                    INSERT INTO selected_features (symbol, feature_name, rank, iv)
                    VALUES (?, ?, ?, ?)
                """, [target_symbol, row['feature_name'], row['rank'], row['iv']])

            conn.commit()

            # Show top 10
            print(f"\n  Top 10 features:")
            for _, row in df.head(10).iterrows():
                print(f"    {row['rank']:3d}. {row['feature_name']:50s} IV={row['iv']:.4f}")

            all_selected.append(df)

        # Export to CSV for next step
        df_all = pd.concat(all_selected, ignore_index=False)
        output_file = "v4/data/top_400_features_by_iv.csv"
        Path(output_file).parent.mkdir(parents=True, exist_ok=True)
        df_all.to_csv(output_file, index=False)

        print("\n" + "="*70)
        print("STEP 1 COMPLETE")
        print("="*70)
        print(f"✓ Selected features saved to database")
        print(f"✓ Exported to {output_file}")
        print(f"\nNext: Run step 2 - fit_continuous_woe.py")
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
