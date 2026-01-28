"""Strategy builder factory.

Creates strategy instances and handles the complete workflow:
strike selection, risk/reward calculation, validation, and decision logging.
"""

from typing import Dict, Optional
from .base_strategy import AbstractBaseStrategy, StrategyError
from .iron_condor_strategy import IronCondorStrategy
from .call_spread_strategy import CallSpreadStrategy
from .put_spread_strategy import PutSpreadStrategy


class StrategyBuilder:
    """
    Factory for building trading strategies.

    Maps strategy type strings to strategy classes and handles
    the complete workflow: instantiation, strike selection,
    risk/reward calculation, validation, and decision logging.

    Strategy mapping:
    - 'iron_condor' → IronCondorStrategy
    - 'bull_call_spread' → CallSpreadStrategy (bull)
    - 'bear_put_spread' → PutSpreadStrategy (bear)
    - 'bull_put_spread' → CallSpreadStrategy (bull, but different delta targets)
    - 'bear_call_spread' → PutSpreadStrategy (bear, but different delta targets)
    - 'iron_butterfly' → IronCondorStrategy (fallback, uses same structure)
    - 'call_spread' → CallSpreadStrategy (bull by default)
    - 'put_spread' → PutSpreadStrategy (bear by default)

    Example:
        >>> builder = StrategyBuilder()
        >>> strategy = builder.build_strategy(
        ...     strategy_type='iron_condor',
        ...     underlying='SPY',
        ...     option_chain=chain_df,
        ...     market_context={'spot_price': 480, 'iv_rank': 45.2, ...}
        ... )
        >>> print(strategy.strategy_id)
        strat_20260128_spy_ic_093542
    """

    STRATEGY_MAPPING = {
        'iron_condor': IronCondorStrategy,
        'iron_butterfly': IronCondorStrategy,  # Fallback
        'bull_call_spread': CallSpreadStrategy,
        'bear_put_spread': PutSpreadStrategy,
        'bull_put_spread': CallSpreadStrategy,
        'bear_call_spread': PutSpreadStrategy,
        'call_spread': CallSpreadStrategy,
        'put_spread': PutSpreadStrategy
    }

    def __init__(self):
        """Initialize strategy builder."""
        pass

    def build_strategy(
        self,
        strategy_type: str,
        underlying: str,
        option_chain,
        market_context: Dict,
        spark=None
    ) -> AbstractBaseStrategy:
        """
        Build a complete strategy with validation and logging.

        Workflow:
        1. Look up strategy class from mapping
        2. Instantiate with underlying and market_context
        3. Call select_strikes() to get legs
        4. Call calculate_risk_reward() to validate economics
        5. Call validate_legs() to ensure structure
        6. Call log_decision_context() to persist decision
        7. Return strategy object with all metadata

        Args:
            strategy_type: Strategy type from mapping
            underlying: Underlying symbol
            option_chain: DataFrame with option chain data
            market_context: Dict with market conditions
            spark: PySpark session (optional, for decision logging)

        Returns:
            Strategy object with strikes_selected, risk_reward, and decision_data populated

        Raises:
            ValueError: If strategy_type not in mapping
            StrategyError: If validation fails
        """
        # Step 1: Look up strategy class
        strategy_class = self.STRATEGY_MAPPING.get(strategy_type)

        if strategy_class is None:
            raise ValueError(
                f"Unknown strategy type: {strategy_type}. "
                f"Valid types: {list(self.STRATEGY_MAPPING.keys())}"
            )

        # Step 2: Instantiate strategy
        # Determine spread_type for spread strategies
        if strategy_type in ['bull_put_spread', 'bear_call_spread']:
            # These use opposite spread types
            if strategy_type == 'bull_put_spread':
                strategy = strategy_class(
                    underlying=underlying,
                    market_context=market_context,
                    spread_type='bull'  # Bull put spread
                )
            else:  # bear_call_spread
                strategy = strategy_class(
                    underlying=underlying,
                    market_context=market_context,
                    spread_type='bear'  # Bear call spread
                )
        else:
            strategy = strategy_class(
                underlying=underlying,
                market_context=market_context
            )

        # Step 3: Select strikes
        try:
            iv_rank = market_context.get('iv_rank', 50.0)
            strikes = strategy.select_strikes(option_chain, iv_rank)
        except Exception as e:
            raise StrategyError(f"Failed to select strikes: {e}")

        # Step 4: Calculate risk/reward
        try:
            risk_reward = strategy.calculate_risk_reward(strikes, option_chain)
        except Exception as e:
            raise StrategyError(f"Failed to calculate risk/reward: {e}")

        # Step 5: Validate structure
        try:
            is_valid = strategy.validate_legs(strikes)
            if not is_valid:
                raise StrategyError("Strategy structure validation failed")
        except Exception as e:
            raise StrategyError(f"Strategy validation failed: {e}")

        # Step 6: Log decision context
        decision_data = self._prepare_decision_data(
            strategy, strikes, risk_reward, market_context
        )

        try:
            strategy.log_decision_context(decision_data, spark)
        except Exception as e:
            # Log failure is not critical - continue
            print(f"Warning: Failed to log decision: {e}")

        # Step 7: Return strategy
        return strategy

    def _prepare_decision_data(
        self,
        strategy: AbstractBaseStrategy,
        strikes: Dict,
        risk_reward: Dict,
        market_context: Dict
    ) -> Dict:
        """
        Prepare decision data dict for logging.

        Args:
            strategy: Strategy instance
            strikes: Selected strikes
            risk_reward: Risk/reward metrics
            market_context: Market conditions

        Returns:
            Dict with complete decision context
        """
        # Build delta mapping from strikes
        deltas_at_entry = {}
        for leg_name, leg_detail in strikes.items():
            deltas_at_entry[leg_name] = leg_detail['delta']

        # Prepare decision data
        decision_data = {
            # Market conditions
            'decision_timestamp': market_context.get('timestamp'),
            'underlying': strategy.underlying,
            'spot_price': market_context.get('spot_price'),
            'iv_rank': market_context.get('iv_rank'),
            'iv_percentile': market_context.get('iv_percentile'),
            'market_regime': market_context.get('market_regime'),
            'iv_regime': market_context.get('iv_regime'),
            'trend': market_context.get('trend'),

            # Strategy selection
            'candidate_strategies': market_context.get('candidate_strategies', []),
            'selected_strategy': strategy.strategy_type,
            'selection_ranking': market_context.get('selection_ranking'),
            'selection_rationale': market_context.get('selection_rationale'),

            # Strike selection
            'target_delta_ranges': market_context.get('target_delta_ranges', {}),
            'selected_strikes': {
                leg: {
                    'strike': detail['strike'],
                    'delta': detail['delta'],
                    'mid_price': detail['mid_price']
                }
                for leg, detail in strikes.items()
            },
            'deltas_at_entry': deltas_at_entry,

            # Risk/reward
            'max_profit': risk_reward.get('max_profit'),
            'max_loss': risk_reward.get('max_loss'),
            'risk_reward_ratio': risk_reward.get('risk_reward_ratio'),

            # Validation
            'whatif_margin': market_context.get('whatif_margin'),
            'whatif_commission': market_context.get('whatif_commission'),
            'validation_passed': True,

            # Execution (will be populated later)
            'order_id': None,
            'execution_status': 'pending',

            # Errors and warnings
            'errors': [],
            'warnings': market_context.get('warnings', [])
        }

        return decision_data

    def get_strategy_class(self, strategy_type: str) -> type:
        """
        Get strategy class for a given strategy type.

        Useful for testing or manual instantiation.

        Args:
            strategy_type: Strategy type string

        Returns:
            Strategy class

        Raises:
            ValueError: If strategy_type not in mapping
        """
        strategy_class = self.STRATEGY_MAPPING.get(strategy_type)

        if strategy_class is None:
            raise ValueError(
                f"Unknown strategy type: {strategy_type}. "
                f"Valid types: {list(self.STRATEGY_MAPPING.keys())}"
            )

        return strategy_class

    def list_supported_strategies(self) -> list:
        """
        List all supported strategy types.

        Returns:
            List of strategy type strings
        """
        return list(self.STRATEGY_MAPPING.keys())
