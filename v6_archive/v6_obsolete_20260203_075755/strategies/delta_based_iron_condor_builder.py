#!/usr/bin/env python3
"""
Delta-Based Iron Condor Builder

Builds Iron Condors using:
1. Delta-based strike selection (16-20 delta for short strikes)
2. Percentage-based wing widths (2% of ATM price)
3. Configuration from config/strategy_deltas.yaml
4. Validation for delta balance and wing widths

This replaces the fixed-percentage approach with proper delta-based selection.
"""

import sys
from pathlib import Path
from datetime import date, datetime

import yaml
import polars as pl
from deltalake import DeltaTable
from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from v6.strategies.models import (
    Strategy,
    StrategyType,
    LegSpec,
    LegAction,
    OptionRight
)


class DeltaBasedIronCondorBuilder:
    """
    Delta-based Iron Condor builder following Tastytrade guidelines.

    Uses:
    - Delta 16-20 for short strikes (68% probability of OTM)
    - Percentage-based wing widths (2% of ATM price)
    - Delta balance validation (≤5 delta difference between PUT/CALL shorts)

    Configuration loaded from: config/strategy_deltas.yaml
    """

    def __init__(self, config_path: str = "config/strategy_deltas.yaml"):
        """Initialize builder with configuration."""
        self.config = self._load_config(config_path)
        self.iron_condor_config = self.config['iron_condor']

    def _load_config(self, config_path: str) -> dict:
        """Load strategy configuration from YAML."""
        try:
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            logger.info(f"✓ Loaded configuration from {config_path}")
            return config
        except Exception as e:
            logger.error(f"Failed to load config from {config_path}: {e}")
            raise

    def calculate_wing_width(self, atm_price: float) -> float:
        """
        Calculate wing width as percentage of ATM price.

        Args:
            atm_price: Current underlying price

        Returns:
            Wing width in points
        """
        wing_config = self.iron_condor_config['wing_width']

        target_pct = wing_config['target_width_pct']  # 2.0
        min_pct = wing_config['min_width_pct']  # 1.0
        max_pct = wing_config['max_width_pct']  # 3.0
        min_points = wing_config['min_width_points']  # 3.0
        max_points = wing_config['max_width_points']  # 25.0

        # Calculate target width
        wing_width = atm_price * (target_pct / 100)

        # Apply percentage limits
        wing_width = max(
            atm_price * (min_pct / 100),
            min(wing_width, atm_price * (max_pct / 100))
        )

        # Apply point limits (safety)
        wing_width = max(min_points, min(wing_width, max_points))

        return round(wing_width, 1)

    def find_strike_with_delta(
        self,
        symbol: str,
        right: str,
        target_delta: float,
        atm_price: float,
        expiration: str,
        tolerance: float = 0.02
    ) -> float:
        """
        Find strike with target delta from option snapshots.

        Args:
            symbol: Underlying symbol
            right: 'PUT' or 'CALL'
            target_delta: Target delta (e.g., 0.18 for 18 delta)
            atm_price: Current underlying price
            expiration: Expiration date string (YYYYMMDD)
            tolerance: Delta tolerance (default 0.02 = 2 delta)

        Returns:
            Selected strike price
        """
        try:
            # Load option snapshots
            dt = DeltaTable('data/lake/option_snapshots')
            df = pl.from_pandas(dt.to_pandas())

            # Map right to snapshot format
            right_map = {'PUT': 'P', 'CALL': 'C'}
            right_mapped = right_map.get(right.upper(), right)

            # Filter for symbol, right, expiration
            df_filtered = df.filter(
                (pl.col('symbol') == symbol) &
                (pl.col('right') == right_mapped) &
                (pl.col('expiry') == expiration)
            )

            if df_filtered.is_empty():
                logger.warning(
                    f"No data found for {symbol} {right} {expiration}, "
                    f"using fallback calculation"
                )
                return self._fallback_strike_selection(
                    right, target_delta, atm_price
                )

            # Get latest delta for each strike
            latest = df_filtered.sort('timestamp', descending=True).group_by(
                'strike'
            ).first()

            # Filter for PUT or CALL deltas
            if right.upper() == 'PUT':
                # PUT deltas are negative, target should be negative
                df_target = latest.filter(
                    (pl.col('delta') <= -target_delta + tolerance) &
                    (pl.col('delta') >= -target_delta - tolerance)
                )
                # Sort by closest to target delta
                df_target = df_target.sort(
                    pl.col('delta').abs().diff(-target_delta)
                )
            else:
                # CALL deltas are positive
                df_target = latest.filter(
                    (pl.col('delta') >= target_delta - tolerance) &
                    (pl.col('delta') <= target_delta + tolerance)
                )
                # Sort by closest to target delta
                df_target = df_target.sort(
                    pl.col('delta').diff(target_delta).abs()
                )

            if df_target.is_empty():
                logger.warning(
                    f"No strikes found within delta tolerance for {symbol} {right}, "
                    f"expanding search range"
                )
                # Expand tolerance and try again
                if right.upper() == 'PUT':
                    df_target = latest.filter(
                        pl.col('delta') < 0
                    ).sort(
                        pl.col('delta').abs().diff(-target_delta)
                    )
                else:
                    df_target = latest.filter(
                        pl.col('delta') > 0
                    ).sort(
                        pl.col('delta').diff(target_delta).abs()
                    )

            if df_target.is_empty():
                logger.warning(
                    f"No suitable strikes found for {symbol} {right}, "
                    f"using fallback calculation"
                )
                return self._fallback_strike_selection(
                    right, target_delta, atm_price
                )

            # Get closest strike
            strike = df_target.row(0, named=True)['strike']
            actual_delta = df_target.row(0, named=True)['delta']

            logger.info(
                f"✓ Found {right} strike: {strike} (delta={actual_delta:.3f}, "
                f"target={target_delta:.3f})"
            )

            return float(strike)

        except Exception as e:
            logger.error(f"Error finding strike with delta: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return self._fallback_strike_selection(
                right, target_delta, atm_price
            )

    def _fallback_strike_selection(
        self,
        right: str,
        target_delta: float,
        atm_price: float
    ) -> float:
        """
        Fallback strike selection using percentage approximation.

        This is used when option snapshot data is not available.
        Note: This is NOT accurate and should only be used for testing!

        Args:
            right: 'PUT' or 'CALL'
            target_delta: Target delta (e.g., 0.18)
            atm_price: Current underlying price

        Returns:
            Approximate strike price
        """
        logger.warning(
            f"Using FALLBACK strike selection for {right} "
            f"(delta={target_delta:.2f}, atm=${atm_price:.0f})"
        )

        # Rough approximations (NOT accurate!)
        if right.upper() == 'PUT':
            # PUT: 18 delta ≈ 5% below ATM (very rough!)
            offset_pct = 0.05 + (target_delta - 0.18) * 0.2
            strike = atm_price * (1 - offset_pct)
        else:
            # CALL: 18 delta ≈ 5% above ATM (very rough!)
            offset_pct = 0.05 + (target_delta - 0.18) * 0.2
            strike = atm_price * (1 + offset_pct)

        # Round to nearest strike increment (usually 5 or 1)
        if atm_price > 100:
            strike = round(strike / 5) * 5
        else:
            strike = round(strike)

        logger.warning(
            f"Fallback {right} strike: {strike:.0f} "
            f"({offset_pct*100:.1f}% from ATM=${atm_price:.0f})"
        )

        return strike

    def validate_delta_balance(
        self,
        short_put_delta: float,
        short_call_delta: float
    ) -> tuple[bool, str]:
        """
        Validate that short PUT and CALL deltas are balanced.

        Args:
            short_put_delta: Delta of short PUT
            short_call_delta: Delta of short CALL (absolute value)

        Returns:
            Tuple of (is_valid, message)
        """
        balance_config = self.iron_condor_config['balance_tolerance']
        max_diff = balance_config['max_delta_diff']  # 0.05

        delta_diff = abs(short_put_delta - short_call_delta)

        if delta_diff > max_diff:
            return False, (
                f"Iron Condor not balanced: Δ difference = {delta_diff:.3f} "
                f"(target ≤ {max_diff:.2f})\n"
                f"  PUT delta: {short_put_delta:.3f}\n"
                f"  CALL delta: {short_call_delta:.3f}"
            )

        return True, "Iron Condor delta balance validated"

    def validate_wing_widths(
        self,
        put_wing: float,
        call_wing: float,
        target_wing: float
    ) -> tuple[bool, str]:
        """
        Validate that wing widths are within target range.

        Args:
            put_wing: PUT wing width (points)
            call_wing: CALL wing width (points)
            target_wing: Target wing width (points)

        Returns:
            Tuple of (is_valid, message)
        """
        tolerance = 2.0  # Allow 2-point tolerance

        put_diff = abs(put_wing - target_wing)
        call_diff = abs(call_wing - target_wing)

        if put_diff > tolerance or call_diff > tolerance:
            return False, (
                f"Wing widths not within target range:\n"
                f"  Target: {target_wing:.1f} points\n"
                f"  PUT wing: {put_wing:.1f} points (diff: {put_diff:.1f})\n"
                f"  CALL wing: {call_wing:.1f} points (diff: {call_diff:.1f})\n"
                f"  Tolerance: ±{tolerance:.1f} points"
            )

        return True, "Wing widths validated"

    def build_iron_condor(
        self,
        symbol: str,
        atm_price: float,
        expiration: str,
        quantity: int = 1
    ) -> dict:
        """
        Build an Iron Condor using delta-based strike selection.

        Args:
            symbol: Underlying symbol
            atm_price: Current underlying price
            expiration: Expiration date string (YYYYMMDD)
            quantity: Number of Iron Condors

        Returns:
            Dictionary with Iron Condor details

        Raises:
            ValueError: If validation fails
        """
        logger.info("=" * 70)
        logger.info(f"BUILDING DELTA-BASED IRON CONDOR: {symbol}")
        logger.info("=" * 70)
        logger.info(f"ATM Price: ${atm_price:.0f}")
        logger.info(f"Expiration: {expiration}")
        logger.info(f"Quantity: {quantity}")

        # Get target delta from config
        delta_target = self.iron_condor_config['short_puts']['target_delta']  # 0.18
        min_delta = self.iron_condor_config['short_puts']['min_delta']  # 0.16
        max_delta = self.iron_condor_config['short_puts']['max_delta']  # 0.20

        logger.info(f"Target Delta: {min_delta:.2f} - {max_delta:.2f} (target: {delta_target:.2f})")

        # Calculate wing width
        wing_width = self.calculate_wing_width(atm_price)
        logger.info(f"Target Wing Width: {wing_width:.1f} points (2% of ${atm_price:.0f})")

        # Step 1: Find short PUT strike at target delta
        logger.info("Step 1: Finding short PUT strike...")
        short_put_strike = self.find_strike_with_delta(
            symbol=symbol,
            right='PUT',
            target_delta=delta_target,
            atm_price=atm_price,
            expiration=expiration
        )

        # Step 2: Find short CALL strike at target delta
        logger.info("Step 2: Finding short CALL strike...")
        short_call_strike = self.find_strike_with_delta(
            symbol=symbol,
            right='CALL',
            target_delta=delta_target,
            atm_price=atm_price,
            expiration=expiration
        )

        # Step 3: Calculate wing strikes
        logger.info("Step 3: Calculating wing strikes...")
        long_put_strike = short_put_strike - wing_width
        long_call_strike = short_call_strike + wing_width

        # Round strikes
        short_put_strike = round(short_put_strike)
        short_call_strike = round(short_call_strike)
        long_put_strike = round(long_put_strike)
        long_call_strike = round(long_call_strike)

        logger.info(f"  PUT Wing: Long={long_put_strike}, Short={short_put_strike} "
                   f"(width={short_put_strike - long_put_strike:.1f})")
        logger.info(f"  CALL Wing: Short={short_call_strike}, Long={long_call_strike} "
                   f"(width={long_call_strike - short_call_strike:.1f})")

        # Step 4: Validate structure
        logger.info("Step 4: Validating Iron Condor structure...")
        if not (long_put_strike < short_put_strike <
                short_call_strike < long_call_strike):
            raise ValueError(
                f"Invalid strike structure: "
                f"LP={long_put_strike}, SP={short_put_strike}, "
                f"SC={short_call_strike}, LC={long_call_strike}"
            )
        logger.info("  ✓ Strike structure valid (LP < SP < SC < LC)")

        # Step 5: Validate wing widths
        logger.info("Step 5: Validating wing widths...")
        put_wing = short_put_strike - long_put_strike
        call_wing = long_call_strike - short_call_strike

        valid, msg = self.validate_wing_widths(put_wing, call_wing, wing_width)
        if not valid:
            logger.warning(f"  ⚠ {msg}")
            # Don't fail on wing width warning, just log it
        else:
            logger.info(f"  ✓ {msg}")

        # Step 6: Calculate deltas for validation
        logger.info("Step 6: Calculating position deltas...")
        try:
            dt = DeltaTable('data/lake/option_snapshots')
            df = pl.from_pandas(dt.to_pandas())

            right_map = {'PUT': 'P', 'CALL': 'C'}
            expiry_str = expiration.replace('-', '')

            # Get short PUT delta
            sp_delta = df.filter(
                (pl.col('symbol') == symbol) &
                (pl.col('right') == right_map['PUT']) &
                (pl.col('strike') == short_put_strike) &
                (pl.col('expiry') == expiry_str)
            ).sort('timestamp', descending=True).row(0, named=True)['delta']

            # Get short CALL delta
            sc_delta = df.filter(
                (pl.col('symbol') == symbol) &
                (pl.col('right') == right_map['CALL']) &
                (pl.col('strike') == short_call_strike) &
                (pl.col('expiry') == expiry_str)
            ).sort('timestamp', descending=True).row(0, named=True)['delta']

            logger.info(f"  Short PUT delta: {sp_delta:.3f}")
            logger.info(f"  Short CALL delta: {sc_delta:.3f}")

            # Validate delta balance
            valid, msg = self.validate_delta_balance(abs(sp_delta), abs(sc_delta))
            if not valid:
                logger.warning(f"  ⚠ {msg}")
                # Don't fail on delta balance warning, just log it
            else:
                logger.info(f"  ✓ {msg}")

        except Exception as e:
            logger.warning(f"  ⚠ Could not validate delta balance: {e}")

        logger.info("=" * 70)
        logger.info("✅ IRON CONDOR BUILT SUCCESSFULLY")
        logger.info("=" * 70)
        logger.info(f"Symbol: {symbol}")
        logger.info(f"Expiration: {expiration}")
        logger.info(f"Quantity: {quantity}")
        logger.info("Strikes:")
        logger.info(f"  Long PUT:    ${long_put_strike}")
        logger.info(f"  Short PUT:   ${short_put_strike}")
        logger.info(f"  Short CALL:  ${short_call_strike}")
        logger.info(f"  Long CALL:   ${long_call_strike}")
        logger.info(f"Wing Widths: PUT={put_wing:.1f}, CALL={call_wing:.1f} (target={wing_width:.1f})")

        return {
            'symbol': symbol,
            'expiration': expiration,
            'quantity': quantity,
            'long_put_strike': long_put_strike,
            'short_put_strike': short_put_strike,
            'short_call_strike': short_call_strike,
            'long_call_strike': long_call_strike,
            'put_wing_width': put_wing,
            'call_wing_width': call_wing,
            'target_wing_width': wing_width,
            'short_put_delta': sp_delta if 'sp_delta' in locals() else None,
            'short_call_delta': sc_delta if 'sc_delta' in locals() else None,
        }


def main():
    """Test the delta-based Iron Condor builder."""

    # Setup logging
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )

    builder = DeltaBasedIronCondorBuilder()

    # Test with SPY
    symbol = 'SPY'
    atm_price = 695.0
    expiration = '20260320'  # March 20, 2026

    try:
        ic = builder.build_iron_condor(
            symbol=symbol,
            atm_price=atm_price,
            expiration=expiration,
            quantity=1
        )

        print()
        print("🎯 IRON CONDOR SUMMARY:")
        print(f"   Symbol: {ic['symbol']}")
        print(f"   Expiration: {ic['expiration']}")
        print(f"   Long PUT: ${ic['long_put_strike']}")
        print(f"   Short PUT: ${ic['short_put_strike']} (delta={ic['short_put_delta']:.3f})")
        print(f"   Short CALL: ${ic['short_call_strike']} (delta={ic['short_call_delta']:.3f})")
        print(f"   Long CALL: ${ic['long_call_strike']}")
        print(f"   PUT Wing: {ic['put_wing_width']:.1f} points")
        print(f"   CALL Wing: {ic['call_wing_width']:.1f} points")

    except Exception as e:
        logger.error(f"Failed to build Iron Condor: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
