"""
V4 Binary Prediction Strategy

Machine learning strategy using XGBoost binary classifier.

Strategy Logic:
1. Load trained XGBoost model
2. Extract current week's features
3. Model predicts UP or DOWN with probability
4. Map probability to trading zones:
   - P(UP) ≥ 0.70: SELL_PUT (strong bullish)
   - P(UP) ≤ 0.30: SELL_CALL (strong bearish)
   - 0.40 ≤ P(UP) ≤ 0.60: IRON_CONDOR (sideways - 72% accuracy!)
   - Else: NO_TRADE (low confidence zones)

Key Insight: SIDEWAYS zone (0.4-0.6) has highest win rate at 72%.

Usage:
    from v4.strategies.binary_prediction_strategy import BinaryPredictionStrategy

    strategy = BinaryPredictionStrategy(config, model_path='model.pkl')
    signals = strategy.analyze(market_data)
"""

import os
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
import logging

from v4.strategies.base_strategy import (
    AbstractStrategy,
    Signal,
    SignalType,
    TradeSignal,
    TradeAction,
    StrategyError
)
from v4.utils.logging_setup import get_logger
from v4.utils.validators import validate_strike, validate_dte, validate_probability_threshold
from v4.config import Config

# Try to import joblib for model loading
try:
    import joblib
    JOBKIT_AVAILABLE = True
except ImportError:
    JOBKIT_AVAILABLE = False


# Probability zone configurations
PROBABILITY_ZONES = {
    'STRONG_UP': {
        'threshold': 0.70,
        'action': TradeAction.SELL_PUT,
        'confidence': 'HIGH',
        'description': 'Strong bullish signal'
    },
    'STRONG_DOWN': {
        'threshold': 0.30,
        'action': TradeAction.SELL_CALL,
        'confidence': 'HIGH',
        'description': 'Strong bearish signal'
    },
    'SIDEWAYS': {
        'range': (0.40, 0.60),
        'action': TradeAction.IRON_CONDOR,
        'confidence': 'HIGH',
        'expected_accuracy': 0.72,
        'description': 'Sideways market - 72% win rate!'
    },
    'WEAK_UP': {
        'range': (0.60, 0.70),
        'action': None,  # NO_TRADE
        'confidence': 'LOW',
        'description': 'Weak bullish - skip'
    },
    'WEAK_DOWN': {
        'range': (0.30, 0.40),
        'action': None,  # NO_TRADE
        'confidence': 'LOW',
        'description': 'Weak bearish - skip'
    }
}


