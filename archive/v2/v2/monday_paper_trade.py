#!/usr/bin/env python3
"""
Monday Morning Paper Trade Executor

Automatically executes paper trades based on V2 model prediction.

Usage:
    python3 v2/monday_paper_trade.py [--dte 21]

This script:
1. Loads the V2 binary model
2. Gets current features
3. Makes prediction
4. Determines zone and action
5. Executes paper trade (if trading zone)
6. Logs everything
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
    """
    Get current week's features for model prediction.

    In production, this would calculate features from real-time data.
    For now, loads the most recent feature row.
    """
    try:
        # Load features from parquet file
        df_all = pd.read_parquet('features_with_wheel_targets.parquet')
        target_col = 'wheel_target'
        feature_cols = [col for col in df_all.columns if col != target_col]
        df_features = df_all[feature_cols].iloc[[-1]]
        return df_features, df_all.columns.tolist()
    except Exception as e:
        print(f"Error loading features: {e}")
        return None, None


def make_prediction():
    """
    Make prediction using V2 binary model.

    Returns:
        dict with prediction, probability, zone, and action
    """
    print("="*70)
    print("V2 MONDAY MORNING PAPER TRADE EXECUTOR")
    print("="*70)
    print(f"\nDate: {datetime.now().strftime('%Y-%m-%d')}")
    print(f"Time: {datetime.now().strftime('%H:%M:%S')}")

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
        print(f"\n   Make sure you've trained the model first:")
        print(f"   python3 v2/train_xgboost_binary.py")
        return None

    # 2. Get current features
    print(f"\n2. Getting current week's features...")
    df_features, all_cols = get_current_features()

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

    extra_features = set(df_features.columns) - set(feature_names)
    if extra_features:
        print(f"   ⚠ Warning: {len(extra_features)} extra features ignored")

    X = df_features[feature_names]
    print(f"   ✓ Feature shape: {X.shape}")

    # 4. Make prediction
    print(f"\n4. Making prediction...")

    y_proba = model.predict_proba(X)[0]
    prob_down = y_proba[0]  # P(class=0) = DOWN
    prob_up = y_proba[1]    # P(class=1) = UP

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
        confidence = "HIGH"
        reason = f"Strong DOWN signal: UP probability {prob_up_value*100:.1f}% ≤ 30%"
        should_trade = True

    elif prob_up_value >= 0.7:
        zone = "STRONG_UP"
        action = "SELL_PUT"
        confidence = "HIGH"
        reason = f"Strong UP signal: UP probability {prob_up_value*100:.1f}% ≥ 70%"
        should_trade = True

    elif 0.4 <= prob_up_value <= 0.6:
        zone = "SIDEWAYS"
        action = "IRON_CONDOR"
        confidence = "HIGH"
        reason = f"SIDEWAYS zone: UP probability {prob_up_value*100:.1f}% in [40%, 60%]"
        should_trade = True

    else:
        # 0.3-0.4 or 0.6-0.7 = LOW ACCURACY ZONES
        if 0.3 < prob_up_value < 0.4:
            zone = "WEAK_DOWN"
            reason = f"Weak DOWN zone: UP probability {prob_up_value*100:.1f}% in [30%, 40%]"
        else:  # 0.6 < prob_up_value < 0.7
            zone = "WEAK_UP"
            reason = f"Weak UP zone: UP probability {prob_up_value*100:.1f}% in [60%, 70%]"

        action = "NO_TRADE"
        confidence = "LOW"
        should_trade = False

    print(f"   Zone: {zone}")
    print(f"   Action: {action}")
    print(f"   Confidence: {confidence}")
    print(f"   Reason: {reason}")

    return {
        'prediction': int(y_pred),
        'prediction_name': label_names[y_pred],
        'prob_up': float(prob_up),
        'prob_down': float(prob_down),
        'zone': zone,
        'action': action,
        'confidence': confidence,
        'should_trade': should_trade,
        'reason': reason
    }


def main():
    """Main execution function."""
    parser = argparse.ArgumentParser(description='Monday Morning Paper Trade Executor')
    parser.add_argument('--dte', type=int, default=21,
                       help='Days to expiration (default: 21)')
    parser.add_argument('--force', action='store_true',
                       help='Force trade even in low confidence zones')

    args = parser.parse_args()

    # Make prediction
    prediction = make_prediction()

    if prediction is None:
        print("\n✗ Prediction failed - cannot execute trade")
        return

    print(f"\n{'='*70}")
    print("TRADING DECISION")
    print(f"{'='*70}")

    # Get current QQQ price
    current_price = get_current_qqq_price()
    if current_price is None:
        print(f"\n⚠ Warning: Could not fetch current price, using fallback")
        current_price = 500.00

    print(f"\nCurrent QQQ Price: ${current_price:.2f}")
    print(f"Probability UP: {prediction['prob_up']*100:.1f}%")
    print(f"Zone: {prediction['zone']}")
    print(f"Action: {prediction['action']}")

    # Decide whether to trade
    should_trade = prediction['should_trade'] or args.force

    if not should_trade:
        print(f"\n⚠ NO TRADE - Low confidence zone")
        print(f"   {prediction['reason']}")
        print(f"   Staying in cash this week")
        if not args.force:
            print(f"   Use --force to override")
        print(f"\n{'='*70}\n")
        return

    # Execute paper trade
    print(f"\n✓ TRADING SIGNAL - Executing paper trade")
    print(f"   DTE: {args.dte} days")

    trader = PaperTrader()

    trade = trader.execute_trade(
        prob_up=prediction['prob_up'],
        zone=prediction['zone'],
        action=prediction['action'],
        dte=args.dte
    )

    print(f"\n{'='*70}")
    print("PAPER TRADE EXECUTED")
    print(f"{'='*70}")
    print(f"\nTrade ID: {trade['trade_id']}")
    print(f"Action: {prediction['action']}")
    print(f"Zone: {prediction['zone']}")
    print(f"DTE: {args.dte} days")
    print(f"Entry Price: ${current_price:.2f}")

    if prediction['action'] == 'SELL_PUT':
        strikes = trade['strikes']
        print(f"Strike Price: ${strikes['strike_price']:.2f}")
        print(f"Delta: {strikes['expected_delta']}")
        print(f"OTM: {strikes['otm_percentage']*100:.1f}%")

    elif prediction['action'] == 'SELL_CALL':
        strikes = trade['strikes']
        print(f"Strike Price: ${strikes['strike_price']:.2f}")
        print(f"Delta: {strikes['expected_delta']}")
        print(f"OTM: {strikes['otm_percentage']*100:.1f}%")

    elif prediction['action'] == 'IRON_CONDOR':
        strikes = trade['strikes']
        print(f"Short Call: ${strikes['short_call']:.2f}")
        print(f"Short Put: ${strikes['short_put']:.2f}")
        print(f"Range: ${strikes['expected_range'][0]:.2f} - ${strikes['expected_range'][1]:.2f}")

    print(f"\n📝 NEXT STEPS")
    print(f"   1. Monitor position daily (Tue-Thu)")
    print(f"      python3 v2/daily_monitor.py")
    print(f"   2. Close position on Friday")
    print(f"      python3 v2/daily_monitor.py --close")
    print(f"   3. Track results in:")
    print(f"      v2/paper_trades/trades.json")
    print(f"      v2/paper_trades/trading_log.txt")

    print(f"\n{'='*70}\n")

    # Show overall status
    trader.print_status()


if __name__ == '__main__':
    main()
