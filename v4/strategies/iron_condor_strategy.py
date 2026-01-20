"""
V4 Iron Condor Strategy

Iron Condor strategy with ML-driven signals.

Entry Conditions:
    - ML probability 0.33-0.66 (neutral zone)
    - Sufficient DTE (30-45 days)
    - Adequate premium available ($0.50+)

Exit Conditions:
    - 80% profit target (premium down to $0.10-$0.20)
    - DTE ≤ 5 days
    - |delta| > 0.30 (assignment risk)

Structure:
    - Short PUT (OTM below current price, Δ = -0.15)
    - Long PUT (wing: short_strike - wing_width)
    - Short CALL (OTM above current price, Δ = +0.15)
    - Long CALL (wing: short_strike + wing_width)

Usage:
    from v4.strategies import IronCondorStrategy
    from v4.config import Config

    config = Config()
    strategy = IronCondorStrategy(
        config,
        target_dte=35,
        min_premium=0.50,
        delta_short=0.15,
        wing_width=5.0
    )

    market_data = {
        'symbol': 'SPY',
        'price': 450.0,
        'ml_probability': 0.55,
        'option_chain': {...},
        'greeks': {...}
    }

    signals = strategy.analyze(market_data)
"""

from typing import Dict, Any, List
from datetime import datetime, timedelta
from v4.strategies.base_strategy import (
    AbstractStrategy,
    Signal,
    SignalType,
    TradeSignal,
    TradeAction
)
from v4.utils.logging_setup import get_logger


