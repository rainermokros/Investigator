"""
Credit Spread Builder - 45-21 DTE Framework

Builds vertical credit spreads at 45 DTE using:
- Delta-based strike selection (25-35 delta, IV-adjusted)
- Percentage-based spread width (1% of ATM price)
- 30-delta standard for directional premium selling

Supports:
- Bull Put Spread: Sell OTM put, buy further OTM put (bullish)
- Bear Call Spread: Sell OTM call, buy further OTM call (bearish)
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import List, Optional

from loguru import logger

from v6.indicators.iv_rank import IVRankCalculator
from v6.strategies.models import (
    LegSpec,
    Strategy,
    StrategyType,
    OptionRight,
    LegAction,
)
from v6.data.smart_strike_lookup import SmartStrikeLookup


@dataclass(slots=True)
class CreditSpreadBuilder45_21:
    """
    Build credit spreads using 45-21 DTE framework.

    Entry Principles:
    - Enter at 45 DTE to capture theta decay
    - Delta as probability proxy (25-35 delta = ~70% POT for credit spreads)
    - IV rank adjusts delta targets dynamically
    - Percentage-based spread width (1% of ATM price)

    Supports:
    - Bull Put Spreads (credit, bullish)
    - Bear Call Spreads (credit, bearish)

    Parameters:
        - config_path: Path to strategy_deltas.yaml config file
        - spread_width_pct: Spread width as percentage of ATM price (default 1%)
        - lookback_days: IV rank lookback period (default 60 days)
    """

    priority: int = 11
    name: str = "CreditSpreadBuilder45_21"
    config_path: Optional[str] = None
    spread_width_pct: float = 0.01  # 1% of ATM price
    lookback_days: int = 60
    iv_calculator: Optional[IVRankCalculator] = None

    def __post_init__(self):
        """Initialize IV calculator after dataclass init."""
        if self.iv_calculator is None:
            self.iv_calculator = IVRankCalculator(
                lookback_days=self.lookback_days,
                config_path=self.config_path
            )

    def build_bull_put_spread(
        self,
        symbol: str,
        underlying_price: float,
        option_chain: List[dict],
        quantity: int = 1,
        target_dte: int = 45
    ) -> Strategy:
        """
        Build bull put spread (credit spread).

        Strategy:
        - Sell OTM put at target delta (credit)
        - Buy further OTM put for protection (defines max risk)

        Target delta: 25-35 delta (IV-adjusted, 30 is standard)
        Spread width: 1% of ATM price

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            underlying_price: Current underlying price
            option_chain: Available strikes with Greeks
            quantity: Number of spreads
            target_dte: Target days to expiration (default 45)

        Returns:
            Strategy specification

        Raises:
            ValueError: If strategy cannot be built
        """
        logger.info(f"Building 45-21 Bull Put Spread for {symbol} @ ${underlying_price:.2f}")

        # Calculate IV rank
        iv_rank = self.iv_calculator.calculate(symbol)

        # Adjust delta for IV
        base_delta = 0.30  # 30 delta standard for credit spreads
        adjusted_delta = self.iv_calculator.adjust_delta(
            base_delta, iv_rank, 'credit_spread'
        )

        # Calculate spread width (1% of ATM)
        spread_width_points = underlying_price * self.spread_width_pct

        # Apply min/max limits
        min_width = underlying_price * 0.008  # 0.8% minimum
        max_width = underlying_price * 0.02  # 2% maximum
        spread_width_points = max(min_width, min(max_width, spread_width_points))

        # Select short PUT
        short_put_strike = self._find_strike_with_delta(
            symbol, 'PUT', adjusted_delta, option_chain, underlying_price
        )

        # Calculate long PUT (protection)
        long_put_strike = short_put_strike - spread_width_points

        # Round
        short_put_strike = round(short_put_strike)
        long_put_strike = round(long_put_strike)

        # Validate
        if long_put_strike >= short_put_strike:
            raise ValueError(
                f"Invalid spread: long ({long_put_strike}) >= short ({short_put_strike})"
            )

        # Get delta for metadata
        short_delta = self._get_delta(short_put_strike, option_chain)

        # Calculate expiration
        expiration = date.today() + timedelta(days=target_dte)

        # Build legs
        legs = [
            # Long Put (protection, further OTM)
            LegSpec(
                right=OptionRight.PUT,
                strike=float(long_put_strike),
                quantity=quantity,
                action=LegAction.BUY,
                expiration=expiration
            ),
            # Short Put (credit, closer to ATM)
            LegSpec(
                right=OptionRight.PUT,
                strike=float(short_put_strike),
                quantity=quantity,
                action=LegAction.SELL,
                expiration=expiration
            ),
        ]

        # Create strategy
        strategy = Strategy(
            strategy_id=f"BPS4521_{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            symbol=symbol,
            strategy_type=StrategyType.VERTICAL_SPREAD,
            legs=legs,
            entry_time=datetime.now(),
            status="OPEN",
            metadata={
                "framework": "45_21",
                "direction": "bullish",
                "spread_type": "bull_put_spread",
                "underlying_price": underlying_price,
                "iv_rank": iv_rank,
                "target_delta": adjusted_delta,
                "entry_dte": target_dte,
                "long_put_strike": long_put_strike,
                "short_put_strike": short_put_strike,
                "spread_width": short_put_strike - long_put_strike,
                "target_spread_width": spread_width_points,
                "short_put_delta": short_delta,
                "spread_width_pct": self.spread_width_pct,
            }
        )

        logger.info(
            f"✓ Built 45-21 Bull Put Spread for {symbol}: "
            f"LP=${long_put_strike}, SP=${short_put_strike} (δ={short_delta:.3f}) "
            f"(IVR={iv_rank:.0f}%, width=${short_put_strike - long_put_strike:.1f})"
        )

        return strategy

    def build_bear_call_spread(
        self,
        symbol: str,
        underlying_price: float,
        option_chain: List[dict],
        quantity: int = 1,
        target_dte: int = 45
    ) -> Strategy:
        """
        Build bear call spread (credit spread).

        Strategy:
        - Sell OTM call at target delta (credit)
        - Buy further OTM call for protection (defines max risk)

        Target delta: 25-35 delta (IV-adjusted, 30 is standard)
        Spread width: 1% of ATM price

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            underlying_price: Current underlying price
            option_chain: Available strikes with Greeks
            quantity: Number of spreads
            target_dte: Target days to expiration (default 45)

        Returns:
            Strategy specification

        Raises:
            ValueError: If strategy cannot be built
        """
        logger.info(f"Building 45-21 Bear Call Spread for {symbol} @ ${underlying_price:.2f}")

        # Calculate IV rank
        iv_rank = self.iv_calculator.calculate(symbol)

        # Adjust delta for IV
        base_delta = 0.30  # 30 delta standard for credit spreads
        adjusted_delta = self.iv_calculator.adjust_delta(
            base_delta, iv_rank, 'credit_spread'
        )

        # Calculate spread width (1% of ATM)
        spread_width_points = underlying_price * self.spread_width_pct

        # Apply min/max limits
        min_width = underlying_price * 0.008  # 0.8% minimum
        max_width = underlying_price * 0.02  # 2% maximum
        spread_width_points = max(min_width, min(max_width, spread_width_points))

        # Select short CALL
        short_call_strike = self._find_strike_with_delta(
            symbol, 'CALL', adjusted_delta, option_chain, underlying_price
        )

        # Calculate long CALL (protection)
        long_call_strike = short_call_strike + spread_width_points

        # Round
        short_call_strike = round(short_call_strike)
        long_call_strike = round(long_call_strike)

        # Validate
        if long_call_strike <= short_call_strike:
            raise ValueError(
                f"Invalid spread: long ({long_call_strike}) <= short ({short_call_strike})"
            )

        # Get delta for metadata
        short_delta = self._get_delta(short_call_strike, option_chain)

        # Calculate expiration
        expiration = date.today() + timedelta(days=target_dte)

        # Build legs
        legs = [
            # Short Call (credit, closer to ATM)
            LegSpec(
                right=OptionRight.CALL,
                strike=float(short_call_strike),
                quantity=quantity,
                action=LegAction.SELL,
                expiration=expiration
            ),
            # Long Call (protection, further OTM)
            LegSpec(
                right=OptionRight.CALL,
                strike=float(long_call_strike),
                quantity=quantity,
                action=LegAction.BUY,
                expiration=expiration
            ),
        ]

        # Create strategy
        strategy = Strategy(
            strategy_id=f"BCS4521_{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            symbol=symbol,
            strategy_type=StrategyType.VERTICAL_SPREAD,
            legs=legs,
            entry_time=datetime.now(),
            status="OPEN",
            metadata={
                "framework": "45_21",
                "direction": "bearish",
                "spread_type": "bear_call_spread",
                "underlying_price": underlying_price,
                "iv_rank": iv_rank,
                "target_delta": adjusted_delta,
                "entry_dte": target_dte,
                "short_call_strike": short_call_strike,
                "long_call_strike": long_call_strike,
                "spread_width": long_call_strike - short_call_strike,
                "target_spread_width": spread_width_points,
                "short_call_delta": short_delta,
                "spread_width_pct": self.spread_width_pct,
            }
        )

        logger.info(
            f"✓ Built 45-21 Bear Call Spread for {symbol}: "
            f"SC=${short_call_strike} (δ={short_delta:.3f}), LC=${long_call_strike} "
            f"(IVR={iv_rank:.0f}%, width=${long_call_strike - short_call_strike:.1f})"
        )

        return strategy

    def build_bull_put_spread_with_smart_lookup(
        self,
        symbol: str,
        quantity: int = 1,
        target_dte: int = 45,
        use_deltalake: bool = True
    ) -> Strategy:
        """
        Build Bull Put Spread using SMART strike lookup from Delta Lake.

        This method uses Quicksort-style binary search instead of brute force:
        - Makes 3-4 targeted queries instead of loading 7,000+ contracts
        - O(log n) efficiency instead of O(n)
        - ~99% reduction in data processing

        Target delta: 30 delta (25-35 IV-adjusted)
        Spread width: 1% of ATM price

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            quantity: Number of spreads
            target_dte: Target days to expiration (default 45)
            use_deltalake: If True, query Delta Lake; if False, use IB API (future)

        Returns:
            Strategy with leg specifications

        Raises:
            ValueError: If strategy cannot be built
        """
        logger.info(f"Building 45-21 Bull Put Spread with SMART lookup for {symbol}")

        # Step 1: Calculate IV rank
        iv_rank = self.iv_calculator.calculate(symbol)

        # Step 2: Adjust delta target based on IV rank
        base_delta = 0.30  # 30 delta standard for credit spreads
        adjusted_delta = self.iv_calculator.adjust_delta(
            base_delta, iv_rank, 'credit_spread'
        )

        logger.info(f"IV Rank: {iv_rank:.1f}%, Target delta: {adjusted_delta:.2f}")

        # Step 3: Smart strike lookup using Delta Lake
        lookup = SmartStrikeLookup()

        # Find short PUT (the credit we collect)
        logger.info("Looking for short PUT...")
        put_strike, put_delta, put_metadata = lookup.find_strike_from_deltalake(
            symbol=symbol,
            right='PUT',
            target_delta=adjusted_delta,
            dte=target_dte
        )

        logger.info(f"Smart lookup complete: PUT=${put_strike:.0f} (δ={abs(put_delta):.3f})")
        logger.info(f"Efficiency: {put_metadata.get('records_scanned', 'N/A')} contracts scanned, "
                   f"~{put_metadata.get('records_scanned', 1) // 4} API calls")

        # Get underlying price from metadata
        if 'underlying_price' in put_metadata:
            underlying_price = put_metadata['underlying_price']
        else:
            # Estimate from strike (for PUTs, underlying is higher)
            underlying_price = put_strike * 1.05  # Rough estimate
            logger.warning(f"Estimated underlying price: ${underlying_price:.2f}")

        # Step 4: Calculate spread width (1% of ATM)
        spread_width = underlying_price * self.spread_width_pct

        # Apply min/max limits
        min_width = underlying_price * 0.005  # 0.5% minimum
        max_width = underlying_price * 0.02  # 2% maximum
        spread_width = max(min_width, min(max_width, spread_width))

        # Step 5: Calculate long PUT (protection)
        long_put_strike = put_strike - spread_width

        # Round to valid strikes
        put_strike = round(put_strike)
        long_put_strike = round(long_put_strike)

        # Step 6: Validate structure
        if long_put_strike >= put_strike:
            raise ValueError(
                f"Invalid spread structure: long ({long_put_strike}) >= short ({put_strike})"
            )

        # Step 7: Calculate expiration date
        expiration = date.today() + timedelta(days=target_dte)

        # Step 8: Build legs
        legs = [
            # Long Put (protection, further OTM)
            LegSpec(
                right=OptionRight.PUT,
                strike=float(long_put_strike),
                quantity=quantity,
                action=LegAction.BUY,
                expiration=expiration
            ),
            # Short Put (credit, closer to ATM)
            LegSpec(
                right=OptionRight.PUT,
                strike=float(put_strike),
                quantity=quantity,
                action=LegAction.SELL,
                expiration=expiration
            ),
        ]

        # Step 9: Create strategy
        strategy = Strategy(
            strategy_id=f"BPS4521_SMART_{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            symbol=symbol,
            strategy_type=StrategyType.VERTICAL_SPREAD,
            legs=legs,
            entry_time=datetime.now(),
            status="OPEN",
            metadata={
                "framework": "45_21",
                "strike_lookup_method": "smart_binary_search",
                "underlying_price": underlying_price,
                "iv_rank": iv_rank,
                "target_delta": adjusted_delta,
                "quantity": quantity,
                "entry_dte": target_dte,
                "long_put_strike": long_put_strike,
                "short_put_strike": put_strike,
                "spread_width": put_strike - long_put_strike,
                "target_spread_width": spread_width,
                "short_put_delta": abs(put_delta),
                "spread_width_pct": self.spread_width_pct,
                "lookup_efficiency": {
                    "put_records_scanned": put_metadata.get('records_scanned', 'N/A'),
                    "estimated_api_calls": "~2-4 total (1 PUT binary search)",
                }
            }
        )

        logger.info(
            f"✓ Built 45-21 Bull Put Spread with SMART lookup: {symbol} "
            f"LP=${long_put_strike}, SP=${put_strike} (δ={abs(put_delta):.3f})"
        )

        return strategy

    def _find_strike_with_delta(
        self,
        symbol: str,
        right: str,
        target_delta: float,
        option_chain: List[dict],
        underlying_price: float,
        tolerance: float = 0.03
    ) -> float:
        """
        Find strike closest to target delta.

        Args:
            symbol: Underlying symbol
            right: 'PUT' or 'CALL'
            target_delta: Target delta (absolute value)
            option_chain: List of option chain entries
            underlying_price: Current underlying price
            tolerance: Delta tolerance (default ±0.03)

        Returns:
            Selected strike price

        Raises:
            ValueError: If no suitable strike found
        """
        # Filter by right type and OTM direction
        if right.upper() == 'PUT':
            # Puts: OTM means strike < underlying price
            filtered = [
                s for s in option_chain
                if s.get('right', s.get('right', '')).upper() == 'P'
                and s['strike'] < underlying_price
            ]
            target_abs = abs(target_delta)
        else:  # CALL
            # Calls: OTM means strike > underlying price
            filtered = [
                s for s in option_chain
                if s.get('right', s.get('right', '')).upper() == 'C'
                and s['strike'] > underlying_price
            ]
            target_abs = target_delta

        if not filtered:
            raise ValueError(
                f"No {right} strikes available for {symbol} "
                f"(underlying=${underlying_price:.2f}, target_delta={target_delta:.2f})"
            )

        # Find closest delta
        best = min(filtered, key=lambda s: abs(abs(s.get('delta', 0)) - target_abs))

        logger.debug(
            f"Selected {right} ${best['strike']:.0f} "
            f"(delta={best.get('delta', 0):.3f}, target={target_delta:.2f})"
        )

        return best['strike']

    def _get_delta(self, strike: float, option_chain: List[dict]) -> float:
        """
        Get current delta for strike.

        Args:
            strike: Strike price
            option_chain: List of option chain entries

        Returns:
            Delta value

        Raises:
            ValueError: If strike not found
        """
        for leg in option_chain:
            if leg['strike'] == strike:
                return leg.get('delta', 0.0)

        raise ValueError(f"Strike {strike} not found in option chain")

    def validate(self, strategy: Strategy) -> bool:
        """
        Validate a credit spread strategy.

        Checks:
        - Has exactly 2 legs
        - Both legs have same right (CALL or PUT)
        - Both legs have same expiration
        - One leg is BUY, one is SELL
        - Strikes are different and properly structured

        Args:
            strategy: Strategy to validate

        Returns:
            True if valid, False otherwise
        """
        # Check leg count
        if len(strategy.legs) != 2:
            logger.error(f"Credit Spread must have 2 legs, got {len(strategy.legs)}")
            return False

        leg1, leg2 = strategy.legs[0], strategy.legs[1]

        # Check same right
        if leg1.right != leg2.right:
            logger.error(
                f"Credit Spread legs must have same right, got {leg1.right} and {leg2.right}"
            )
            return False

        # Check same expiration
        if leg1.expiration != leg2.expiration:
            logger.error(f"Credit Spread legs must have same expiration")
            return False

        # Check one BUY, one SELL
        actions = {leg1.action, leg2.action}
        if actions != {LegAction.BUY, LegAction.SELL}:
            logger.error(f"Credit Spread must have one BUY and one SELL, got {actions}")
            return False

        # Check different strikes
        if leg1.strike == leg2.strike:
            logger.error(f"Credit Spread legs must have different strikes")
            return False

        logger.info(f"✓ Credit Spread validation passed for {strategy.symbol}")
        return True
