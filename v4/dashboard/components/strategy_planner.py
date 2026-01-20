"""
Strategy Planner for V4 Dashboard

Determine which strategies to execute based on ML predictions.
References v4/scripts/execute_ml_strategies.py for logic.
"""

import pandas as pd
from typing import List, Dict, Optional
from datetime import datetime


class StrategyPlanner:
    """
    Plan option strategies based on ML predictions.

    Strategy selection logic:
    - UP prediction + high confidence (>0.70): Call Spread
    - DOWN prediction + high confidence (>0.70): Put Spread
    - Medium confidence (0.50-0.70): Iron Condor
    - Low confidence (<0.50): No trade
    """

    def __init__(
        self,
        call_spread_threshold: float = 0.70,
        put_spread_threshold: float = 0.70,
        iron_condor_min: float = 0.50,
        iron_condor_max: float = 0.70
    ):
        """
        Initialize strategy planner.

        Args:
            call_spread_threshold: Min confidence for call spread (UP)
            put_spread_threshold: Min confidence for put spread (DOWN)
            iron_condor_min: Min confidence for iron condor
            iron_condor_max: Max confidence for iron condor
        """
        self.call_threshold = call_spread_threshold
        self.put_threshold = put_spread_threshold
        self.ic_min = iron_condor_min
        self.ic_max = iron_condor_max

    def plan_strategies(
        self,
        predictions_df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        Determine strategies to execute based on predictions.

        Args:
            predictions_df: DataFrame with columns:
                - symbol: SPY, QQQ, IWM
                - predicted_class: 0 (DOWN) or 1 (UP)
                - confidence: float (0-1)
                - prob_UP: float
                - prob_DOWN: float

        Returns:
            DataFrame with columns:
                - symbol
                - strategy_type: CALL_SPREAD, PUT_SPREAD, IRON_CONDOR, NONE
                - reason: Explanation of strategy choice
                - confidence: ML confidence
                - margin_required: Estimated margin (placeholder)
        """
        if predictions_df.empty:
            return pd.DataFrame()

        results = []

        for _, row in predictions_df.iterrows():
            symbol = row['symbol']
            predicted_class = row['predicted_class']
            confidence = row['confidence']

            # Determine strategy
            if predicted_class == 1 and confidence >= self.call_threshold:
                # UP prediction with high confidence -> Call Spread
                strategy = 'CALL_SPREAD'
                reason = f"UP prediction with {confidence:.1%} confidence"

            elif predicted_class == 0 and confidence >= self.put_threshold:
                # DOWN prediction with high confidence -> Put Spread
                strategy = 'PUT_SPREAD'
                reason = f"DOWN prediction with {confidence:.1%} confidence"

            elif self.ic_min <= confidence < self.ic_max:
                # Medium confidence -> Iron Condor
                strategy = 'IRON_CONDOR'
                reason = f"Medium confidence ({confidence:.1%}) - neutral strategy"

            else:
                # Low confidence -> No trade
                strategy = 'NONE'
                reason = f"Low confidence ({confidence:.1%}) - no trade"

            results.append({
                'symbol': symbol,
                'strategy_type': strategy,
                'reason': reason,
                'confidence': confidence,
                'margin_required': 0.0  # Will be calculated in Task 2
            })

        return pd.DataFrame(results)

    def estimate_margin_requirement(
        self,
        strategy_type: str,
        symbol: str,
        quantity: int = 1
    ) -> float:
        """
        Get margin requirement from IB (NO ESTIMATES).

        This is a placeholder - real margin comes from IB's whatIfOrder during execution.

        Args:
            strategy_type: IRON_CONDOR, CALL_SPREAD, PUT_SPREAD
            symbol: Underlying symbol
            quantity: Number of contracts

        Returns:
            0.0 (real margin calculated during execution)
        """
        # NO IMAGINARY NUMBERS - Real margin from IB during execution only
        return 0.0
