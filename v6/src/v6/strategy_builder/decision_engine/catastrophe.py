"""
Catastrophe Protection Decision Rules

This module implements the highest priority decision rule for catastrophe protection.
Per the "Spread Integrity" plan, only CatastropheProtection remains from this module.

Rules:
- CatastropheProtection (Priority 1): Market crash or IV explosion → CLOSE IMMEDIATE

Key patterns:
- Highest priority rule (Priority 1)
- IMMEDIATE urgency for catastrophe protection
- Market data dependency (IV, underlying change)

Reference: ../v5/caretaker/decision_engine.py for v5 logic
"""

from datetime import date, datetime
from typing import Optional

from loguru import logger

from v6.strategy_builder.decision_engine.models import Decision, DecisionAction, Urgency


class CatastropheProtection:
    """
    Catastrophe protection rule (Priority 1).

    Monitors for market crashes and IV explosions. Triggers immediate close
    if underlying drops >3% in 1 hour or IV spikes >50%.

    Priority 1: Highest priority, executes before all other rules.
    """

    priority = 1
    name = "catastrophe_protection"

    def __init__(self):
        """Initialize catastrophe protection rule."""
        self.market_drop_threshold = -0.03  # -3%
        self.iv_spike_threshold = 0.50  # +50%

    async def evaluate(
        self,
        snapshot,
        market_data: Optional[dict] = None
    ) -> Optional[Decision]:
        """
        Evaluate catastrophe protection conditions.

        Args:
            snapshot: Position snapshot (Polars Row or dict-like)
            market_data: Optional dict with market data:
                - "1h_change": Underlying 1-hour price change (decimal)
                - "iv_change_percent": IV change percentage (decimal)

        Returns:
            Decision with CLOSE + IMMEDIATE if catastrophe detected, None otherwise
        """
        if not market_data:
            return None

        # Check underlying 1-hour change (market crash)
        hour_change = market_data.get("1h_change", 0)
        if hour_change < self.market_drop_threshold:
            # Market crash detected
            symbol = getattr(snapshot, 'symbol', 'UNKNOWN')
            return Decision(
                action=DecisionAction.CLOSE,
                reason=f"Market crash: {symbol} down {hour_change*100:.1f}%",
                rule="catastrophe_3pct_drop",
                urgency=Urgency.IMMEDIATE,
                metadata={
                    "hour_change": hour_change,
                    "threshold": self.market_drop_threshold,
                }
            )

        # Check IV spike (IV explosion)
        iv_change = market_data.get("iv_change_percent", 0)
        if iv_change > self.iv_spike_threshold:
            # IV explosion detected
            symbol = getattr(snapshot, 'symbol', 'UNKNOWN')
            return Decision(
                action=DecisionAction.CLOSE,
                reason=f"IV explosion: +{iv_change*100:.1f}%",
                rule="catastrophe_iv_spike",
                urgency=Urgency.IMMEDIATE,
                metadata={
                    "iv_change_percent": iv_change,
                    "threshold": self.iv_spike_threshold,
                }
            )

        return None
