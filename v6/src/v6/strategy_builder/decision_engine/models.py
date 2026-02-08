"""
Decision Models for Risk Management

Defines the core decision data structures used throughout the system.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional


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
