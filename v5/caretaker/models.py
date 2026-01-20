"""
V5 Caretaker Bot - Data Models

Dataclasses for decision-making and position monitoring.

Classes:
    Decision: Caretaker decision (CLOSE, ROLL, HOLD)
    PositionSnapshot: Position state at a point in time
    LegData: Option leg data with Greeks
    ExecutionResult: Result of order execution

Usage:
    from v5.caretaker.models import Decision, PositionSnapshot
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


# =============================================================================
# Enums
# =============================================================================

class DecisionAction(Enum):
    """Decision action types."""
    HOLD = "HOLD"
    CLOSE = "CLOSE"
    ROLL = "ROLL"


class Urgency(Enum):
    """Decision urgency levels."""
    IMMEDIATE = "IMMEDIATE"  # Execute immediately (catastrophe, stop loss, time exit)
    HIGH = "HIGH"  # Execute soon (delta risk, DTE roll, gamma risk)
    NORMAL = "NORMAL"  # Execute at next opportunity (take profit, IV crush)


class AdjustmentType(Enum):
    """Position adjustment types."""
    ROLL_UNTESTED = "ROLL_UNTESTED"  # Roll to new expiration (same strategy)
    DELTA_HEDGE = "DELTA_HEDGE"  # Hedge delta risk
    ROLL_OUT = "ROLL_OUT"  # Roll to further expiration
    RATIO_TRANSFORM = "RATIO_TRANSFORM"  # Convert to ratio spread


class Outcome(Enum):
    """Adjustment outcome."""
    SAVED = "SAVED"  # Adjustment saved the position
    FAILED = "FAILED"  # Adjustment failed
    BREAKEVEN = "BREAKEVEN"  # Adjustment broke even
    PENDING = "PENDING"  # Waiting for result


# =============================================================================
# Decision Model
# =============================================================================

@dataclass
class Decision:
    """
    Caretaker decision for a position.

    Attributes:
        action: Decision action (CLOSE, ROLL, HOLD)
        reason: Human-readable reason (e.g., "Take profit at 80%")
        rule: Rule name that triggered (e.g., "take_profit_80pct")
        urgency: Decision urgency (IMMEDIATE, HIGH, NORMAL)
        triggered_at: Timestamp when decision was made
        metadata: Additional context (optional)
    """
    action: DecisionAction
    reason: str
    rule: str
    urgency: Urgency = Urgency.NORMAL
    triggered_at: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        """Validate decision data with error handling."""
        # Validate action enum
        if isinstance(self.action, str):
            try:
                self.action = DecisionAction(self.action)
            except ValueError as e:
                raise ValueError(
                    f"Invalid action: '{self.action}'. "
                    f"Must be one of {[e.value for e in DecisionAction]}"
                ) from e
        elif not isinstance(self.action, DecisionAction):
            raise ValueError(
                f"Invalid action type: {type(self.action)}. "
                f"Must be DecisionAction enum or string value"
            )

        # Validate urgency enum
        if isinstance(self.urgency, str):
            try:
                self.urgency = Urgency(self.urgency)
            except ValueError as e:
                raise ValueError(
                    f"Invalid urgency: '{self.urgency}'. "
                    f"Must be one of {[e.value for e in Urgency]}"
                ) from e
        elif not isinstance(self.urgency, Urgency):
            raise ValueError(
                f"Invalid urgency type: {type(self.urgency)}. "
                f"Must be Urgency enum or string value"
            )

    def is_immediate(self) -> bool:
        """Check if decision requires immediate action."""
        return self.urgency == Urgency.IMMEDIATE

    def is_hold(self) -> bool:
        """Check if decision is HOLD."""
        return self.action == DecisionAction.HOLD

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "action": self.action.value,
            "reason": self.reason,
            "rule": self.rule,
            "urgency": self.urgency.value,
            "triggered_at": self.triggered_at.isoformat(),
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Decision":
        """Create from dictionary."""
        return cls(
            action=DecisionAction(data["action"]),
            reason=data["reason"],
            rule=data["rule"],
            urgency=Urgency(data.get("urgency", "NORMAL")),
            triggered_at=datetime.fromisoformat(data["triggered_at"]) if data.get("triggered_at") else datetime.now(),
            metadata=data.get("metadata", {}),
        )


# =============================================================================
# Leg Data Model
# =============================================================================

@dataclass
class LegData:
    """
    Option leg data with live Greeks.

    Attributes:
        leg_id: Database leg ID
        leg_number: Leg number (1, 2, 3, 4)
        action: BUY or SELL
        right: CALL or PUT
        strike: Strike price
        expiration: Expiration date (YYYY-MM-DD)
        dte: Days to expiration
        premium: Current mid-market price
        entry_premium: Entry price
        quantity: Number of contracts
        delta: Option delta
        gamma: Option gamma
        theta: Option theta
        vega: Option vega
        iv: Implied volatility
        conid: IB contract ID
        status: OPEN or CLOSED
    """
    leg_id: int
    leg_number: int
    action: str  # BUY, SELL
    right: str  # CALL, PUT
    strike: float
    expiration: str  # YYYY-MM-DD
    dte: int
    premium: float
    entry_premium: float
    quantity: int
    delta: float
    gamma: float
    theta: float
    vega: float
    iv: float
    conid: Optional[int] = None
    status: str = "OPEN"

    @property
    def notional_value(self) -> float:
        """Calculate notional value (premium * quantity * 100)."""
        return self.premium * self.quantity * 100

    @property
    def is_short(self) -> bool:
        """Check if this is a short leg."""
        return self.action == "SELL"

    @property
    def is_long(self) -> bool:
        """Check if this is a long leg."""
        return self.action == "BUY"

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "leg_id": self.leg_id,
            "leg_number": self.leg_number,
            "action": self.action,
            "right": self.right,
            "strike": self.strike,
            "expiration": self.expiration,
            "dte": self.dte,
            "premium": self.premium,
            "entry_premium": self.entry_premium,
            "quantity": self.quantity,
            "delta": self.delta,
            "gamma": self.gamma,
            "theta": self.theta,
            "vega": self.vega,
            "iv": self.iv,
            "conid": self.conid,
            "status": self.status,
        }

    @classmethod
    def from_db_row(cls, row: Dict[str, Any]) -> "LegData":
        """Create from database row."""
        return cls(
            leg_id=row["id"],
            leg_number=row["leg_number"],
            action=row["action"],
            right=row["right"],
            strike=row["strike"],
            expiration=row["expiration"],
            dte=row["dte_entry"],
            premium=row.get("current_premium", row["premium"]),
            entry_premium=row["premium"],
            quantity=row["quantity"],
            delta=row.get("delta", 0.0),
            gamma=row.get("gamma", 0.0),
            theta=row.get("theta", 0.0),
            vega=row.get("vega", 0.0),
            iv=row.get("iv", 0.0),
            conid=row.get("conid"),
            status=row.get("status", "OPEN"),
        )


# =============================================================================
# Position Snapshot Model
# =============================================================================

@dataclass
class PositionSnapshot:
    """
    Position state at a point in time.

    Aggregates data from all legs in a strategy.

    Attributes:
        strategy_execution_id: Parent strategy ID
        symbol: Underlying symbol (SPY, QQQ, IWM)
        strategy_type: Strategy type (IRON_CONDOR, CALL_SPREAD, PUT_SPREAD)
        entry_date: Strategy entry date
        total_premium_entry: Total premium received/paid at entry
        dte_current: Current days to expiration (min across legs)
        current_premium_net: Net premium (current mid-market)
        upl: Unrealized P&L ($)
        upl_percent: UPL as percentage of entry premium
        net_delta: Net delta across all legs
        net_gamma: Net gamma across all legs
        net_theta: Net theta across all legs
        net_vega: Net vega across all legs
        iv_avg: Average implied volatility across legs
        legs: List of leg data
        decision: Caretaker decision
        snapshot_timestamp: Timestamp of snapshot
    """
    strategy_execution_id: int
    symbol: str
    strategy_type: str
    entry_date: str
    total_premium_entry: float
    dte_current: int
    current_premium_net: float
    upl: float
    upl_percent: float
    net_delta: float
    net_gamma: float
    net_theta: float
    net_vega: float
    iv_avg: float
    iv_entry: float = 0.0  # Entry IV (for IV crush detection)
    legs: List[LegData]
    decision: Optional[Decision] = None
    snapshot_timestamp: datetime = field(default_factory=datetime.now)

    @property
    def is_profitable(self) -> bool:
        """Check if position is profitable."""
        return self.upl > 0

    @property
    def is_iron_condor(self) -> bool:
        """Check if this is an iron condor."""
        return self.strategy_type == "IRON_CONDOR"

    @property
    def is_credit_spread(self) -> bool:
        """Check if this is a credit spread."""
        return self.strategy_type in ("CALL_SPREAD", "PUT_SPREAD")

    @property
    def delta_risk_limit(self) -> float:
        """Get delta risk limit based on strategy type."""
        if self.is_iron_condor:
            return 0.30
        else:
            return 0.40

    def has_excessive_delta(self) -> bool:
        """Check if delta exceeds risk limit."""
        return abs(self.net_delta) > self.delta_risk_limit

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "strategy_execution_id": self.strategy_execution_id,
            "symbol": self.symbol,
            "strategy_type": self.strategy_type,
            "entry_date": self.entry_date,
            "total_premium_entry": self.total_premium_entry,
            "dte_current": self.dte_current,
            "current_premium_net": self.current_premium_net,
            "upl": self.upl,
            "upl_percent": self.upl_percent,
            "net_delta": self.net_delta,
            "net_gamma": self.net_gamma,
            "net_theta": self.net_theta,
            "net_vega": self.net_vega,
            "iv_avg": self.iv_avg,
            "iv_entry": self.iv_entry,
            "legs": [leg.to_dict() for leg in self.legs],
            "decision": self.decision.to_dict() if self.decision else None,
            "snapshot_timestamp": self.snapshot_timestamp.isoformat(),
        }


# =============================================================================
# Execution Result Model
# =============================================================================

@dataclass
class ExecutionResult:
    """
    Result of order execution.

    Attributes:
        success: Whether execution was successful
        action_taken: Action taken (CLOSED_MARKET, ROLLED, HEDGED, NO_ACTION)
        order_ids: List of IB order IDs
        new_strategy_id: New strategy ID (for rolls)
        error_message: Error message (if failed)
        execution_timestamp: Timestamp of execution
    """
    success: bool
    action_taken: str
    order_ids: List[str] = field(default_factory=list)
    new_strategy_id: Optional[int] = None
    error_message: Optional[str] = None
    execution_timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "success": self.success,
            "action_taken": self.action_taken,
            "order_ids": self.order_ids,
            "new_strategy_id": self.new_strategy_id,
            "error_message": self.error_message,
            "execution_timestamp": self.execution_timestamp.isoformat(),
        }


# =============================================================================
# Adjustment Log Model
# =============================================================================

@dataclass
class AdjustmentLog:
    """
    Position adjustment log entry.

    Attributes:
        strategy_execution_id: Parent strategy ID
        adjustment_type: Type of adjustment (ROLL_UNTESTED, DELTA_HEDGE, etc.)
        reason: Reason for adjustment
        old_legs: Legs before adjustment (JSON)
        old_premium: Premium before adjustment
        new_legs: Legs after adjustment (JSON, optional)
        new_premium: Premium after adjustment (optional)
        ib_order_ids: IB order IDs
        net_credit: Net credit/debit from adjustment
        outcome: Adjustment outcome
        final_pnl: Final P&L (filled later)
        adjustment_timestamp: Timestamp of adjustment
    """
    strategy_execution_id: int
    adjustment_type: AdjustmentType
    reason: str
    old_legs: str  # JSON
    old_premium: float
    new_legs: Optional[str] = None  # JSON
    new_premium: Optional[float] = None
    ib_order_ids: Optional[str] = None  # Comma-separated
    net_credit: Optional[float] = None
    outcome: Outcome = Outcome.PENDING
    final_pnl: Optional[float] = None
    adjustment_timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "strategy_execution_id": self.strategy_execution_id,
            "adjustment_type": self.adjustment_type.value,
            "reason": self.reason,
            "old_legs": self.old_legs,
            "old_premium": self.old_premium,
            "new_legs": self.new_legs,
            "new_premium": self.new_premium,
            "ib_order_ids": self.ib_order_ids,
            "net_credit": self.net_credit,
            "outcome": self.outcome.value,
            "final_pnl": self.final_pnl,
            "adjustment_timestamp": self.adjustment_timestamp.isoformat(),
        }


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("V5 Caretaker Models")
    print("=" * 70)

    # Test Decision
    decision = Decision(
        action=DecisionAction.CLOSE,
        reason="Take profit at 80%",
        rule="take_profit_80pct",
        urgency=Urgency.NORMAL,
    )
    print(f"\nDecision: {decision.action.value} - {decision.reason}")
    print(f"Immediate: {decision.is_immediate()}")

    # Test LegData
    leg = LegData(
        leg_id=1,
        leg_number=1,
        action="SELL",
        right="CALL",
        strike=455.0,
        expiration="2024-02-15",
        dte=30,
        premium=1.20,
        entry_premium=1.50,
        quantity=1,
        delta=0.25,
        gamma=0.02,
        theta=-0.05,
        vega=0.15,
        iv=0.20,
    )
    print(f"\nLeg: {leg.action} {leg.right} @ {leg.strike}")
    print(f"Notional: ${leg.notional_value:.2f}")

    # Test PositionSnapshot
    snapshot = PositionSnapshot(
        strategy_execution_id=123,
        symbol="SPY",
        strategy_type="IRON_CONDOR",
        entry_date="2024-01-15",
        total_premium_entry=2.50,
        dte_current=30,
        current_premium_net=1.80,
        upl=70.0,
        upl_percent=28.0,
        net_delta=0.15,
        net_gamma=0.05,
        net_theta=5.0,
        net_vega=-0.50,
        iv_avg=0.18,
        legs=[leg],
        decision=decision,
    )
    print(f"\nSnapshot: {snapshot.symbol} {snapshot.strategy_type}")
    print(f"UPL: ${snapshot.upl:.2f} ({snapshot.upl_percent:.1f}%)")
    print(f"Profitable: {snapshot.is_profitable}")
    print(f"Delta Risk: {snapshot.has_excessive_delta()}")

    # Test ExecutionResult
    result = ExecutionResult(
        success=True,
        action_taken="CLOSED_MARKET",
        order_ids=["12345", "12346"],
    )
    print(f"\nExecution: {result.action_taken} - Success: {result.success}")

    print("\n✓ All models created successfully")
