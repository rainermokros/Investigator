#!/usr/bin/env python3
"""
Monday Morning Multi-DTE Paper Trade Executor

Opens 5 separate paper trades with different DTE values:
- DTE 60: Long-term options
- DTE 45: Medium-long term
- DTE 30: Medium term
- DTE 15: Short term
- DTE 5: Very short term (weekly)

All based on the SAME model prediction, so we can compare which DTE performs best!

Usage:
    python3 v2/monday_multi_dte.py [--dte-list 60,45,30,15,5]
"""

import sys
import os
import joblib
import pandas as pd
import argparse
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from v2.paper_trader import PaperTrader
from v2.price_fetcher import get_current_qqq_price


def get_current_features():
    """Get current week's features for model prediction."""
    try:
        df_all = pd.read_parquet('features_with_wheel_targets.parquet')
        target_col = 'wheel_target'
        feature_cols = [col for col in df_all.columns if col != target_col]
        df_features = df_all[feature_cols].iloc[[-1]]
        return df_features
    except Exception as e:
        print(f"Error loading features: {e}")
        return None


def make_prediction():
    """Make prediction using V2 binary model."""
    print("="*70)
    print("V2 MULTI-DTE PAPER TRADE EXECUTOR")
    print("="*70)
    print(f"\nDate: {datetime.now().strftime('%Y-%m-%d')}")
    print(f"Time: {datetime.now().strftime('%H:%M:%S')}")
    print("\nThis will open 5 separate trades with different DTE values")

    # 1. Load model
    print(f"\n1. Loading V2 binary model...")
    model_path = 'v2/wheel_binary_classifier_v2.pkl'

    try:
        model_data = joblib.load(model_path)
        model = model_data['model']
        feature_names = model_data['feature_names']
        label_names = model_data['label_names']
        print(f"   ✓ Model loaded")
        print(f"   ✓ Classes: {label_names}")
    except Exception as e:
        print(f"   ✗ Error loading model: {e}")
        return None

    # 2. Get current features
    print(f"\n2. Getting current week's features...")
    df_features = get_current_features()

    if df_features is None:
        return None

    print(f"   ✓ Features loaded")
    print(f"   ✓ Date: {df_features.index[0]}")

    # 3. Align features
    print(f"\n3. Aligning features with model...")

    missing_features = set(feature_names) - set(df_features.columns)
    if missing_features:
        print(f"   ⚠ Warning: {len(missing_features)} features missing")
        for feat in missing_features:
            df_features[feat] = 0.0

    X = df_features[feature_names]
    print(f"   ✓ Feature shape: {X.shape}")

    # 4. Make prediction
    print(f"\n4. Making prediction...")

    y_proba = model.predict_proba(X)[0]
    prob_down = y_proba[0]
    prob_up = y_proba[1]
    y_pred = model.predict(X)[0]

    print(f"   ✓ Prediction complete")
    print(f"   P(DOWN) = {prob_down*100:.1f}%")
    print(f"   P(UP) = {prob_up*100:.1f}%")

    # 5. Determine zone and action
    print(f"\n5. Determining trading zone...")

    prob_up_value = prob_up

    if prob_up_value <= 0.3:
        zone = "STRONG_DOWN"
        action = "SELL_CALL"
        should_trade = True
        reason = f"Strong DOWN: {prob_up_value*100:.1f}% ≤ 30%"

    elif prob_up_value >= 0.7:
        zone = "STRONG_UP"
        action = "SELL_PUT"
        should_trade = True
        reason = f"Strong UP: {prob_up_value*100:.1f}% ≥ 70%"

    elif 0.4 <= prob_up_value <= 0.6:
        zone = "SIDEWAYS"
        action = "IRON_CONDOR"
        should_trade = True
        reason = f"SIDEWAYS: {prob_up_value*100:.1f}% in [40%, 60%]"

    else:
        should_trade = False
        if 0.3 < prob_up_value < 0.4:
            zone = "WEAK_DOWN"
            reason = f"Weak DOWN: {prob_up_value*100:.1f}% in [30%, 40%]"
        else:
            zone = "WEAK_UP"
            reason = f"Weak UP: {prob_up_value*100:.1f}% in [60%, 70%]"
        action = "NO_TRADE"

    print(f"   Zone: {zone}")
    print(f"   Action: {action}")
    print(f"   Reason: {reason}")

    return {
        'prediction': int(y_pred),
        'prediction_name': label_names[y_pred],
        'prob_up': float(prob_up),
        'prob_down': float(prob_down),
        'zone': zone,
        'action': action,
        'should_trade': should_trade,
        'reason': reason
    }


