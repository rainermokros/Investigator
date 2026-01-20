#!/usr/bin/env python3
"""
Save Approved Feature Names for Daily Model Drift Monitoring

This script:
1. Loads the approved top 100 features per target from top_features table
2. Saves them to multiple formats for daily monitoring:
   - CSV: For easy review and comparison
   - JSON: For programmatic access
   - SQL: For database queries
3. Creates a monitoring structure to track feature importance over time

Usage:
    python3 v4/scripts/save_approved_features.py
"""

import sys
import sqlite3
import pandas as pd
import json
from pathlib import Path
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def save_approved_features():
    """Save approved features for daily monitoring."""
    db_path = "db/sentiment_data.db"
    output_dir = project_root / "v4" / "data" / "approved_features"
    output_dir.mkdir(parents=True, exist_ok=True)

    print("="*70)
    print("SAVE APPROVED FEATURES FOR MODEL DRIFT MONITORING")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Output: {output_dir}")
    print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    conn = sqlite3.connect(db_path)

    try:
        target_symbols = ['SPY', 'QQQ', 'IWM']
        all_features = {}

        for target_symbol in target_symbols:
            print(f"\n{'='*70}")
            print(f"Loading features for: {target_symbol}")
            print(f"{'='*70}")

            # Load top 100 features
            query = """
                SELECT feature_name, importance, rank
                FROM top_features
                WHERE symbol = ?
                ORDER BY rank
            """
            df = pd.read_sql_query(query, conn, params=(target_symbol,))

            print(f"  Loaded: {len(df)} features")
            print(f"  Min importance: {df['importance'].min():.6f}")
            print(f"  Max importance: {df['importance'].max():.6f}")
            print(f"  Avg importance: {df['importance'].mean():.6f}")

            all_features[target_symbol] = df

            # Save to CSV
            csv_file = output_dir / f"{target_symbol}_top_100_features.csv"
            df.to_csv(csv_file, index=False)
            print(f"  ✓ Saved to {csv_file}")

            # Save feature names to text file (one per line)
            txt_file = output_dir / f"{target_symbol}_feature_names.txt"
            with open(txt_file, 'w') as f:
                for feature_name in df['feature_name'].tolist():
                    f.write(f"{feature_name}\n")
            print(f"  ✓ Saved to {txt_file}")

        # Save combined CSV
        df_all = pd.concat([
            df.assign(symbol=target_symbol)
            for target_symbol, df in all_features.items()
        ], ignore_index=True)

        combined_csv = output_dir / "all_targets_top_100_features.csv"
        df_all.to_csv(combined_csv, index=False)
        print(f"\n✓ Combined CSV saved to {combined_csv}")

        # Save to JSON
        json_file = output_dir / "approved_features.json"
        json_data = {
            'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'targets': {
                target_symbol: {
                    'count': len(df),
                    'features': df.to_dict('records')
                }
                for target_symbol, df in all_features.items()
            }
        }

        with open(json_file, 'w') as f:
            json.dump(json_data, f, indent=2)
        print(f"✓ JSON saved to {json_file}")

        # Create monitoring SQL view
        # This view will be used to daily check feature importance
        conn.execute("""
            CREATE VIEW IF NOT EXISTS v_approved_features AS
            SELECT
                symbol,
                feature_name,
                importance,
                rank,
                created_at
            FROM top_features
            ORDER BY symbol, rank
        """)
        conn.commit()
        print(f"✓ Created SQL view: v_approved_features")

        # Create a snapshot table for historical tracking
        conn.execute("""
            CREATE TABLE IF NOT EXISTS feature_importance_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_date TEXT NOT NULL,
                symbol TEXT NOT NULL,
                feature_name TEXT NOT NULL,
                importance REAL NOT NULL,
                rank INTEGER NOT NULL,
                UNIQUE(snapshot_date, symbol, feature_name)
            )
        """)

        # Take initial snapshot
        snapshot_date = datetime.now().strftime('%Y-%m-%d')
        for target_symbol, df in all_features.items():
            for _, row in df.iterrows():
                conn.execute("""
                    INSERT OR REPLACE INTO feature_importance_snapshots
                    (snapshot_date, symbol, feature_name, importance, rank)
                    VALUES (?, ?, ?, ?, ?)
                """, [snapshot_date, target_symbol, row['feature_name'], row['importance'], row['rank']])

        conn.commit()
        print(f"✓ Created snapshot table with initial data: {snapshot_date}")

        # Summary
        print("\n" + "="*70)
        print("FEATURE MONITORING SETUP COMPLETE")
        print("="*70)
        print("\nFiles created:")
        print(f"  1. {output_dir / 'SPY_top_100_features.csv'}")
        print(f"  2. {output_dir / 'QQQ_top_100_features.csv'}")
        print(f"  3. {output_dir / 'IWM_top_100_features.csv'}")
        print(f"  4. {output_dir / 'all_targets_top_100_features.csv'}")
        print(f"  5. {output_dir / 'approved_features.json'}")
        print(f"  6. Database view: v_approved_features")
        print(f"  7. Snapshot table: feature_importance_snapshots")

        print("\nDaily monitoring workflow:")
        print("  1. Run XGBoost feature importance on latest data")
        print("  2. Compare with saved baseline (this snapshot)")
        print("  3. Detect drift: features dropping in rank or importance")
        print("  4. Alert if drift > threshold (e.g., 20% change)")

        print(f"\nBaseline snapshot date: {snapshot_date}")
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    finally:
        conn.close()


if __name__ == '__main__':
    save_approved_features()
