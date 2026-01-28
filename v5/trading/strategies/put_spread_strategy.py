"""Put Spread strategy (bearish).

Vertical spread using puts. Can be debit spread (bear put) or credit spread (bull put).
Uses delta-based strike selection: long_put=-50Δ, short_put=-25Δ.
"""

from typing import Dict, Optional
from .base_strategy import AbstractBaseStrategy, StrategyError
from ..selectors.delta_strike_selector import DeltaStrikeSelector


class PutSpreadStrategy(AbstractBaseStrategy):
    """
    Put Spread strategy with delta-based strike selection.

    Bear Put Spread (debit):
    - Buy ATM/ITM put at -50Δ
    - Sell OTM put at -25Δ
    - Net debit paid
    - Max profit = (long_strike - short_strike) * 100 - net_debit
    - Max loss = net_debit

    Bull Put Spread (credit):
    - Sell OTM put at -25Δ
    - Buy further OTM put at -10Δ (or same as bear but reversed)
    - Net credit received
    - Max profit = net_credit
    - Max loss = (long_strike - short_strike) * 100 - net_credit

    Example:
        >>> strategy = PutSpreadStrategy(
        ...     underlying='SPY',
        ...     market_context={'spot_price': 480, 'iv_rank': 45.2},
        ...     spread_type='bear'  # or 'bull'
        ... )
        >>> strikes = strategy.select_strikes(option_chain, iv_rank=45.2)
        >>> risk_reward = strategy.calculate_risk_reward(strikes, option_chain)
    """

    # Delta targets for put spreads
    DELTA_TARGETS = {
        'bear': {
            'long_put': -50.0,
            'short_put': -25.0
        },
        'bull': {
            'short_put': -25.0,
            'long_put': -10.0
        }
    }

    def __init__(
        self,
        underlying: str,
        market_context: Dict,
        spread_type: str = 'bear',
        delta_selector: Optional[DeltaStrikeSelector] = None
    ):
        """
        Initialize Put Spread strategy.

        Args:
            underlying: Underlying symbol
            market_context: Market conditions at decision time
            spread_type: 'bear' (bear put spread) or 'bull' (bull put spread)
            delta_selector: DeltaStrikeSelector instance (optional)
        """
        # Determine strategy type
        if spread_type == 'bear':
            strategy_type = 'bear_put_spread'
        elif spread_type == 'bull':
            strategy_type = 'bull_put_spread'
        else:
            raise ValueError(f"Invalid spread_type: {spread_type}. Must be 'bear' or 'bull'")

        super().__init__(
            underlying=underlying,
            strategy_type=strategy_type,
            market_context=market_context
        )

        self.spread_type = spread_type
        self.delta_selector = delta_selector or DeltaStrikeSelector()

    def select_strikes(
        self,
        option_chain,
        iv_rank: float
    ) -> Dict:
        """
        Select strikes for put spread using delta targets.

        Args:
            option_chain: DataFrame with option chain data
            iv_rank: Current IV rank

        Returns:
            Dict with keys:
                - long_put: Strike details for long put (bear) or protection (bull)
                - short_put: Strike details for short put (bear) or sold (bull)
        """
        # Get delta targets for spread type
        delta_targets = self.DELTA_TARGETS[self.spread_type]
        strikes = {}

        try:
            # Long put (or protection for bull spread)
            strikes['long_put'] = self.delta_selector.select_strike_by_delta(
                option_chain,
                target_delta=delta_targets['long_put'],
                side='put'
            )
        except Exception as e:
            raise StrategyError(f"Failed to select long put: {e}")

        try:
            # Short put (or sold for bull spread)
            strikes['short_put'] = self.delta_selector.select_strike_by_delta(
                option_chain,
                target_delta=delta_targets['short_put'],
                side='put'
            )
        except Exception as e:
            raise StrategyError(f"Failed to select short put: {e}")

        # Store for later use
        self.strikes_selected = strikes

        return strikes

    def calculate_risk_reward(
        self,
        strikes: Dict,
        option_chain
    ) -> Dict:
        """
        Calculate risk/reward metrics for put spread.

        For Bear Put Spread (debit):
        - Pay debit for long put, receive credit for short put
        - Net debit = long_put.cost - short_put.credit
        - Max profit = (long_strike - short_strike) * 100 - net_debit
        - Max loss = net_debit

        For Bull Put Spread (credit):
        - Receive credit for short put, pay debit for long put
        - Net credit = short_put.credit - long_put.cost
        - Max profit = net_credit
        - Max loss = (long_strike - short_strike) * 100 - net_credit

        Args:
            strikes: Dict with selected strikes
            option_chain: Option chain (not used, prices in strikes)

        Returns:
            Dict with max_profit, max_loss, risk_reward_ratio, break_evens
        """
        # Extract prices
        long_put_price = strikes['long_put']['mid_price']
        short_put_price = strikes['short_put']['mid_price']

        # Calculate spread width
        spread_width = abs(strikes['long_put']['strike'] - strikes['short_put']['strike'])
        spread_width_dollars = spread_width * 100

        if self.spread_type == 'bear':
            # Bear put spread: debit spread
            net_debit = long_put_price - short_put_price
            max_loss = net_debit * 100
            max_profit = spread_width_dollars - max_loss
            break_even = strikes['long_put']['strike'] - net_debit

        else:  # bull
            # Bull put spread: credit spread
            net_credit = short_put_price - long_put_price
            max_profit = net_credit * 100
            max_loss = spread_width_dollars - max_profit
            break_even = strikes['short_put']['strike'] - net_credit

        # Risk/reward ratio
        if max_loss == 0:
            risk_reward_ratio = float('inf')
        else:
            risk_reward_ratio = max_profit / max_loss

        result = {
            'max_profit': round(max_profit, 2),
            'max_loss': round(max_loss, 2),
            'risk_reward_ratio': round(risk_reward_ratio, 4),
            'spread_width': round(spread_width, 2),
            'break_evens': {
                'lower': None,  # Only one break-even for vertical spreads
                'upper': round(break_even, 2)
            }
        }

        # Add net credit/debit based on spread type
        if self.spread_type == 'bear':
            result['net_debit'] = round(net_debit, 4)
        else:
            result['net_credit'] = round(net_credit, 4)

        # Store for later use
        self.risk_reward = result

        return result

    def validate_legs(self, strikes: Dict) -> bool:
        """
        Validate put spread structure.

        Checks:
        1. Both strikes present
        2. short_put < long_put (correct structure)
        3. Same expiration

        Args:
            strikes: Dict with selected strikes

        Returns:
            True if valid

        Raises:
            StrategyError: If structure is invalid
        """
        errors = []

        # Check both legs present
        if 'long_put' not in strikes or strikes['long_put'] is None:
            errors.append("Missing leg: long_put")

        if 'short_put' not in strikes or strikes['short_put'] is None:
            errors.append("Missing leg: short_put")

        if errors:
            raise StrategyError(f"Invalid put spread structure: {errors}")

        # Validate structure (short_put < long_put)
        if strikes['short_put']['strike'] >= strikes['long_put']['strike']:
            errors.append(
                f"Put spread structure invalid: "
                f"short_put ({strikes['short_put']['strike']}) must be < "
                f"long_put ({strikes['long_put']['strike']})"
            )

        # Check same expiration
        if strikes['short_put']['expiration'] != strikes['long_put']['expiration']:
            errors.append(
                f"Both legs must have same expiration: "
                f"short_put={strikes['short_put']['expiration']}, "
                f"long_put={strikes['long_put']['expiration']}"
            )

        if errors:
            raise StrategyError(f"Invalid put spread structure: {'; '.join(errors)}")

        return True

    def log_decision_context(
        self,
        decision_data: Dict,
        spark=None,
        data_path: str = '/data/lake/trading/decisions'
    ) -> None:
        """
        Log decision context with put spread-specific data.
        """
        # Add spread-specific data
        if self.strikes_selected:
            decision_data['spread_type'] = self.spread_type
            decision_data['delta_targets'] = self.DELTA_TARGETS[self.spread_type]
            decision_data['selected_strikes'] = {
                leg: {
                    'strike': detail['strike'],
                    'delta': detail['delta'],
                    'mid_price': detail['mid_price']
                }
                for leg, detail in self.strikes_selected.items()
            }

        if self.risk_reward:
            if self.spread_type == 'bear':
                decision_data['net_debit'] = self.risk_reward.get('net_debit')
            else:
                decision_data['net_credit'] = self.risk_reward.get('net_credit')
            decision_data['spread_width'] = self.risk_reward.get('spread_width')

        # Call parent method
        super().log_decision_context(decision_data, spark, data_path)
