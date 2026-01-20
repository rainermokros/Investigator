#!/usr/bin/env python3
"""
V4 WoE Binning - Cross-Asset Feature Engineering

Fits OptBinning transformers for:
- 3 target symbols (SPY, QQQ, IWM)
- Features from ALL 73 symbols
- Total: 3 × 73 × 124 = 27,156 WoE transformers

Breakdown per symbol:
- 30 trades features
- 47 IV features
- 47 HV features
- Total: 124 features per symbol

Each target symbol gets features from all 73 symbols (cross-asset features).
For example: SPY target uses SPY features + QQQ features + IWM features + GLD features + ...

Parameters:
- max_n_bins = 5
- min_bin_size = 0.05 (5%)
"""

import sys
import sqlite3
import pandas as pd
import pickle
import json
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import List, Dict
from optbinning import OptimalBinning

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def load_all_features(conn) -> pd.DataFrame:
    """
    Load features from ALL 73 symbols.

    Returns:
        DataFrame with all features from all symbols, indexed by date
    """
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

    # Pivot to wide format (one column per symbol-feature combination)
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

    # Pivot to wide format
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

    # Pivot to wide format
    hv_features = [c for c in df_hv.columns if c not in ['symbol', 'date']]
    df_hv_wide = df_hv.pivot(index='date', columns='symbol', values=hv_features)
    df_hv_wide.columns = [f"{feat}_{sym}" for sym, feat in df_hv_wide.columns]

    # 4. Merge trades, IV and HV features
    df_all = pd.concat([df_trades_wide, df_iv_wide, df_hv_wide], axis=1)

    print(f"  ✓ Loaded {len(df_all)} dates with {len(df_all.columns)} features")
    print(f"    (From 73 symbols × 124 features per symbol)")

    return df_all


def load_targets_for_symbol(conn, target_symbol: str) -> pd.DataFrame:
    """
    Load targets for a specific symbol.

    Returns:
        DataFrame with date and target_value
    """
    query = """
        SELECT date, target_value
        FROM model_targets
        WHERE symbol = ?
        AND target_value IS NOT NULL
        ORDER BY date
    """
    df_targets = pd.read_sql_query(query, conn, params=(target_symbol,))
    df_targets['date'] = pd.to_datetime(df_targets['date'])

    return df_targets


