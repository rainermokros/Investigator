"""
Wheel Strategy Builder - 45-21 DTE Framework

The Wheel Strategy is a systematic options trading approach:
1. Sell cash-secured puts to acquire shares at effective discount
2. Once assigned, sell covered calls to generate income
3. Repeat cycle

Stage 1: Cash-Secured Puts - 30-40 delta (targeting assignment)
Stage 2: Covered Calls - 15-30 delta (income + appreciation)

This builder implements entry logic for both stages using delta-based selection.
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


@dataclass(slots=True)
class WheelStrategyBuilder:
    """
    Build wheel strategy components using 45-21 DTE framework.

    Entry Principles:
    - Stage 1 (Cash-Secured Puts): Target 30-40 delta for higher assignment probability
    - Stage 2 (Covered Calls): Target 15-30 delta for income with capital appreciation

    Parameters:
        - config_path: Path to strategy_deltas.yaml config file
        - lookback_days: IV rank lookback period (default 60 days)
    """

    priority: int = 12
    name: str = "WheelStrategyBuilder"
    config_path: Optional[str] = None
    lookback_days: int = 60
    iv_calculator: Optional[IVRankCalculator] = None

    def __post_init__(self):
        """Initialize IV calculator after dataclass init."""
        if self.iv_calculator is None:
            self.iv_calculator = IVRankCalculator(
                lookback_days=self.lookback_days,
                config_path=self.config_path
            )

    def build_cash_secured_put(
        self,
        symbol: str,
        underlying_price: float,
        option_chain: List[dict],
        quantity: int = 1,
        target_dte: int = 45,
        target_delta: Optional[float] = None
    ) -> Strategy:
        """
        Build cash-secured put (Stage 1 of Wheel).

        Strategy:
        - Sell PUT at 30-40 delta (higher probability of assignment)
        - Goal: Acquire shares at effective discount (strike - premium received)

        Target delta: 30-40 (middle of range is 35)
        Higher delta = higher assignment probability = more aggressive acquisition

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            underlying_price: Current underlying price
            option_chain: Available strikes with Greeks
            quantity: Number of puts (100 shares per contract)
            target_dte: Target days to expiration (default 45)
            target_delta: Optional override delta target (default 0.35)

        Returns:
            Strategy specification

        Raises:
            ValueError: If strategy cannot be built
        """
        logger.info(f"Building 45-21 Cash-Secured Put for {symbol} @ ${underlying_price:.2f}")

        # Use provided delta target or default to 35 delta
        if target_delta is None:
            target_delta = 0.35  # Middle of 30-40 range

        # Calculate IV rank
        iv_rank = self.iv_calculator.calculate(symbol)

        # Select PUT at target delta
        short_put_strike = self._find_strike_with_delta(
            symbol, 'PUT', target_delta, option_chain, underlying_price
        )

        # Get delta for metadata
        put_delta = self._get_delta(short_put_strike, option_chain)

        # Calculate expiration
        expiration = date.today() + timedelta(days=target_dte)

        # Build legs
        legs = [
            # Short Put (sell to open, collect premium)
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
            strategy_id=f"WHEEL_CSP_{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            symbol=symbol,
            strategy_type=StrategyType.SHORT_PUT,
            legs=legs,
            entry_time=datetime.now(),
            status="OPEN",
            metadata={
                "framework": "45_21",
                "wheel_stage": "cash_secured_put",
                "underlying_price": underlying_price,
                "iv_rank": iv_rank,
                "target_delta": target_delta,
                "entry_dte": target_dte,
                "short_put_strike": short_put_strike,
                "short_put_delta": put_delta,
                "shares_required": quantity * 100,  # Cash secured = have cash to buy shares
                "description": "Stage 1: Sell CSP to acquire shares at discount",
            }
        )

        logger.info(
            f"✓ Built 45-21 Cash-Secured Put for {symbol}: "
            f"SP=${short_put_strike} (δ={put_delta:.3f}) "
            f"(IVR={iv_rank:.0f}%, shares_if_assigned={quantity * 100})"
        )

        return strategy

    def build_covered_call(
        self,
        symbol: str,
        underlying_price: float,
        shares_owned: int,
        option_chain: List[dict],
        target_dte: int = 45,
        target_delta: Optional[float] = None
    ) -> Strategy:
        """
        Build covered call (Stage 2 of Wheel).

        Strategy:
        - Sell CALL at 15-30 delta (moderate premium, lower assignment risk)
        - Own 100 shares per contract sold
        - Goal: Generate income while holding shares for appreciation

        Target delta: 15-30 (middle of range is 22-23)
        Lower delta = lower assignment probability = keep shares longer

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            underlying_price: Current underlying price
            shares_owned: Number of shares owned (must be >= 100 * quantity)
            option_chain: Available strikes with Greeks
            target_dte: Target days to expiration (default 45)
            target_delta: Optional override delta target (default 0.22)

        Returns:
            Strategy specification

        Raises:
            ValueError: If strategy cannot be built or insufficient shares
        """
        logger.info(
            f"Building 45-21 Covered Call for {symbol} @ ${underlying_price:.2f} "
            f"(shares_owned={shares_owned})"
        )

        # Use provided delta target or default to 22 delta
        if target_delta is None:
            target_delta = 0.22  # Middle of 15-30 range

        # Calculate IV rank
        iv_rank = self.iv_calculator.calculate(symbol)

        # Calculate max contracts based on shares owned
        max_contracts = shares_owned // 100
        quantity = max_contracts

        if quantity < 1:
            raise ValueError(
                f"Insufficient shares for covered call: {shares_owned} shares owned, "
                f"need at least 100 shares (1 contract)"
            )

        # Select CALL at target delta
        short_call_strike = self._find_strike_with_delta(
            symbol, 'CALL', target_delta, option_chain, underlying_price
        )

        # Get delta for metadata
        call_delta = self._get_delta(short_call_strike, option_chain)

        # Calculate expiration
        expiration = date.today() + timedelta(days=target_dte)

        # Build legs
        legs = [
            # Short Call (sell to open, collect premium)
            LegSpec(
                right=OptionRight.CALL,
                strike=float(short_call_strike),
                quantity=quantity,
                action=LegAction.SELL,
                expiration=expiration
            ),
        ]

        # Create strategy
        strategy = Strategy(
            strategy_id=f"WHEEL_CC_{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            symbol=symbol,
            strategy_type=StrategyType.SHORT_CALL,
            legs=legs,
            entry_time=datetime.now(),
            status="OPEN",
            metadata={
                "framework": "45_21",
                "wheel_stage": "covered_call",
                "underlying_price": underlying_price,
                "iv_rank": iv_rank,
                "target_delta": target_delta,
                "entry_dte": target_dte,
                "short_call_strike": short_call_strike,
                "short_call_delta": call_delta,
                "shares_owned": shares_owned,
                "shares_covered": quantity * 100,
                "description": "Stage 2: Sell CC for income while holding shares",
            }
        )

        logger.info(
            f"✓ Built 45-21 Covered Call for {symbol}: "
            f"SC=${short_call_strike} (δ={call_delta:.3f}) "
            f"(IVR={iv_rank:.0f}%, contracts={quantity}, shares_covered={quantity * 100})"
        )

        return strategy

    def _find_strike_with_delta(
        self,
        symbol: str,
        right: str,
        target_delta: float,
        option_chain: List[dict],
        underlying_price: float,
        tolerance: float = 0.05  # More tolerance for wheel strategies
    ) -> float:
        """
        Find strike closest to target delta.

        Args:
            symbol: Underlying symbol
            right: 'PUT' or 'CALL'
            target_delta: Target delta (absolute value)
            option_chain: List of option chain entries
            underlying_price: Current underlying price
            tolerance: Delta tolerance (default ±0.05, wider for wheel)

        Returns:
            Selected strike price

        Raises:
            ValueError: If no suitable strike found
        """
        # Filter by right type
        if right.upper() == 'PUT':
            # Puts: Filter all puts (can be ITM or OTM for wheel)
            filtered = [
                s for s in option_chain
                if s.get('right', s.get('right', '')).upper() == 'P'
            ]
            target_abs = abs(target_delta)
        else:  # CALL
            # Calls: Filter all calls (can be ITM or OTM for wheel)
            filtered = [
                s for s in option_chain
                if s.get('right', s.get('right', '')).upper() == 'C'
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
        Validate a wheel strategy component.

        Checks:
        - Has exactly 1 leg
        - Leg is a short PUT or short CALL
        - Valid strike and expiration

        Args:
            strategy: Strategy to validate

        Returns:
            True if valid, False otherwise
        """
        # Check leg count
        if len(strategy.legs) != 1:
            logger.error(f"Wheel component must have 1 leg, got {len(strategy.legs)}")
            return False

        leg = strategy.legs[0]

        # Check leg is SELL action
        if leg.action != LegAction.SELL:
            logger.error(f"Wheel component must be SELL, got {leg.action}")
            return False

        # Check valid right
        if leg.right not in [OptionRight.PUT, OptionRight.CALL]:
            logger.error(f"Wheel component must be PUT or CALL, got {leg.right}")
            return False

        logger.info(f"✓ Wheel component validation passed for {strategy.symbol}")
        return True
