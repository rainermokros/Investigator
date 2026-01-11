#!/usr/bin/env python3
"""
XGBoost Binary Wheel Strategy Prediction - V2 OPTIMIZED

This script uses OPTIMIZED probability zones based on backtest results:
- ≤ 0.3:      SELL_CALL (strong bearish signal)
- 0.4 - 0.6:  IRON_CONDOR (72% accuracy - BEST ZONE!)
- ≥ 0.7:      SELL_PUT (strong bullish signal)
- 0.3-0.4 or 0.6-0.7: NO TRADE (low accuracy zones)

Key Insight: SIDEWAYS zone (0.4-0.6) has 72% win rate - most profitable!

Usage:
  python3 v2/predict_binary_optimized.py
"""

import pandas as pd
import numpy as np
import joblib
from datetime import datetime
import json
import sys
import os

# Add v2 directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

from price_fetcher import get_current_qqq_price
from strike_selector import generate_strike_recommendation


def predict_binary_optimized(
    model_path='v2/wheel_binary_classifier_v2.pkl',
    features_path=None
):
    """
    Make prediction using binary XGBoost model with OPTIMIZED zones.

    Optimized Zones (based on backtest):
    - ≤ 0.3: SELL_CALL (strong DOWN)
    - 0.4 - 0.6: IRON_CONDOR (72% accuracy - GOLD MINE!)
    - ≥ 0.7: SELL_PUT (strong UP)
    - 0.3-0.4 or 0.6-0.7: NO TRADE (low accuracy zones)

    Args:
        model_path: Path to trained binary model
        features_path: Path to current week features (optional)

    Returns:
        dict with prediction, probability, and trading action
    """

    print("="*70)
    print("XGBOOST BINARY WHEEL STRATEGY - OPTIMIZED ZONES")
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

    # 5. Determine zone and action (OPTIMIZED ZONES)
    print(f"\n5. Determining trading zone (OPTIMIZED)...")

    prob_up_value = prob_up

    if prob_up_value <= 0.3:
        zone = "STRONG_DOWN"
        action = "SELL_CALL"
        confidence = "HIGH"
        reason = f"Strong DOWN signal: UP probability {prob_up_value*100:.1f}% ≤ 30%"
        expected_accuracy = "Unknown (need data)"

    elif prob_up_value >= 0.7:
        zone = "STRONG_UP"
        action = "SELL_PUT"
        confidence = "HIGH"
        reason = f"Strong UP signal: UP probability {prob_up_value*100:.1f}% ≥ 70%"
        expected_accuracy = "Unknown (need data)"

    elif 0.4 <= prob_up_value <= 0.6:
        zone = "SIDEWAYS"
        action = "IRON_CONDOR"
        confidence = "HIGH"
        reason = f"SIDEWAYS zone: UP probability {prob_up_value*100:.1f}% in [40%, 60%]"
        expected_accuracy = "72% (backtested - BEST ZONE!)"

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
        expected_accuracy = "46-64% (poor accuracy - SKIP!)"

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
        'reason': reason,
        'expected_accuracy': expected_accuracy
    }

    # 7. Calculate strike prices (if trading zone)
    if action != "NO_TRADE":
        print(f"\n7. Calculating strike prices...")

        # Get current QQQ price
        current_price = get_current_qqq_price(preferred_source='auto')

        if current_price is None:
            print(f"   ✗ Failed to fetch QQQ price")
            print(f"   Using fallback price: $500.00")
            current_price = 500.00
        else:
            print(f"   ✓ Current QQQ Price: ${current_price:.2f}")

        # Generate strike recommendation
        strikes = generate_strike_recommendation(
            current_price=current_price,
            prob_up=prob_up_value,
            zone=zone,
            action=action
        )

        # Add strikes to result
        result['strikes'] = strikes
        result['current_price'] = current_price

        # Display strike information
        print(f"\n" + "="*70)
        print("STRIKE PRICE RECOMMENDATION")
        print("="*70)

        if strikes.get('strategy') == 'SELL_PUT':
            print(f"\n📉 SELL PUT STRATEGY")
            print(f"   Strike Price: ${strikes['strike_price']:.2f}")
            print(f"   OTM: {strikes['otm_percentage']*100:.1f}%")
            print(f"   Distance: ${strikes['distance_from_price']:.2f} below current")
            print(f"   Expected Delta: {strikes['expected_delta']:.2f}")
            print(f"   Breakeven: ~${strikes['breakeven']:.2f}")

        elif strikes.get('strategy') == 'SELL_CALL':
            print(f"\n📈 SELL CALL STRATEGY")
            print(f"   Strike Price: ${strikes['strike_price']:.2f}")
            print(f"   OTM: {strikes['otm_percentage']*100:.1f}%")
            print(f"   Distance: ${strikes['distance_from_price']:.2f} above current")
            print(f"   Expected Delta: {strikes['expected_delta']:.2f}")
            print(f"   Breakeven: ~${strikes['breakeven']:.2f}")

        elif strikes.get('strategy') == 'IRON_CONDOR':
            print(f"\n🎯 IRON CONDOR STRATEGY")
            print(f"   Short Call: ${strikes['short_call']:.2f} (+${strikes['short_call'] - current_price:.2f})")
            print(f"   Short Put:  ${strikes['short_put']:.2f} (-${current_price - strikes['short_put']:.2f})")
            print(f"   Long Call Wing: ${strikes['long_call_wing']:.2f} (protection)")
            print(f"   Long Put Wing:  ${strikes['long_put_wing']:.2f} (protection)")
            print(f"   Expected Range: ${strikes['expected_range'][0]:.2f} - ${strikes['expected_range'][1]:.2f}")
            print(f"   Range Width: ${strikes['range_width']:.2f} ({strikes['total_width_pct']*100:.1f}%)")
            print(f"   Max Profit: Credit collected")
            print(f"   Max Loss: ${strikes['range_width']:.2f} - credit")

    else:
        print(f"\n7. Strike calculation skipped (NO_TRADE zone)")

    # 8. Display results
    print(f"\n" + "="*70)
    print("PREDICTION RESULTS (OPTIMIZED ZONES)")
    print("="*70)

    print(f"\nDate: {result['date']}")
    print(f"Binary Prediction: {result['prediction_name']}")
    print(f"UP Probability: {prob_up_value*100:.1f}%")
    print(f"DOWN Probability: {prob_down*100:.1f}%")

    if action != "NO_TRADE":
        print(f"\nCurrent QQQ Price: ${result['current_price']:.2f}")

    print(f"\n" + "-"*70)
    print("OPTIMIZED PROBABILITY ZONES")
    print("-"*70)

    # Visualize zones
    print(f"\n0.0 ----|------|----------|----------|------|---- 1.0")
    print(f"        0.3    0.4        0.5        0.6    0.7")
    print(f"        ↑      ↑          ↑          ↑      ↑")
    print(f"      DOWN  SKIP      SIDEWAYS    SKIP    UP")

    # Show where we are
    if prob_up_value <= 0.3:
        marker = "↓" * int((prob_up_value / 0.3) * 10)
        print(f"\nPosition: {marker} ({prob_up_value:.2f})")
        print(f"Zone:     STRONG DOWN (SELL_CALL)")
    elif prob_up_value >= 0.7:
        spaces = " " * 40
        marker = "↑" * int(((prob_up_value - 0.7) / 0.3) * 10)
        print(f"\nPosition: {spaces}{marker} ({prob_up_value:.2f})")
        print(f"Zone:     STRONG UP (SELL_PUT)")
    elif 0.4 <= prob_up_value <= 0.6:
        spaces = " " * int((prob_up_value - 0.4) / 0.2 * 40)
        marker = "◆"
        print(f"\nPosition: {spaces}{marker} ({prob_up_value:.2f})")
        print(f"Zone:     SIDEWAYS (IRON_CONDOR) ← BEST ZONE! 72% accuracy")
    else:
        # Weak zones
        if 0.3 < prob_up_value < 0.4:
            spaces = " " * int(((prob_up_value - 0.3) / 0.1) * 10)
            marker = "•"
            print(f"\nPosition: {spaces}{marker} ({prob_up_value:.2f})")
            print(f"Zone:     WEAK DOWN (NO TRADE) - Low accuracy zone")
        else:
            spaces = " " * int(((prob_up_value - 0.6) / 0.1) * 30 + 10)
            marker = "•"
            print(f"\nPosition: {spaces}{marker} ({prob_up_value:.2f})")
            print(f"Zone:     WEAK UP (NO TRADE) - Low accuracy zone")

    print(f"\n" + "="*70)
    print("TRADING RECOMMENDATION")
    print("="*70)

    print(f"\nAction:     {action}")
    print(f"Confidence: {confidence}")
    print(f"Reason:     {reason}")
    print(f"Expected:   {expected_accuracy}")

    if action == "NO_TRADE":
        print(f"\n⚠ STAY IN CASH")
        print(f"   This probability zone has poor historical accuracy (46-64%)")
        print(f"   Wait for a clearer signal before trading")
        print(f"   ")
        print(f"   Better zones:")
        print(f"     - ≤ 0.3:  SELL_CALL (strong bearish)")
        print(f"     - 0.4-0.6: IRON_CONDOR (72% accuracy!)")
        print(f"     - ≥ 0.7:  SELL_PUT (strong bullish)")

    elif action == "SELL_CALL":
        print(f"\nStrategy: SELL CALLS (Bearish)")
        print(f"  1. Sell out-of-the-money CALLs")
        print(f"  2. Target: Price stays flat or drops")
        print(f"  3. TP: 80-90% profit (premium decay to $0.10-$0.20)")
        print(f"  4. SL: 2x credit or delta > 0.30")
        print(f"  5. Position: Full size (strong signal)")

    elif action == "SELL_PUT":
        print(f"\nStrategy: SELL PUTS (Bullish)")
        print(f"  1. Sell out-of-the-money PUTs")
        print(f"  2. Target: Price stays flat or rises")
        print(f"  3. TP: 80-90% profit (premium decay to $0.10-$0.20)")
        print(f"  4. SL: 2x credit or |delta| > 0.30")
        print(f"  5. Position: Full size (strong signal)")

    elif action == "IRON_CONDOR":
        print(f"\nStrategy: IRON CONDOR (Neutral) ✨ BEST ZONE!")
        print(f"  ⭐ Historical accuracy: 72% in this zone")
        print(f"  1. Sell iron condor (strangle + wings)")
        print(f"  2. Target: Price stays in range")
        print(f"  3. TP: 80-90% profit (options decay)")
        print(f"  4. SL: 2x credit or |delta| > 0.30")
        print(f"  5. Position: Full size (HIGH CONFIDENCE)")
        print(f"")
        print(f"  Expected Monthly Return:")
        print(f"    4 trades/month × 72% win rate = +$880/month")
        print(f"    (based on backtest: 18 winners, 7 losers)")

    # 9. Save prediction
    print(f"\n9. Saving prediction...")

    output_path = f"binary_optimized_prediction_{datetime.now().strftime('%Y%m%d')}.json"
    with open(output_path, 'w') as f:
        json.dump(result, f, indent=2)

    print(f"   ✓ Saved to {output_path}")

    # 10. Summary
    print(f"\n" + "="*70)
    print("SUMMARY")
    print("="*70)

    print(f"\nUP Probability:    {prob_up_value*100:.1f}%")
    print(f"DOWN Probability:  {prob_down*100:.1f}%")
    print(f"Zone:              {zone}")
    print(f"Action:            {action}")
    print(f"Confidence:        {confidence}")

    if action == "NO_TRADE":
        print(f"\n⚠ RECOMMENDATION: STAY IN CASH")
        print(f"   Wait for clearer signal in better zones")
    else:
        print(f"\n✓ RECOMMENDATION: {action}")
        print(f"   Full position size - {confidence} confidence zone")

    print(f"\nTo execute trade:")
    print(f"  python3 monday_startup_v2.py")

    print(f"\n" + "="*70 + "\n")

    return result


if __name__ == '__main__':
    import sys

    features_path = sys.argv[1] if len(sys.argv) > 1 else None

    result = predict_binary_optimized(features_path=features_path)

    if result:
        print("✓ Prediction complete!")
    else:
        print("✗ Prediction failed!")
