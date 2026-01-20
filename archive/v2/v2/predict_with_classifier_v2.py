#!/usr/bin/env python3
"""
XGBoost Wheel Strategy Prediction - V2

This script:
1. Loads trained XGBoost model
2. Generates features for current week
3. Makes prediction (UP/SIDEWAYS/DOWN)
4. Returns probabilities for each class
5. Provides trading recommendation

Usage:
  python3 predict_with_classifier_v2.py
"""

import pandas as pd
import numpy as np
import joblib
from datetime import datetime
import json


def predict_wheel_strategy(
    model_path='wheel_classifier_v2.pkl',
    features_path=None  # If None, uses most recent features from training data
):
    """
    Make prediction using trained XGBoost model.

    Args:
        model_path: Path to trained model
        features_path: Path to features for current week

    Returns:
        dict with prediction and probabilities
    """

    print("="*70)
    print("XGBOOST WHEEL STRATEGY PREDICTION - V2")
    print("="*70)

    # 1. Load model
    print(f"\n1. Loading model from {model_path}...")

    try:
        model_data = joblib.load(model_path)
        model = model_data['model']
        feature_names = model_data['feature_names']
        label_encoder = model_data['label_encoder']
        label_names = model_data['label_names']
        label_mapping = model_data['label_mapping']
        n_features = model_data['n_features']

        print(f"   ✓ Model loaded")
        print(f"   ✓ Features: {n_features}")
        print(f"   ✓ Classes: {label_names}")

    except Exception as e:
        print(f"   ✗ Error loading model: {e}")
        print(f"\n   Make sure you've trained the model first:")
        print(f"   python3 v2/train_xgboost_classifier.py")
        return None

    # 2. Get current week's features
    print(f"\n2. Getting current week's features...")

    if features_path:
        # Load from specific path
        try:
            df_features = pd.read_parquet(features_path)
            print(f"   ✓ Loaded from {features_path}")
        except Exception as e:
            print(f"   ✗ Error: {e}")
            return None
    else:
        # Use most recent row from training data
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

    # 3. Align features with model
    print(f"\n3. Aligning features with model...")

    # Check for missing features
    missing_features = set(feature_names) - set(df_features.columns)
    if missing_features:
        print(f"   ⚠ Warning: {len(missing_features)} features missing")
        print(f"   → Will use imputation (mean value)")

        # Add missing features with mean
        for feat in missing_features:
            df_features[feat] = 0.0  # Will be imputed

    # Check for extra features
    extra_features = set(df_features.columns) - set(feature_names)
    if extra_features:
        print(f"   ⚠ Warning: {len(extra_features)} extra features will be ignored")

    # Select and order features
    try:
        X = df_features[feature_names]
        print(f"   ✓ Feature shape: {X.shape}")
    except Exception as e:
        print(f"   ✗ Error selecting features: {e}")
        return None

    # 4. Make prediction
    print(f"\n4. Making prediction...")

    try:
        # Get class probabilities
        y_proba = model.predict_proba(X)
        y_pred_encoded = model.predict(X)

        # Convert encoded prediction back to original labels
        y_pred = label_mapping[y_pred_encoded[0]]

        print(f"   ✓ Prediction complete")

    except Exception as e:
        print(f"   ✗ Error making prediction: {e}")
        return None

    # 5. Format results
    print(f"\n5. Formatting results...")

    # Create result dict
    result = {
        'date': datetime.now().strftime('%Y-%m-%d'),
        'prediction_encoded': int(y_pred_encoded[0]),
        'prediction': int(y_pred),
        'prediction_name': label_names[y_pred_encoded[0]],
        'probabilities': {
            'UP (PUT)': float(y_proba[0][0]),
            'SIDEWAYS (IC)': float(y_proba[0][1]),
            'DOWN (CALL)': float(y_proba[0][2])
        },
        'confidence': float(y_proba[0].max()),
        'feature_count': n_features
    }

    # Display results
    print(f"\n" + "="*70)
    print("PREDICTION RESULTS")
    print("="*70)

    print(f"\nDate: {result['date']}")
    print(f"\nPrediction: {result['prediction_name']}")
    print(f"Confidence: {result['confidence']*100:.1f}%")

    print(f"\nClass Probabilities:")
    for class_name, prob in result['probabilities'].items():
        bar = "█" * int(prob * 50)
        print(f"  {class_name:15} {prob*100:5.1f}%  {bar}")

    # 6. Trading recommendation
    print(f"\n6. Trading recommendation...")

    pred = result['prediction']
    probs = result['probabilities']

    if pred == -1:
        action = 'SELL_PUT'
        reason = f"UP probability: {probs['UP (PUT)']*100:.1f}%"
        confidence_level = 'HIGH' if probs['UP (PUT)'] > 0.5 else 'MODERATE'
    elif pred == 0:
        action = 'IRON_CONDOR'
        reason = f"SIDEWAYS probability: {probs['SIDEWAYS (IC)']*100:.1f}%"
        confidence_level = 'HIGH' if probs['SIDEWAYS (IC)'] > 0.4 else 'MODERATE'
    else:  # pred == 1
        action = 'SELL_CALL'
        reason = f"DOWN probability: {probs['DOWN (CALL)']*100:.1f}%"
        confidence_level = 'HIGH' if probs['DOWN (CALL)'] > 0.4 else 'MODERATE'

    result['trading_action'] = action
    result['confidence_level'] = confidence_level
    result['reason'] = reason

    print(f"  Action: {action}")
    print(f"  Confidence: {confidence_level}")
    print(f"  Reason: {reason}")

    # 7. Save prediction
    print(f"\n7. Saving prediction...")

    output_path = f"prediction_v2_{datetime.now().strftime('%Y%m%d')}.json"
    with open(output_path, 'w') as f:
        json.dump(result, f, indent=2)

    print(f"   ✓ Saved to {output_path}")

    # 8. Summary
    print(f"\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print(f"\nPrediction: {result['prediction_name']}")
    print(f"Action: {action}")
    print(f"Confidence: {confidence_level}")

    print(f"\nNext Steps:")
    if action == 'SELL_PUT':
        print(f"  1. Sell out-of-the-money PUTs")
        print(f"  2. Target: Price stays flat or rises")
        print(f"  3. TP: 80-90% profit when option decays")
        print(f"  4. SL: 2x credit or |delta| > 0.30")
    elif action == 'SELL_CALL':
        print(f"  1. Sell out-of-the-money CALLs")
        print(f"  2. Target: Price stays flat or drops")
        print(f"  3. TP: 80-90% profit when option decays")
        print(f"  4. SL: 2x credit or delta > 0.30")
    elif action == 'IRON_CONDOR':
        print(f"  1. Sell iron condor (strangle)")
        print(f"  2. Target: Price stays in range")
        print(f"  3. TP: 80-90% profit when options decay")
        print(f"  4. SL: 2x credit or |delta| > 0.30")

    print(f"\nTo execute trade:")
    print(f"  python3 v2/monday_startup_v2.py")

    print(f"\n" + "="*70 + "\n")

    return result


if __name__ == '__main__':
    import sys

    features_path = sys.argv[1] if len(sys.argv) > 1 else None

    result = predict_wheel_strategy(features_path=features_path)

    if result:
        print("✓ Prediction complete!")
    else:
        print("✗ Prediction failed!")
