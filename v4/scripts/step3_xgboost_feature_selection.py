#!/usr/bin/env python3
"""
Step 3: XGBoost Feature Selection

Uses XGBoost to find the 100 most important features for each target symbol.
Runs feature importance analysis and generates detailed report for user approval.
"""

import sys
import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
import json

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

try:
    import xgboost as xgb
    from sklearn.model_selection import TimeSeriesSplit
    from sklearn.metrics import accuracy_score, classification_report
    XGB_AVAILABLE = True
except ImportError:
    XGB_AVAILABLE = False
    print("Warning: XGBoost not installed. Install with: pip install xgboost scikit-learn")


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


def load_all_features(conn, target_symbol: str, selected_features: list) -> pd.DataFrame:
    """Load all features for a target symbol."""
    print(f"\nLoading features for {target_symbol}...")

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

    # 4. Merge all features
    df_all = pd.concat([df_trades_wide, df_iv_wide, df_hv_wide], axis=1)

    # 5. Load new features (40 raw features)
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

    # Add new features to all features
    df_all = pd.merge(df_all, df_new, on='date', how='inner')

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

    # Merge with targets
    df = pd.merge(df_all, df_targets, on='date', how='inner')

    # Filter to selected features only + 40 new features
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

    # Filter columns to only selected + new features
    available_cols = [c for c in selected_features if c in df.columns]
    feature_cols = available_cols + [c for c in new_features if c in df.columns]

    df = df[['date'] + feature_cols + ['target_value']]

    print(f"  Dataset: {len(df)} samples × {len(feature_cols)} features")

    return df


def run_xgboost_feature_selection(conn, target_symbol: str, top_n: int = 100) -> pd.DataFrame:
    """Run XGBoost and select top N features by importance."""
    print(f"\n{'='*70}")
    print(f"XGBoost Feature Selection for {target_symbol}")
    print(f"{'='*70}")

    # Load selected feature names
    selected_features = load_selected_features(conn, target_symbol)

    # Load data
    df = load_all_features(conn, target_symbol, selected_features)

    # Prepare X and y
    feature_cols = [c for c in df.columns if c not in ['date', 'target_value']]
    X = df[feature_cols].copy()
    y = df['target_value'].copy()

    # Handle missing values
    X = X.fillna(0)
    X = X.replace([np.inf, -np.inf], 0)

    print(f"  Features: {len(feature_cols)}")
    print(f"  Samples: {len(X)}")
    print(f"  Target distribution: {y.value_counts().to_dict()}")

    # Time-series cross-validation
    tscv = TimeSeriesSplit(n_splits=5)

    # Store feature importances across folds
    feature_importances = []

    for fold, (train_idx, test_idx) in enumerate(tscv.split(X)):
        print(f"\n  Fold {fold + 1}/5...")
        X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

        # Train XGBoost
        model = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=6,
            learning_rate=0.1,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            use_label_encoder=False,
            eval_metric='logloss'
        )

        model.fit(X_train, y_train, verbose=False)

        # Predict
        y_pred = model.predict(X_test)
        accuracy = accuracy_score(y_test, y_pred)
        print(f"    Accuracy: {accuracy:.4f}")

        # Get feature importances
        importances = model.feature_importances_
        feature_importances.append(dict(zip(feature_cols, importances)))

    # Average feature importances across folds
    avg_importances = {}
    for feat in feature_cols:
        avg_importances[feat] = np.mean([imp.get(feat, 0) for imp in feature_importances])

    # Create DataFrame and sort by importance
    df_importance = pd.DataFrame({
        'feature': list(avg_importances.keys()),
        'importance': list(avg_importances.values())
    })
    df_importance = df_importance.sort_values('importance', ascending=False)
    df_importance['rank'] = range(1, len(df_importance) + 1)

    # Select top N
    df_top = df_importance.head(top_n).copy()

    print(f"\n  Top {top_n} features selected")
    print(f"  Min importance (top {top_n}): {df_top['importance'].min():.6f}")
    print(f"  Max importance (top {top_n}): {df_top['importance'].max():.6f}")

    # Show top 20
    print(f"\n  Top 20 features:")
    for _, row in df_top.head(20).iterrows():
        print(f"    {row['rank']:3d}. {row['feature']:50s} {row['importance']:.6f}")

    return df_importance, df_top


def save_feature_importance(conn, target_symbol: str, df_importance: pd.DataFrame, df_top: pd.DataFrame):
    """Save feature importance to database."""
    print(f"\n  Saving to database...")

    # Clear old entries
    conn.execute("DELETE FROM feature_importance WHERE symbol = ?", (target_symbol,))

    # Save all features with importance
    for _, row in df_importance.iterrows():
        conn.execute("""
            INSERT INTO feature_importance (symbol, feature_name, importance, rank)
            VALUES (?, ?, ?, ?)
        """, [target_symbol, row['feature'], row['importance'], row['rank']])

    conn.commit()

    # Save top features
    conn.execute("DELETE FROM top_features WHERE symbol = ?", (target_symbol,))

    for _, row in df_top.iterrows():
        conn.execute("""
            INSERT INTO top_features (symbol, feature_name, importance, rank)
            VALUES (?, ?, ?, ?)
        """, [target_symbol, row['feature'], row['importance'], row['rank']])

    conn.commit()

    print(f"  ✓ Saved to database")


