#!/usr/bin/env python3
"""
Step 2: Fit Continuous WoE for Selected Features

Fits OptBinning transformers with special parameters for the selected top 400 features:
- max_n_bins = 8 (more bins for continuous WoE)
- min_bin_size = 0.05 (5%)

These are the FINAL WoE transformers that will be used for model training.
"""

import sys
import sqlite3
import pandas as pd
import pickle
import json
import numpy as np
from pathlib import Path
from datetime import datetime
from optbinning import OptimalBinning

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def load_selected_features(conn, target_symbol: str) -> list:
    """Load selected feature names for a target symbol."""
    query = """
        SELECT feature_name
        FROM selected_features
        WHERE symbol = ?
        ORDER BY rank
    """
    df = pd.read_sql_query(query, conn, params=(target_symbol,))
    return df['feature_name'].tolist()


def load_all_features(conn) -> pd.DataFrame:
    """Load all features (trades, IV, HV) from all 73 symbols."""
    print("\nLoading features from all 73 symbols...")

    # 1. Load all trades features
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

    # 2. Load all IV features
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

    # 3. Load all HV features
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

    # 4. Merge all features
    df_all = pd.concat([df_trades_wide, df_iv_wide, df_hv_wide], axis=1)

    print(f"  ✓ Loaded {len(df_all)} dates with {len(df_all.columns)} features")

    return df_all


def load_targets(conn, target_symbol: str) -> pd.DataFrame:
    """Load targets for a symbol."""
    query = """
        SELECT date, target_value
        FROM model_targets
        WHERE symbol = ?
        AND target_value IS NOT NULL
        ORDER BY date
    """
    df = pd.read_sql_query(query, conn, params=(target_symbol,))
    df['date'] = pd.to_datetime(df['date'])
    return df


def fit_continuous_woe(feature_values: pd.Series, target_values: pd.Series,
                       feature_name: str, target_symbol: str) -> dict:
    """
    Fit OptBinning transformer for continuous WoE.

    Parameters:
        max_n_bins = 8 (more granular)
        min_bin_size = 0.05 (5%)
    """
    try:
        # Remove NaN values
        mask = ~(feature_values.isna() | target_values.isna())
        X = feature_values[mask].values
        y = target_values[mask].values

        if len(X) < 100 or len(np.unique(y)) < 2:
            return None

        # Fit OptBinning with continuous WoE parameters
        optb = OptimalBinning(
            name=feature_name,
            dtype='numerical',
            solver='mip',
            max_n_bins=8,          # More bins for continuous WoE
            min_bin_size=0.05,     # 5% per bin
            monotonic_trend='auto'
        )

        optb.fit(X, y)

        # Build binning table first (required to access IV)
        binning_table_df = optb.binning_table.build()

        # Get information value (from binning_table property after building)
        iv = optb.binning_table.iv

        # Get bin splits
        splits = optb.splits
        if splits is None:
            splits = []
        else:
            splits = splits.tolist()

        # Calculate n_bins from splits (n_bins = len(splits) + 1)
        n_bins = len(optb.splits) + 1 if optb.splits is not None else 1

        # Serialize transformer
        transformer_blobs = pickle.dumps(optb)

        # Get WoE stats (from the built DataFrame)
        woe_stats = binning_table_df.to_json()

        return {
            'transformer': transformer_blobs,
            'iv': iv,
            'splits': json.dumps(splits),
            'n_bins': n_bins,
            'woe_stats': woe_stats
        }

    except Exception as e:
        print(f"      ✗ Error fitting {feature_name}: {e}")
        return None


