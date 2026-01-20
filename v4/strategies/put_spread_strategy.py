"""
V4 Put Spread Strategy

Put Spread strategy (bullish) with ML-driven signals.

Entry Conditions:
    - ML probability ≤ 0.33 (bearish zone)
    - Sufficient DTE (30-45 days)
    - Adequate premium available ($0.50+)

Exit Conditions:
    - 80% profit target (premium down to $0.10-$0.20)
    - DTE ≤ 5 days
    - |delta| > 0.30 (assignment risk)

Structure:
    - Short PUT (OTM below current price, Δ = -0.20 to -0.30)
    - Long PUT (wing: short_strike - wing_width, defines max loss)

Usage:
    from v4.strategies.put_spread_strategy import PutSpreadStrategy
    from v4.config import Config

    config = Config()
    strategy = PutSpreadStrategy(config, target_dte=35, delta_short=0.25)
    signals = strategy.analyze(market_data)
"""

from v4.strategies.base_strategy import (
    AbstractStrategy,
    Signal,
    SignalType,
    TradeSignal,
    TradeAction
)
from typing import Dict, Any, List
from datetime import datetime, timedelta


class PutSpreadStrategy(AbstractStrategy):
    """
    Put Spread strategy (bullish) with ML-driven signals.

    Entry Conditions:
        - ML probability ≤ 0.33 (bearish zone - sells OTM puts expecting price to stay above)
        - Sufficient DTE (30-45 days)
        - Adequate premium available ($0.50+)

    Exit Conditions:
        - 80% profit target (premium down to $0.10-$0.20)
        - DTE ≤ 5 days
        - |delta| > 0.30 (assignment risk)

    Structure:
        - Short PUT (OTM below current price, Δ = -0.20 to -0.30)
        - Long PUT (wing: short_strike - wing_width, defines max loss)

    Attributes:
        target_dte: Target days to expiration (default: 35)
        min_premium: Minimum premium per leg (default: $0.50)
        delta_short: Target delta for short put (default: 0.25)
        wing_width: Width between strikes (default: $5.0)
        tp_percent: Take profit percentage (default: 0.80 = 80%)
        sl_multiplier: Stop loss multiplier (default: 2.0 = 2x premium)
    """

    def __init__(self, config, **kwargs):
        """
        Initialize Put Spread strategy.

        Args:
            config: V4 configuration object
            **kwargs: Strategy-specific parameters
                - target_dte: Target days to expiration (default: 45)
                - min_premium: Minimum premium (default: 0.50)
                - delta_short: Short put delta (default: 0.25)
                - wing_width: Wing width in dollars (default: 5.0)
                - tp_percent: Take profit % (default: 0.80)
                - sl_multiplier: Stop loss multiplier (default: 2.0)

        Example:
            >>> strategy = PutSpreadStrategy(
            ...     config,
            ...     target_dte=45,
            ...     delta_short=0.25,
            ...     wing_width=5.0
            ... )
        """
        super().__init__(config)
        self.target_dte = kwargs.get('target_dte', 45)
        self.min_premium = kwargs.get('min_premium', 0.50)
        self.delta_short = kwargs.get('delta_short', 0.25)  # Higher magnitude than IC (more OTM)
        self.wing_width = kwargs.get('wing_width', 5.0)
        self.tp_percent = kwargs.get('tp_percent', 0.80)  # 80% profit
        self.sl_multiplier = kwargs.get('sl_multiplier', 2.0)  # 2x premium

        # Strategy metadata
        self.name = 'PutSpreadStrategy'
        self.description = 'Bullish put spread for bearish ML predictions'
        self.parameters = {
            'target_dte': self.target_dte,
            'min_premium': self.min_premium,
            'delta_short': self.delta_short,
            'wing_width': self.wing_width,
            'tp_percent': self.tp_percent,
            'sl_multiplier': self.sl_multiplier
        }

    def analyze(
        self,
        market_data: Dict[str, Any],
        positions: List[Dict[str, Any]] = None
    ) -> List[Signal]:
        """
        Generate put spread signals based on ML probability.

        Args:
            market_data: Dictionary with market data including:
                - symbol: Underlying symbol (SPY, QQQ, IWM)
                - price: Current price
                - ml_probability: ML prediction probability (from Phase 5)
                - option_chain: Option chain data for strike selection
                - greeks: Option Greeks
            positions: Current open positions (ignored in Phase 6)

        Returns:
            List[Signal] with TradeSignal for put spread

        Example:
            >>> market_data = {
            ...     'symbol': 'SPY',
            ...     'price': 450.0,
            ...     'ml_probability': 0.25,
            ...     'option_chain': {...},
            ...     'greeks': {...}
            ... }
            >>> signals = strategy.analyze(market_data)
        """
        signals = []
        ml_prob = market_data.get('ml_probability', 0.5)

        # IV rank filter - skip if IV too low
        iv_rank = market_data.get('iv_rank', 50.0)
        iv_threshold = self.config.STRATEGY.IV_RANK_THRESHOLD

        if iv_rank < iv_threshold:
            self.logger.info(
                f"IV rank {iv_rank:.1f}% below {iv_threshold:.0f}% threshold - "
                f"skipping Put Spread for {market_data['symbol']}"
            )
            return []

        # Check if in bearish zone (≤ 0.33)
        if ml_prob <= 0.33:
            try:
                legs = self._build_put_spread(market_data)
            except ValueError as e:
                # NO IB DATA - fail loudly
                print(f"❌ CANNOT BUILD STRATEGY: {e}")
                print(f"   → NO SIGNAL GENERATED for {market_data['symbol']}")
                return []

            trade_signal = TradeSignal(
                symbol=market_data['symbol'],
                action=TradeAction.SELL_PUT,  # Short put spread
                strike=0.0,  # Not applicable for multi-leg
                expiration='',
                dte=0,
                premium=sum(leg.get('premium', 0) for leg in legs),
                quantity=1,
                probability=ml_prob,
                confidence=0.7,
                zone='BEARISH',
                reason=f"ML probability {ml_prob:.2f} in bearish zone (≤ 0.33)",
                metadata={
                    'strategy': 'put_spread',
                    'legs': legs,
                    'take_profit': self.tp_percent,
                    'stop_loss': self.sl_multiplier
                }
            )

            signal = Signal(
                signal_type=SignalType.ENTRY,
                symbol=market_data['symbol'],
                confidence=0.7,
                reason=f"Bearish zone: ML prob {ml_prob:.2f}",
                trade_signal=trade_signal
            )

            signals.append(signal)

        return signals

    def _build_put_spread(
        self,
        market_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Build put spread legs based on current market data.

        Args:
            market_data: Market data dictionary with option chain

        Returns:
            List of 2 legs in order: [short_put, long_put]
            Each leg: {
                leg_number, action, right, strike, quantity,
                dte, premium, delta, gamma, theta, vega
            }

        Example:
            >>> legs = strategy._build_put_spread(market_data)
            >>> print(f"Short put: {legs[0]['strike']}")
            >>> print(f"Long put: {legs[1]['strike']}")
        """
        symbol = market_data['symbol']

        # Check if ib_conn is available (direct IB connection - WORKING WAY)
        ib_conn = market_data.get('ib_conn')
        if ib_conn:
            self.logger.info(f"Using direct IB connection for {symbol}")
            try:
                from v4.strategies.strategy_builder import StrategyBuilder
                builder = StrategyBuilder(self.config)
                # Use asyncio to run the async method
                import asyncio
                legs = asyncio.run(builder.build_put_spread(
                    symbol,
                    ib_conn,
                    target_dte=self.target_dte,
                    width=self.wing_width
                ))
                return legs
            except Exception as e:
                self.logger.error(f"Error using StrategyBuilder: {e}")
                raise ValueError(f"Cannot build Put Spread: {e}")

        # FALLBACK: Use old option_chain method (NOT WORKING WELL)
        current_price = market_data['price']
        option_chain = market_data.get('option_chain', {})

        # MUST have real IB data - no fallbacks
        if not option_chain:
            raise ValueError(f"❌ NO IB DATA for {symbol} - option_chain is empty")

        if 'expiration_yyyymmdd' not in option_chain:
            raise ValueError(f"❌ NO IB EXPIRATION in option_chain for {symbol}")

        # Use REAL IB expiration from option chain
        exp_yyyymmdd = option_chain['expiration_yyyymmdd']
        expiration = f"{exp_yyyymmdd[:4]}-{exp_yyyymmdd[4:6]}-{exp_yyyymmdd[6:8]}"

        legs = []

        # 1. Short PUT (delta -0.25, more OTM than iron condor)
        short_put_strike = self._find_strike_by_delta(
            option_chain, 'PUT', -self.delta_short, current_price
        )
        legs.append({
            'leg_number': 1,
            'action': 'SELL',
            'right': 'PUT',
            'strike': short_put_strike,
            'quantity': 1,
            'expiration': expiration,
            'dte': self._get_dte(option_chain, short_put_strike, 'PUT'),
            'premium': self._get_premium(option_chain, short_put_strike, 'PUT', 'SELL'),
            'delta': self._get_greek(option_chain, short_put_strike, 'PUT', 'delta'),
            'gamma': self._get_greek(option_chain, short_put_strike, 'PUT', 'gamma'),
            'theta': self._get_greek(option_chain, short_put_strike, 'PUT', 'theta'),
            'vega': self._get_greek(option_chain, short_put_strike, 'PUT', 'vega')
        })

        # 2. Long PUT (wing: short_strike - wing_width)
        long_put_strike = short_put_strike - self.wing_width
        legs.append({
            'leg_number': 2,
            'action': 'BUY',
            'right': 'PUT',
            'strike': long_put_strike,
            'quantity': 1,
            'expiration': expiration,
            'dte': self._get_dte(option_chain, long_put_strike, 'PUT'),
            'premium': self._get_premium(option_chain, long_put_strike, 'PUT', 'BUY'),
            'delta': self._get_greek(option_chain, long_put_strike, 'PUT', 'delta'),
            'gamma': self._get_greek(option_chain, long_put_strike, 'PUT', 'gamma'),
            'theta': self._get_greek(option_chain, long_put_strike, 'PUT', 'theta'),
            'vega': self._get_greek(option_chain, long_put_strike, 'PUT', 'vega')
        })

        return legs

    def _find_strike_by_delta(
        self,
        option_chain: Dict[str, Any],
        right: str,
        target_delta: float,
        current_price: float
    ) -> float:
        """
        Find strike with closest delta to target from IB option chain data.

        Raises:
            ValueError: If no IB data available
        """
        # MUST have real IB data - no fallbacks
        if not option_chain or right not in option_chain or not option_chain[right]:
            raise ValueError(f"❌ NO IB DATA for {right} options - cannot find strike")

        options_by_right = option_chain[right]
        closest_strike = None
        min_delta_diff = float('inf')

        for strike, option_data in options_by_right.items():
            delta = option_data.get('delta')
            if delta is None:
                continue
            delta_diff = abs(delta - target_delta)
            if delta_diff < min_delta_diff:
                min_delta_diff = delta_diff
                closest_strike = strike

        if closest_strike is None:
            raise ValueError(f"❌ NO DELTA DATA in IB option chain for {right} - cannot find strike")

        return round(closest_strike / 5) * 5

    def _get_dte(self, option_chain: Dict[str, Any], strike: float, right: str) -> int:
        """
        Get days to expiration for option.

        Args:
            option_chain: Option chain data
            strike: Strike price
            right: PUT or CALL

        Returns:
            Days to expiration

        Note:
            Placeholder implementation - returns target_dte
        """
        return self.target_dte

    def _get_premium(self, option_chain: Dict[str, Any], strike: float, right: str, action: str) -> float:
        """
        Get premium for option from IB option chain data.

        Raises:
            ValueError: If no IB data available or strike not found
        """
        # MUST have real IB data - no fallbacks
        if not option_chain or right not in option_chain:
            raise ValueError(f"❌ NO IB DATA for {right} options - cannot get premium")

        options_by_right = option_chain[right]
        closest_strike = None
        min_diff = float('inf')

        for available_strike in options_by_right.keys():
            diff = abs(available_strike - strike)
            if diff < min_diff:
                min_diff = diff
                closest_strike = available_strike

        if closest_strike is None or min_diff > 1.0:
            raise ValueError(f"❌ NO STRIKE ${strike:.2f} in IB option chain for {right}")

        option_data = options_by_right[closest_strike]
        premium = option_data.get('premium')

        if premium is None:
            raise ValueError(f"❌ NO PREMIUM data for {right} ${closest_strike} in IB option chain")

        return premium

    def _get_greek(self, option_chain: Dict[str, Any], strike: float, right: str, greek: str) -> float:
        """
        Get Greek value from IB option chain data.

        Raises:
            ValueError: If no IB data available
        """
        # MUST have real IB data - no fallbacks
        if not option_chain or right not in option_chain:
            raise ValueError(f"❌ NO IB DATA for {right} options - cannot get {greek}")

        options_by_right = option_chain[right]
        closest_strike = None
        min_diff = float('inf')

        for available_strike in options_by_right.keys():
            diff = abs(available_strike - strike)
            if diff < min_diff:
                min_diff = diff
                closest_strike = available_strike

        if closest_strike is None or min_diff > 1.0:
            raise ValueError(f"❌ NO STRIKE ${strike:.2f} in IB option chain for {right} - cannot get {greek}")

        option_data = options_by_right[closest_strike]
        value = option_data.get(greek)

        if value is None:
            return 0.0  # Greeks might be None for illiquid options

        return value