def generate_feature_importance_report(conn, target_symbols: list) -> str:
    """Generate detailed feature importance report."""
    report_lines = []
    report_lines.append("="*70)
    report_lines.append("XGBOOST FEATURE IMPORTANCE REPORT")
    report_lines.append("="*70)
    report_lines.append(f"\nGenerated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    for target_symbol in target_symbols:
        report_lines.append(f"\n{'='*70}")
        report_lines.append(f"TARGET: {target_symbol}")
        report_lines.append(f"{'='*70}")

        # Load top features
        query = """
            SELECT feature_name, importance, rank
            FROM top_features
            WHERE symbol = ?
            ORDER BY rank
        """
        df = pd.read_sql_query(query, conn, params=(target_symbol,))

        report_lines.append(f"\nTop 100 Features by XGBoost Importance:")
        report_lines.append(f"{'Rank':<6} {'Feature':<50} {'Importance':<12}")
        report_lines.append("-"*68)

        for _, row in df.head(100).iterrows():
            report_lines.append(f"{row['rank']:<6} {row['feature_name']:<50} {row['importance']:<12.6f}")

        # Feature type breakdown
        query = """
            SELECT
                CASE
                    WHEN feature_name LIKE 'momentum_%' THEN 'Momentum'
                    WHEN feature_name LIKE 'trend_z_%' THEN 'Trend'
                    WHEN feature_name LIKE 'alpha_%' THEN 'Alpha'
                    WHEN feature_name LIKE 'volume_ratio_%' THEN 'Volume'
                    WHEN feature_name LIKE 'IV%' THEN 'IV'
                    WHEN feature_name LIKE 'HV%' THEN 'HV'
                    WHEN feature_name LIKE 'Intra%' OR feature_name LIKE 'Wick%'
                         OR feature_name LIKE 'Upper%' OR feature_name LIKE 'Lower%'
                         OR feature_name LIKE 'Body%' OR feature_name LIKE 'Close%'
                         OR feature_name LIKE 'Open%' OR feature_name LIKE 'Midpoint%'
                         OR feature_name LIKE 'Price%' OR feature_name LIKE 'Volume%'
                         OR feature_name LIKE 'Trade%' OR feature_name LIKE 'Bar%'
                         OR feature_name LIKE 'Average%' OR feature_name LIKE 'Range%'
                         THEN 'Trades'
                    ELSE 'Other'
                END as feature_type,
                COUNT(*) as count,
                AVG(importance) as avg_importance
            FROM top_features
            WHERE symbol = ?
            GROUP BY feature_type
            ORDER BY avg_importance DESC
        """
        df_breakdown = pd.read_sql_query(query, conn, params=(target_symbol,))

        report_lines.append(f"\nFeature Type Breakdown:")
        report_lines.append(f"{'Type':<15} {'Count':<8} {'Avg Importance':<15}")
        report_lines.append("-"*40)

        for _, row in df_breakdown.iterrows():
            report_lines.append(f"{row['feature_type']:<15} {row['count']:<8} {row['avg_importance']:<15.6f}")

    report_lines.append(f"\n{'='*70}")
    report_lines.append("APPROVAL REQUIRED")
    report_lines.append(f"{'='*70}")
    report_lines.append(f"\nPlease review the top 100 features for each target symbol above.")
    report_lines.append(f"\nOptions:")
    report_lines.append(f"  1. Approve - Use these features for model training")
    report_lines.append(f"  2. Modify - Manually adjust the feature list")
    report_lines.append(f"  3. Re-run - Change parameters and re-run XGBoost selection")

    report_text = "\n".join(report_lines)

    return report_text


def main():
    db_path = "db/sentiment_data.db"
    top_n = 100

    print("="*70)
    print("STEP 3: XGBOOST FEATURE SELECTION")
    print("="*70)
    print(f"Database: {db_path}")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"\nConfiguration:")
    print(f"  - Select top {top_n} features per target")
    print(f"  - Method: XGBoost feature importance")
    print(f"  - Cross-validation: 5-fold time-series")

    if not XGB_AVAILABLE:
        print("\n✗ XGBoost not installed!")
        print("Install with: pip install xgboost scikit-learn")
        return

    conn = sqlite3.connect(db_path)

    try:
        # Create tables
        conn.execute("""
            CREATE TABLE IF NOT EXISTS feature_importance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                feature_name TEXT NOT NULL,
                importance REAL NOT NULL,
                rank INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, feature_name)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS top_features (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                feature_name TEXT NOT NULL,
                importance REAL NOT NULL,
                rank INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, feature_name)
            )
        """)
        conn.commit()

        # Check if step 2 completed
        query = "SELECT COUNT(*) as count FROM woe_bins_continuous"
        df = pd.read_sql_query(query, conn)
        count = df['count'].iloc[0]

        if count == 0:
            print("\n✗ No continuous WoE transformers found!")
            print("Run step 2 first: python3 v4/scripts/step2_fit_continuous_woe.py")
            return

        print(f"\n✓ Continuous WoE transformers found: {count:,}")

        target_symbols = ['SPY', 'QQQ', 'IWM']

        # Run XGBoost for each target
        for target_symbol in target_symbols:
            df_importance, df_top = run_xgboost_feature_selection(conn, target_symbol, top_n)
            save_feature_importance(conn, target_symbol, df_importance, df_top)

        print("\n" + "="*70)
        print("STEP 3 COMPLETE - PAUSED FOR APPROVAL")
        print("="*70)

        # Generate report
        report = generate_feature_importance_report(conn, target_symbols)

        # Save report
        report_file = "v4/data/feature_importance_report.txt"
        Path(report_file).parent.mkdir(parents=True, exist_ok=True)
        with open(report_file, 'w') as f:
            f.write(report)

        print(f"\n✓ Feature importance report saved to {report_file}")
        print("\n" + report)
        print(f"\n✓ Report also displayed above")
        print(f"\n⏸️ PAUSED - Please review and approve the top 100 features")
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