def execute_multi_dte_trades(prediction, dte_list):
    """Execute multiple trades with different DTE values."""
    trader = PaperTrader()
    current_price = get_current_qqq_price()

    if current_price is None:
        current_price = 500.00

    print(f"\n{'='*70}")
    print("EXECUTING MULTI-DTE TRADES")
    print(f"{'='*70}")
    print(f"\nCurrent QQQ Price: ${current_price:.2f}")
    print(f"Probability UP: {prediction['prob_up']*100:.1f}%")
    print(f"Zone: {prediction['zone']}")
    print(f"Action: {prediction['action']}")
    print(f"\nWill open {len(dte_list)} trades with DTE: {dte_list}")

    trades_opened = []

    for i, dte in enumerate(dte_list, 1):
        print(f"\n{'─'*70}")
        print(f"Trade {i}/{len(dte_list)}: DTE = {dte} days")
        print(f"{'─'*70}")

        try:
            trade = trader.execute_trade(
                prob_up=prediction['prob_up'],
                zone=prediction['zone'],
                action=prediction['action'],
                dte=dte
            )

            trades_opened.append({
                'trade_id': trade['trade_id'],
                'dte': dte,
                'strike_price': trade['strikes'].get('strike_price', 'N/A'),
                'delta': trade['strikes'].get('expected_delta', 'N/A')
            })

        except Exception as e:
            print(f"Error opening DTE {dte} trade: {e}")

    # Summary
    print(f"\n{'='*70}")
    print("TRADES OPENED SUMMARY")
    print(f"{'='*70}")

    print(f"\n{'Trade ID':<30} {'DTE':<6} {'Strike':<10} {'Delta':<6}")
    print("─"*70)

    for trade in trades_opened:
        strike = trade['strike_price']
        if isinstance(strike, float):
            strike = f"${strike:.2f}"
        print(f"{trade['trade_id']:<30} {trade['dte']:<6} {strike:<10} {trade['delta']:<6}")

    print(f"\n✓ {len(trades_opened)} trades opened successfully")

    # Show current positions
    trader.print_status()

    return trades_opened


def main():
    """Main execution function."""
    parser = argparse.ArgumentParser(description='Multi-DTE Paper Trade Executor')
    parser.add_argument('--dte-list', type=str, default='60,45,30,15,5',
                       help='Comma-separated DTE values (default: 60,45,30,15,5)')
    parser.add_argument('--force', action='store_true',
                       help='Force trade even in low confidence zones')

    args = parser.parse_args()

    # Parse DTE list
    dte_list = [int(dte.strip()) for dte in args.dte_list.split(',')]

    print("="*70)
    print("MULTI-DTE TESTING STRATEGY")
    print("="*70)
    print(f"\nThis will open {len(dte_list)} separate paper trades")
    print(f"Each with a different DTE: {dte_list}")
    print(f"\nPurpose: Compare which DTE performs best over time")

    # Make prediction
    prediction = make_prediction()

    if prediction is None:
        print("\n✗ Prediction failed - cannot execute trades")
        return

    # Decide whether to trade
    should_trade = prediction['should_trade'] or args.force

    if not should_trade:
        print(f"\n⚠ NO TRADE - Low confidence zone")
        print(f"   {prediction['reason']}")
        print(f"   Staying in cash this week")
        if not args.force:
            print(f"   Use --force to override")
        return

    # Execute multi-DTE trades
    trades_opened = execute_multi_dte_trades(prediction, dte_list)

    print(f"\n{'='*70}")
    print("NEXT STEPS")
    print(f"{'='*70}")
    print(f"\n📝 You now have {len(trades_opened)} open positions with different DTEs")
    print(f"\n📊 Each position will be monitored separately:")
    print(f"   - DTE 5:  Closes this week (Friday)")
    print(f"   - DTE 15: Closes in ~2 weeks")
    print(f"   - DTE 30: Closes in ~4 weeks")
    print(f"   - DTE 45: Closes in ~6 weeks")
    print(f"   - DTE 60: Closes in ~8 weeks")

    print(f"\n🔔 Monitor positions daily:")
    print(f"   python3 v2/daily_monitor.py")

    print(f"\n💰 Close positions when:")
    print(f"   - Take Profit reached (80-90% gain)")
    print(f"   - Stop Loss hit (2x premium or delta > 0.30)")
    print(f"   - Expiration approaching")

    print(f"\n📈 After 3-6 months, analyze:")
    print(f"   python3 v2/analyze_paper_trades.py --by-dte")
    print(f"   → See which DTE performed best!")

    print(f"\n{'='*70}\n")


if __name__ == '__main__':
    main()