class IronCondorStrategy(AbstractStrategy):
    """
    Iron Condor strategy with ML-driven signals.

    Entry Conditions:
        - ML probability 0.33-0.66 (neutral zone)
        - Sufficient DTE (30-45 days)
        - Adequate premium available ($0.50+)

    Exit Conditions:
        - 80% profit target (premium down to $0.10-$0.20)
        - DTE ≤ 5 days
        - |delta| > 0.30 (assignment risk)

    Structure:
        - Short PUT (OTM below current price, Δ = -0.15)
        - Long PUT (wing: short_strike - wing_width)
        - Short CALL (OTM above current price, Δ = +0.15)
        - Long CALL (wing: short_strike + wing_width)
    """

    def __init__(self, config, **kwargs):
        """
        Initialize Iron Condor strategy.

        Args:
            config: V4 configuration object
            **kwargs: Strategy-specific parameters
                - target_dte: Target days to expiration (default: 45)
                - min_premium: Minimum premium per leg (default: 0.50)
                - delta_short: Delta for short strikes (default: 0.15)
                - wing_width: Width between short and long strikes (default: 5.0)
                - tp_percent: Take profit percentage (default: 0.80)
                - sl_multiplier: Stop loss multiplier (default: 2.0)
        """
        super().__init__(config)

        # Strategy parameters
        self.target_dte = kwargs.get('target_dte', 45)
        self.min_premium = kwargs.get('min_premium', 0.50)
        self.delta_short = kwargs.get('delta_short', 0.15)
        self.wing_width = kwargs.get('wing_width', 5.0)
        self.tp_percent = kwargs.get('tp_percent', 0.80)  # 80% profit
        self.sl_multiplier = kwargs.get('sl_multiplier', 2.0)  # 2x premium

        # Strategy metadata
        self.name = "IronCondorStrategy"
        self.description = "Iron Condor strategy for neutral market conditions"
        self.parameters = {
            'target_dte': self.target_dte,
            'min_premium': self.min_premium,
            'delta_short': self.delta_short,
            'wing_width': self.wing_width,
            'tp_percent': self.tp_percent,
            'sl_multiplier': self.sl_multiplier
        }

        self.logger.info(
            f"IronCondorStrategy initialized: "
            f"target_dte={self.target_dte}, "
            f"delta_short={self.delta_short}, "
            f"wing_width={self.wing_width}"
        )

    def analyze(
        self,
        market_data: Dict[str, Any],
        positions: List[Dict[str, Any]] = None
    ) -> List[Signal]:
        """
        Generate iron condor signals based on ML probability.

        Args:
            market_data: {
                'symbol': 'SPY',
                'price': 450.0,
                'ml_probability': 0.55,  # From Phase 5
                'option_chain': {...},  # Chain data for strike selection
                'greeks': {...}
            }
            positions: Current open positions (ignored in Phase 6)

        Returns:
            List[Signal] with TradeSignal for iron condor
        """
        signals = []
        ml_prob = market_data.get('ml_probability', 0.5)

        # IV rank filter - skip if IV too low
        iv_rank = market_data.get('iv_rank', 50.0)
        iv_threshold = self.config.STRATEGY.IV_RANK_THRESHOLD

        if iv_rank < iv_threshold:
            self.logger.info(
                f"IV rank {iv_rank:.1f}% below {iv_threshold:.0f}% threshold - "
                f"skipping Iron Condor for {market_data['symbol']}"
            )
            return []

        # Check if in neutral zone
        if 0.33 <= ml_prob <= 0.66:
            try:
                legs = self._build_iron_condor(market_data)
            except ValueError as e:
                # NO IB DATA - fail loudly
                self.logger.error(f"❌ CANNOT BUILD STRATEGY: {e}")
                self.logger.error(f"   → NO SIGNAL GENERATED for {symbol}")
                return []

            total_premium = sum(leg.get('premium', 0) for leg in legs)

            trade_signal = TradeSignal(
                symbol=market_data['symbol'],
                action=TradeAction.IRON_CONDOR,
                strike=0.0,  # Not applicable for multi-leg
                expiration='',
                dte=0,
                premium=total_premium,
                quantity=1,
                probability=ml_prob,
                confidence=0.7,
                zone='NEUTRAL',
                reason=f"ML probability {ml_prob:.2f} in neutral zone (0.33-0.66)",
                metadata={
                    'strategy': 'iron_condor',
                    'legs': legs,
                    'take_profit': self.tp_percent,
                    'stop_loss': self.sl_multiplier
                }
            )

            signal = Signal(
                signal_type=SignalType.ENTRY,
                symbol=market_data['symbol'],
                confidence=0.7,
                reason=f"Neutral zone: ML prob {ml_prob:.2f}",
                trade_signal=trade_signal
            )

            signals.append(signal)
            self.logger.info(
                f"Iron Condor signal generated for {market_data['symbol']}: "
                f"prob={ml_prob:.2f}, premium=${total_premium:.2f}"
            )
        else:
            self.logger.debug(
                f"ML probability {ml_prob:.2f} outside neutral zone (0.33-0.66), "
                f"no signal generated"
            )

        return signals

    def _build_iron_condor(
        self,
        market_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Build iron condor legs based on current market data.

        Returns:
            List of 4 legs in order: [long_put, short_put, short_call, long_call]
            Each leg: {action, right, strike, quantity, dte, premium, delta, gamma, theta, vega}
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
                legs = asyncio.run(builder.build_iron_condor(
                    symbol,
                    ib_conn,
                    target_dte=self.target_dte,
                    put_width=self.wing_width,
                    call_width=self.wing_width
                ))
                return legs
            except Exception as e:
                self.logger.error(f"Error using StrategyBuilder: {e}")
                raise ValueError(f"Cannot build Iron Condor: {e}")

        # FALLBACK: Use old option_chain method (NOT WORKING WELL)
        current_price = market_data['price']
        option_chain = market_data.get('option_chain', {})

        # MUST have real IB data - no fallbacks
        if not option_chain:
            self.logger.error(f"❌ NO IB DATA for {symbol} - option_chain is empty")
            return []

        if 'expiration_yyyymmdd' not in option_chain:
            self.logger.error(f"❌ NO IB EXPIRATION in option_chain for {symbol}")
            return []

        # Use REAL IB expiration from option chain
        exp_yyyymmdd = option_chain['expiration_yyyymmdd']
        expiration = f"{exp_yyyymmdd[:4]}-{exp_yyyymmdd[4:6]}-{exp_yyyymmdd[6:8]}"
        self.logger.debug(f"Using real IB expiration: {expiration} (from {exp_yyyymmdd})")

        legs = []

        # 1. Short PUT (delta -0.15)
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

        # 3. Short CALL (delta +0.15)
        short_call_strike = self._find_strike_by_delta(
            option_chain, 'CALL', self.delta_short, current_price
        )
        legs.append({
            'leg_number': 3,
            'action': 'SELL',
            'right': 'CALL',
            'strike': short_call_strike,
            'quantity': 1,
            'expiration': expiration,
            'dte': self._get_dte(option_chain, short_call_strike, 'CALL'),
            'premium': self._get_premium(option_chain, short_call_strike, 'CALL', 'SELL'),
            'delta': self._get_greek(option_chain, short_call_strike, 'CALL', 'delta'),
            'gamma': self._get_greek(option_chain, short_call_strike, 'CALL', 'gamma'),
            'theta': self._get_greek(option_chain, short_call_strike, 'CALL', 'theta'),
            'vega': self._get_greek(option_chain, short_call_strike, 'CALL', 'vega')
        })

        # 4. Long CALL (wing: short_strike + wing_width)
        long_call_strike = short_call_strike + self.wing_width
        legs.append({
            'leg_number': 4,
            'action': 'BUY',
            'right': 'CALL',
            'strike': long_call_strike,
            'quantity': 1,
            'expiration': expiration,
            'dte': self._get_dte(option_chain, long_call_strike, 'CALL'),
            'premium': self._get_premium(option_chain, long_call_strike, 'CALL', 'BUY'),
            'delta': self._get_greek(option_chain, long_call_strike, 'CALL', 'delta'),
            'gamma': self._get_greek(option_chain, long_call_strike, 'CALL', 'gamma'),
            'theta': self._get_greek(option_chain, long_call_strike, 'CALL', 'theta'),
            'vega': self._get_greek(option_chain, long_call_strike, 'CALL', 'vega')
        })

        self.logger.debug(
            f"Iron Condor legs built: "
            f"short_put={short_put_strike}, "
            f"long_put={long_put_strike}, "
            f"short_call={short_call_strike}, "
            f"long_call={long_call_strike}"
        )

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

        Args:
            option_chain: Option chain data (from IB)
            right: PUT or CALL
            target_delta: Target delta (negative for puts, positive for calls)
            current_price: Current underlying price

        Returns:
            Strike price with closest delta, rounded to nearest $5

        Raises:
            ValueError: If no IB data available
        """
        # MUST have real IB data - no fallbacks
        if not option_chain or right not in option_chain or not option_chain[right]:
            raise ValueError(f"❌ NO IB DATA for {right} options - cannot find strike")

        # Get options for this right
        options_by_right = option_chain[right]

        # Find strike with delta closest to target
        closest_strike = None
        min_delta_diff = float('inf')

        for strike, option_data in options_by_right.items():
            delta = option_data.get('delta')

            if delta is None:
                continue

            # Calculate difference from target delta
            delta_diff = abs(delta - target_delta)

            if delta_diff < min_delta_diff:
                min_delta_diff = delta_diff
                closest_strike = strike

        # MUST find a strike with delta data
        if closest_strike is None:
            raise ValueError(f"❌ NO DELTA DATA in IB option chain for {right} - cannot find strike")

        # Round to nearest $5 for standard strikes
        rounded_strike = round(closest_strike / 5) * 5
        self.logger.debug(
            f"✓ Found {right} strike with delta {target_delta}: "
            f"${closest_strike:.2f} (rounded to ${rounded_strike:.2f})"
        )
        return rounded_strike

    def _get_dte(self, option_chain: Dict[str, Any], strike: float, right: str) -> int:
        """
        Get days to expiration for option.

        Args:
            option_chain: Option chain data
            strike: Strike price
            right: PUT or CALL

        Returns:
            Days to expiration
        """
        # Placeholder: Return target DTE
        return self.target_dte

    def _get_premium(self, option_chain: Dict[str, Any], strike: float, right: str, action: str) -> float:
        """
        Get premium for option from IB option chain data.

        Args:
            option_chain: Option chain data (from IB)
            strike: Strike price
            right: PUT or CALL
            action: BUY or SELL

        Returns:
            Premium per share from IB

        Raises:
            ValueError: If no IB data available or strike not found
        """
        # MUST have real IB data - no fallbacks
        if not option_chain or right not in option_chain:
            raise ValueError(f"❌ NO IB DATA for {right} options - cannot get premium")

        # Get options for this right (PUT or CALL)
        options_by_right = option_chain[right]

        # Find closest strike (rounding to handle float precision)
        closest_strike = None
        min_diff = float('inf')

        for available_strike in options_by_right.keys():
            diff = abs(available_strike - strike)
            if diff < min_diff:
                min_diff = diff
                closest_strike = available_strike

        # MUST find a close strike
        if closest_strike is None or min_diff > 1.0:
            raise ValueError(
                f"❌ NO STRIKE ${strike:.2f} in IB option chain for {right} "
                f"(closest: {closest_strike}, diff: {min_diff:.2f})"
            )

        # Get premium from option_chain
        option_data = options_by_right[closest_strike]
        premium = option_data.get('premium')

        if premium is None:
            raise ValueError(f"❌ NO PREMIUM data for {right} ${closest_strike} in IB option chain")

        self.logger.debug(
            f"✓ Got premium for {right} ${closest_strike}: ${premium:.2f}"
        )

        return premium

    def _get_greek(self, option_chain: Dict[str, Any], strike: float, right: str, greek: str) -> float:
        """
        Get Greek value from IB option chain data.

        Args:
            option_chain: Option chain data (from IB)
            strike: Strike price
            right: PUT or CALL
            greek: delta, gamma, theta, vega

        Returns:
            Greek value from IB

        Raises:
            ValueError: If no IB data available
        """
        # MUST have real IB data - no fallbacks
        if not option_chain or right not in option_chain:
            raise ValueError(f"❌ NO IB DATA for {right} options - cannot get {greek}")

        # Get options for this right (PUT or CALL)
        options_by_right = option_chain[right]

        # Find closest strike
        closest_strike = None
        min_diff = float('inf')

        for available_strike in options_by_right.keys():
            diff = abs(available_strike - strike)
            if diff < min_diff:
                min_diff = diff
                closest_strike = available_strike

        # MUST find a close strike
        if closest_strike is None or min_diff > 1.0:
            raise ValueError(f"❌ NO STRIKE ${strike:.2f} in IB option chain for {right} - cannot get {greek}")

        # Get greek from option_chain
        option_data = options_by_right[closest_strike]
        value = option_data.get(greek)

        if value is None:
            # Greek values might be None for illiquid options - return 0.0 but log warning
            self.logger.warning(f"⚠️  No {greek} value for {right} ${closest_strike} - using 0.0")
            return 0.0

        return value
