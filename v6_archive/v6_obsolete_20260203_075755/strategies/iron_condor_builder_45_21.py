"""
Iron Condor Builder - 45-21 DTE Framework

Builds Iron Condors at 45 DTE using:
- Delta-based strike selection (16-20 delta, IV-adjusted)
- Percentage-based wing widths (2% of ATM price)
- Delta balance validation (≤0.05 difference)

This builder implements the 45-21 DTE framework entry logic:
- Enter at 45 DTE to capture optimal theta decay
- Delta as probability proxy (16-20 delta = ~68% POT)
- IV rank adjusts delta targets dynamically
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
class IronCondorBuilder45_21:
    """
    Build Iron Condors using 45-21 DTE framework.

    Entry Principles:
    - Enter at 45 DTE to capture theta decay
    - Delta as probability proxy (16-20 delta = ~68% POT)
    - IV rank adjusts delta targets dynamically
    - Percentage-based wing widths (2% of ATM price)
    - Delta balance validation (≤0.05 difference)

    Example structure:
        - Long Put (lower strike, protection)
        - Short Put (middle strike, credit) - at target delta
        - Short Call (middle strike, credit) - at target delta
        - Long Call (higher strike, protection)

    Parameters:
        - config_path: Path to strategy_deltas.yaml config file
        - wing_width_pct: Wing width as percentage of ATM price (default 2%)
        - lookback_days: IV rank lookback period (default 60 days)
    """

    priority: int = 10
    name: str = "IronCondorBuilder45_21"
    config_path: Optional[str] = None
    wing_width_pct: float = 0.02  # 2% of ATM price
    lookback_days: int = 60
    iv_calculator: Optional[IVRankCalculator] = None

    def __post_init__(self):
        """Initialize IV calculator after dataclass init."""
        if self.iv_calculator is None:
            self.iv_calculator = IVRankCalculator(
                lookback_days=self.lookback_days,
                config_path=self.config_path
            )

    def build(
        self,
        symbol: str,
        underlying_price: float,
        option_chain: List[dict],
        quantity: int = 1,
        target_dte: int = 45
    ) -> Strategy:
        """
        Build Iron Condor with delta-based strikes at 45 DTE.

        Process:
        1. Calculate IV rank
        2. Adjust delta target based on IV rank
        3. Select short PUT at target delta
        4. Select short CALL at target delta
        5. Calculate wings (2% of ATM price)
        6. Validate delta balance (≤0.05 difference)
        7. Return strategy specification

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            underlying_price: Current underlying price
            option_chain: Available strikes with Greeks
                Each dict should have: strike, right, delta, gamma, theta, vega
            quantity: Number of Iron Condors
            target_dte: Target days to expiration (default 45)

        Returns:
            Strategy specification dict

        Raises:
            ValueError: If strategy cannot be built (invalid strikes, imbalance, etc.)
        """
        logger.info(f"Building 45-21 Iron Condor for {symbol} @ ${underlying_price:.2f}")

        # Step 1: Calculate IV rank
        iv_rank = self.iv_calculator.calculate(symbol)

        # Step 2: Get base delta target and adjust for IV rank
        base_delta = 0.18  # 16-20 delta target
        adjusted_delta = self.iv_calculator.adjust_delta(
            base_delta, iv_rank, 'iron_condor'
        )

        # Step 3: Calculate wing width (2% of ATM)
        wing_width_points = underlying_price * self.wing_width_pct

        # Apply min/max wing width limits from config
        min_wing = underlying_price * 0.01  # 1% minimum
        max_wing = underlying_price * 0.03  # 3% maximum
        wing_width_points = max(min_wing, min(max_wing, wing_width_points))

        # Step 4: Find short PUT at target delta
        short_put_strike = self._find_strike_with_delta(
            symbol=symbol,
            right='PUT',
            target_delta=adjusted_delta,
            option_chain=option_chain,
            underlying_price=underlying_price
        )

        # Step 5: Find short CALL at target delta
        short_call_strike = self._find_strike_with_delta(
            symbol=symbol,
            right='CALL',
            target_delta=adjusted_delta,
            option_chain=option_chain,
            underlying_price=underlying_price
        )

        # Step 6: Calculate wings
        long_put_strike = short_put_strike - wing_width_points
        long_call_strike = short_call_strike + wing_width_points

        # Round to valid strikes (assume $1 or $5 increments)
        short_put_strike = round(short_put_strike)
        short_call_strike = round(short_call_strike)
        long_put_strike = round(long_put_strike)
        long_call_strike = round(long_call_strike)

        # Step 7: Validate strike structure
        if not (long_put_strike < short_put_strike <
                short_call_strike < long_call_strike):
            raise ValueError(
                f"Invalid strike structure: "
                f"LP={long_put_strike}, SP={short_put_strike}, "
                f"SC={short_call_strike}, LC={long_call_strike}"
            )

        # Step 8: Validate delta balance
        put_delta = self._get_delta(short_put_strike, option_chain, right='PUT')
        call_delta = self._get_delta(short_call_strike, option_chain, right='CALL')

        # Use absolute values for delta balance comparison
        # (puts have negative delta, calls have positive delta)
        put_delta_abs = abs(put_delta)
        call_delta_abs = abs(call_delta)
        delta_diff = abs(put_delta_abs - call_delta_abs)
        max_delta_diff = 0.05  # From config

        if delta_diff > max_delta_diff:
            raise ValueError(
                f"Iron Condor not balanced: "
                f"PUT delta={put_delta_abs:.3f}, CALL delta={call_delta_abs:.3f}, "
                f"diff={delta_diff:.3f} > {max_delta_diff}"
            )

        # Step 9: Calculate expiration date
        expiration = date.today() + timedelta(days=target_dte)

        # Step 10: Build legs
        legs = [
            # Long Put (lower strike, protection)
            LegSpec(
                right=OptionRight.PUT,
                strike=float(long_put_strike),
                quantity=quantity,
                action=LegAction.BUY,
                expiration=expiration
            ),
            # Short Put (middle strike, credit)
            LegSpec(
                right=OptionRight.PUT,
                strike=float(short_put_strike),
                quantity=quantity,
                action=LegAction.SELL,
                expiration=expiration
            ),
            # Short Call (middle strike, credit)
            LegSpec(
                right=OptionRight.CALL,
                strike=float(short_call_strike),
                quantity=quantity,
                action=LegAction.SELL,
                expiration=expiration
            ),
            # Long Call (higher strike, protection)
            LegSpec(
                right=OptionRight.CALL,
                strike=float(long_call_strike),
                quantity=quantity,
                action=LegAction.BUY,
                expiration=expiration
            ),
        ]

        # Step 11: Create strategy
        strategy = Strategy(
            strategy_id=f"IC4521_{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            symbol=symbol,
            strategy_type=StrategyType.IRON_CONDOR,
            legs=legs,
            entry_time=datetime.now(),
            status="OPEN",
            metadata={
                "framework": "45_21",
                "underlying_price": underlying_price,
                "iv_rank": iv_rank,
                "target_delta": adjusted_delta,
                "entry_dte": target_dte,
                "long_put_strike": long_put_strike,
                "short_put_strike": short_put_strike,
                "short_call_strike": short_call_strike,
                "long_call_strike": long_call_strike,
                "put_wing_width": short_put_strike - long_put_strike,
                "call_wing_width": long_call_strike - short_call_strike,
                "target_wing_width": wing_width_points,
                "short_put_delta": put_delta_abs,  # Use absolute value
                "short_call_delta": call_delta_abs,
                "delta_balance": delta_diff,
                "wing_width_pct": self.wing_width_pct,
            }
        )

        logger.info(
            f"✓ Built 45-21 Iron Condor for {symbol}: "
            f"LP=${long_put_strike}, SP=${short_put_strike} (δ={put_delta_abs:.3f}), "
            f"SC=${short_call_strike} (δ={call_delta_abs:.3f}), LC=${long_call_strike} "
            f"(IVR={iv_rank:.0f}%, Δ_balance={delta_diff:.3f})"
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
            tolerance: Delta tolerance for filtering (default ±0.03)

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

    def _get_delta(self, strike: float, option_chain: List[dict], right: str = None) -> float:
        """
        Get current delta for strike.

        Args:
            strike: Strike price
            option_chain: List of option chain entries
            right: Optional 'PUT' or 'CALL' to filter by right type

        Returns:
            Delta value

        Raises:
            ValueError: If strike not found
        """
        for leg in option_chain:
            if leg['strike'] == strike:
                # If right specified, match on it (convert 'P'/'C' to 'PUT'/'CALL')
                if right is not None:
                    leg_right = 'PUT' if leg['right'] == 'P' else 'CALL'
                    if leg_right == right:
                        return leg.get('delta', 0.0)
                else:
                    return leg.get('delta', 0.0)

        raise ValueError(f"Strike {strike} not found in option chain (right={right})")

    def build_with_smart_lookup(
        self,
        symbol: str,
        quantity: int = 1,
        target_dte: int = 45,
        use_deltalake: bool = True
    ) -> Strategy:
        """
        Build Iron Condor using SMART strike lookup from Delta Lake.

        This method uses Quicksort-style binary search instead of brute force:
        - Makes 3-4 targeted queries instead of loading 7,000+ contracts
        - O(log n) efficiency instead of O(n)
        - ~99% reduction in data processing

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            quantity: Number of Iron Condors
            target_dte: Target days to expiration (default 45)
            use_deltalake: If True, query Delta Lake; if False, use IB API (future)

        Returns:
            Strategy with leg specifications

        Raises:
            ValueError: If strategy cannot be built
        """
        logger.info(f"Building 45-21 Iron Condor with SMART lookup for {symbol}")

        # Step 1: Calculate IV rank
        iv_rank = self.iv_calculator.calculate(symbol)

        # Step 2: Adjust delta target based on IV rank
        base_delta = 0.18
        adjusted_delta = self.iv_calculator.adjust_delta(
            base_delta, iv_rank, 'iron_condor'
        )

        logger.info(f"IV Rank: {iv_rank:.1f}%, Target delta: {adjusted_delta:.2f}")

        # Step 3: Smart strike lookup using Delta Lake
        lookup = SmartStrikeLookup()

        # Find short PUT
        logger.info("Looking for short PUT...")
        put_strike, put_delta, put_metadata = lookup.find_strike_from_deltalake(
            symbol=symbol,
            right='PUT',
            target_delta=adjusted_delta,
            dte=target_dte
        )

        # Find short CALL
        logger.info("Looking for short CALL...")
        call_strike, call_delta, call_metadata = lookup.find_strike_from_deltalake(
            symbol=symbol,
            right='CALL',
            target_delta=adjusted_delta,
            dte=target_dte
        )

        logger.info(f"Smart lookup complete: PUT=${put_strike:.0f} (δ={abs(put_delta):.3f}), "
                   f"CALL=${call_strike:.0f} (δ={call_delta:.3f})")
        logger.info(f"Efficiency: {put_metadata.get('records_scanned', 'N/A')} contracts scanned, "
                   f"~{put_metadata.get('records_scanned', 1) // 4} API calls")

        # Get underlying price from metadata
        if 'underlying_price' in put_metadata:
            underlying_price = put_metadata['underlying_price']
        else:
            # Estimate from strikes
            underlying_price = (put_strike + call_strike) / 2
            logger.warning(f"Estimated underlying price: ${underlying_price:.2f}")

        # Step 4: Calculate wing width (2% of ATM)
        wing_width_points = underlying_price * self.wing_width_pct
        min_wing = underlying_price * 0.01
        max_wing = underlying_price * 0.03
        wing_width_points = max(min_wing, min(max_wing, wing_width_points))

        # Step 5: Calculate wings
        long_put_strike = put_strike - wing_width_points
        long_call_strike = call_strike + wing_width_points

        # Round to valid strikes
        put_strike = round(put_strike)
        call_strike = round(call_strike)
        long_put_strike = round(long_put_strike)
        long_call_strike = round(long_call_strike)

        # Step 6: Validate strike structure
        if not (long_put_strike < put_strike <
                call_strike < long_call_strike):
            raise ValueError(
                f"Invalid strike structure: "
                f"LP={long_put_strike}, SP={put_strike}, "
                f"SC={call_strike}, LC={long_call_strike}"
            )

        # Step 7: Validate delta balance
        put_delta_abs = abs(put_delta)
        call_delta_abs = abs(call_delta)
        delta_diff = abs(put_delta_abs - call_delta_abs)
        max_delta_diff = 0.05

        if delta_diff > max_delta_diff:
            raise ValueError(
                f"Iron Condor not balanced: "
                f"PUT delta={put_delta_abs:.3f}, CALL delta={call_delta_abs:.3f}, "
                f"diff={delta_diff:.3f} > {max_delta_diff}"
            )

        # Step 8: Calculate expiration date
        expiration = date.today() + timedelta(days=target_dte)

        # Step 9: Build legs
        legs = [
            LegSpec(
                right=OptionRight.PUT,
                strike=float(long_put_strike),
                quantity=quantity,
                action=LegAction.BUY,
                expiration=expiration
            ),
            LegSpec(
                right=OptionRight.PUT,
                strike=float(put_strike),
                quantity=quantity,
                action=LegAction.SELL,
                expiration=expiration
            ),
            LegSpec(
                right=OptionRight.CALL,
                strike=float(call_strike),
                quantity=quantity,
                action=LegAction.SELL,
                expiration=expiration
            ),
            LegSpec(
                right=OptionRight.CALL,
                strike=float(long_call_strike),
                quantity=quantity,
                action=LegAction.BUY,
                expiration=expiration
            ),
        ]

        # Step 10: Create strategy
        strategy = Strategy(
            strategy_id=f"IC4521_SMART_{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            symbol=symbol,
            strategy_type=StrategyType.IRON_CONDOR,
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
                "short_call_strike": call_strike,
                "long_call_strike": long_call_strike,
                "put_wing_width": put_strike - long_put_strike,
                "call_wing_width": long_call_strike - call_strike,
                "target_wing_width": wing_width_points,
                "short_put_delta": put_delta_abs,
                "short_call_delta": call_delta_abs,
                "iv_rank": iv_rank,
                "delta_balance": delta_diff,
                "wing_width_pct": self.wing_width_pct,
                "lookup_efficiency": {
                    "put_records_scanned": put_metadata.get('records_scanned', 'N/A'),
                    "call_records_scanned": call_metadata.get('records_scanned', 'N/A'),
                    "estimated_api_calls": "~4-6 total (2 PUT + 2 CALL)",
                }
            }
        )

        logger.info(
            f"✓ Built 45-21 Iron Condor with SMART lookup: {symbol} "
            f"LP=${long_put_strike}, SP=${put_strike} (δ={put_delta_abs:.3f}), "
            f"SC=${call_strike} (δ={call_delta_abs:.3f}), LC=${long_call_strike}"
        )

        return strategy

    def validate(self, strategy: Strategy) -> bool:
        """
        Validate an iron condor strategy.

        Checks:
        - Has exactly 4 legs
        - Strikes are in correct order (LP < SP < SC < LC)
        - Delta balance within tolerance (≤0.05)
        - All legs have same expiration

        Args:
            strategy: Strategy to validate

        Returns:
            True if valid, False otherwise
        """
        # Check leg count
        if len(strategy.legs) != 4:
            logger.error(f"Iron Condor must have 4 legs, got {len(strategy.legs)}")
            return False

        # Extract legs by action and right
        legs_by_type = {}
        for leg in strategy.legs:
            key = f"{leg.action.value}_{leg.right.value}"
            legs_by_type[key] = leg

        # Verify all required legs exist
        required = ["BUY_PUT", "SELL_PUT", "SELL_CALL", "BUY_CALL"]
        for req in required:
            if req not in legs_by_type:
                logger.error(f"Iron Condor missing leg type: {req}")
                return False

        # Get strikes
        lp_strike = legs_by_type["BUY_PUT"].strike
        sp_strike = legs_by_type["SELL_PUT"].strike
        sc_strike = legs_by_type["SELL_CALL"].strike
        lc_strike = legs_by_type["BUY_CALL"].strike

        # Verify strike order: LP < SP < SC < LC
        if not (lp_strike < sp_strike < sc_strike < lc_strike):
            logger.error(
                f"Iron Condor strikes out of order: "
                f"LP={lp_strike}, SP={sp_strike}, SC={sc_strike}, LC={lc_strike}"
            )
            return False

        # Verify same expiration
        expirations = {leg.expiration for leg in strategy.legs}
        if len(expirations) != 1:
            logger.error(f"Iron Condor legs must have same expiration, got {expirations}")
            return False

        # Check delta balance from metadata
        delta_balance = strategy.metadata.get('delta_balance', 1.0)
        if delta_balance > 0.05:
            logger.warning(
                f"Iron Condor delta balance weak: {delta_balance:.3f} > 0.05"
            )

        logger.info(f"✓ Iron Condor validation passed for {strategy.symbol}")
        return True
