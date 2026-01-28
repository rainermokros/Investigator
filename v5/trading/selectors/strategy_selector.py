"""Strategy selector with 6-condition matrix routing.

Maps market conditions (regime, IV level) to optimal strategies.
"""

from typing import Dict, List, Optional


class StrategySelector:
    """
    Selects trading strategies based on 6-condition matrix.

    6-Condition Matrix:
    - Bullish + High IV:  bull_put_spread (sell expensive puts)
    - Bullish + Low IV:   bull_call_spread (buy cheap calls)
    - Bearish + High IV:  bear_call_spread (sell expensive calls)
    - Bearish + Low IV:   bear_put_spread (buy cheap puts)
    - Neutral + High IV:  iron_condor (sell premium)
    - Neutral + Low IV:   iron_butterfly (or iron_condor as fallback)

    Selection rule: Choose top-ranked strategy by risk/reward ratio
    unless overridden by matrix conditions.

    Example:
        >>> selector = StrategySelector()
        >>> strategy = selector.select_strategy_by_matrix('bullish', 'high')
        >>> print(strategy)
        bull_put_spread
    """

    # 6-condition matrix
    STRATEGY_MATRIX = {
        ('bullish', 'high'): 'bull_put_spread',
        ('bullish', 'low'): 'bull_call_spread',
        ('bearish', 'high'): 'bear_call_spread',
        ('bearish', 'low'): 'bear_put_spread',
        ('neutral', 'high'): 'iron_condor',
        ('neutral', 'low'): 'iron_butterfly'
    }

    # Valid strategy types
    VALID_STRATEGIES = [
        'iron_condor',
        'iron_butterfly',
        'bull_call_spread',
        'bull_put_spread',
        'bear_call_spread',
        'bear_put_spread',
        'call_spread',
        'put_spread'
    ]

    def __init__(self, fallback_to_condor: bool = True):
        """
        Initialize strategy selector.

        Args:
            fallback_to_condor: If True, use iron_condor for neutral+low IV
                when iron_butterfly not available
        """
        self.fallback_to_condor = fallback_to_condor

    def select_strategy_by_matrix(
        self,
        market_regime: str,
        iv_regime: str
    ) -> str:
        """
        Select strategy based on 6-condition matrix.

        Args:
            market_regime: 'bullish', 'bearish', or 'neutral'
            iv_regime: 'high' or 'low'

        Returns:
            Strategy type string

        Raises:
            ValueError: If invalid regime combinations
        """
        # Normalize inputs
        market_regime = market_regime.lower()
        iv_regime = iv_regime.lower()

        # Validate
        if market_regime not in ['bullish', 'bearish', 'neutral']:
            raise ValueError(
                f"Invalid market_regime: {market_regime}. "
                "Must be 'bullish', 'bearish', or 'neutral'"
            )

        if iv_regime not in ['high', 'low']:
            raise ValueError(
                f"Invalid iv_regime: {iv_regime}. "
                "Must be 'high' or 'low'"
            )

        # Look up strategy
        strategy = self.STRATEGY_MATRIX.get((market_regime, iv_regime))

        if strategy is None:
            raise ValueError(
                f"No strategy found for matrix combination: "
                f"{market_regime} + {iv_regime}"
            )

        # Fallback for iron_butterfly
        if strategy == 'iron_butterfly' and self.fallback_to_condor:
            strategy = 'iron_condor'

        return strategy

    def rank_strategies_by_risk_reward(
        self,
        candidate_strategies: List[Dict]
    ) -> List[Dict]:
        """
        Rank strategies by risk/reward ratio.

        Args:
            candidate_strategies: List of dicts with keys:
                - strategy_type (str)
                - max_profit (float)
                - max_loss (float)
                - Any additional metadata

        Returns:
            List of strategies sorted by risk/reward ratio (descending),
            with additional keys:
                - risk_reward_ratio (float)
                - selection_ranking (int)
                - selection_rationale (str)

        Example:
            >>> candidates = [
            ...     {'strategy_type': 'iron_condor', 'max_profit': 150, 'max_loss': 350},
            ...     {'strategy_type': 'call_spread', 'max_profit': 200, 'max_loss': 500}
            ... ]
            >>> ranked = selector.rank_strategies_by_risk_reward(candidates)
            >>> print(ranked[0]['strategy_type'], ranked[0]['risk_reward_ratio'])
            iron_condor 0.43
        """
        if not candidate_strategies:
            return []

        # Calculate risk/reward ratio for each
        for strategy in candidate_strategies:
            max_profit = strategy.get('max_profit', 0)
            max_loss = strategy.get('max_loss', 1)

            if max_loss == 0:
                rr_ratio = float('inf')
            else:
                rr_ratio = max_profit / max_loss

            strategy['risk_reward_ratio'] = round(rr_ratio, 4)

        # Sort descending by risk/reward ratio
        ranked = sorted(
            candidate_strategies,
            key=lambda x: x['risk_reward_ratio'],
            reverse=True
        )

        # Add ranking and rationale
        for i, strategy in enumerate(ranked, start=1):
            strategy['selection_ranking'] = i
            strategy['selection_rationale'] = (
                f"Rank #{i}: Risk/reward ratio {strategy['risk_reward_ratio']:.4f} "
                f"(${strategy['max_profit']:.0f} profit / ${strategy['max_loss']:.0f} loss)"
            )

        return ranked

    def select_best_strategy(
        self,
        market_regime: str,
        iv_regime: str,
        candidate_strategies: List[Dict]
    ) -> Dict:
        """
        Select best strategy combining matrix and risk/reward ranking.

        Args:
            market_regime: Market regime ('bullish', 'bearish', 'neutral')
            iv_regime: IV regime ('high', 'low')
            candidate_strategies: List of strategy dicts with max_profit, max_loss

        Returns:
            Dict with selected strategy and rationale

        Example:
            >>> candidates = [
            ...     {'strategy_type': 'iron_condor', 'max_profit': 150, 'max_loss': 350},
            ...     {'strategy_type': 'call_spread', 'max_profit': 200, 'max_loss': 500}
            ... ]
            >>> best = selector.select_best_strategy('neutral', 'high', candidates)
            >>> print(best['strategy']['strategy_type'])
            iron_condor
        """
        # Get matrix recommendation
        matrix_strategy = self.select_strategy_by_matrix(market_regime, iv_regime)

        # Rank candidates by risk/reward
        ranked = self.rank_strategies_by_risk_reward(candidate_strategies)

        if not ranked:
            return {
                'strategy': None,
                'rationale': 'No candidate strategies provided',
                'matrix_strategy': matrix_strategy,
                'ranking_override': False
            }

        # Check if top-ranked strategy matches matrix
        top_strategy = ranked[0]
        ranking_override = top_strategy['strategy_type'] != matrix_strategy

        # Decide: use matrix recommendation or top-ranked?
        # Default: use matrix recommendation unless risk/reward significantly better
        selected_strategy = matrix_strategy

        # Find strategy details
        strategy_details = None
        for s in ranked:
            if s['strategy_type'] == selected_strategy:
                strategy_details = s
                break

        # If matrix strategy not in candidates, fall back to top-ranked
        if strategy_details is None:
            selected_strategy = top_strategy['strategy_type']
            strategy_details = top_strategy
            ranking_override = True

        return {
            'strategy': strategy_details,
            'selected_strategy_type': selected_strategy,
            'rationale': (
                f"Selected: {selected_strategy}. "
                f"Matrix recommendation: {matrix_strategy}. "
                f"Risk/reward ranking: #{strategy_details['selection_ranking']}. "
                f"Override: {ranking_override}"
            ),
            'matrix_strategy': matrix_strategy,
            'top_ranked_strategy': top_strategy['strategy_type'],
            'ranking_override': ranking_override,
            'all_ranked': ranked
        }

    def validate_strategy_type(self, strategy_type: str) -> bool:
        """
        Validate strategy type is supported.

        Args:
            strategy_type: Strategy type to validate

        Returns:
            True if valid, False otherwise
        """
        return strategy_type in self.VALID_STRATEGIES

    def get_strategy_description(self, strategy_type: str) -> str:
        """
        Get human-readable description of strategy.

        Args:
            strategy_type: Strategy type

        Returns:
            Description string

        Raises:
            ValueError: If strategy type not recognized
        """
        descriptions = {
            'iron_condor': 'Iron Condor - neutral strategy, sells premium both sides',
            'iron_butterfly': 'Iron Butterfly - neutral strategy, sells ATM premium',
            'bull_call_spread': 'Bull Call Spread - bullish debit spread',
            'bull_put_spread': 'Bull Put Spread - bullish credit spread',
            'bear_call_spread': 'Bear Call Spread - bearish credit spread',
            'bear_put_spread': 'Bear Put Spread - bearish debit spread',
            'call_spread': 'Call Spread - directional or neutral',
            'put_spread': 'Put Spread - directional or neutral'
        }

        desc = descriptions.get(strategy_type)
        if desc is None:
            raise ValueError(f"Unknown strategy type: {strategy_type}")

        return desc
