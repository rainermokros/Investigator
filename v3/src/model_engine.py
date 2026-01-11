#!/usr/bin/env python3
"""
V3 Model Engine - Asset-Specific Predictions

Loads V3 trained models (SPY, QQQ, IWM) and generates predictions.
Each asset has its own trained model.

Usage:
    from v3.src.model_engine import load_v3_models, predict_v3

    models = load_v3_models()
    prediction = predict_v3('QQQ', features, models)
"""

import pandas as pd
import numpy as np
import joblib
import logging
from typing import Dict, Optional
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# V3 model paths
V3_MODELS = {
    'SPY': 'v3/models/SPY_regime_model.pkl',
    'QQQ': 'v3/models/QQQ_regime_model.pkl',
    'IWM': 'v3/models/IWM_regime_model.pkl'
}


def load_v3_model(asset: str) -> Optional[Dict]:
    """
    Load V3 trained model for specific asset.

    Args:
        asset: Asset symbol (SPY, QQQ, IWM)

    Returns:
        Model data dictionary or None if failed
    """
    asset = asset.upper()
    if asset not in V3_MODELS:
        logger.error(f"✗ Unknown asset: {asset}")
        return None

    model_path = V3_MODELS[asset]

    try:
        model_data = joblib.load(model_path)
        logger.info(f"✓ Loaded {asset} model from {model_path}")
        logger.info(f"  Features: {model_data['metadata']['n_features']}")
        logger.info(f"  Test accuracy: {model_data['metadata']['test_accuracy']:.2%}")
        return model_data
    except Exception as e:
        logger.error(f"✗ Error loading {asset} model from {model_path}: {e}")
        return None


def load_v3_models(assets: list = None) -> Dict[str, Optional[Dict]]:
    """
    Load V3 models for all assets.

    Args:
        assets: List of assets to load (default: all SPY, QQQ, IWM)

    Returns:
        Dictionary of model data for each asset
    """
    if assets is None:
        assets = ['SPY', 'QQQ', 'IWM']

    logger.info("="*70)
    logger.info("Loading V3 Models")
    logger.info("="*70)

    models = {}
    for asset in assets:
        logger.info(f"\nLoading {asset} model...")
        models[asset] = load_v3_model(asset)

    # Check success
    loaded = [k for k, v in models.items() if v is not None]
    if loaded:
        logger.info(f"\n✓ Loaded models: {', '.join(loaded)}")
    else:
        logger.error(f"\n✗ No models loaded successfully!")

    return models


def predict_v3_single(
    asset: str,
    model_data: Dict,
    features: pd.DataFrame
) -> Optional[Dict]:
    """
    Make prediction for single asset using V3 model.

    Args:
        asset: Asset symbol
        model_data: Model data dictionary
        features: Feature DataFrame (latest row)

    Returns:
        Prediction dictionary or None if failed
    """
    try:
        model = model_data['model']
        feature_names = model_data['feature_names']
        label_names = model_data['label_names']

        logger.info(f"Predicting for {asset}...")
        logger.info(f"  Model features: {len(feature_names)}")
        logger.info(f"  Input features: {len(features.columns)}")

        # Align features with model
        missing_features = set(feature_names) - set(features.columns)
        if missing_features:
            logger.warning(f"  Missing {len(missing_features)} features, filling with 0")
            for feat in missing_features:
                features[feat] = 0.0

        # Use only model's features
        X = features[feature_names]

        # Make prediction
        y_proba = model.predict_proba(X)[0]
        prob_down = float(y_proba[0])  # P(class=0) = BEARISH
        prob_up = float(y_proba[1])    # P(class=1) = BULLISH

        y_pred = int(model.predict(X)[0])

        logger.info(f"  ✓ BEARISH (0): {prob_down:.3f}")
        logger.info(f"  ✓ BULLISH (1): {prob_up:.3f}")
        logger.info(f"  ✓ Prediction: {label_names[y_pred]}")

        return {
            'asset': asset,
            'prediction': y_pred,
            'prediction_name': label_names[y_pred],
            'prob_up': prob_up,
            'prob_down': prob_down,
            'model_accuracy': model_data['metadata']['test_accuracy']
        }

    except Exception as e:
        logger.error(f"✗ Error predicting {asset}: {e}")
        import traceback
        traceback.print_exc()
        return None


