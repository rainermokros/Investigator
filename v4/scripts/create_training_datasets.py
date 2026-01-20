#!/usr/bin/env python3
"""
Step 1: Create Final WoE-Transformed Training Datasets

This script:
1. Loads the approved top 100 features per target
2. Applies WoE transformation using woe_bins_continuous transformers
3. Combines with 40 new features (momentum/trend/alpha/volume)
4. Creates final training datasets ready for model training
5. Saves to database tables: training_datasets

Usage:
    python3 v4/scripts/create_training_datasets.py
"""

import sys
import sqlite3
import pandas as pd
import pickle
import numpy as np
from pathlib import Path
from datetime import datetime

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def load_approved_features(conn, target_symbol: str) -> list:
    """Load approved feature names for a target symbol."""
    query = """
        SELECT feature_name
        FROM top_features
        WHERE symbol = ?
        ORDER BY rank
    """
    df = pd.read_sql_query(query, conn, params=(target_symbol,))
    return df['feature_name'].tolist()


def apply_woe_transform(feature_values: pd.Series, transformer_blob: bytes) -> pd.Series:
    """Apply WoE transformation to a feature using pre-fitted transformer."""
    try:
        optb = pickle.loads(transformer_blob)
        # Transform using the binning table
        binning_table = optb.binning_table.build()
        # Get WoE values
        woe_values = binning_table['WoE'].values

        # Map original values to WoE bins
        # This is a simplified approach - OptBinning has a transform method
        transformed = optb.transform(feature_values.values, metric="woe")

        return pd.Series(transformed, index=feature_values.index)
    except Exception as e:
        print(f"    ⚠ Warning: WoE transform failed: {e}")
        return feature_values  # Return original if transform fails