def fit_woe_transformer(feature_values: pd.Series, target_values: pd.Series,
                        feature_name: str, target_symbol: str,
                        show_error: bool = False) -> dict:
    """
    Fit OptBinning transformer for a single feature.

    Parameters:
        max_n_bins = 5
        min_bin_size = 0.05 (5%)
        show_error: If True, print error messages (for first few failures)

    Returns:
        dict with transformer, IV, splits, n_bins
    """
    try:
        # Remove NaN values
        mask = ~(feature_values.isna() | target_values.isna())
        X = feature_values[mask].values
        y = target_values[mask].values

        if len(X) < 100 or len(np.unique(y)) < 2:
            if show_error:
                print(f"      ⚠ Skipped {feature_name}: insufficient data (n={len(X)}, unique_y={len(np.unique(y))})")
            return None

        # Fit OptBinning with user-specified parameters
        optb = OptimalBinning(
            name=feature_name,
            dtype='numerical',
            solver='mip',
            max_n_bins=5,          # User specified
            min_bin_size=0.05,     # 5% per bin (user specified)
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
        if show_error:
            print(f"      ✗ Error fitting {feature_name}: {e}")
        return None


def fit_woe_for_target_symbol(conn, target_symbol: str, df_all_features: pd.DataFrame) -> int:
    """
    Fit WoE transformers for all features for one target symbol.

    Uses ALL features from ALL 73 symbols to predict this target.

    Returns:
        Number of transformers fitted
    """
    print(f"\n{'='*70}")
    print(f"Fitting WoE transformers for target: {target_symbol}")
    print(f"  Using features from ALL 73 symbols (cross-asset)")
    print(f"{'='*70}")

    # Load targets for this symbol
    df_targets = load_targets_for_symbol(conn, target_symbol)

    if len(df_targets) == 0:
        print(f"  ✗ No targets for {target_symbol}")
        return 0

    # Merge features with targets
    df = pd.merge(df_all_features, df_targets, on='date', how='inner')

    print(f"  Merged dataset: {len(df)} samples")

    # Get feature columns (all except date and target)
    feature_cols = [c for c in df.columns if c not in ['date', 'target_value']]
    print(f"  Features to process: {len(feature_cols)}")

    # Fit transformer for each feature
    fitted_count = 0
    skipped_count = 0
    existing_count = 0
    error_count = 0
    errors_shown = 0
    max_errors_to_show = 10

    for i, feature_name in enumerate(feature_cols):
        if (i + 1) % 500 == 0:
            print(f"    Progress: {i+1}/{len(feature_cols)} ({100*(i+1)/len(feature_cols):.1f}%)")

        # Check if already exists for this target_symbol
        query = """
            SELECT id FROM woe_bins
            WHERE symbol = ? AND feature_name = ?
        """
        existing = conn.execute(query, (target_symbol, feature_name)).fetchone()

        if existing:
            existing_count += 1
            fitted_count += 1
            continue

        # Fit transformer (show error for first few failures only)
        show_error = errors_shown < max_errors_to_show
        result = fit_woe_transformer(
            df[feature_name],
            df['target_value'],
            feature_name,
            target_symbol,
            show_error=show_error
        )

        if result:
            # Insert into database
            query = """
                INSERT INTO woe_bins (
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
            # Feature failed to fit (either insufficient data or exception)
            error_count += 1
            skipped_count += 1
            if show_error:
                errors_shown += 1

        # Commit every 100 features to avoid large transactions
        if (i + 1) % 100 == 0:
            conn.commit()

    conn.commit()

    print(f"\n  ✓ Newly fitted: {fitted_count}")
    print(f"  ⚠ Skipped (failed): {skipped_count}")
    if error_count > 0:
        print(f"    (Showing first {min(errors_shown, max_errors_to_show)} errors, {error_count - errors_shown} more hidden)")
    print(f"  ✓ Already existed: {existing_count}")
    print(f"  Total: {fitted_count + skipped_count + existing_count}")

    return fitted_count


def main():
    db_path = "db/sentiment_data.db"

    print("="*70)
    print("V4 WOE BINNING - CROSS-ASSET FEATURE ENGINEERING")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"\nConfiguration:")
    print(f"  - Target symbols: SPY, QQQ, IWM (3)")
    print(f"  - Feature sources: ALL 73 symbols")
    print(f"  - Features per symbol: 124 (30 trades + 47 IV + 47 HV)")
    print(f"  - Total WoE transformers: 3 × 73 × 124 = 27,156")
    print(f"  - max_n_bins: 5")
    print(f"  - min_bin_size: 0.05 (5%)")

    conn = sqlite3.connect(db_path)

    try:
        # Load all features once (from all 73 symbols)
        df_all_features = load_all_features(conn)

        # Target symbols
        target_symbols = ['SPY', 'QQQ', 'IWM']

        # Fit WoE transformers for each target symbol
        total_fitted = 0

        for target_symbol in target_symbols:
            fitted = fit_woe_for_target_symbol(conn, target_symbol, df_all_features)
            total_fitted += fitted

        print("\n" + "="*70)
        print("WOE BINNING COMPLETE")
        print("="*70)

        # Summary
        query = "SELECT COUNT(*) as count FROM woe_bins"
        df = pd.read_sql_query(query, conn)
        total_transformers = df['count'].iloc[0]

        query = "SELECT COUNT(DISTINCT symbol) as count FROM woe_bins"
        df = pd.read_sql_query(query, conn)
        symbols_count = df['count'].iloc[0]

        query = "SELECT COUNT(DISTINCT feature_name) as count FROM woe_bins"
        df = pd.read_sql_query(query, conn)
        features_count = df['count'].iloc[0]

        print(f"\nSummary:")
        print(f"  Total WoE transformers: {total_transformers:,}")
        print(f"  Target symbols: {symbols_count}")
        print(f"  Unique features: {features_count}")
        print(f"  Expected: 3 × ~9,000 = ~27,000 (124 features × 73 sources)")

        # IV statistics
        query = """
            SELECT
                MIN(iv) as min_iv,
                MAX(iv) as max_iv,
                AVG(iv) as avg_iv,
                COUNT(*) as total
            FROM woe_bins
            WHERE iv IS NOT NULL
        """
        df = pd.read_sql_query(query, conn)
        print(f"\nInformation Value (IV) Statistics:")
        print(f"  Min: {df['min_iv'].iloc[0]:.4f}")
        print(f"  Max: {df['max_iv'].iloc[0]:.4f}")
        print(f"  Average: {df['avg_iv'].iloc[0]:.4f}")

        # Per-symbol breakdown
        query = """
            SELECT symbol, COUNT(*) as count, AVG(iv) as avg_iv
            FROM woe_bins
            GROUP BY symbol
        """
        df = pd.read_sql_query(query, conn)
        print(f"\nPer target symbol:")
        for _, row in df.iterrows():
            print(f"  {row['symbol']}: {row['count']:,} features, avg IV = {row['avg_iv']:.4f}")

        print(f"\n✓ WoE transformers fitted for cross-asset features")
        print(f"✓ Ready for feature selection by IV")
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
