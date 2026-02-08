"""
Psychology Tracker for Paper Trading

Tracks manual overrides, emotional decisions, and rule violations during
paper trading to analyze psychological factors affecting performance.

Key features:
- Track manual overrides of automated signals
- Log emotional decisions (fear/greed)
- Record rule violations with justifications
- Track discipline wins (following rules despite pressure)
- Calculate discipline score (0-100)
- Delta Lake persistence

Usage:
    from v6.paper_trading import PsychologyTracker

    tracker = PsychologyTracker()

    # Record manual override
    tracker.record_manual_override(
        trade_id="abc123",
        action="skip_entry",
        reason="Market felt bearish",
        emotional_state="fearful"
    )

    # Get summary
    summary = tracker.get_override_summary()
    print(f"Discipline Score: {summary['discipline_score']:.0f}/100")
"""

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional, Dict, Any, List

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger

logger = logging.getLogger(__name__)


class EmotionalState(str, Enum):
    """Emotional states during trading decisions."""
    NEUTRAL = "neutral"
    CONFIDENT = "confident"
    FEARFUL = "fearful"
    GREEDY = "greedy"
    ANXIOUS = "anxious"
    CALM = "calm"
    FRUSTRATED = "frustrated"
    EXCITED = "excited"


class OverrideType(str, Enum):
    """Types of manual overrides."""
    SKIP_ENTRY = "skip_entry"  # Didn't enter when signal said BUY
    MANUAL_ENTRY = "manual_entry"  # Entered without signal
    EARLY_EXIT = "early_exit"  # Exited before signal said to
    HOLD_THROUGH_EXIT = "hold_through_exit"  # Didn't exit when signal said to
    ADJUST_POSITION = "adjust_position"  # Manually adjusted size/strikes
    SKIP_EXIT = "skip_exit"  # Didn't exit when signal said to


class RuleViolation(str, Enum):
    """Common trading rule violations."""
    POSITION_SIZE = "position_size"  # Too large/small
    RISK_LIMIT = "risk_limit"  # Exceeded max risk
    CORRELATION = "correlation"  # Too correlated positions
    DTE_RULE = "dte_rule"  # DTE outside acceptable range
    DELTA_LIMIT = "delta_limit"  # Delta exposure too high
    OVERTRADING = "overtrading"  # Too many trades
    REVENGE_TRADE = "revenge_trade"  # Trading after loss


@dataclass
class PsychologyEvent:
    """A psychology-related trading event."""
    timestamp: datetime
    trade_id: str
    event_type: str  # manual_override, emotional_decision, rule_violation, discipline_win
    action: str
    reason: str
    emotional_state: str
    details: Dict[str, Any] = field(default_factory=dict)


