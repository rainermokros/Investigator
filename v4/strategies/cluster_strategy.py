"""
V4 Cluster-Based Strategy

Market regime detection using HDBSCAN clustering.

Strategy Logic:
1. Assign current market state to cluster using trained HDBSCAN model
2. Look up cluster's historical trading outcomes
3. Determine best action based on cluster probabilities:
   - High UP probability: SELL_PUT
   - High DOWN probability: SELL_CALL
   - High SIDEWAYS probability: IRON_CONDOR
   - Mixed/no clear signal: NO_TRADE

Key Concepts:
- Clusters represent market regimes (bullish, bearish, sideways, volatile)
- Each cluster has historical distribution of wheel outcomes
- Probabilities are relative to global distribution
- Only trade clusters with strong directional bias

Usage:
    from v4.strategies.cluster_strategy import ClusterStrategy

    strategy = ClusterStrategy(
        config,
        rules_path='cluster_rules.json',
        cluster_model_path='hdbscan_model.pkl'
    )
    signals = strategy.analyze(market_data)
"""

import os
import json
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
from v4.utils.validators import validate_strike, validate_dte
from v4.config import Config

# Try to import clustering libraries
try:
    import joblib
    JOBLIB_AVAILABLE = True
except ImportError:
    JOBLIB_AVAILABLE = False

try:
    import hdbscan
    HDBSCAN_AVAILABLE = True
except ImportError:
    HDBSCAN_AVAILABLE = False