def get_zone_from_probability(prob_up: float) -> Dict:
    """
    Determine trading zone from probability (V2 optimized zones).

    Args:
        prob_up: Probability of UP movement (0.0-1.0)

    Returns:
        Dictionary with zone, action, should_trade
    """
    if prob_up <= 0.3:
        zone = "STRONG_DOWN"
        action = "SELL_CALL"
        should_trade = True
    elif prob_up >= 0.7:
        zone = "STRONG_UP"
        action = "SELL_PUT"
        should_trade = True
    elif 0.4 <= prob_up <= 0.6:
        zone = "SIDEWAYS"
        action = "IRON_CONDOR"
        should_trade = True
    elif 0.3 < prob_up < 0.4:
        zone = "WEAK_DOWN"
        action = "NO_TRADE"
        should_trade = False
    else:  # 0.6 < prob_up < 0.7
        zone = "WEAK_UP"
        action = "NO_TRADE"
        should_trade = False

    return {
        'zone': zone,
        'action': action,
        'should_trade': should_trade
    }


def predict_v3(
    asset: str,
    features: pd.DataFrame,
    models: Dict[str, Optional[Dict]] = None
) -> Optional[Dict]:
    """
    Make prediction for asset using V3 model.

    Args:
        asset: Asset symbol (SPY, QQQ, IWM)
        features: Feature DataFrame (latest row)
        models: Pre-loaded models (optional, will load if None)

    Returns:
        Prediction dictionary with zone, action, probability
        or None if prediction fails
    """
    logger.info("="*70)
    logger.info(f"V3 Prediction for {asset}")
    logger.info("="*70)

    asset = asset.upper()

    # Load model if not provided
    if models is None or asset not in models or models[asset] is None:
        logger.info(f"Loading {asset} model...")
        model_data = load_v3_model(asset)
        if model_data is None:
            return None
    else:
        model_data = models[asset]

    # Make prediction
    prediction = predict_v3_single(asset, model_data, features)
    if prediction is None:
        return None

    # Determine zone and action
    zone_info = get_zone_from_probability(prediction['prob_up'])

    # Combine results
    result = {
        **prediction,
        **zone_info
    }

    logger.info(f"\n✓ Prediction complete:")
    logger.info(f"  Zone: {result['zone']}")
    logger.info(f"  Action: {result['action']}")
    logger.info(f"  Should trade: {result['should_trade']}")
    logger.info(f"  Probability UP: {result['prob_up']:.3f}")

    return result


def predict_v3_all(
    features: pd.DataFrame,
    models: Dict[str, Optional[Dict]] = None
) -> Dict[str, Optional[Dict]]:
    """
    Make predictions for all assets.

    Args:
        features: Feature DataFrame
        models: Pre-loaded models (optional)

    Returns:
        Dictionary of predictions for each asset
    """
    logger.info("="*70)
    logger.info("V3 Predictions for All Assets")
    logger.info("="*70)

    # Load models if not provided
    if models is None:
        models = load_v3_models()

    predictions = {}
    for asset in ['SPY', 'QQQ', 'IWM']:
        logger.info(f"\n{'='*70}")
        predictions[asset] = predict_v3(asset, features, models)

    # Summary
    logger.info(f"\n{'='*70}")
    logger.info("Summary:")
    logger.info(f"{'='*70}")

    for asset, pred in predictions.items():
        if pred:
            logger.info(f"  {asset}: {pred['zone']} ({pred['action']}) - prob_up={pred['prob_up']:.3f}")
        else:
            logger.info(f"  {asset}: FAILED")

    return predictions


def get_latest_features() -> Optional[pd.DataFrame]:
    """
    Load latest features from parquet file.

    Returns:
        DataFrame with latest row of features
    """
    try:
        # Try V3 features first
        if Path('final_features_all_targets.parquet').exists():
            df = pd.read_parquet('final_features_all_targets.parquet')
            logger.info(f"✓ Loaded features from final_features_all_targets.parquet")
            logger.info(f"  Date range: {df.index.min()} to {df.index.max()}")
            logger.info(f"  Latest date: {df.index[-1]}")
            return df.iloc[[-1]]

        # Fallback to V2 features
        elif Path('features_with_wheel_targets.parquet').exists():
            df = pd.read_parquet('features_with_wheel_targets.parquet')
            logger.info(f"✓ Loaded features from features_with_wheel_targets.parquet")
            logger.info(f"  Date range: {df.index.min()} to {df.index.max()}")
            logger.info(f"  Latest date: {df.index[-1]}")
            return df.iloc[[-1]]

        else:
            logger.error("✗ No feature files found")
            return None

    except Exception as e:
        logger.error(f"✗ Error loading features: {e}")
        return None


def test_v3_prediction():
    """
    Test V3 prediction with latest features.
    """
    logger.info("Testing V3 prediction engine...")

    # Load features
    features = get_latest_features()
    if features is None:
        logger.error("✗ Cannot test without features")
        return

    # Load models and predict
    predictions = predict_v3_all(features)

    # Check results
    success_count = sum(1 for p in predictions.values() if p is not None)
    logger.info(f"\n✓ Test complete: {success_count}/3 assets successful")


if __name__ == '__main__':
    test_v3_prediction()
