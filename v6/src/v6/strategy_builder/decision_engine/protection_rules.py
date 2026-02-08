"""
IV Crush Protection Decision Rules

This module implements the IV Crush protection rule per the "Spread Integrity" plan.
All TP/SL rules have been removed (handled by Bracket Orders at entry time).

Rules:
- IVCrushDelta (Priority 4): IV drop >30% AND profit >20% → CLOSE

Key patterns:
- IV-based exit protection (Priority 4)
- Prevents IV crush from eroding gains after earnings or events
- Portfolio-level Greek risk removed (deferred to future implementation)

Reference: ../v5/caretaker/decision_engine.py for v5 logic
"""

from typing import Optional

from loguru import logger

from v6.strategy_builder.decision_engine.models import Decision, DecisionAction, Urgency


class IVCrushDelta:
    """
    IV crush exit rule (Priority 4).

    Closes positions when IV drops significantly while in profit:
    - IV drop > 30% AND current profit > 20% → CLOSE

    Prevents IV crush from eroding gains after earnings or events.

    Priority 4: High priority, after catastrophe protection.
    Renamed from IVCrush to IVCrushDelta per "Spread Integrity" plan.
    """

    priority = 4
    name = "iv_crush_delta"

    def __init__(self):
        """Initialize IV crush rule."""
        self.iv_drop_threshold = -0.30  # -30% IV change
        self.profit_threshold = 0.20  # 20% profit required

    async def evaluate(
        self,
        snapshot,
        market_data: Optional[dict] = None
    ) -> Optional[Decision]:
        """
        Evaluate IV crush conditions.

        Args:
            snapshot: Position snapshot with unrealized_pnl, entry_price
            market_data: Optional dict with market data:
                - "iv_change_percent": IV change since entry (decimal)

        Returns:
            Decision with CLOSE if IV crush detected, None otherwise
        """
        if not market_data:
            return None

        iv_change = market_data.get("iv_change_percent")
        if iv_change is None:
            return None

        # Check IV drop threshold
        if iv_change > self.iv_drop_threshold:
            return None

        # Check profit threshold
        try:
            unrealized_pnl = float(snapshot['unrealized_pnl'])
            entry_price = float(snapshot['entry_price'])
        except (KeyError, AttributeError, TypeError) as e:
            logger.warning(f"Could not calculate UPL for IV crush: {e}")
            return None

        if entry_price == 0:
            return None

        upl_pct = unrealized_pnl / entry_price

        # Both conditions must be true
        if iv_change <= self.iv_drop_threshold and upl_pct >= self.profit_threshold:
            return Decision(
                action=DecisionAction.CLOSE,
                reason=(
                    f"IV crush: IV {iv_change*100:.1f}% (drop >{abs(self.iv_drop_threshold)*100:.0f}%), "
                    f"profit {upl_pct*100:.1f}% >= {self.profit_threshold*100:.0f}%"
                ),
                rule="iv_crush_delta",
                urgency=Urgency.NORMAL,
                metadata={
                    "iv_change_percent": iv_change,
                    "upl_pct": upl_pct,
                    "iv_drop_threshold": self.iv_drop_threshold,
                    "profit_threshold": self.profit_threshold,
                }
            )

        return None