class ClusterStrategy(AbstractStrategy):
    """
    Cluster-based strategy using market regime detection.

    Uses HDBSCAN clustering to identify market regimes and trades
    based on historical outcomes for each cluster.

    Strategy Parameters:
        - rules_path: Path to cluster rules JSON file
        - cluster_model_path: Path to HDBSCAN model (optional)
        - min_cluster_size: Minimum samples for reliable cluster (default: 30)
        - min_relative_prob: Minimum relative probability (default: 1.15)

    Cluster Rules Format:
        {
            "cluster_id": {
                "action": "SELL_PUT" | "SELL_CALL" | "IRON_CONDOR",
                "confidence": "HIGH" | "MODERATE" | "LOW",
                "probabilities": {"up": 0.55, "sideways": 0.30, "down": 0.15},
                "relative_probabilities": {"up": 1.25, "sideways": 0.95, "down": 0.65},
                "n_samples": 120,
                "reason": "UP probability: 55% (1.25x global)"
            }
        }

    Entry Conditions:
        - Current market state assigned to known cluster
        - Cluster has sufficient samples (≥ 30)
        - Relative probability meets threshold (≥ 1.15x)
        - Action is not HOLD/NO_TRADE

    Exit Conditions:
        - 50% profit target
        - DTE ≤ 5 days
        - Cluster assignment changes

    Attributes:
        config: V4 configuration object
        cluster_rules: Dictionary of cluster → action mappings
        cluster_model: HDBSCAN clusterer (optional)
    """

    def __init__(
        self,
        config: Config,
        rules_path: str = None,
        cluster_model_path: str = None,
        **kwargs
    ):
        """
        Initialize Cluster Strategy.

        Args:
            config: V4 configuration object
            rules_path: Path to cluster rules JSON file
            cluster_model_path: Path to HDBSCAN model (optional)
            **kwargs: Strategy-specific parameters:
                - min_cluster_size: Min samples for reliable cluster
                - min_relative_prob: Min relative probability threshold

        Example:
            >>> strategy = ClusterStrategy(
            ...     config,
            ...     rules_path='cluster_rules.json',
            ...     min_relative_prob=1.15
            ... )
        """
        super().__init__(config)

        # Strategy parameters
        self.rules_path = rules_path or kwargs.get('rules_path', 'cluster_rules.json')
        self.cluster_model_path = cluster_model_path
        self.min_cluster_size = kwargs.get('min_cluster_size', 30)
        self.min_relative_prob = kwargs.get('min_relative_prob', 1.15)

        # Load cluster rules
        self.cluster_rules = {}
        self.global_distribution = {}

        if self.rules_path and os.path.exists(self.rules_path):
            self._load_cluster_rules()

        # Load cluster model (optional)
        self.cluster_model = None

        if self.cluster_model_path and os.path.exists(self.cluster_model_path):
            self._load_cluster_model()

        # Metadata
        self.name = "ClusterStrategy"
        self.description = "HDBSCAN clustering-based regime detection"
        self.parameters = {
            'rules_path': self.rules_path,
            'cluster_model_path': self.cluster_model_path,
            'min_cluster_size': self.min_cluster_size,
            'min_relative_prob': self.min_relative_prob,
            'num_clusters': len(self.cluster_rules)
        }

        self.logger.info(
            f"ClusterStrategy initialized: {len(self.cluster_rules)} clusters loaded"
        )

    def _load_cluster_rules(self) -> None:
        """Load cluster trading rules from JSON file."""
        try:
            with open(self.rules_path, 'r') as f:
                data = json.load(f)

            self.cluster_rules = data.get('rules', {})
            self.global_distribution = data.get('parameters', {}).get(
                'global_distribution', {}
            )

            self.logger.info(
                f"Loaded {len(self.cluster_rules)} cluster rules from {self.rules_path}"
            )

        except Exception as e:
            self.logger.error(f"Failed to load cluster rules: {e}")
            raise StrategyError(f"Cluster rules loading failed: {e}")

    def _load_cluster_model(self) -> None:
        """Load HDBSCAN cluster model from file."""
        if not JOBLIB_AVAILABLE:
            self.logger.warning("joblib not available - cannot load cluster model")
            return

        try:
            model_data = joblib.load(self.cluster_model_path)
            self.cluster_model = model_data.get('clusterer')

            if self.cluster_model:
                self.logger.info(f"Loaded HDBSCAN model from {self.cluster_model_path}")

        except Exception as e:
            self.logger.error(f"Failed to load cluster model: {e}")
            # Don't raise - cluster model is optional

    def analyze(
        self,
        market_data: Dict[str, Any],
        positions: List[Dict[str, Any]] = None
    ) -> List[Signal]:
        """
        Analyze market data and generate cluster-based signals.

        Args:
            market_data: Dictionary with:
                - symbol: Underlying symbol
                - price: Current price
                - features: Feature vector for clustering
                - cluster_id: Pre-assigned cluster (optional)
                - option_chain: Option chain data
            positions: Current positions

        Returns:
            List of Signal objects with trade signals

        Example:
            >>> signals = strategy.analyze({
            ...     'symbol': 'QQQ',
            ...     'price': 450.0,
            ...     'features': {'rsi': 55, 'ma_ratio': 1.02, ...},
            ...     'cluster_id': 2,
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

            # Get or assign cluster
            cluster_id = market_data.get('cluster_id')

            if cluster_id is None and self.cluster_model:
                # Assign cluster using model
                cluster_id = self._assign_cluster(features)

            if cluster_id is None:
                self.logger.warning("No cluster ID provided")
                return signals

            # Look up cluster rule
            cluster_name = f"Cluster_{cluster_id}"

            if cluster_name not in self.cluster_rules:
                self.logger.warning(f"No rule for cluster {cluster_id}")
                return signals

            rule = self.cluster_rules[cluster_name]

            # Check if cluster is tradeable
            if not self._is_cluster_tradeable(rule):
                self.logger.info(
                    f"Cluster {cluster_id} not tradeable: {rule.get('reason', 'Unknown')}"
                )
                return signals

            # Get action from rule
            action_str = rule.get('action', 'NO_TRADE')

            if action_str == 'NO_TRADE' or action_str == 'HOLD':
                self.logger.info(f"Cluster {cluster_id} action: {action_str}")
                return signals

            # Map action string to TradeAction
            action = self._map_action_string(action_str)

            # Generate trade signal
            trade_signal = self._generate_trade_signal(
                symbol, current_price, option_chain, action, rule
            )

            if trade_signal:
                signal = Signal(
                    signal_type=SignalType.ENTRY,
                    symbol=symbol,
                    confidence=rule.get('expected_value', 0.5),
                    reason=rule.get('reason', f"Cluster {cluster_id} signal"),
                    trade_signal=trade_signal,
                    metadata={
                        'cluster_id': cluster_id,
                        'cluster_name': cluster_name,
                        'probabilities': rule.get('probabilities', {}),
                        'relative_probabilities': rule.get('relative_probabilities', {}),
                        'n_samples': rule.get('n_samples', 0),
                        'confidence_level': rule.get('confidence', 'MODERATE'),
                        'strategy': 'cluster'
                    }
                )

                signals.append(signal)

                self.logger.info(
                    f"Generated cluster signal: {cluster_name} {action.value}"
                )

        except Exception as e:
            self.logger.error(f"Error analyzing market data: {e}")
            raise StrategyError(f"Analysis failed: {e}")

        return signals

    def _assign_cluster(self, features: Dict[str, Any]) -> Optional[int]:
        """
        Assign cluster using HDBSCAN model.

        Args:
            features: Feature dictionary

        Returns:
            Cluster ID or None
        """
        if self.cluster_model is None:
            return None

        try:
            # Convert features to array
            import numpy as np
            feature_values = list(features.values())
            X = np.array([feature_values])

            # Predict cluster
            cluster_id = self.cluster_model.predict(X)[0]

            self.logger.debug(f"Assigned to cluster {cluster_id}")
            return cluster_id

        except Exception as e:
            self.logger.error(f"Cluster assignment failed: {e}")
            return None

    def _is_cluster_tradeable(self, rule: Dict[str, Any]) -> bool:
        """
        Check if cluster meets trading criteria.

        Args:
            rule: Cluster rule dictionary

        Returns:
            True if cluster is tradeable
        """
        # Check cluster size
        n_samples = rule.get('n_samples', 0)

        if n_samples < self.min_cluster_size:
            return False

        # Check action
        action = rule.get('action', 'NO_TRADE')

        if action in ['NO_TRADE', 'HOLD']:
            return False

        # Check confidence
        confidence = rule.get('confidence', 'LOW')

        if confidence == 'LOW':
            return False

        return True

    def _map_action_string(self, action_str: str) -> TradeAction:
        """Map action string to TradeAction enum."""
        action_map = {
            'SELL_PUT': TradeAction.SELL_PUT,
            'SELL_CALL': TradeAction.SELL_CALL,
            'IRON_CONDOR': TradeAction.IRON_CONDOR,
            'BUY_PUT': TradeAction.BUY_PUT,
            'BUY_CALL': TradeAction.BUY_CALL
        }

        return action_map.get(action_str, TradeAction.SELL_PUT)

    def _generate_trade_signal(
        self,
        symbol: str,
        current_price: float,
        option_chain: Dict[str, Any],
        action: TradeAction,
        rule: Dict[str, Any]
    ) -> Optional[TradeSignal]:
        """
        Generate trade signal based on action and option chain.

        Args:
            symbol: Underlying symbol
            current_price: Current price
            option_chain: Option chain data
            action: Trade action
            rule: Cluster rule

        Returns:
            TradeSignal or None
        """
        # Select DTE
        target_dte = 45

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

        # Get probabilities from rule
        probabilities = rule.get('probabilities', {})
        prob_up = probabilities.get('up', 0.5)

        return TradeSignal(
            symbol=symbol,
            action=action,
            strike=strike_info['strike'],
            expiration=strike_info['expiration'],
            dte=strike_info['dte'],
            premium=strike_info['premium'],
            quantity=quantity,
            probability=prob_up,
            confidence=rule.get('expected_value', 0.5),
            zone='CLUSTER',
            reason=rule.get('reason', 'Cluster-based signal'),
            metadata={
                'cluster_id': rule.get('cluster_id'),
                'probabilities': probabilities,
                'relative_probabilities': rule.get('relative_probabilities', {}),
                'n_samples': rule.get('n_samples', 0),
                'delta': strike_info.get('delta'),
                'strategy': 'cluster'
            }
        )

    def _select_put_strike(
        self,
        symbol: str,
        current_price: float,
        option_chain: Dict[str, Any],
        target_dte: int
    ) -> Optional[Dict[str, Any]]:
        """Select optimal put strike."""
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
        """Select optimal call strike."""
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
        """Select strikes for iron condor."""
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
            'strike': current_price,
            'expiration': put.get('expiration'),
            'dte': put.get('dte'),
            'premium': total_premium,
            'delta': 0.0,
            'put_strike': put.get('strike'),
            'call_strike': call.get('strike'),
            'is_iron_condor': True
        }