def fit_woe_for_target(conn, target_symbol: str, df_all_features: pd.DataFrame) -> int:
    """Fit continuous WoE for selected features of a target symbol."""
    print(f"\n{'='*70}")
    print(f"Fitting Continuous WoE for: {target_symbol}")
    print(f"{'='*70}")

    # Load selected features
    selected_features = load_selected_features(conn, target_symbol)
    print(f"  Selected features: {len(selected_features)}")

    # Load targets
    df_targets = load_targets(conn, target_symbol)
    print(f"  Targets: {len(df_targets)}")

    # Merge features with targets
    df = pd.merge(df_all_features, df_targets, on='date', how='inner')
    print(f"  Merged dataset: {len(df)} samples")

    # Clear old continuous WoE transformers
    conn.execute("DELETE FROM woe_bins_continuous WHERE symbol = ?", (target_symbol,))

    # Fit continuous WoE for each selected feature
    fitted_count = 0
    skipped_count = 0

    for i, feature_name in enumerate(selected_features):
        if (i + 1) % 50 == 0:
            print(f"    Progress: {i+1}/{len(selected_features)} ({100*(i+1)/len(selected_features):.1f}%)")

        if feature_name not in df.columns:
            print(f"      ⚠ Feature not found: {feature_name}")
            skipped_count += 1
            continue

        # Fit continuous WoE
        result = fit_continuous_woe(
            df[feature_name],
            df['target_value'],
            feature_name,
            target_symbol
        )

        if result:
            # Insert into woe_bins_continuous table
            query = """
                INSERT INTO woe_bins_continuous (
                    symbol, feature_name, binning_transformer,
                    n_bins, splits, iv, woe_stats
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """
            conn.execute(query, [
                target_symbol,
                feature_name,
                result['transformer'],
                result['n_bins'],
                result['splits'],
                result['iv'],
                result['woe_stats']
            ])
            fitted_count += 1
        else:
            skipped_count += 1

        # Commit every 50 features
        if (i + 1) % 50 == 0:
            conn.commit()

    conn.commit()

    print(f"\n  ✓ Fitted: {fitted_count}")
    print(f"  ⚠ Skipped: {skipped_count}")

    return fitted_count


def main():
    db_path = "db/sentiment_data.db"

    print("="*70)
    print("STEP 2: FIT CONTINUOUS WOE FOR SELECTED FEATURES")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"\nConfiguration:")
    print(f"  - Features per target: 400 (selected by IV)")
    print(f"  - max_n_bins: 8 (continuous WoE)")
    print(f"  - min_bin_size: 0.05 (5%)")

    conn = sqlite3.connect(db_path)

    try:
        # Create woe_bins_continuous table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS woe_bins_continuous (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                feature_name TEXT NOT NULL,
                binning_transformer BLOB NOT NULL,
                n_bins INTEGER NOT NULL,
                splits TEXT,
                iv REAL,
                woe_stats TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, feature_name)
            )
        """)
        conn.commit()

        # Check if step 1 completed
        query = "SELECT COUNT(*) as count FROM selected_features"
        df = pd.read_sql_query(query, conn)
        count = df['count'].iloc[0]

        if count == 0:
            print("\n✗ No selected features found!")
            print("Run step 1 first: python3 v4/scripts/step1_select_top_400_features.py")
            return

        print(f"\n✓ Selected features found: {count}")

        # Load all features once
        df_all_features = load_all_features(conn)

        # Fit continuous WoE for each target
        target_symbols = ['SPY', 'QQQ', 'IWM']
        total_fitted = 0

        for target_symbol in target_symbols:
            fitted = fit_woe_for_target(conn, target_symbol, df_all_features)
            total_fitted += fitted

        print("\n" + "="*70)
        print("STEP 2 COMPLETE")
        print("="*70)

        # Summary
        query = "SELECT COUNT(*) as count FROM woe_bins_continuous"
        df = pd.read_sql_query(query, conn)
        total_continuous = df['count'].iloc[0]

        query = "SELECT COUNT(DISTINCT symbol) as count FROM woe_bins_continuous"
        df = pd.read_sql_query(query, conn)
        symbols = df['count'].iloc[0]

        print(f"\nSummary:")
        print(f"  Total continuous WoE transformers: {total_continuous:,}")
        print(f"  Target symbols: {symbols}")
        print(f"  Expected: 1,200 (400 × 3)")

        print(f"\n✓ Continuous WoE transformers saved to woe_bins_continuous")
        print(f"\nNext: Run step 3 - xgboost_feature_selection.py")
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
