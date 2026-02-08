"""
Decision Models for Risk Management

Defines the core decision data structures used throughout the system.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional


@dataclass(slots=True)
class GreeksBudget:
    """
    Remaining Greeks budget for new positions.

    Tracks remaining capacity for portfolio Greeks limits to enable
    pre-filtering of strategies before expensive construction.

    Attributes:
        remaining_delta: Remaining delta capacity (max_delta - current_delta)
        remaining_gamma: Remaining gamma capacity (max_gamma - current_gamma)
        utilization_delta: Current delta utilization as ratio (0-1)
        utilization_gamma: Current gamma utilization as ratio (0-1)
        max_delta: Maximum allowed portfolio delta (from config)
        max_gamma: Maximum allowed portfolio gamma (from config)

    Example:
        >>> budget = GreeksBudget(
        ...     remaining_delta=25.0,
        ...     remaining_gamma=1.5,
        ...     utilization_delta=0.5,
        ...     utilization_gamma=0.75,
        ...     max_delta=50.0,
        ...     max_gamma=2.0
        ... )
        >>> if budget.can_afford(position_delta=5.0, position_gamma=0.1):
        ...     print("Can enter position")
    """

    remaining_delta: float
    remaining_gamma: float
    utilization_delta: float  # 0-1 (1.0 = at limit)
    utilization_gamma: float  # 0-1
    max_delta: float = 50.0
    max_gamma: float = 2.0

    def can_afford(self, position_delta: float, position_gamma: float) -> bool:
        """
        Check if budget can afford a position with given Greeks.

        Args:
            position_delta: Estimated delta contribution of position
            position_gamma: Estimated gamma contribution of position

        Returns:
            True if position fits within remaining budget

        Example:
            >>> budget.can_afford(position_delta=5.0, position_gamma=0.1)
            True
        """
        return (
            self.remaining_delta >= abs(position_delta) and
            self.remaining_gamma >= abs(position_gamma)
        )

    def get_affordable_quantity(
        self,
        position_delta: float,
        position_gamma: float,
        max_quantity: int = 10
    ) -> int:
        """
        Calculate max quantity based on remaining budget.

        Determines how many contracts of a strategy can be entered
        without exceeding portfolio Greeks limits.

        Args:
            position_delta: Delta per unit/contract
            position_gamma: Gamma per unit/contract
            max_quantity: Maximum quantity to consider (default: 10)

        Returns:
            Maximum quantity that fits in budget (minimum 1)

        Example:
            >>> budget.get_affordable_quantity(position_delta=5.0, position_gamma=0.1, max_quantity=5)
            3
        """
        # Avoid division by zero
        delta_qty = max_quantity
        gamma_qty = max_quantity

        if position_delta > 0:
            delta_qty = int(self.remaining_delta / position_delta)
        if position_gamma > 0:
            gamma_qty = int(self.remaining_gamma / position_gamma)

        # Ensure at least 1 if there's any capacity
        affordable = min(delta_qty, gamma_qty, max_quantity)
        if affordable < 1 and (self.remaining_delta > 0 or self.remaining_gamma > 0):
            # If we have some capacity but not enough for full unit, return 1
            # This allows small positions when near limits
            affordable = 1

        return max(1, affordable)

    def get_utilization_alert(self) -> Optional[str]:
        """
        Check if budget utilization requires alert.

        Returns alert message if utilization exceeds 80% threshold.

        Returns:
            Alert message if high utilization, None otherwise
        """
        max_util = max(self.utilization_delta, self.utilization_gamma)
        if max_util > 0.9:
            return (
                f"CRITICAL: Portfolio at {max_util:.1%} capacity - "
                f"delta={self.utilization_delta:.1%}, gamma={self.utilization_gamma:.1%}"
            )
        elif max_util > 0.8:
            return (
                f"WARNING: Portfolio at {max_util:.1%} capacity - "
                f"delta={self.utilization_delta:.1%}, gamma={self.utilization_gamma:.1%}"
            )
        return None

    def __repr__(self) -> str:
        """Return string representation of Greeks budget."""
        return (
            f"GreeksBudget("
            f"delta_rem={self.remaining_delta:.2f}/{self.max_delta:.2f}, "
            f"gamma_rem={self.remaining_gamma:.2f}/{self.max_gamma:.2f}, "
            f"util_delta={self.utilization_delta:.1%}, "
            f"util_gamma={self.utilization_gamma:.1%})"
        )


class DecisionAction(str, Enum):
    """Actions that can be taken on a position."""
    HOLD = "HOLD"          # No action needed
    ENTER = "ENTER"        # Enter new position
    CLOSE = "CLOSE"        # Close entire position
    ROLL = "ROLL"          # Roll to new expiration/strikes
    ADJUST = "ADJUST"      # Adjust position (add/remove legs)
    REDUCE = "REDUCE"      # Reduce position size


class Urgency(str, Enum):
    """Urgency level for decision/action."""
    IMMEDIATE = "IMMEDIATE"  # Act now (within seconds)
    HIGH = "HIGH"           # Act soon (within minutes)
    NORMAL = "NORMAL"       # Normal priority (default for most decisions)
    MEDIUM = "MEDIUM"       # Act this hour
    LOW = "LOW"            # Act today


@dataclass(slots=True)
class Decision:
    """
    Decision result from rule evaluation.

    Supports both entry decisions (ENTER action) and exit decisions
    (CLOSE, ROLL, ADJUST, REDUCE actions).

    Attributes:
        action: DecisionAction to take
        reason: Human-readable explanation
        rule: Name of rule that triggered
        urgency: How urgent this decision is
        strategy_type: Strategy type for ENTER decisions (optional)
        confidence: Confidence score for decisions (0.0-1.0, optional)
        metadata: Additional context (strike, premium, etc.)
    """
    action: DecisionAction
    reason: str
    rule: str
    urgency: Urgency = Urgency.MEDIUM
    strategy_type: Optional[Any] = None  # StrategyType for ENTER decisions
    confidence: Optional[float] = None   # Confidence score (0.0-1.0)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        if self.action == DecisionAction.ENTER and self.strategy_type:
            return f"{self.action.value} {self.strategy_type} ({self.rule}) - {self.reason}"
        return f"{self.action.value} ({self.rule}) - {self.reason}"
