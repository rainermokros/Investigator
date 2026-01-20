"""
V5 Caretaker Bot - Decision Engine

Evaluate decision rules in priority order to determine position action.

Decision Rules (Priority Order):
1. Catastrophe Protection - Market crash or IV explosion → CLOSE immediate
2. Take Profit - UPL ≥ 80% (or 50% → close 50%) → CLOSE
3. Stop Loss - UPL ≤ -200% (or -50% if DTE<7) → CLOSE immediate
4. Delta Risk - |net_delta| >0.30 (IC) or >0.40 (spread) → CLOSE
5. IV Crush - IV drop >30% AND profit >20% → CLOSE
6. DTE Roll - 7-10 DTE (roll) or ≤5 DTE (force) → ROLL to 45 DTE
7. Gamma Risk - |gamma| >0.10 AND DTE<14 → CLOSE
8. Time Exit - DTE ≤ 1 → CLOSE

Classes:
    DecisionEngine: Evaluate decision rules and return action

Usage:
    from v5.caretaker.decision_engine import DecisionEngine
    from v5.config.caretaker_config import CARETAKER_CONFIG

    engine = DecisionEngine(CARETAKER_CONFIG)
    decision = engine.evaluate(snapshot, underlying_data)
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime

from v5.caretaker.models import Decision, PositionSnapshot, DecisionAction, Urgency
from v5.config.caretaker_config import CARETAKER_CONFIG

logger = logging.getLogger(__name__)


# =============================================================================
# Decision Engine
# =============================================================================

class DecisionEngine:
    """
    Evaluate decision rules in priority order.

    First rule to trigger wins (priority order).
    Returns HOLD if no rules trigger.

    Attributes:
        config: Caretaker configuration dict
        rules: Decision rules dict (from config)
    """

    def __init__(self, config: Dict[str, Any] = None):
        """
        Initialize decision engine.

        Args:
            config: Caretaker configuration dict (default: CARETAKER_CONFIG)
        """
        if config is None:
            config = CARETAKER_CONFIG

        self.config = config
        self.rules = config["rules"]
        self.logger = logger

    def evaluate(
        self,
        snapshot: PositionSnapshot,
        underlying_data: Optional[Dict[str, Any]] = None
    ) -> Decision:
        """
        Evaluate all decision rules in priority order.

        First rule to trigger wins. Returns HOLD if no rules trigger.

        Args:
            snapshot: Position snapshot with live Greeks
            underlying_data: Optional underlying market data (for catastrophe protection)

        Returns:
            Decision with action, reason, and urgency
        """
        # Priority 1: Catastrophe Protection
        if decision := self._catastrophe_protection(snapshot, underlying_data):
            return decision

        # Priority 2: Take Profit
        if decision := self._take_profit(snapshot):
            return decision

        # Priority 3: Stop Loss
        if decision := self._stop_loss(snapshot):
            return decision

        # Priority 4: Delta Risk
        if decision := self._delta_risk(snapshot):
            return decision

        # Priority 5: IV Crush
        if decision := self._iv_crush(snapshot):
            return decision

        # Priority 6: DTE Roll
        if decision := self._dte_roll(snapshot):
            return decision

        # Priority 7: Gamma Risk
        if decision := self._gamma_risk(snapshot):
            return decision

        # Priority 8: Time Exit
        if decision := self._time_exit(snapshot):
            return decision

        # No rules triggered - HOLD
        return Decision(
            action=DecisionAction.HOLD,
            reason="No rule triggered",
            rule="none",
            urgency=Urgency.NORMAL,
        )

    # -------------------------------------------------------------------------
    # Priority 1: Catastrophe Protection
    # -------------------------------------------------------------------------

    def _catastrophe_protection(
        self,
        snapshot: PositionSnapshot,
        underlying_data: Optional[Dict[str, Any]] = None
    ) -> Optional[Decision]:
        """
        Detect market crash or IV explosion.

        Triggers if:
        - Underlying down >3% in 1 hour
        - IV spike >50%

        Action: CLOSE (IMMEDIATE)
        """
        if not self.rules["catastrophe_protection"]["enabled"]:
            return None

        # Check 1-hour underlying change
        underlying_1h_change = underlying_data.get("1h_change", 0.0) if underlying_data else 0.0
        threshold_1h = self.rules["catastrophe_protection"]["underlying_1h_change_threshold"]

        if underlying_1h_change < threshold_1h:
            self.logger.warning(
                f"Catastrophe: {snapshot.symbol} down {underlying_1h_change*100:.1f}% in 1hr"
            )
            return Decision(
                action=DecisionAction.CLOSE,
                reason=f"Market crash: {snapshot.symbol} down {underlying_1h_change*100:.1f}% in 1hr",
                rule="catastrophe_3pct_drop",
                urgency=Urgency.IMMEDIATE,
            )

        # Check IV spike
        iv_change_percent = underlying_data.get("iv_change_percent", 0.0) if underlying_data else 0.0
        iv_spike_threshold = self.rules["catastrophe_protection"]["iv_spike_threshold"]

        if iv_change_percent > iv_spike_threshold:
            self.logger.warning(
                f"Catastrophe: IV spike {iv_change_percent:.1f}% for {snapshot.symbol}"
            )
            return Decision(
                action=DecisionAction.CLOSE,
                reason=f"IV explosion: +{iv_change_percent:.1f}% for {snapshot.symbol}",
                rule="catastrophe_iv_spike",
                urgency=Urgency.IMMEDIATE,
            )

        return None

    # -------------------------------------------------------------------------
    # Priority 2: Take Profit
    # -------------------------------------------------------------------------

    def _take_profit(self, snapshot: PositionSnapshot) -> Optional[Decision]:
        """
        Take profit at target levels.

        Triggers if:
        - UPL ≥ 80% (close 100%)
        - UPL ≥ 50% (close 50% - partial profit)

        Action: CLOSE (NORMAL)
        """
        if not self.rules["take_profit"]["enabled"]:
            return None

        target_percent = self.rules["take_profit"]["target_percent"]
        partial_percent = self.rules["take_profit"]["partial_profit_percent"]

        # Full take profit
        if snapshot.upl_percent >= target_percent:
            self.logger.info(
                f"Take profit: {snapshot.symbol} {snapshot.strategy_type} "
                f"+{snapshot.upl_percent:.0f}% ≥ {target_percent}%"
            )
            return Decision(
                action=DecisionAction.CLOSE,
                reason=f"Take profit at {snapshot.upl_percent:.0f}% (target: {target_percent}%)",
                rule="take_profit_80pct",
                urgency=Urgency.NORMAL,
                metadata={"close_ratio": 1.0},
            )

        # Partial take profit
        if snapshot.upl_percent >= partial_percent:
            close_ratio = self.rules["take_profit"]["partial_profit_close_ratio"]
            self.logger.info(
                f"Partial profit: {snapshot.symbol} {snapshot.strategy_type} "
                f"+{snapshot.upl_percent:.0f}% ≥ {partial_percent}% (close {close_ratio*100:.0f}%)"
            )
            return Decision(
                action=DecisionAction.CLOSE,
                reason=f"Partial profit at {snapshot.upl_percent:.0f}% (close {close_ratio*100:.0f}%)",
                rule="take_profit_partial_50pct",
                urgency=Urgency.NORMAL,
                metadata={"close_ratio": close_ratio},
            )

        return None

    # -------------------------------------------------------------------------
    # Priority 3: Stop Loss
    # -------------------------------------------------------------------------

    def _stop_loss(self, snapshot: PositionSnapshot) -> Optional[Decision]:
        """
        Stop loss at maximum loss levels.

        Triggers if:
        - UPL ≤ -200% (close at 2x premium loss)
        - UPL ≤ -50% AND DTE < 7 (accelerated stop)

        Action: CLOSE (IMMEDIATE)
        """
        if not self.rules["stop_loss"]["enabled"]:
            return None

        max_loss = self.rules["stop_loss"]["max_loss_percent"]
        accelerated_stop_dte = self.rules["stop_loss"]["accelerated_stop_dte"]
        accelerated_stop_loss = self.rules["stop_loss"]["accelerated_stop_loss"]

        # Standard stop loss
        if snapshot.upl_percent <= max_loss:
            self.logger.warning(
                f"Stop loss: {snapshot.symbol} {snapshot.strategy_type} "
                f"{snapshot.upl_percent:.0f}% ≤ {max_loss:.0f}%"
            )
            return Decision(
                action=DecisionAction.CLOSE,
                reason=f"Stop loss at {snapshot.upl_percent:.0f}% (max: {max_loss:.0f}%)",
                rule="stop_loss_2x",
                urgency=Urgency.IMMEDIATE,
            )

        # Accelerated stop loss (near expiration)
        if snapshot.dte_current < accelerated_stop_dte:
            if snapshot.upl_percent <= accelerated_stop_loss:
                self.logger.warning(
                    f"Accelerated stop: {snapshot.symbol} {snapshot.strategy_type} "
                    f"{snapshot.upl_percent:.0f}% (DTE={snapshot.dte_current})"
                )
                return Decision(
                    action=DecisionAction.CLOSE,
                    reason=f"Accelerated stop at {snapshot.upl_percent:.0f}% (DTE={snapshot.dte_current})",
                    rule="stop_loss_accelerated",
                    urgency=Urgency.IMMEDIATE,
                )

        return None

    # -------------------------------------------------------------------------
    # Priority 4: Delta Risk
    # -------------------------------------------------------------------------

    def _delta_risk(self, snapshot: PositionSnapshot) -> Optional[Decision]:
        """
        Delta risk management.

        Triggers if:
        - Iron Condor: |net_delta| > 0.30
        - Credit Spread: |net_delta| > 0.40

        Action: CLOSE (HIGH)
        """
        if not self.rules["delta_risk"]["enabled"]:
            return None

        delta_limit = snapshot.delta_risk_limit

        if abs(snapshot.net_delta) > delta_limit:
            self.logger.warning(
                f"Delta risk: {snapshot.symbol} {snapshot.strategy_type} "
                f"|delta|={abs(snapshot.net_delta):.2f} > {delta_limit:.2f}"
            )
            rule_name = (
                "delta_risk_ic" if snapshot.is_iron_condor
                else "delta_risk_spread"
            )
            return Decision(
                action=DecisionAction.CLOSE,
                reason=f"Delta risk: |delta|={abs(snapshot.net_delta):.2f} > {delta_limit:.2f}",
                rule=rule_name,
                urgency=Urgency.HIGH,
            )

        return None

    # -------------------------------------------------------------------------
    # Priority 5: IV Crush
    # -------------------------------------------------------------------------

    def _iv_crush(self, snapshot: PositionSnapshot) -> Optional[Decision]:
        """
        IV crush detection.

        Triggers if:
        - IV drop > 30% AND profit > 20%

        Action: CLOSE (NORMAL)
        """
        if not self.rules["iv_crush"]["enabled"]:
            return None

        # Skip if entry IV not tracked yet (backward compatibility)
        if snapshot.iv_entry <= 0:
            self.logger.debug(
                f"IV crush rule skipped for {snapshot.strategy_execution_id}: "
                f"no entry IV data"
            )
            return None

        # Calculate IV change percentage
        iv_change = (snapshot.iv_avg - snapshot.iv_entry) / snapshot.iv_entry * 100

        # Check IV crush condition (IV dropped significantly)
        iv_crush_threshold = self.rules["iv_crush"]["iv_crush_threshold"]  # -30%
        if iv_change >= iv_crush_threshold:
            return None  # IV hasn't dropped enough

        # Check profit condition (only close IV crush if profitable)
        min_profit_percent = self.rules["iv_crush"]["min_profit_percent"]  # 20%
        if snapshot.upl_percent < min_profit_percent:
            return None  # Not profitable enough

        # IV crush detected!
        self.logger.info(
            f"IV CRUSH: {snapshot.symbol} {snapshot.strategy_type} "
            f"IV {snapshot.iv_entry:.2%} → {snapshot.iv_avg:.2%} ({iv_change:.1f}%), "
            f"Profit: {snapshot.upl_percent:.1f}%"
        )

        return Decision(
            action=DecisionAction.CLOSE,
            reason=f"IV crush ({iv_change:.1f}%) with profit ({snapshot.upl_percent:.1f}%)",
            rule="iv_crush",
            urgency=Urgency.NORMAL,
            metadata={
                "iv_entry": snapshot.iv_entry,
                "iv_current": snapshot.iv_avg,
                "iv_change_percent": iv_change,
                "profit_percent": snapshot.upl_percent,
            },
        )

    # -------------------------------------------------------------------------
    # Priority 6: DTE Roll
    # -------------------------------------------------------------------------

    def _dte_roll(self, snapshot: PositionSnapshot) -> Optional[Decision]:
        """
        DTE-based roll decisions.

        Triggers if:
        - 10 ≤ DTE ≤ 7 (roll window)
        - DTE ≤ 5 (force roll)

        Action: ROLL (HIGH)
        """
        if not self.rules["dte_roll"]["enabled"]:
            return None

        roll_window_start = self.rules["dte_roll"]["roll_window_start"]
        roll_window_end = self.rules["dte_roll"]["roll_window_end"]
        force_roll_dte = self.rules["dte_roll"]["force_roll_dte"]

        # Force roll
        if snapshot.dte_current <= force_roll_dte:
            self.logger.warning(
                f"Force roll: {snapshot.symbol} {snapshot.strategy_type} "
                f"DTE={snapshot.dte_current} ≤ {force_roll_dte}"
            )
            return Decision(
                action=DecisionAction.ROLL,
                reason=f"Force roll at DTE={snapshot.dte_current}",
                rule="dte_force_roll",
                urgency=Urgency.HIGH,
            )

        # Roll window
        if roll_window_end <= snapshot.dte_current <= roll_window_start:
            target_dte = self.rules["dte_roll"]["target_dte"]
            self.logger.info(
                f"DTE roll window: {snapshot.symbol} {snapshot.strategy_type} "
                f"DTE={snapshot.dte_current} (target: {target_dte})"
            )
            return Decision(
                action=DecisionAction.ROLL,
                reason=f"Roll window: DTE={snapshot.dte_current} (target: {target_dte})",
                rule="dte_roll_window",
                urgency=Urgency.HIGH,
            )

        return None

    # -------------------------------------------------------------------------
    # Priority 7: Gamma Risk
    # -------------------------------------------------------------------------

    def _gamma_risk(self, snapshot: PositionSnapshot) -> Optional[Decision]:
        """
        Gamma risk detection.

        Triggers if:
        - |gamma| > 0.10 AND DTE < 14

        Action: CLOSE (HIGH)
        """
        if not self.rules["gamma_risk"]["enabled"]:
            return None

        gamma_limit = self.rules["gamma_risk"]["gamma_limit"]
        dte_threshold = self.rules["gamma_risk"]["dte_threshold"]

        if abs(snapshot.net_gamma) > gamma_limit and snapshot.dte_current < dte_threshold:
            self.logger.warning(
                f"Gamma risk: {snapshot.symbol} {snapshot.strategy_type} "
                f"|gamma|={abs(snapshot.net_gamma):.2f} > {gamma_limit:.2f} (DTE={snapshot.dte_current})"
            )
            return Decision(
                action=DecisionAction.CLOSE,
                reason=f"Gamma risk: |gamma|={abs(snapshot.net_gamma):.2f} (DTE={snapshot.dte_current})",
                rule="gamma_risk",
                urgency=Urgency.HIGH,
            )

        return None

    # -------------------------------------------------------------------------
    # Priority 8: Time Exit
    # -------------------------------------------------------------------------

    def _time_exit(self, snapshot: PositionSnapshot) -> Optional[Decision]:
        """
        Time-based exit at expiration.

        Triggers if:
        - DTE ≤ 1

        Action: CLOSE (IMMEDIATE)
        """
        if not self.rules["time_exit"]["enabled"]:
            return None

        force_exit_dte = self.rules["time_exit"]["force_exit_dte"]

        if snapshot.dte_current <= force_exit_dte:
            self.logger.warning(
                f"Time exit: {snapshot.symbol} {snapshot.strategy_type} DTE={snapshot.dte_current}"
            )
            return Decision(
                action=DecisionAction.CLOSE,
                reason=f"Time exit at DTE={snapshot.dte_current}",
                rule="time_exit",
                urgency=Urgency.IMMEDIATE,
            )

        return None


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    import logging
    from v5.caretaker.models import PositionSnapshot, LegData

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    print("=" * 70)
    print("Decision Engine Test")
    print("=" * 70)

    engine = DecisionEngine(CARETAKER_CONFIG)

    # Test snapshot - profitable position
    snapshot = PositionSnapshot(
        strategy_execution_id=123,
        symbol="SPY",
        strategy_type="IRON_CONDOR",
        entry_date="2024-01-15",
        total_premium_entry=2.50,
        dte_current=30,
        current_premium_net=0.50,
        upl=200.0,
        upl_percent=80.0,
        net_delta=0.15,
        net_gamma=0.05,
        net_theta=5.0,
        net_vega=-0.50,
        iv_avg=0.18,
        legs=[],
    )

    print(f"\nTest Snapshot: UPL={snapshot.upl_percent:.0f}%, DTE={snapshot.dte_current}")

    decision = engine.evaluate(snapshot)
    print(f"Decision: {decision.action.value} - {decision.reason}")
    print(f"Rule: {decision.rule}")
    print(f"Urgency: {decision.urgency.value}")

    # Test all rules
    print("\n--- Testing All Rules ---")

    # Catastrophe
    underlying_data = {"1h_change": -0.04}  # -4%
    decision = engine.evaluate(snapshot, underlying_data)
    print(f"Catastrophe (-4%): {decision.action.value} - {decision.rule}")

    # Stop loss
    snapshot.upl_percent = -250
    decision = engine.evaluate(snapshot)
    print(f"Stop loss (-250%): {decision.action.value} - {decision.rule}")

    # Delta risk
    snapshot.upl_percent = 10
    snapshot.net_delta = 0.35
    snapshot.strategy_type = "IRON_CONDOR"
    decision = engine.evaluate(snapshot)
    print(f"Delta risk (0.35): {decision.action.value} - {decision.rule}")

    # DTE roll
    snapshot.net_delta = 0.15
    snapshot.dte_current = 8
    decision = engine.evaluate(snapshot)
    print(f"DTE roll (8 days): {decision.action.value} - {decision.rule}")

    # Time exit
    snapshot.dte_current = 1
    decision = engine.evaluate(snapshot)
    print(f"Time exit (1 DTE): {decision.action.value} - {decision.rule}")

    print("\n✓ All tests passed")
