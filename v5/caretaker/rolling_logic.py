"""
V5 Caretaker Bot - Rolling Logic

Build roll strategies for positions approaching expiration.

Rolling Logic:
- Preserve strategy type (IC → IC, Call Spread → Call Spread)
- Target DTE: 45 days
- Adjust strikes based on current underlying price
- Collect credit if possible (min $0.10)

Classes:
    RollBuilder: Build roll strategies for existing positions

Usage:
    from v5.caretaker.rolling_logic import RollBuilder

    builder = RollBuilder(config)
    roll_strategy = builder.build_roll_strategy(snapshot, current_underlying_price)
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass

from ib_async import IB, Option
from ib_async.contract import Contract

from v5.caretaker.models import PositionSnapshot, LegData, Decision
from v5.config.caretaker_config import CARETAKER_CONFIG

logger = logging.getLogger(__name__)


# =============================================================================
# Roll Strategy Model
# =============================================================================

@dataclass
class RollStrategy:
    """
    Roll strategy for a position.

    Attributes:
        old_legs: Legs to close (from current position)
        new_legs: Legs to open (new expiration)
        target_dte: Target days to expiration
        net_credit: Expected net credit (positive = collect, negative = pay)
        reason: Reason for roll
        metadata: Additional context
    """
    old_legs: List[LegData]
    new_legs: List[Dict[str, Any]]
    target_dte: int
    net_credit: float
    reason: str
    metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "old_legs": [leg.to_dict() for leg in self.old_legs],
            "new_legs": self.new_legs,
            "target_dte": self.target_dte,
            "net_credit": self.net_credit,
            "reason": self.reason,
            "metadata": self.metadata,
        }


# =============================================================================
# Roll Builder
# =============================================================================

class RollBuilder:
    """
    Build roll strategies for positions approaching expiration.

    Attributes:
        config: Caretaker configuration
        target_dte: Target DTE for new position
    """

    def __init__(self, config: Dict[str, Any] = None):
        """
        Initialize roll builder.

        Args:
            config: Caretaker configuration (default: CARETAKER_CONFIG)
        """
        if config is None:
            config = CARETAKER_CONFIG

        self.config = config
        self.roll_config = config["roll"]
        self.target_dte = self.roll_config["target_dte"]
        self.logger = logger

    def build_roll_strategy(
        self,
        snapshot: PositionSnapshot,
        current_underlying_price: float,
        ib: IB
    ) -> Optional[RollStrategy]:
        """
        Build roll strategy for a position.

        Args:
            snapshot: Current position snapshot
            current_underlying_price: Current underlying price
            ib: IB connection (for checking contract viability)

        Returns:
            RollStrategy with old legs and new legs, or None if roll not possible
        """
        strategy_type = snapshot.strategy_type

        self.logger.info(
            f"Building roll strategy for {snapshot.symbol} {strategy_type} "
            f"(current DTE={snapshot.dte_current}, target DTE={self.target_dte})"
        )

        # Build roll based on strategy type
        if strategy_type == "IRON_CONDOR":
            return self._build_iron_condor_roll(snapshot, current_underlying_price, ib)
        elif strategy_type == "CALL_SPREAD":
            return self._build_call_spread_roll(snapshot, current_underlying_price, ib)
        elif strategy_type == "PUT_SPREAD":
            return self._build_put_spread_roll(snapshot, current_underlying_price, ib)
        else:
            self.logger.warning(f"Unknown strategy type: {strategy_type}")
            return None

    def _build_iron_condor_roll(
        self,
        snapshot: PositionSnapshot,
        current_price: float,
        ib: IB
    ) -> Optional[RollStrategy]:
        """
        Build roll strategy for Iron Condor.

        Iron Condor = Sell Put Spread + Sell Call Spread
        Roll both spreads to new expiration, adjust strikes.

        Args:
            snapshot: Current position snapshot
            current_price: Current underlying price
            ib: IB connection

        Returns:
            RollStrategy for Iron Condor
        """
        # Identify the four legs
        short_put = None
        long_put = None
        short_call = None
        long_call = None

        for leg in snapshot.legs:
            if leg.right == "PUT":
                if leg.action == "SELL":
                    short_put = leg
                else:
                    long_put = leg
            else:  # CALL
                if leg.action == "SELL":
                    short_call = leg
                else:
                    long_call = leg

        if not all([short_put, long_put, short_call, long_call]):
            self.logger.error("Iron Condor must have 4 legs")
            return None

        # Calculate new expiration date
        new_expiration = self._calculate_new_expiration(self.target_dte)

        # Calculate new strikes (adjust based on current price)
        put_width = short_put.strike - long_put.strike
        call_width = long_call.strike - short_call.strike

        # Short strikes at same distance from ATM as before
        # If original was 10-point wings, keep 10-point wings
        short_put_strike = self._calculate_short_put_strike(current_price, put_width)
        short_call_strike = self._calculate_short_call_strike(current_price, call_width)

        # Long strikes (wings)
        long_put_strike = short_put_strike - put_width
        long_call_strike = short_call_strike + call_width

        # Build new legs dict
        new_legs = [
            {
                "leg_number": 1,
                "action": "SELL",
                "right": "PUT",
                "strike": short_put_strike,
                "expiration": new_expiration,
                "quantity": short_put.quantity,
            },
            {
                "leg_number": 2,
                "action": "BUY",
                "right": "PUT",
                "strike": long_put_strike,
                "expiration": new_expiration,
                "quantity": long_put.quantity,
            },
            {
                "leg_number": 3,
                "action": "SELL",
                "right": "CALL",
                "strike": short_call_strike,
                "expiration": new_expiration,
                "quantity": short_call.quantity,
            },
            {
                "leg_number": 4,
                "action": "BUY",
                "right": "CALL",
                "strike": long_call_strike,
                "expiration": new_expiration,
                "quantity": long_call.quantity,
            },
        ]

        # Old legs (all 4 legs to close)
        old_legs = [short_put, long_put, short_call, long_call]

        # Estimate net credit (would need real-time market quotes for accuracy)
        # This is a placeholder - in production, fetch option prices from IB
        net_credit = self.roll_config.get("roll_credit_target", 0.10)

        return RollStrategy(
            old_legs=old_legs,
            new_legs=new_legs,
            target_dte=self.target_dte,
            net_credit=net_credit,
            reason=f"Roll Iron Condor from DTE={snapshot.dte_current} to DTE={self.target_dte}",
            metadata={
                "strategy_type": "IRON_CONDOR",
                "new_expiration": new_expiration,
                "old_expiration": short_put.expiration,
            },
        )

    def _build_call_spread_roll(
        self,
        snapshot: PositionSnapshot,
        current_price: float,
        ib: IB
    ) -> Optional[RollStrategy]:
        """
        Build roll strategy for Call Spread.

        Call Spread = Sell OTM Call + Buy further OTM Call
        Roll both legs to new expiration.

        Args:
            snapshot: Current position snapshot
            current_price: Current underlying price
            ib: IB connection

        Returns:
            RollStrategy for Call Spread
        """
        # Identify legs
        short_call = None
        long_call = None

        for leg in snapshot.legs:
            if leg.action == "SELL":
                short_call = leg
            else:
                long_call = leg

        if not short_call or not long_call:
            self.logger.error("Call Spread must have 2 legs")
            return None

        # Calculate new expiration
        new_expiration = self._calculate_new_expiration(self.target_dte)

        # Calculate new strikes
        spread_width = long_call.strike - short_call.strike
        short_call_strike = self._calculate_short_call_strike(current_price, spread_width)
        long_call_strike = short_call_strike + spread_width

        # Build new legs
        new_legs = [
            {
                "leg_number": 1,
                "action": "SELL",
                "right": "CALL",
                "strike": short_call_strike,
                "expiration": new_expiration,
                "quantity": short_call.quantity,
            },
            {
                "leg_number": 2,
                "action": "BUY",
                "right": "CALL",
                "strike": long_call_strike,
                "expiration": new_expiration,
                "quantity": long_call.quantity,
            },
        ]

        old_legs = [short_call, long_call]
        net_credit = self.roll_config.get("roll_credit_target", 0.10)

        return RollStrategy(
            old_legs=old_legs,
            new_legs=new_legs,
            target_dte=self.target_dte,
            net_credit=net_credit,
            reason=f"Roll Call Spread from DTE={snapshot.dte_current} to DTE={self.target_dte}",
            metadata={
                "strategy_type": "CALL_SPREAD",
                "new_expiration": new_expiration,
                "old_expiration": short_call.expiration,
            },
        )

    def _build_put_spread_roll(
        self,
        snapshot: PositionSnapshot,
        current_price: float,
        ib: IB
    ) -> Optional[RollStrategy]:
        """
        Build roll strategy for Put Spread.

        Put Spread = Sell OTM Put + Buy further OTM Put
        Roll both legs to new expiration.

        Args:
            snapshot: Current position snapshot
            current_price: Current underlying price
            ib: IB connection

        Returns:
            RollStrategy for Put Spread
        """
        # Identify legs
        short_put = None
        long_put = None

        for leg in snapshot.legs:
            if leg.action == "SELL":
                short_put = leg
            else:
                long_put = leg

        if not short_put or not long_put:
            self.logger.error("Put Spread must have 2 legs")
            return None

        # Calculate new expiration
        new_expiration = self._calculate_new_expiration(self.target_dte)

        # Calculate new strikes
        spread_width = short_put.strike - long_put.strike
        short_put_strike = self._calculate_short_put_strike(current_price, spread_width)
        long_put_strike = short_put_strike - spread_width

        # Build new legs
        new_legs = [
            {
                "leg_number": 1,
                "action": "SELL",
                "right": "PUT",
                "strike": short_put_strike,
                "expiration": new_expiration,
                "quantity": short_put.quantity,
            },
            {
                "leg_number": 2,
                "action": "BUY",
                "right": "PUT",
                "strike": long_put_strike,
                "expiration": new_expiration,
                "quantity": long_put.quantity,
            },
        ]

        old_legs = [short_put, long_put]
        net_credit = self.roll_config.get("roll_credit_target", 0.10)

        return RollStrategy(
            old_legs=old_legs,
            new_legs=new_legs,
            target_dte=self.target_dte,
            net_credit=net_credit,
            reason=f"Roll Put Spread from DTE={snapshot.dte_current} to DTE={self.target_dte}",
            metadata={
                "strategy_type": "PUT_SPREAD",
                "new_expiration": new_expiration,
                "old_expiration": short_put.expiration,
            },
        )

    # -------------------------------------------------------------------------
    # Helper Methods
    # -------------------------------------------------------------------------

    def _calculate_new_expiration(self, target_dte: int) -> str:
        """
        Calculate new expiration date from target DTE.

        Args:
            target_dte: Target days to expiration

        Returns:
            Expiration date string (YYYY-MM-DD)
        """
        # Find Friday expiration (standard for options)
        today = datetime.now()
        days_ahead = target_dte

        # Find next Friday
        while days_ahead > 0:
            candidate = today + timedelta(days=1)
            if candidate.weekday() == 4:  # Friday
                days_ahead -= 1
                if days_ahead <= 0:
                    return candidate.strftime('%Y-%m-%d')
            else:
                days_ahead -= 1
            today = candidate

        # Fallback: just add target_dte days
        exp_date = datetime.now() + timedelta(days=target_dte)
        return exp_date.strftime('%Y-%m-%d')

    def _calculate_short_put_strike(self, current_price: float, width: float) -> float:
        """
        Calculate short put strike for roll.

        Args:
            current_price: Current underlying price
            width: Spread width

        Returns:
            Short put strike (rounded to nearest 0.5)
        """
        # Short put at width distance below current price
        raw_strike = current_price - width
        return round(raw_strike * 2) / 2  # Round to nearest 0.5

    def _calculate_short_call_strike(self, current_price: float, width: float) -> float:
        """
        Calculate short call strike for roll.

        Args:
            current_price: Current underlying price
            width: Spread width

        Returns:
            Short call strike (rounded to nearest 0.5)
        """
        # Short call at width distance above current price
        raw_strike = current_price + width
        return round(raw_strike * 2) / 2  # Round to nearest 0.5


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    import logging
    from v5.caretaker.models import LegData

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    print("=" * 70)
    print("Roll Builder Test")
    print("=" * 70)

    builder = RollBuilder(CARETAKER_CONFIG)

    # Test Iron Condor roll
    from v5.caretaker.models import PositionSnapshot

    snapshot = PositionSnapshot(
        strategy_execution_id=123,
        symbol="SPY",
        strategy_type="IRON_CONDOR",
        entry_date="2024-01-15",
        total_premium_entry=2.50,
        dte_current=8,
        current_premium_net=1.80,
        upl=70.0,
        upl_percent=28.0,
        net_delta=0.15,
        net_gamma=0.05,
        net_theta=5.0,
        net_vega=-0.50,
        iv_avg=0.18,
        legs=[
            LegData(
                leg_id=1, leg_number=1, action="SELL", right="PUT",
                strike=440.0, expiration="2024-01-26", dte=8,
                premium=0.80, entry_premium=1.00, quantity=1,
                delta=-0.15, gamma=0.02, theta=-0.03, vega=0.10, iv=0.18
            ),
            LegData(
                leg_id=2, leg_number=2, action="BUY", right="PUT",
                strike=435.0, expiration="2024-01-26", dte=8,
                premium=0.50, entry_premium=0.60, quantity=1,
                delta=-0.10, gamma=0.02, theta=-0.02, vega=0.08, iv=0.18
            ),
            LegData(
                leg_id=3, leg_number=3, action="SELL", right="CALL",
                strike=460.0, expiration="2024-01-26", dte=8,
                premium=0.90, entry_premium=1.10, quantity=1,
                delta=0.15, gamma=0.02, theta=-0.03, vega=0.10, iv=0.18
            ),
            LegData(
                leg_id=4, leg_number=4, action="BUY", right="CALL",
                strike=465.0, expiration="2024-01-26", dte=8,
                premium=0.60, entry_premium=0.70, quantity=1,
                delta=0.10, gamma=0.02, theta=-0.02, vega=0.08, iv=0.18
            ),
        ],
    )

    current_price = 450.0

    print(f"\nTesting Iron Condor roll:")
    print(f"Current SPY price: ${current_price}")
    print(f"Current DTE: {snapshot.dte_current}")
    print(f"Target DTE: {builder.target_dte}")

    # Mock IB connection
    from ib_async import IB
    ib = IB()

    roll_strategy = builder.build_roll_strategy(snapshot, current_price, ib)

    if roll_strategy:
        print(f"\n✓ Roll strategy created:")
        print(f"  Reason: {roll_strategy.reason}")
        print(f"  Old legs: {len(roll_strategy.old_legs)}")
        print(f"  New legs: {len(roll_strategy.new_legs)}")
        print(f"  New expiration: {roll_strategy.metadata['new_expiration']}")
        print(f"  Expected credit: ${roll_strategy.net_credit:.2f}")
    else:
        print("\n✗ Failed to create roll strategy")

    print("\n✓ Test complete")
