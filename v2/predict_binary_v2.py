#!/usr/bin/env python3
"""
XGBoost Binary Wheel Strategy Prediction - V2

This script:
1. Loads trained binary XGBoost model
2. Generates features for current week
3. Makes probability prediction (0=DOWN, 1=UP)
4. Maps probability to 3 zones:
   - 0.0 - 0.3: DOWN (sell CALLs)
   - 0.3 - 0.6: SIDEWAYS (iron condor or NO TRADE)
   - 0.6 - 1.0: UP (sell PUTs)

Usage:
  python3 predict_binary_v2.py
"""

import pandas as pd
import numpy as np
import joblib
from datetime import datetime
import json


def predict_binary_wheel_strategy(
    model_path='v2/wheel_binary_classifier_v2.pkl',
    features_path=None
):
    """
    Make prediction using binary XGBoost model with probability zones.

    Args:
        model_path: Path to trained binary model
        features_path: Path to current week features (optional)

    Returns:
        dict with prediction, probability, and trading action
    """

    print("="*70)
    print("XGBOOST BINARY WHEEL STRATEGY PREDICTION - V2")
    print("="*70)

    # 1. Load model
    print(f"\n1. Loading model from {model_path}...")

    try:
        model_data = joblib.load(model_path)
        model = model_data['model']
        feature_names = model_data['feature_names']
        label_names = model_data['label_names']
        n_features = model_data['n_features']

        print(f"   ✓ Model loaded")
        print(f"   ✓ Features: {n_features}")
        print(f"   ✓ Classes: {label_names}")

    except Exception as e:
        print(f"   ✗ Error loading model: {e}")
        print(f"\n   Make sure you've trained the model first:")
        print(f"   python3 v2/train_xgboost_binary.py")
        return None

    # 2. Get current week's features
    print(f"\n2. Getting current week's features...")

    if features_path:
        try:
            df_features = pd.read_parquet(features_path)
            print(f"   ✓ Loaded from {features_path}")
        except Exception as e:
            print(f"   ✗ Error: {e}")
            return None
    else:
        try:
            df_all = pd.read_parquet('features_with_wheel_targets.parquet')
            target_col = 'wheel_target'
            feature_cols = [col for col in df_all.columns if col != target_col]
            df_features = df_all[feature_cols].iloc[[-1]]
            print(f"   ✓ Using most recent feature row")
            print(f"   ✓ Date: {df_features.index[0]}")
        except Exception as e:
            print(f"   ✗ Error: {e}")
            return None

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

    try:
        X = df_features[feature_names]
        print(f"   ✓ Feature shape: {X.shape}")
    except Exception as e:
        print(f"   ✗ Error: {e}")
        return None

    # 4. Make prediction
    print(f"\n4. Making prediction...")

    try:
        y_proba = model.predict_proba(X)[0]
        prob_down = y_proba[0]  # P(class=0) = DOWN
        prob_up = y_proba[1]    # P(class=1) = UP

        y_pred = model.predict(X)[0]

        print(f"   ✓ Prediction complete")

    except Exception as e:
        print(f"   ✗ Error: {e}")
        return None

    # 5. Determine zone and action
    print(f"\n5. Determining trading zone...")

    prob_up_value = prob_up

    if prob_up_value >= 0.6:
        zone = "UP"
        action = "SELL_PUT"
        confidence = "HIGH"
        reason = f"UP probability: {prob_up_value*100:.1f}% (clear UP signal)"
    elif prob_up_value <= 0.4:
        zone = "DOWN"
        action = "SELL_CALL"
        confidence = "HIGH"
        reason = f"DOWN probability: {prob_down*100:.1f}% (clear DOWN signal)"
    else:
        # 0.4 - 0.6 range = ambiguous
        zone = "SIDEWAYS"
        if prob_up_value >= 0.5:
            action = "IRON_CONDOR"
            confidence = "LOW"
            reason = f"Ambiguous: UP {prob_up_value*100:.1f}% vs DOWN {prob_down*100:.1f}%"
        else:
            action = "IRON_CONDOR"
            confidence = "LOW"
            reason = f"Ambiguous: DOWN {prob_down*100:.1f}% vs UP {prob_up_value*100:.1f}%"

    # 6. Format result
    result = {
        'date': datetime.now().strftime('%Y-%m-%d'),
        'prediction': int(y_pred),
        'prediction_name': label_names[y_pred],
        'prob_up': float(prob_up),
        'prob_down': float(prob_down),
        'zone': zone,
        'probabilities': {
            'DOWN (CALL)': float(prob_down),
            'UP (PUT)': float(prob_up)
        },
        'confidence': float(prob_up_value),
        'trading_action': action,
        'confidence_level': confidence,
        'reason': reason
    }

    # 7. Display results
    print(f"\n" + "="*70)
    print("PREDICTION RESULTS")
    print("="*70)

    print(f"\nDate: {result['date']}")
    print(f"Binary Prediction: {result['prediction_name']}")
    print(f"UP Probability: {prob_up_value*100:.1f}%")
    print(f"DOWN Probability: {prob_down*100:.1f}%")

    print(f"\n" + "-"*70)
    print("PROBABILITY ZONES")
    print("-"*70)

    # Visualize zones
    print(f"\n0.0 ---------|----------|----------|-------- 1.0")
    print(f"             0.4        0.6        0.8")
    print(f"             ↑          ↑          ↑")
    print(f"            DOWN    SIDEWAYS      UP")

    # Show where we are
    if prob_up_value <= 0.4:
        marker = "↓" * int((prob_up_value / 0.4) * 15)
        print(f"\nPosition:   {marker} ({prob_up_value:.2f})")
        print(f"Zone:       DOWN (clear signal)")
    elif prob_up_value >= 0.6:
        spaces = " " * 30
        marker = "↑" * int(((prob_up_value - 0.6) / 0.4) * 15)
        print(f"\nPosition:   {spaces}{marker} ({prob_up_value:.2f})")
        print(f"Zone:       UP (clear signal)")
    else:
        spaces = " " * int((prob_up_value - 0.4) / 0.2 * 30)
        marker = "•"
        print(f"\nPosition:   {spaces}{marker} ({prob_up_value:.2f})")
        print(f"Zone:       SIDEWAYS (ambiguous)")

    print(f"\n" + "="*70)
    print("TRADING RECOMMENDATION")
    print("="*70)

    print(f"\nAction:     {action}")
    print(f"Confidence: {confidence}")
    print(f"Reason:     {reason}")

    if action == "SELL_PUT":
        print(f"\nStrategy:")
        print(f"  1. Sell out-of-the-money PUTs")
        print(f"  2. Target: Price stays flat or rises")
        print(f"  3. TP: 80-90% profit (premium decay to $0.10-$0.20)")
        print(f"  4. SL: 2x credit or |delta| > 0.30")
    elif action == "SELL_CALL":
        print(f"\nStrategy:")
        print(f"  1. Sell out-of-the-money CALLs")
        print(f"  2. Target: Price stays flat or drops")
        print(f"  3. TP: 80-90% profit (premium decay to $0.10-$0.20)")
        print(f"  4. SL: 2x credit or delta > 0.30")
    elif action == "IRON_CONDOR":
        print(f"\nStrategy:")
        print(f"  1. Consider iron condor or stay in CASH")
        print(f"  2. Signal is ambiguous (prob: {prob_up_value*100:.1f}%)")
        print(f"  3. Wait for clearer signal (prob > 0.7 or < 0.3)")
        print(f"  4. Option: Use smaller position size")

    # 8. Save prediction
    print(f"\n8. Saving prediction...")

    output_path = f"binary_prediction_v2_{datetime.now().strftime('%Y%m%d')}.json"
    with open(output_path, 'w') as f:
        json.dump(result, f, indent=2)

    print(f"   ✓ Saved to {output_path}")

    # 9. Summary
    print(f"\n" + "="*70)
    print("SUMMARY")
    print("="*70)

    print(f"\nUP Probability:    {prob_up_value*100:.1f}%")
    print(f"DOWN Probability:  {prob_down*100:.1f}%")
    print(f"Zone:              {zone}")
    print(f"Action:            {action}")
    print(f"Confidence:        {confidence}")

    print(f"\nTo execute trade:")
    print(f"  python3 monday_startup_v2.py")

    print(f"\n" + "="*70 + "\n")

    return result


if __name__ == '__main__':
    import sys

    features_path = sys.argv[1] if len(sys.argv) > 1 else None

    result = predict_binary_wheel_strategy(features_path=features_path)

    if result:
        print("✓ Prediction complete!")
    else:
        print("✗ Prediction failed!")
