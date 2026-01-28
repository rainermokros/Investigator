"""Call Spread strategy (bullish).

Vertical spread using calls. Can be debit spread (bull call) or credit spread (bear call).
Uses delta-based strike selection: long_call=50Δ, short_call=25Δ.
"""

from typing import Dict, Optional
from .base_strategy import AbstractBaseStrategy, StrategyError
from ..selectors.delta_strike_selector import DeltaStrikeSelector


class CallSpreadStrategy(AbstractBaseStrategy):
    """
    Call Spread strategy with delta-based strike selection.

    Bull Call Spread (debit):
    - Buy ATM/ITM call at 50Δ
    - Sell OTM call at 25Δ
    - Net debit paid
    - Max profit = (short_strike - long_strike) - net_debit
    - Max loss = net_debit

    Bear Call Spread (credit):
    - Sell OTM call at 25Δ
    - Buy further OTM call at 10Δ (or same as bull but reversed)
    - Net credit received
    - Max profit = net_credit
    - Max loss = (short_strike - long_strike) - net_credit

    Example:
        >>> strategy = CallSpreadStrategy(
        ...     underlying='SPY',
        ...     market_context={'spot_price': 480, 'iv_rank': 45.2},
        ...     spread_type='bull'  # or 'bear'
        ... )
        >>> strikes = strategy.select_strikes(option_chain, iv_rank=45.2)
        >>> risk_reward = strategy.calculate_risk_reward(strikes, option_chain)
    """

    # Delta targets for call spreads
    DELTA_TARGETS = {
        'bull': {
            'long_call': 50.0,
            'short_call': 25.0
        },
        'bear': {
            'short_call': 25.0,
            'long_call': 10.0
        }
    }

    def __init__(
        self,
        underlying: str,
        market_context: Dict,
        spread_type: str = 'bull',
        delta_selector: Optional[DeltaStrikeSelector] = None
    ):
        """
        Initialize Call Spread strategy.

        Args:
            underlying: Underlying symbol
            market_context: Market conditions at decision time
            spread_type: 'bull' (bull call spread) or 'bear' (bear call spread)
            delta_selector: DeltaStrikeSelector instance (optional)
        """
        # Determine strategy type
        if spread_type == 'bull':
            strategy_type = 'bull_call_spread'
        elif spread_type == 'bear':
            strategy_type = 'bear_call_spread'
        else:
            raise ValueError(f"Invalid spread_type: {spread_type}. Must be 'bull' or 'bear'")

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
        Select strikes for call spread using delta targets.

        Args:
            option_chain: DataFrame with option chain data
            iv_rank: Current IV rank

        Returns:
            Dict with keys:
                - long_call: Strike details for long call (bull) or protection (bear)
                - short_call: Strike details for short call (bull) or sold (bear)
        """
        # Get delta targets for spread type
        delta_targets = self.DELTA_TARGETS[self.spread_type]
        strikes = {}

        try:
            # Long call (or protection for bear spread)
            strikes['long_call'] = self.delta_selector.select_strike_by_delta(
                option_chain,
                target_delta=delta_targets['long_call'],
                side='call'
            )
        except Exception as e:
            raise StrategyError(f"Failed to select long call: {e}")

        try:
            # Short call (or sold for bear spread)
            strikes['short_call'] = self.delta_selector.select_strike_by_delta(
                option_chain,
                target_delta=delta_targets['short_call'],
                side='call'
            )
        except Exception as e:
            raise StrategyError(f"Failed to select short call: {e}")

        # Store for later use
        self.strikes_selected = strikes

        return strikes

    def calculate_risk_reward(
        self,
        strikes: Dict,
        option_chain
    ) -> Dict:
        """
        Calculate risk/reward metrics for call spread.

        For Bull Call Spread (debit):
        - Pay debit for long call, receive credit for short call
        - Net debit = long_call.cost - short_call.credit
        - Max profit = (short_strike - long_strike) * 100 - net_debit
        - Max loss = net_debit

        For Bear Call Spread (credit):
        - Receive credit for short call, pay debit for long call
        - Net credit = short_call.credit - long_call.cost
        - Max profit = net_credit
        - Max loss = (short_strike - long_strike) * 100 - net_credit

        Args:
            strikes: Dict with selected strikes
            option_chain: Option chain (not used, prices in strikes)

        Returns:
            Dict with max_profit, max_loss, risk_reward_ratio, break_evens
        """
        # Extract prices
        long_call_price = strikes['long_call']['mid_price']
        short_call_price = strikes['short_call']['mid_price']

        # Calculate spread width
        spread_width = abs(strikes['short_call']['strike'] - strikes['long_call']['strike'])
        spread_width_dollars = spread_width * 100

        if self.spread_type == 'bull':
            # Bull call spread: debit spread
            net_debit = long_call_price - short_call_price
            max_loss = net_debit * 100
            max_profit = spread_width_dollars - max_loss
            break_even = strikes['long_call']['strike'] + net_debit

        else:  # bear
            # Bear call spread: credit spread
            net_credit = short_call_price - long_call_price
            max_profit = net_credit * 100
            max_loss = spread_width_dollars - max_profit
            break_even = strikes['short_call']['strike'] + net_credit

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
                'lower': round(break_even, 2),
                'upper': None  # Only one break-even for vertical spreads
            }
        }

        # Add net credit/debit based on spread type
        if self.spread_type == 'bull':
            result['net_debit'] = round(net_debit, 4)
        else:
            result['net_credit'] = round(net_credit, 4)

        # Store for later use
        self.risk_reward = result

        return result

    def validate_legs(self, strikes: Dict) -> bool:
        """
        Validate call spread structure.

        Checks:
        1. Both strikes present
        2. short_call > long_call (correct structure)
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
        if 'long_call' not in strikes or strikes['long_call'] is None:
            errors.append("Missing leg: long_call")

        if 'short_call' not in strikes or strikes['short_call'] is None:
            errors.append("Missing leg: short_call")

        if errors:
            raise StrategyError(f"Invalid call spread structure: {errors}")

        # Validate structure (short_call > long_call)
        if strikes['short_call']['strike'] <= strikes['long_call']['strike']:
            errors.append(
                f"Call spread structure invalid: "
                f"short_call ({strikes['short_call']['strike']}) must be > "
                f"long_call ({strikes['long_call']['strike']})"
            )

        # Check same expiration
        if strikes['short_call']['expiration'] != strikes['long_call']['expiration']:
            errors.append(
                f"Both legs must have same expiration: "
                f"short_call={strikes['short_call']['expiration']}, "
                f"long_call={strikes['long_call']['expiration']}"
            )

        if errors:
            raise StrategyError(f"Invalid call spread structure: {'; '.join(errors)}")

        return True

    def log_decision_context(
        self,
        decision_data: Dict,
        spark=None,
        data_path: str = '/data/lake/trading/decisions'
    ) -> None:
        """
        Log decision context with call spread-specific data.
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
            if self.spread_type == 'bull':
                decision_data['net_debit'] = self.risk_reward.get('net_debit')
            else:
                decision_data['net_credit'] = self.risk_reward.get('net_credit')
            decision_data['spread_width'] = self.risk_reward.get('spread_width')

        # Call parent method
        super().log_decision_context(decision_data, spark, data_path)