class BinaryPredictionStrategy(AbstractStrategy):
    """
    Binary prediction strategy using XGBoost classifier.

    Uses trained ML model to predict market direction and generate
    appropriate option trading signals based on probability zones.

    Strategy Parameters:
        - model_path: Path to trained model (.pkl file)
        - feature_names: List of required feature names
        - min_confidence: Minimum probability for trading (default: 0.70)
        - use_optimized_zones: Use optimized zones (default: True)

    Probability Zones (Optimized):
        - P(UP) ≥ 0.70: SELL_PUT (strong bullish)
        - P(UP) ≤ 0.30: SELL_CALL (strong bearish)
        - 0.40 ≤ P(UP) ≤ 0.60: IRON_CONDOR (sideways, 72% accuracy!)
        - 0.30-0.40 or 0.60-0.70: NO_TRADE (low confidence)

    Entry Conditions:
        - Model probability in trading zone
        - Sufficient DTE (30-45 days)
        - Adequate premium available

    Exit Conditions:
        - 50% profit target
        - DTE ≤ 5 days
        - Probability shifts to opposite zone

    Attributes:
        config: V4 configuration object
        model: Trained XGBoost model
        model_path: Path to model file
    """

    def __init__(self, config: Config, model_path: str = None, **kwargs):
        """
        Initialize Binary Prediction Strategy.

        Args:
            config: V4 configuration object
            model_path: Path to trained model file (.pkl)
            **kwargs: Strategy-specific parameters:
                - min_confidence: Min probability for trading (default: 0.70)
                - use_optimized_zones: Use optimized zones (default: True)

        Example:
            >>> strategy = BinaryPredictionStrategy(
            ...     config,
            ...     model_path='models/binary_model.pkl',
            ...     min_confidence=0.70
            ... )
        """
        super().__init__(config)

        # Strategy parameters
        self.model_path = model_path or kwargs.get(
            'model_path',
            self.config.model.model_path
        )
        self.min_confidence = kwargs.get('min_confidence', 0.70)
        self.use_optimized_zones = kwargs.get('use_optimized_zones', True)

        # Load model
        self.model = None
        self.feature_names = []
        self.label_names = []

        if self.model_path and os.path.exists(self.model_path):
            self._load_model()

        # Metadata
        self.name = "BinaryPredictionStrategy"
        self.description = "XGBoost binary classifier with probability zones"
        self.parameters = {
            'model_path': self.model_path,
            'min_confidence': self.min_confidence,
            'use_optimized_zones': self.use_optimized_zones,
            'probability_zones': 'OPTIMIZED' if self.use_optimized_zones else 'STANDARD'
        }

        self.logger.info(
            f"BinaryPredictionStrategy initialized: "
            f"model={self.model_path}, zones={'OPTIMIZED' if self.use_optimized_zones else 'STANDARD'}"
        )

    def _load_model(self) -> None:
        """Load trained XGBoost model from file."""
        if not JOBKIT_AVAILABLE:
            self.logger.warning("jobkit not available - cannot load model")
            return

        try:
            model_data = joblib.load(self.model_path)
            self.model = model_data['model']
            self.feature_names = model_data['feature_names']
            self.label_names = model_data['label_names']

            self.logger.info(
                f"Model loaded: {len(self.feature_names)} features, "
                f"classes: {self.label_names}"
            )

        except Exception as e:
            self.logger.error(f"Failed to load model: {e}")
            raise StrategyError(f"Model loading failed: {e}")

    def analyze(
        self,
        market_data: Dict[str, Any],
        positions: List[Dict[str, Any]] = None
    ) -> List[Signal]:
        """
        Analyze market data and generate binary prediction signals.

        Args:
            market_data: Dictionary with:
                - symbol: Underlying symbol
                - price: Current price
                - features: Feature vector for model prediction
                - option_chain: Option chain data
            positions: Current positions

        Returns:
            List of Signal objects with trade signals

        Example:
            >>> signals = strategy.analyze({
            ...     'symbol': 'QQQ',
            ...     'price': 450.0,
            ...     'features': {'rsi': 55, 'ma_ratio': 1.02, ...},
            ...     'option_chain': {...}
            ... })
        """
        signals = []

        try:
            # Extract market data
            symbol = market_data.get('symbol', 'QQQ')
            current_price = market_data.get('price', 0)
            features = market_data.get('features', {})
            option_chain = market_data.get('option_chain', {})

            # Check if model is loaded
            if self.model is None:
                self.logger.warning("Model not loaded - cannot generate signals")
                return signals

            # Make prediction
            prediction_result = self._predict(features)

            if prediction_result is None:
                self.logger.warning("Prediction failed")
                return signals

            # Determine zone and action
            zone_info = self._determine_zone(prediction_result['prob_up'])

            # Check if we should trade
            if zone_info['action'] is None:
                self.logger.info(
                    f"Probability in low-confidence zone: {zone_info['zone']}"
                )
                return signals

            # Select strike and generate trade signal
            trade_signal = self._generate_trade_signal(
                symbol, current_price, option_chain, zone_info, prediction_result
            )

            if trade_signal:
                signal = Signal(
                    signal_type=SignalType.ENTRY,
                    symbol=symbol,
                    confidence=zone_info.get('probability', prediction_result['prob_up']),
                    reason=f"{zone_info['description']}: P(UP)={prediction_result['prob_up']*100:.1f}%",
                    trade_signal=trade_signal,
                    metadata={
                        'prediction': prediction_result['prediction'],
                        'prob_up': prediction_result['prob_up'],
                        'prob_down': prediction_result['prob_down'],
                        'zone': zone_info['zone'],
                        'expected_accuracy': zone_info.get('expected_accuracy', None),
                        'strategy': 'binary_prediction'
                    }
                )

                signals.append(signal)

                self.logger.info(
                    f"Generated {zone_info['zone']} signal: {symbol} {zone_info['action'].value}"
                )

        except Exception as e:
            self.logger.error(f"Error analyzing market data: {e}")
            raise StrategyError(f"Analysis failed: {e}")

        return signals

    def _predict(self, features: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Make prediction using loaded model.

        Args:
            features: Feature dictionary

        Returns:
            Dictionary with prediction and probabilities
        """
        if self.model is None:
            return None

        try:
            # Align features
            import pandas as pd

            # Create DataFrame from features
            df_features = pd.DataFrame([features])

            # Add missing features
            for feat in self.feature_names:
                if feat not in df_features.columns:
                    df_features[feat] = 0.0

            # Select only model features
            X = df_features[self.feature_names]

            # Make prediction
            y_pred = self.model.predict(X)[0]
            y_proba = self.model.predict_proba(X)[0]

            result = {
                'prediction': int(y_pred),
                'prediction_name': self.label_names[y_pred] if self.label_names else str(y_pred),
                'prob_down': float(y_proba[0]),
                'prob_up': float(y_proba[1])
            }

            self.logger.debug(
                f"Prediction: {result['prediction_name']}, "
                f"P(DOWN)={result['prob_down']*100:.1f}%, "
                f"P(UP)={result['prob_up']*100:.1f}%"
            )

            return result

        except Exception as e:
            self.logger.error(f"Prediction failed: {e}")
            return None

    def _determine_zone(self, prob_up: float) -> Dict[str, Any]:
        """
        Determine probability zone and trading action.

        Args:
            prob_up: Probability of UP movement (0.0 to 1.0)

        Returns:
            Dictionary with zone information
        """
        if prob_up >= 0.70:
            return {
                'zone': 'STRONG_UP',
                'action': TradeAction.SELL_PUT,
                'probability': prob_up,
                'confidence': 'HIGH',
                'description': 'Strong bullish signal'
            }

        elif prob_up <= 0.30:
            return {
                'zone': 'STRONG_DOWN',
                'action': TradeAction.SELL_CALL,
                'probability': prob_up,
                'confidence': 'HIGH',
                'description': 'Strong bearish signal'
            }

        elif 0.40 <= prob_up <= 0.60:
            return {
                'zone': 'SIDEWAYS',
                'action': TradeAction.IRON_CONDOR,
                'probability': prob_up,
                'confidence': 'HIGH',
                'expected_accuracy': 0.72,
                'description': 'Sideways market - 72% win rate!'
            }

        elif 0.60 < prob_up < 0.70:
            return {
                'zone': 'WEAK_UP',
                'action': None,  # NO_TRADE
                'probability': prob_up,
                'confidence': 'LOW',
                'description': 'Weak bullish - skip'
            }

        else:  # 0.30 < prob_up < 0.40
            return {
                'zone': 'WEAK_DOWN',
                'action': None,  # NO_TRADE
                'probability': prob_up,
                'confidence': 'LOW',
                'description': 'Weak bearish - skip'
            }

    def _generate_trade_signal(
        self,
        symbol: str,
        current_price: float,
        option_chain: Dict[str, Any],
        zone_info: Dict[str, Any],
        prediction_result: Dict[str, Any]
    ) -> Optional[TradeSignal]:
        """
        Generate trade signal based on zone and option chain.

        Args:
            symbol: Underlying symbol
            current_price: Current price
            option_chain: Option chain data
            zone_info: Zone information
            prediction_result: Model prediction result

        Returns:
            TradeSignal or None
        """
        action = zone_info['action']

        # Select DTE based on zone
        if action == TradeAction.IRON_CONDOR:
            target_dte = 30  # Shorter DTE for iron condor
        else:
            target_dte = 45  # Standard DTE for puts/calls

        # Select strike based on action
        if action == TradeAction.SELL_PUT:
            strike_info = self._select_put_strike(
                symbol, current_price, option_chain, target_dte
            )
        elif action == TradeAction.SELL_CALL:
            strike_info = self._select_call_strike(
                symbol, current_price, option_chain, target_dte
            )
        elif action == TradeAction.IRON_CONDOR:
            strike_info = self._select_iron_condor_strikes(
                symbol, current_price, option_chain, target_dte
            )
        else:
            return None

        if not strike_info:
            return None

        # Calculate position size
        quantity = self.calculate_position_size(
            account_value=self.config.trading.capital_per_trade * self.config.trading.max_positions,
            risk_per_trade=0.01,
            entry_price=strike_info.get('premium', 1.0)
        )

        return TradeSignal(
            symbol=symbol,
            action=action,
            strike=strike_info['strike'],
            expiration=strike_info['expiration'],
            dte=strike_info['dte'],
            premium=strike_info['premium'],
            quantity=quantity,
            probability=prediction_result['prob_up'],
            confidence=zone_info['probability'],
            zone=zone_info['zone'],
            reason=zone_info['description'],
            metadata={
                'prob_up': prediction_result['prob_up'],
                'prob_down': prediction_result['prob_down'],
                'expected_accuracy': zone_info.get('expected_accuracy', None),
                'delta': strike_info.get('delta'),
                'strategy': 'binary_prediction'
            }
        )

    def _select_put_strike(
        self,
        symbol: str,
        current_price: float,
        option_chain: Dict[str, Any],
        target_dte: int
    ) -> Optional[Dict[str, Any]]:
        """Select optimal put strike for SELL_PUT action."""
        puts = option_chain.get('puts', [])

        # Filter by DTE
        valid = [p for p in puts if abs(p.get('dte', 0) - target_dte) <= 10]

        if not valid:
            return None

        # Select OTM put with delta around -0.30
        valid = [p for p in valid if -0.40 <= p.get('delta', 0) <= -0.20]

        if not valid:
            return None

        # Select closest to -0.30 delta
        best = min(valid, key=lambda p: abs(p.get('delta', 0) + 0.30))

        return {
            'strike': best.get('strike'),
            'expiration': best.get('expiration'),
            'dte': best.get('dte'),
            'premium': best.get('bid'),
            'delta': best.get('delta')
        }

    def _select_call_strike(
        self,
        symbol: str,
        current_price: float,
        option_chain: Dict[str, Any],
        target_dte: int
    ) -> Optional[Dict[str, Any]]:
        """Select optimal call strike for SELL_CALL action."""
        calls = option_chain.get('calls', [])

        # Filter by DTE
        valid = [c for c in calls if abs(c.get('dte', 0) - target_dte) <= 10]

        if not valid:
            return None

        # Select OTM call with delta around 0.30
        valid = [c for c in valid if 0.20 <= c.get('delta', 0) <= 0.40]

        if not valid:
            return None

        # Select closest to 0.30 delta
        best = min(valid, key=lambda c: abs(c.get('delta', 0) - 0.30))

        return {
            'strike': best.get('strike'),
            'expiration': best.get('expiration'),
            'dte': best.get('dte'),
            'premium': best.get('bid'),
            'delta': best.get('delta')
        }

    def _select_iron_condor_strikes(
        self,
        symbol: str,
        current_price: float,
        option_chain: Dict[str, Any],
        target_dte: int
    ) -> Optional[Dict[str, Any]]:
        """
        Select strikes for iron condor.

        Returns combined information for both sides.
        """
        puts = option_chain.get('puts', [])
        calls = option_chain.get('calls', [])

        # Filter by DTE
        valid_puts = [p for p in puts if abs(p.get('dte', 0) - target_dte) <= 10]
        valid_calls = [c for c in calls if abs(c.get('dte', 0) - target_dte) <= 10]

        if not valid_puts or not valid_calls:
            return None

        # Select OTM put (delta ~ -0.20)
        put = min(
            [p for p in valid_puts if -0.30 <= p.get('delta', 0) <= -0.10],
            key=lambda p: abs(p.get('delta', 0) + 0.20),
            default=None
        )

        # Select OTM call (delta ~ 0.20)
        call = min(
            [c for c in valid_calls if 0.10 <= c.get('delta', 0) <= 0.30],
            key=lambda c: abs(c.get('delta', 0) - 0.20),
            default=None
        )

        if not put or not call:
            return None

        # Combine premiums
        total_premium = put.get('bid', 0) + call.get('bid', 0)

        return {
            'strike': current_price,  # Reference strike
            'expiration': put.get('expiration'),
            'dte': put.get('dte'),
            'premium': total_premium,
            'delta': 0.0,  # Iron condor is delta-neutral
            'put_strike': put.get('strike'),
            'call_strike': call.get('strike'),
            'is_iron_condor': True
        }
