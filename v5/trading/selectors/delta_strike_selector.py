"""Delta-based strike selector.

Selects option strikes by targeting specific delta values rather than
fixed dollar widths. Delta normalizes across underlying prices, IV levels,
and time to expiry.

Pattern reference: RESEARCH.md "Pattern 1: Delta-Based Strike Selection"
"""

from typing import Dict, List, Optional
import pandas as pd


class DeltaStrikeSelector:
    """
    Selects option strikes by delta target values.

    Replaces fixed-width strike selection (e.g., "$5 wide spreads") with
    delta-based selection (e.g., "16Δ short wings") for consistent risk
    profiles across different market conditions.

    Strategy-specific delta targets:
    - Iron Condor: short_call=16Δ, long_call=10Δ, short_put=-16Δ, long_put=-10Δ
    - Call Spread: long_call=50Δ, short_call=25Δ
    - Put Spread: long_put=-50Δ, short_put=-25Δ

    Example:
        >>> selector = DeltaStrikeSelector()
        >>> chain = pd.DataFrame({
        ...     'strike': [480, 485, 490, 495, 500],
        ...     'delta': [45, 35, 25, 15, 5],
        ...     'bid': [10.5, 6.2, 3.1, 1.2, 0.3],
        ...     'ask': [11.0, 6.5, 3.3, 1.3, 0.4],
        ...     'iv': [0.18, 0.19, 0.20, 0.21, 0.22],
        ...     'option_type': ['call'] * 5,
        ...     'expiration': ['2026-02-14'] * 5
        ... })
        >>> result = selector.select_strike_by_delta(chain, target_delta=25, side='call')
        >>> print(result['strike'], result['delta'])
        490 25.0
    """

    # Delta targets for each strategy
    DELTA_TARGETS = {
        'iron_condor': {
            'short_call': 16.0,
            'long_call': 10.0,
            'short_put': -16.0,
            'long_put': -10.0
        },
        'call_spread': {
            'long_call': 50.0,
            'short_call': 25.0
        },
        'put_spread': {
            'long_put': -50.0,
            'short_put': -25.0
        },
        'bull_call_spread': {
            'long_call': 50.0,
            'short_call': 25.0
        },
        'bear_put_spread': {
            'long_put': -50.0,
            'short_put': -25.0
        },
        'bull_put_spread': {
            'long_put': -50.0,
            'short_put': -25.0
        },
        'bear_call_spread': {
            'long_call': 50.0,
            'short_call': 25.0
        }
    }

    def __init__(self):
        """Initialize delta strike selector."""
        pass

    def select_strike_by_delta(
        self,
        option_chain: pd.DataFrame,
        target_delta: float,
        side: str,
        prefer_exact_match: bool = True
    ) -> Dict:
        """
        Select strike with delta closest to target.

        Algorithm:
        1. Filter chain by option_type (call/put)
        2. Filter by nearest expiration
        3. Calculate delta_distance = abs(delta - target_delta)
        4. Select row with minimum delta_distance
        5. Return dict with strike, delta, mid_price, iv

        Args:
            option_chain: DataFrame with columns:
                [strike, delta, bid, ask, iv, option_type, expiration, ...]
            target_delta: Desired delta value (e.g., 16.0 for short wings)
            side: 'call' or 'put'
            prefer_exact_match: If True, prioritize exact match over nearest

        Returns:
            Dict with keys:
                - strike (float): Selected strike price
                - delta (float): Actual delta at selected strike
                - mid_price (float): (bid + ask) / 2
                - bid (float): Bid price
                - ask (float): Ask price
                - iv (float): Implied volatility
                - delta_distance (float): Distance from target delta
                - expiration (str): Expiration date

        Raises:
            ValueError: If option_chain is empty or missing required columns
            ValueError: If no strikes found for given side
        """
        # Validate input
        if option_chain is None or len(option_chain) == 0:
            raise ValueError("Option chain is empty")

        required_cols = ['strike', 'delta', 'bid', 'ask', 'iv', 'option_type', 'expiration']
        missing_cols = [c for c in required_cols if c not in option_chain.columns]
        if missing_cols:
            raise ValueError(f"Missing required columns: {missing_cols}")

        # Normalize side
        side = side.lower()
        if side not in ['call', 'put']:
            raise ValueError(f"Invalid side: {side}. Must be 'call' or 'put'")

        # Filter by option type
        filtered = option_chain[option_chain['option_type'] == side].copy()

        if len(filtered) == 0:
            raise ValueError(f"No {side} options found in chain")

        # Filter by nearest expiration
        nearest_exp = filtered['expiration'].min()
        filtered = filtered[filtered['expiration'] == nearest_exp]

        if len(filtered) == 0:
            raise ValueError(f"No {side} options found for nearest expiration {nearest_exp}")

        # Calculate delta distance
        filtered['delta_distance'] = abs(filtered['delta'] - target_delta)

        # Select closest match
        if prefer_exact_match:
            # Try to find exact match first
            exact_match = filtered[filtered['delta'] == target_delta]
            if len(exact_match) > 0:
                selected = exact_match.iloc[0]
            else:
                selected = filtered.loc[filtered['delta_distance'].idxmin()]
        else:
            selected = filtered.loc[filtered['delta_distance'].idxmin()]

        # Build result dict
        result = {
            'strike': float(selected['strike']),
            'delta': float(selected['delta']),
            'mid_price': float((selected['bid'] + selected['ask']) / 2),
            'bid': float(selected['bid']),
            'ask': float(selected['ask']),
            'iv': float(selected['iv']),
            'delta_distance': float(selected['delta_distance']),
            'expiration': str(selected['expiration']),
            'option_type': side
        }

        return result

    def select_strategy_strikes(
        self,
        option_chain: pd.DataFrame,
        strategy_type: str
    ) -> Dict[str, Dict]:
        """
        Select all strikes for a strategy using delta targets.

        Args:
            option_chain: DataFrame with option chain data
            strategy_type: Strategy type (e.g., 'iron_condor', 'call_spread')

        Returns:
            Dict mapping leg names to strike details

        Example:
            >>> selector = DeltaStrikeSelector()
            >>> strikes = selector.select_strategy_strikes(chain, 'iron_condor')
            >>> print(strikes['short_call']['strike'])
            495.0
        """
        if strategy_type not in self.DELTA_TARGETS:
            raise ValueError(
                f"Unknown strategy type: {strategy_type}. "
                f"Valid types: {list(self.DELTA_TARGETS.keys())}"
            )

        targets = self.DELTA_TARGETS[strategy_type]
        strikes = {}

        for leg_name, target_delta in targets.items():
            # Determine side from leg name
            side = 'call' if 'call' in leg_name else 'put'

            try:
                strike_detail = self.select_strike_by_delta(
                    option_chain, target_delta, side
                )
                strikes[leg_name] = strike_detail
            except ValueError as e:
                # If we can't find a strike, log and continue
                print(f"Warning: Could not select strike for {leg_name}: {e}")
                strikes[leg_name] = None

        return strikes

    def validate_selected_strikes(
        self,
        strikes: Dict[str, Dict],
        strategy_type: str
    ) -> Dict:
        """
        Validate that selected strikes form a valid strategy structure.

        Args:
            strikes: Dict of selected strikes from select_strategy_strikes()
            strategy_type: Strategy type

        Returns:
            Dict with 'is_valid' (bool) and 'errors' (list of str)
        """
        errors = []

        # Check all strikes found
        missing = [name for name, detail in strikes.items() if detail is None]
        if missing:
            errors.append(f"Missing strikes: {missing}")

        if strategy_type == 'iron_condor':
            # Validate IC structure: short_call > long_call, short_put < long_put
            if strikes.get('short_call') and strikes.get('long_call'):
                if strikes['short_call']['strike'] <= strikes['long_call']['strike']:
                    errors.append("short_call strike must be > long_call strike")

            if strikes.get('short_put') and strikes.get('long_put'):
                if strikes['short_put']['strike'] >= strikes['long_put']['strike']:
                    errors.append("short_put strike must be < long_put strike")

            # Check same expiration
            exps = [
                strikes['short_call']['expiration'] if strikes.get('short_call') else None,
                strikes['long_call']['expiration'] if strikes.get('long_call') else None,
                strikes['short_put']['expiration'] if strikes.get('short_put') else None,
                strikes['long_put']['expiration'] if strikes.get('long_put') else None,
            ]
            exps = [e for e in exps if e is not None]
            if len(set(exps)) > 1:
                errors.append(f"All legs must have same expiration, found: {set(exps)}")

        elif strategy_type in ['call_spread', 'bull_call_spread', 'bear_call_spread']:
            # Validate call spread: short_call > long_call
            if strikes.get('short_call') and strikes.get('long_call'):
                if strikes['short_call']['strike'] <= strikes['long_call']['strike']:
                    errors.append("short_call strike must be > long_call strike")

        elif strategy_type in ['put_spread', 'bull_put_spread', 'bear_put_spread']:
            # Validate put spread: short_put < long_put
            if strikes.get('short_put') and strikes.get('long_put'):
                if strikes['short_put']['strike'] >= strikes['long_put']['strike']:
                    errors.append("short_put strike must be < long_put strike")

        return {
            'is_valid': len(errors) == 0,
            'errors': errors
        }