def create_training_dataset(conn, target_symbol: str) -> pd.DataFrame:
    """Create WoE-transformed training dataset for a target symbol."""
    print(f"\n{'='*70}")
    print(f"Creating training dataset for: {target_symbol}")
    print(f"{'='*70}")

    # Load approved feature names
    approved_features = load_approved_features(conn, target_symbol)
    print(f"  Approved features: {len(approved_features)}")

    # Load raw features (trades, IV, HV)
    print(f"\n  Loading raw features...")

    # 1. Load trades features
    query = """
        SELECT symbol, date,
               IntraBaStrength, WickBodyRatio, UpperWick, LowerWick,
               PriceEfficiencyRatio, AverageDeviation, VolumeConcentration,
               AvgPositionStrength, TradeSize, TradeImpact, AvgDevNorm,
               CloseVsAvg, OpenEfficiency, MidpointBias, ClosePosition,
               OpenPosition, BodyMidpoint, VolumePerPrice, TradeVelocity,
               VolumeIntensity, BarCountEfficiency, VolumeRangePressure,
               TotalWickRatio, WickImbalance, BodySymmetry, TradeDensity,
               AverageReversion, RangeUtilization, VolumeAverageGap, BodyPosition
        FROM trades_features_daily
        ORDER BY symbol, date
    """
    df_trades = pd.read_sql_query(query, conn)
    df_trades['date'] = pd.to_datetime(df_trades['date'])

    trades_features = [c for c in df_trades.columns if c not in ['symbol', 'date']]
    df_trades_wide = df_trades.pivot(index='date', columns='symbol', values=trades_features)
    df_trades_wide.columns = [f"{feat}_{sym}" for sym, feat in df_trades_wide.columns]

    # 2. Load IV features
    query = """
        SELECT symbol, date,
               IVPremiumShift, IVExpectationRange, IVRichness, IVCheapness,
               IVMomentum, IVSkewDirection, OptionDemandPressure, IVBuyingInterest,
               IVSellingPressure, IVAccumulation, IVDistribution, IVAbsorption,
               FearGaugeShift, ComplacencyGauge, IVPanicRatio, IVStressTest,
               MarketAnxiety, IVRelaxation, IVEfficiency, IVMeanReversion,
               IVOscillation, IVStabilization, IVConvergence, IVRegimeLevel,
               IVTrendStrength, IVBodyRatio, IVWickRatio, IVUpperRejection,
               IVLowerSupport, IVCrushPotential, IVExpansionRoom, IVAsymmetry,
               PremiumExhaustion, IVRecoveryStrength, IVPeakDecay, IVVolatility,
               IVMidpointCross, IVBodyPosition, IVCenterGravity, IVPremiumGradient,
               VolSellSignal, VolBuySignal, IVRankIntrabar, PremiumDecayRate,
               IVSpikeMagnitude
        FROM iv_features_daily
        ORDER BY symbol, date
    """
    df_iv = pd.read_sql_query(query, conn)
    df_iv['date'] = pd.to_datetime(df_iv['date'])

    iv_features = [c for c in df_iv.columns if c not in ['symbol', 'date']]
    df_iv_wide = df_iv.pivot(index='date', columns='symbol', values=iv_features)
    df_iv_wide.columns = [f"{feat}_{sym}" for sym, feat in df_iv_wide.columns]

    # 3. Load HV features
    query = """
        SELECT symbol, date,
               HVPremiumShift, HVExpectationRange, HVRichness, HVCheapness,
               HVMomentum, HVSkewDirection, HVPressure, HVStrength, HVWeakness,
               HVAccumulation, HVDistribution, HVAbsorption, HVSurge,
               HVSupport, HVPanicRatio, HVStressTest, HVAnxiety, HVRelaxation,
               HVEfficiency, HVMeanReversion, HVOscillation, HVStabilization,
               HVConvergence, HVRegimeLevel, HVTrendStrength, HVBodyRatio,
               HVWickRatio, HVUpperRejection, HVLowerSupport, HVDecayPotential,
               HVExpansionRoom, HVAsymmetry, HVPremiumExhaustion, HVRecoveryStrength,
               HVPeakDecay, HVVolatility, HVMidpointCross, HVBodyPosition,
               HVCenterGravity, HVPremiumGradient, HVHighSignal, HVLowSignal,
               HVRankIntrabar, HVDecayRate, HVSpikeMagnitude
        FROM hv_features_daily
        ORDER BY symbol, date
    """
    df_hv = pd.read_sql_query(query, conn)
    df_hv['date'] = pd.to_datetime(df_hv['date'])

    hv_features = [c for c in df_hv.columns if c not in ['symbol', 'date']]
    df_hv_wide = df_hv.pivot(index='date', columns='symbol', values=hv_features)
    df_hv_wide.columns = [f"{feat}_{sym}" for sym, feat in df_hv_wide.columns]

    # 4. Merge all raw features
    df_all = pd.concat([df_trades_wide, df_iv_wide, df_hv_wide], axis=1)

    # 5. Load new features (40 features)
    query = """
        SELECT date,
               momentum_1d, momentum_2d, momentum_3d, momentum_4d, momentum_5d,
               momentum_6d, momentum_7d, momentum_8d, momentum_9d, momentum_10d,
               trend_z_10, trend_z_20, trend_z_30, trend_z_40, trend_z_50,
               trend_z_60, trend_z_70, trend_z_80, trend_z_90, trend_z_100,
               alpha_1d, alpha_2d, alpha_3d, alpha_4d, alpha_5d,
               alpha_6d, alpha_7d, alpha_8d, alpha_9d, alpha_10d,
               volume_ratio_1d, volume_ratio_2d, volume_ratio_3d, volume_ratio_4d, volume_ratio_5d,
               volume_ratio_6d, volume_ratio_7d, volume_ratio_8d, volume_ratio_9d, volume_ratio_10d
        FROM new_features_daily
        WHERE symbol = ?
        ORDER BY date
    """
    df_new = pd.read_sql_query(query, conn, params=(target_symbol,))
    df_new['date'] = pd.to_datetime(df_new['date'])

    # 6. Load targets
    query = """
        SELECT date, target_value
        FROM model_targets
        WHERE symbol = ?
        AND target_value IS NOT NULL
        ORDER BY date
    """
    df_targets = pd.read_sql_query(query, conn, params=(target_symbol,))
    df_targets['date'] = pd.to_datetime(df_targets['date'])

    # 7. Merge all
    df = pd.merge(df_all, df_new, on='date', how='inner')
    df = pd.merge(df, df_targets, on='date', how='inner')

    print(f"  Merged dataset: {len(df)} samples × {len(df.columns)-2} features")

    # 8. Apply WoE transformation to approved features
    print(f"\n  Applying WoE transformation...")

    # Get WoE transformers for approved features
    approved_woe_features = [f for f in approved_features if not f.startswith(('momentum_', 'trend_z_', 'alpha_', 'volume_ratio_'))]

    for i, feature_name in enumerate(approved_woe_features):
        if (i + 1) % 20 == 0:
            print(f"    Progress: {i+1}/{len(approved_woe_features)}")

        # Load WoE transformer
        query = """
            SELECT binning_transformer
            FROM woe_bins_continuous
            WHERE symbol = ? AND feature_name = ?
        """
        result = conn.execute(query, (target_symbol, feature_name)).fetchone()

        if result and feature_name in df.columns:
            transformer_blob = result[0]
            # Apply WoE transformation
            df[feature_name] = apply_woe_transform(df[feature_name], transformer_blob)

    # 9. Filter to approved features + target
    new_features = [
        'momentum_1d', 'momentum_2d', 'momentum_3d', 'momentum_4d', 'momentum_5d',
        'momentum_6d', 'momentum_7d', 'momentum_8d', 'momentum_9d', 'momentum_10d',
        'trend_z_10', 'trend_z_20', 'trend_z_30', 'trend_z_40', 'trend_z_50',
        'trend_z_60', 'trend_z_70', 'trend_z_80', 'trend_z_90', 'trend_z_100',
        'alpha_1d', 'alpha_2d', 'alpha_3d', 'alpha_4d', 'alpha_5d',
        'alpha_6d', 'alpha_7d', 'alpha_8d', 'alpha_9d', 'alpha_10d',
        'volume_ratio_1d', 'volume_ratio_2d', 'volume_ratio_3d', 'volume_ratio_4d', 'volume_ratio_5d',
        'volume_ratio_6d', 'volume_ratio_7d', 'volume_ratio_8d', 'volume_ratio_9d', 'volume_ratio_10d'
    ]

    # Keep only approved features and new features that exist
    feature_cols = [c for c in approved_features if c in df.columns]
    feature_cols.extend([c for c in new_features if c in df.columns])

    # Remove duplicates
    feature_cols = list(dict.fromkeys(feature_cols))

    df_final = df[['date'] + feature_cols + ['target_value']].copy()

    # Handle missing values
    df_final = df_final.fillna(0)
    df_final = df_final.replace([np.inf, -np.inf], 0)

    print(f"\n  ✓ Final dataset: {len(df_final)} samples × {len(feature_cols)} features")

    return df_final


