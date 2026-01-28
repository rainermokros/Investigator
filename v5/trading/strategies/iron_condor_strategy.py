"""Iron Condor strategy with delta-based strike selection.

Neutral strategy that sells premium both sides. Uses delta targets:
- Short wings at 16Δ (approximately 1 standard deviation, ~84% probability of expiring worthless)
- Long wings at 10Δ (protection at approximately 1.28 standard deviations)
"""

from typing import Dict, Optional
from .base_strategy import AbstractBaseStrategy, StrategyError
from ..selectors.delta_strike_selector import DeltaStrikeSelector


class IronCondorStrategy(AbstractBaseStrategy):
    """
    Iron Condor strategy with delta-based wing selection.

    Structure:
    - Sell OTM call spread (short_call at 16Δ, long_call at 10Δ)
    - Sell OTM put spread (short_put at -16Δ, long_put at -10Δ)
    - Net credit received
    - Max profit = net credit received
    - Max loss = width of spreads - net credit

    Example:
        >>> strategy = IronCondorStrategy(
        ...     underlying='SPY',
        ...     market_context={'spot_price': 480, 'iv_rank': 45.2}
        ... )
        >>> strikes = strategy.select_strikes(option_chain, iv_rank=45.2)
        >>> risk_reward = strategy.calculate_risk_reward(strikes, option_chain)
    """

    # Delta targets for Iron Condor
    DELTA_TARGETS = {
        'short_call': 16.0,
        'long_call': 10.0,
        'short_put': -16.0,
        'long_put': -10.0
    }

    def __init__(
        self,
        underlying: str,
        market_context: Dict,
        delta_selector: Optional[DeltaStrikeSelector] = None
    ):
        """
        Initialize Iron Condor strategy.

        Args:
            underlying: Underlying symbol
            market_context: Market conditions at decision time
            delta_selector: DeltaStrikeSelector instance (optional, creates default if None)
        """
        super().__init__(
            underlying=underlying,
            strategy_type='iron_condor',
            market_context=market_context
        )
        self.delta_selector = delta_selector or DeltaStrikeSelector()

    def select_strikes(
        self,
        option_chain,
        iv_rank: float
    ) -> Dict:
        """
        Select all 4 strikes for Iron Condor using delta targets.

        Args:
            option_chain: DataFrame with option chain data
            iv_rank: Current IV rank (may adjust delta targets based on IV)

        Returns:
            Dict with keys:
                - short_call: Strike details for short call
                - long_call: Strike details for long call
                - short_put: Strike details for short put
                - long_put: Strike details for long put
        """
        # Use delta selector for each wing
        strikes = {}

        try:
            # Short call at 16Δ
            strikes['short_call'] = self.delta_selector.select_strike_by_delta(
                option_chain,
                target_delta=self.DELTA_TARGETS['short_call'],
                side='call'
            )
        except Exception as e:
            raise StrategyError(f"Failed to select short call: {e}")

        try:
            # Long call at 10Δ
            strikes['long_call'] = self.delta_selector.select_strike_by_delta(
                option_chain,
                target_delta=self.DELTA_TARGETS['long_call'],
                side='call'
            )
        except Exception as e:
            raise StrategyError(f"Failed to select long call: {e}")

        try:
            # Short put at -16Δ
            strikes['short_put'] = self.delta_selector.select_strike_by_delta(
                option_chain,
                target_delta=self.DELTA_TARGETS['short_put'],
                side='put'
            )
        except Exception as e:
            raise StrategyError(f"Failed to select short put: {e}")

        try:
            # Long put at -10Δ
            strikes['long_put'] = self.delta_selector.select_strike_by_delta(
                option_chain,
                target_delta=self.DELTA_TARGETS['long_put'],
                side='put'
            )
        except Exception as e:
            raise StrategyError(f"Failed to select long put: {e}")

        # Store for later use
        self.strikes_selected = strikes

        return strikes

    def calculate_risk_reward(
        self,
        strikes: Dict,
        option_chain
    ) -> Dict:
        """
        Calculate risk/reward metrics for Iron Condor.

        For Iron Condor:
        - Credit received from short call + short put
        - Debit paid for long call + long put
        - Net credit = (short_call.credit + short_put.credit) - (long_call.debit + long_put.debit)
        - Max profit = net credit
        - Max loss = (width_call_spread - net_credit) + (width_put_spread - net_credit)
           - Simplified: (call_spread_width + put_spread_width) / 2 - net_credit

        Args:
            strikes: Dict with selected strikes
            option_chain: Option chain (not used for IC, prices in strikes)

        Returns:
            Dict with max_profit, max_loss, risk_reward_ratio, break_evens
        """
        # Extract prices (mid_price used for estimation)
        # For IC, we SELL the short legs (receive credit), BUY the long legs (pay debit)
        short_call_credit = strikes['short_call']['mid_price']
        long_call_debit = strikes['long_call']['mid_price']
        short_put_credit = strikes['short_put']['mid_price']
        long_put_debit = strikes['long_put']['mid_price']

        # Calculate net credit
        total_credit = short_call_credit + short_put_credit
        total_debit = long_call_debit + long_put_debit
        net_credit = total_credit - total_debit

        # Calculate spread widths
        call_spread_width = abs(strikes['short_call']['strike'] - strikes['long_call']['strike'])
        put_spread_width = abs(strikes['long_put']['strike'] - strikes['short_put']['strike'])

        # Convert widths to dollars (assume 1x multiplier, 100 shares per contract)
        call_spread_width_dollars = call_spread_width * 100
        put_spread_width_dollars = put_spread_width * 100

        # Max profit = net credit received
        max_profit = net_credit * 100

        # Max loss = (width - net_credit) for each spread
        # Actually: max_loss = (call_spread_width + put_spread_width) * 100 - max_profit
        max_loss = (call_spread_width_dollars + put_spread_width_dollars) - max_profit

        # Risk/reward ratio
        if max_loss == 0:
            risk_reward_ratio = float('inf')
        else:
            risk_reward_ratio = max_profit / max_loss

        # Calculate break-evens
        # Upper BE = short_call_strike + net_credit
        # Lower BE = short_put_strike - net_credit
        net_credit_per_share = net_credit  # Already per-share
        upper_break_even = strikes['short_call']['strike'] + net_credit_per_share
        lower_break_even = strikes['short_put']['strike'] - net_credit_per_share

        result = {
            'max_profit': round(max_profit, 2),
            'max_loss': round(max_loss, 2),
            'risk_reward_ratio': round(risk_reward_ratio, 4),
            'net_credit': round(net_credit, 4),
            'call_spread_width': round(call_spread_width, 2),
            'put_spread_width': round(put_spread_width, 2),
            'break_evens': {
                'upper': round(upper_break_even, 2),
                'lower': round(lower_break_even, 2)
            },
            'widths': {
                'call_spread': round(call_spread_width_dollars, 2),
                'put_spread': round(put_spread_width_dollars, 2)
            }
        }

        # Store for later use
        self.risk_reward = result

        return result

    def validate_legs(self, strikes: Dict) -> bool:
        """
        Validate Iron Condor structure.

        Checks:
        1. All 4 strikes present
        2. short_call > long_call (correct structure for call spread)
        3. short_put < long_put (correct structure for put spread)
        4. All strikes have same expiration

        Args:
            strikes: Dict with selected strikes

        Returns:
            True if valid

        Raises:
            StrategyError: If structure is invalid
        """
        errors = []

        # Check all legs present
        required_legs = ['short_call', 'long_call', 'short_put', 'long_put']
        for leg in required_legs:
            if leg not in strikes or strikes[leg] is None:
                errors.append(f"Missing leg: {leg}")

        if errors:
            raise StrategyError(f"Invalid Iron Condor structure: {errors}")

        # Validate call spread structure (short_call > long_call)
        if strikes['short_call']['strike'] <= strikes['long_call']['strike']:
            errors.append(
                f"Call spread structure invalid: "
                f"short_call ({strikes['short_call']['strike']}) must be > "
                f"long_call ({strikes['long_call']['strike']})"
            )

        # Validate put spread structure (short_put < long_put)
        if strikes['short_put']['strike'] >= strikes['long_put']['strike']:
            errors.append(
                f"Put spread structure invalid: "
                f"short_put ({strikes['short_put']['strike']}) must be < "
                f"long_put ({strikes['long_put']['strike']})"
            )

        # Check same expiration
        expirations = [
            strikes['short_call']['expiration'],
            strikes['long_call']['expiration'],
            strikes['short_put']['expiration'],
            strikes['long_put']['expiration']
        ]

        if len(set(expirations)) > 1:
            errors.append(
                f"All legs must have same expiration, found: {set(expirations)}"
            )

        if errors:
            raise StrategyError(f"Invalid Iron Condor structure: {'; '.join(errors)}")

        return True

    def log_decision_context(
        self,
        decision_data: Dict,
        spark=None,
        data_path: str = '/data/lake/trading/decisions'
    ) -> None:
        """
        Log decision context with Iron Condor-specific data.

        Adds IC-specific fields:
        - wing_deltas: Delta targets for each wing
        - net_credit: Total credit received
        - width_call_spread: Width of call spread in dollars
        - width_put_spread: Width of put spread in dollars
        """
        # Add IC-specific data to decision_data
        if self.strikes_selected:
            decision_data['wing_deltas'] = self.DELTA_TARGETS
            decision_data['selected_strikes'] = {
                leg: {
                    'strike': detail['strike'],
                    'delta': detail['delta'],
                    'mid_price': detail['mid_price']
                }
                for leg, detail in self.strikes_selected.items()
            }

        if self.risk_reward:
            decision_data['net_credit'] = self.risk_reward.get('net_credit')
            decision_data['width_call_spread'] = self.risk_reward.get('call_spread_width')
            decision_data['width_put_spread'] = self.risk_reward.get('put_spread_width')

        # Call parent method to log to Delta Lake
        super().log_decision_context(decision_data, spark, data_path)
