"""
Time-Based Decision Rules

This module implements decision rules for time-based management per the "Spread Integrity" plan.
Gamma risk rule removed (handled by DTE roll).

Rules:
- DTERoll (Priority 5): 21-25 DTE → ROLL, ≤21 DTE → ROLL (force)
- TimeExit (Priority 6): DTE ≤ 20 → CLOSE (assignment safety)

Key patterns:
- Time-based roll decisions (Priority 5)
- Time-based exit to avoid assignment risk (Priority 6)
- ROLL action includes metadata for execution layer

Reference: ../v5/caretaker/decision_engine.py for v5 logic
"""

from datetime import date, datetime
from typing import Optional

from loguru import logger

from v6.strategy_builder.decision_engine.models import Decision, DecisionAction, Urgency


class DTERoll:
    """
    DTE-based roll rule (Priority 5).

    Recommends rolling positions to 45 DTE:
    - 21 ≤ DTE ≤ 25 → ROLL (recommend roll to 45 DTE)
    - DTE ≤ 21 → ROLL (force roll to 45 DTE)

    Priority 5: Medium priority, after IV crush.

    ROLL action means "close current position, open same strategy with 45 DTE".
    The execution layer (Phase 4) handles the actual roll operation.

    Priority changed from 6 to 5 per "Spread Integrity" plan.
    """

    priority = 5
    name = "dte_roll"

    def __init__(self):
        """Initialize DTE roll rule."""
        self.roll_start_dte = 25  # Start considering roll at 25 DTE
        self.roll_force_dte = 21  # Force roll at 21 DTE
        self.roll_to_dte = 45  # Target DTE for roll

    async def evaluate(
        self,
        snapshot,
        market_data: Optional[dict] = None
    ) -> Optional[Decision]:
        """
        Evaluate DTE roll conditions.

        Args:
            snapshot: Position snapshot with expiry date
            market_data: Not used for this rule

        Returns:
            Decision with ROLL action if DTE condition met, None otherwise
        """
        try:
            expiry = snapshot['expiry']

            # Handle both date and datetime
            if isinstance(expiry, datetime):
                expiry_date = expiry.date()
            else:
                expiry_date = expiry

            dte = (expiry_date - date.today()).days
        except (KeyError, AttributeError, TypeError) as e:
            logger.warning(f"Could not calculate DTE for roll rule: {e}")
            return None

        # Check if roll is needed
        if dte <= self.roll_start_dte:
            # Determine if this is a force roll
            is_force = dte <= self.roll_force_dte

            urgency = Urgency.HIGH if is_force else Urgency.NORMAL

            return Decision(
                action=DecisionAction.ROLL,
                reason=(
                    f"DTE roll: {dte} days (force={is_force}), roll to {self.roll_to_dte} DTE"
                ),
                rule="dte_roll",
                urgency=urgency,
                metadata={
                    "current_dte": dte,
                    "roll_to_dte": self.roll_to_dte,
                    "force_roll": is_force,
                }
            )

        return None


class TimeExit:
    """
    Time-based exit rule (Priority 6).

    Closes positions to avoid assignment risk:
    - DTE ≤ 20 → CLOSE

    Priority 6: High priority, ensures exit before assignment risk zone.

    Changed from DTE ≤ 1 to DTE ≤ 20 per "Spread Integrity" plan to exit
    well before pin-risk zone (Friday afternoon).

    This is a safety net to prevent assignment risk on expiration.
    """

    priority = 6
    name = "time_exit"

    def __init__(self):
        """Initialize time exit rule."""
        self.dte_threshold = 20  # Exit at 20 DTE (changed from 1)

    async def evaluate(
        self,
        snapshot,
        market_data: Optional[dict] = None
    ) -> Optional[Decision]:
        """
        Evaluate time exit conditions.

        Args:
            snapshot: Position snapshot with expiry
            market_data: Not used for this rule

        Returns:
            Decision with CLOSE if DTE condition met, None otherwise
        """
        try:
            expiry = snapshot['expiry']

            # Handle both date and datetime
            if isinstance(expiry, datetime):
                expiry_date = expiry.date()
            else:
                expiry_date = expiry

            dte = (expiry_date - date.today()).days
        except (KeyError, AttributeError, TypeError) as e:
            logger.warning(f"Could not calculate DTE for time exit: {e}")
            return None

        # Check DTE threshold
        if dte <= self.dte_threshold:
            return Decision(
                action=DecisionAction.CLOSE,
                reason=f"Time exit: DTE {dte} <= {self.dte_threshold} (assignment safety)",
                rule="time_exit",
                urgency=Urgency.HIGH,
                metadata={
                    "dte": dte,
                    "threshold": self.dte_threshold,
                }
            )

        return None