def main():
    db_path = "db/sentiment_data.db"

    print("="*70)
    print("CREATE FINAL WOE-TRANSFORMED TRAINING DATASETS")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    conn = sqlite3.connect(db_path)

    try:
        # Create training_datasets table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS training_datasets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                date TEXT NOT NULL,
                features TEXT NOT NULL,
                target_value INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, date)
            )
        """)
        conn.commit()

        target_symbols = ['SPY', 'QQQ', 'IWM']

        for target_symbol in target_symbols:
            # Create training dataset
            df = create_training_dataset(conn, target_symbol)

            # Save to database
            print(f"\n  Saving to database...")

            # Clear old data
            conn.execute("DELETE FROM training_datasets WHERE symbol = ?", (target_symbol,))

            # Insert new data
            for _, row in df.iterrows():
                # Convert features to JSON
                features_dict = {k: v for k, v in row.items() if k not in ['date', 'target_value']}
                features_json = json.dumps(features_dict)

                conn.execute("""
                    INSERT INTO training_datasets (symbol, date, features, target_value)
                    VALUES (?, ?, ?, ?)
                """, [target_symbol, row['date'].strftime('%Y-%m-%d'), features_json, int(row['target_value'])])

            conn.commit()

            print(f"  ✓ Saved {len(df)} rows to training_datasets")

        print("\n" + "="*70)
        print("TRAINING DATASETS CREATED")
        print("="*70)
        print(f"\n✓ Training datasets ready for model training")
        print(f"✓ Data stored in: training_datasets table")
        print(f"\nNext: Step 2 - Train models (Logistic Regression + XGBoost)")
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    finally:
        conn.close()


if __name__ == '__main__':
    import json
    main()