class PsychologyTracker:
    """
    Track psychological factors during paper trading.

    Records manual overrides, emotional decisions, and rule violations
    to analyze discipline and its impact on trading performance.

    **Psychology Tracking Schema:**
    - timestamp: When the event occurred
    - trade_id: Associated strategy/trade ID
    - event_type: Type of event (override, emotional, violation, discipline)
    - action: Specific action taken
    - reason: Trader's justification
    - emotional_state: Self-reported emotional state
    - details: Additional context (JSON)

    **Discipline Score:**
    - 0-100 scale
    - Penalizes manual overrides and rule violations
    - Rewards discipline wins
    - Weighted by impact on P&L

    Attributes:
        table_path: Path to Delta Lake table for psychology tracking
    """

    # Event types
    EVENT_MANUAL_OVERRIDE = "manual_override"
    EVENT_EMOTIONAL_DECISION = "emotional_decision"
    EVENT_RULE_VIOLATION = "rule_violation"
    EVENT_DISCIPLINE_WIN = "discipline_win"

    # Scoring weights
    DISCIPLINE_WIN_BONUS = 5
    OVERRIDE_PENALTY = -10
    VIOLATION_PENALTY = -20
    BASE_SCORE = 100

    def __init__(self, table_path: str = "data/lake/psychology_tracking"):
        """
        Initialize psychology tracker.

        Args:
            table_path: Path to Delta Lake table for psychology tracking
        """
        self.table_path = Path(table_path)
        self._ensure_table_exists()

    def _ensure_table_exists(self) -> None:
        """Create Delta Lake table if it doesn't exist."""
        if DeltaTable.is_deltatable(str(self.table_path)):
            return

        # Schema for psychology tracking
        schema = pl.Schema({
            'timestamp': pl.Datetime("us"),
            'trade_id': pl.String,
            'event_type': pl.String,
            'action': pl.String,
            'reason': pl.String,
            'emotional_state': pl.String,
            'details': pl.String,  # JSON
        })

        # Create empty table
        empty_df = pl.DataFrame(schema=schema)
        write_deltalake(
            str(self.table_path),
            empty_df.limit(0),
            mode="overwrite",
        )

        logger.info(f"Created psychology tracking table: {self.table_path}")

    def _record_event(self, event: PsychologyEvent) -> None:
        """Record psychology event to Delta Lake."""
        record = {
            'timestamp': event.timestamp,
            'trade_id': event.trade_id,
            'event_type': event.event_type,
            'action': event.action,
            'reason': event.reason,
            'emotional_state': event.emotional_state,
            'details': json.dumps(event.details) if event.details else None,
        }

        df = pl.DataFrame([record])
        write_deltalake(
            str(self.table_path),
            df,
            mode="append",
        )

    def record_manual_override(
        self,
        trade_id: str,
        action: str,
        reason: str,
        emotional_state: str = EmotionalState.NEUTRAL,
        impact_pnl: Optional[float] = None,
    ) -> None:
        """
        Record when user manually intervenes in trading.

        Args:
            trade_id: Strategy or trade ID
            action: Type of override (skip_entry, manual_exit, etc.)
            reason: User's justification
            emotional_state: User's emotional state
            impact_pnl: Financial impact if known (positive = good decision)
        """
        event = PsychologyEvent(
            timestamp=datetime.now(),
            trade_id=trade_id,
            event_type=self.EVENT_MANUAL_OVERRIDE,
            action=action,
            reason=reason,
            emotional_state=emotional_state,
            details={"impact_pnl": impact_pnl} if impact_pnl is not None else {},
        )

        self._record_event(event)
        logger.info(
            f"[PSYCH] Manual override: {action} for {trade_id} "
            f"(state: {emotional_state}, reason: {reason})"
        )

    def record_emotional_decision(
        self,
        trade_id: str,
        decision: str,
        emotional_trigger: str,
        emotional_state: str,
    ) -> None:
        """
        Record emotional trading decision.

        Args:
            trade_id: Associated trade ID
            decision: Decision made (enter, exit, hold, etc.)
            emotional_trigger: What triggered the emotion (loss, win, news, etc.)
            emotional_state: The emotional state experienced
        """
        event = PsychologyEvent(
            timestamp=datetime.now(),
            trade_id=trade_id,
            event_type=self.EVENT_EMOTIONAL_DECISION,
            action=decision,
            reason=emotional_trigger,
            emotional_state=emotional_state,
            details={},
        )

        self._record_event(event)
        logger.warning(
            f"[PSYCH] Emotional decision: {decision} for {trade_id} "
            f"(trigger: {emotional_trigger}, state: {emotional_state})"
        )

    def record_rule_violation(
        self,
        trade_id: str,
        rule_violated: str,
        justification: str,
        emotional_state: str = EmotionalState.NEUTRAL,
    ) -> None:
        """
        Record when trading rules were broken.

        Args:
            trade_id: Associated trade ID
            rule_violated: Which rule was violated
            justification: User's explanation
            emotional_state: User's emotional state
        """
        event = PsychologyEvent(
            timestamp=datetime.now(),
            trade_id=trade_id,
            event_type=self.EVENT_RULE_VIOLATION,
            action=rule_violated,
            reason=justification,
            emotional_state=emotional_state,
            details={},
        )

        self._record_event(event)
        logger.error(
            f"[PSYCH] Rule violation: {rule_violated} for {trade_id} "
            f"(justification: {justification})"
        )

    def record_discipline_win(
        self,
        trade_id: str,
        difficult_action_taken: str,
        emotional_pressure: str,
    ) -> None:
        """
        Record when user followed rules despite pressure.

        Args:
            trade_id: Associated trade ID
            difficult_action_taken: What the user did (took loss, skipped trade, etc.)
            emotional_pressure: What made it difficult (FOMO, loss aversion, etc.)
        """
        event = PsychologyEvent(
            timestamp=datetime.now(),
            trade_id=trade_id,
            event_type=self.EVENT_DISCIPLINE_WIN,
            action=difficult_action_taken,
            reason=emotional_pressure,
            emotional_state=EmotionalState.CALM,
            details={},
        )

        self._record_event(event)
        logger.info(
            f"[PSYCH] Discipline win: {difficult_action_taken} for {trade_id} "
            f"(pressure: {emotional_pressure})"
        )

    def get_override_summary(self) -> Dict[str, Any]:
        """
        Get summary of overrides and psychology metrics.

        Returns:
            Dict with total_overrides, override_types, emotional_state_distribution,
            most_violated_rules, discipline_score
        """
        df = pl.read_delta(str(self.table_path))

        if df.height == 0:
            return {
                "total_events": 0,
                "total_overrides": 0,
                "total_violations": 0,
                "discipline_wins": 0,
                "override_types": {},
                "emotional_state_distribution": {},
                "most_violated_rules": {},
                "discipline_score": 100,
            }

        # Count by event type
        event_counts = (
            df.group_by("event_type")
            .agg(pl.count("event_type").alias("count"))
            .sort("count", descending=True)
        )

        total_overrides = event_counts.filter(
            pl.col("event_type") == self.EVENT_MANUAL_OVERRIDE
        ).select("count").item() if self.EVENT_MANUAL_OVERRIDE in event_counts["event_type"].to_list() else 0

        total_violations = event_counts.filter(
            pl.col("event_type") == self.EVENT_RULE_VIOLATION
        ).select("count").item() if self.EVENT_RULE_VIOLATION in event_counts["event_type"].to_list() else 0

        discipline_wins = event_counts.filter(
            pl.col("event_type") == self.EVENT_DISCIPLINE_WIN
        ).select("count").item() if self.EVENT_DISCIPLINE_WIN in event_counts["event_type"].to_list() else 0

        # Override types
        override_types = (
            df.filter(pl.col("event_type") == self.EVENT_MANUAL_OVERRIDE)
            .group_by("action")
            .agg(pl.count("action").alias("count"))
            .sort("count", descending=True)
        )
        override_types_dict = dict(zip(
            override_types["action"].to_list(),
            override_types["count"].to_list()
        ))

        # Emotional state distribution
        emotion_dist = (
            df.group_by("emotional_state")
            .agg(pl.count("emotional_state").alias("count"))
            .sort("count", descending=True)
        )
        emotion_dist_dict = dict(zip(
            emotion_dist["emotional_state"].to_list(),
            emotion_dist["count"].to_list()
        ))

        # Most violated rules
        violations = (
            df.filter(pl.col("event_type") == self.EVENT_RULE_VIOLATION)
            .group_by("action")
            .agg(pl.count("action").alias("count"))
            .sort("count", descending=True)
        )
        violations_dict = dict(zip(
            violations["action"].to_list(),
            violations["count"].to_list()
        ))

        # Calculate discipline score
        discipline_score = self._calculate_discipline_score(
            total_overrides,
            total_violations,
            discipline_wins,
        )

        return {
            "total_events": df.height,
            "total_overrides": total_overrides,
            "total_violations": total_violations,
            "discipline_wins": discipline_wins,
            "override_types": override_types_dict,
            "emotional_state_distribution": emotion_dist_dict,
            "most_violated_rules": violations_dict,
            "discipline_score": discipline_score,
        }

    def analyze_discipline_score(self) -> float:
        """
        Calculate 0-100 discipline score based on rule adherence.

        Returns:
            Discipline score (0-100)
        """
        summary = self.get_override_summary()
        return summary["discipline_score"]

    def _calculate_discipline_score(
        self,
        overrides: int,
        violations: int,
        wins: int,
    ) -> float:
        """
        Calculate discipline score.

        Formula:
            BASE_SCORE + (wins * BONUS) + (overrides * PENALTY) + (violations * PENALTY)

        Score is clamped to 0-100 range.

        Args:
            overrides: Number of manual overrides
            violations: Number of rule violations
            wins: Number of discipline wins

        Returns:
            Discipline score (0-100)
        """
        score = (
            self.BASE_SCORE +
            (wins * self.DISCIPLINE_WIN_BONUS) +
            (overrides * self.OVERRIDE_PENALTY) +
            (violations * self.VIOLATION_PENALTY)
        )

        return max(0, min(100, score))

    def get_emotional_triggers(self) -> Dict[str, int]:
        """
        Get frequency of emotional triggers.

        Returns:
            Dict mapping trigger to count
        """
        df = pl.read_delta(str(self.table_path))

        if df.height == 0:
            return {}

        # Get reasons (triggers) for emotional decisions
        emotional = df.filter(
            pl.col("event_type") == self.EVENT_EMOTIONAL_DECISION
        )

        if emotional.height == 0:
            return {}

        triggers = (
            emotional.group_by("reason")
            .agg(pl.count("reason").alias("count"))
            .sort("count", descending=True)
        )

        return dict(zip(triggers["reason"].to_list(), triggers["count"].to_list()))

    def get_recent_events(
        self,
        limit: int = 20,
        event_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get recent psychology events.

        Args:
            limit: Maximum number of events to return
            event_type: Filter by event type (optional)

        Returns:
            List of event dicts
        """
        df = pl.read_delta(str(self.table_path))

        if df.height == 0:
            return []

        # Filter by event type if specified
        if event_type:
            df = df.filter(pl.col("event_type") == event_type)

        # Get recent events
        recent = df.sort("timestamp", descending=True).head(limit)

        # Convert to list of dicts
        events = []
        for row in recent.iter_rows(named=True):
            events.append({
                "timestamp": row["timestamp"],
                "trade_id": row["trade_id"],
                "event_type": row["event_type"],
                "action": row["action"],
                "reason": row["reason"],
                "emotional_state": row["emotional_state"],
            })

        return events


# Convenience functions

def record_override(
    trade_id: str,
    action: str,
    reason: str,
    emotional_state: str = EmotionalState.NEUTRAL,
    table_path: str = "data/lake/psychology_tracking",
) -> None:
    """
    Convenience function to record manual override.

    Args:
        trade_id: Strategy or trade ID
        action: Type of override
        reason: User's justification
        emotional_state: User's emotional state
        table_path: Path to psychology tracking table
    """
    tracker = PsychologyTracker(table_path=table_path)
    tracker.record_manual_override(
        trade_id=trade_id,
        action=action,
        reason=reason,
        emotional_state=emotional_state,
    )


def get_override_summary(
    table_path: str = "data/lake/psychology_tracking",
) -> Dict[str, Any]:
    """
    Convenience function to get override summary.

    Args:
        table_path: Path to psychology tracking table

    Returns:
        Summary dict with all psychology metrics
    """
    tracker = PsychologyTracker(table_path=table_path)
    return tracker.get_override_summary()
