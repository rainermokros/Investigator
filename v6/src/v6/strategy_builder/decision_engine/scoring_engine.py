"""
Scoring & Ranking Engine for Strategy Selection

This module provides the ScoringEngine class that evaluates all applicable
rules and selects the highest-scoring strategy, replacing the first-wins
semantics of the original DecisionEngine.

Key patterns:
- Evaluate ALL applicable rules (not stopped at first match)
- Composite scoring: EV (40%) + Portfolio Fit (25%) + Regime Alignment (20%) + Risk-Adjusted Return (15%)
- Returns ranked list of candidates with scores
- Backward compatible with DecisionEngine

Reference: ../v5/caretaker/decision_engine.py for priority-based evaluation,
but adapted to v6 architecture (async, protocol-based, scoring-based selection).
"""

from dataclasses import dataclass, field
from typing import Any, Optional

from loguru import logger

from v6.strategy_builder.decision_engine.models import Decision, DecisionAction
from v6.strategy_builder.decision_engine.portfolio_risk import PortfolioRisk


@dataclass(slots=True)
class ScoredCandidate:
    """
    A scored strategy candidate.

    Represents a rule that was applicable and scored during evaluation.

    Attributes:
        rule_name: Name of the rule that generated this candidate
        score: Composite score (0-100)
        decision: The decision object with strategy details
        score_breakdown: Individual component scores for analysis
        priority: Rule priority (for tiebreaking)
    """

    rule_name: str
    score: float
    decision: Decision
    score_breakdown: dict[str, float] = field(default_factory=dict)
    priority: int = 99

    def __repr__(self) -> str:
        """Return string representation of scored candidate."""
        return (
            f"ScoredCandidate(rule={self.rule_name}, score={self.score:.2f}, "
            f"action={self.decision.action.value}, "
            f"strategy={self.decision.metadata.get('strategy_type', 'N/A')})"
        )


@dataclass(slots=True)
class RankedDecision:
    """
    Result of scoring engine evaluation.

    Contains all candidates ranked by score, with the highest-scoring
    candidate selected.

    Attributes:
        selected: The highest-scoring candidate (or None if no candidates)
        candidates: All scored candidates, ranked by score (descending)
        rejected: Lower-scoring candidates (for logging/analysis)
        total_evaluated: Total number of rules evaluated
        scoring_method: Method used for scoring (e.g., "composite_v1")
    """

    selected: Optional[ScoredCandidate]
    candidates: list[ScoredCandidate]
    rejected: list[ScoredCandidate] = field(default_factory=list)
    total_evaluated: int = 0
    scoring_method: str = "composite_v1"

    def __repr__(self) -> str:
        """Return string representation of ranked decision."""
        if self.selected:
            return (
                f"RankedDecision(selected={self.selected.rule_name}, "
                f"score={self.selected.score:.2f}, "
                f"candidates={len(self.candidates)})"
            )
        return f"RankedDecision(no candidates, {self.total_evaluated} evaluated)"


class ScoringEngine:
    """
    Evaluate all applicable rules and return highest-scoring strategy.

    **Scoring Factors:**
    - 40%: Expected Value (EV) from backtest data
    - 25%: Portfolio Fit (delta/gamma capacity utilization)
    - 20%: Regime Alignment (how well strategy matches current regime)
    - 15%: Risk-Adjusted Return (Sharpe-like ratio)

    **Behavior:**
    - Evaluates ALL applicable rules (does not stop at first match)
    - Scores each applicable rule using composite scoring
    - Returns highest-scoring strategy
    - Logs all candidates and their scores for analysis

    **Tiebreaking:**
    - If scores are within 1 point, priority wins (lower priority number wins)
    - This preserves priority semantics for close scores while allowing
      higher-priority rules to be overridden by significantly better scores

    Attributes:
        rules: List of rules to evaluate
        portfolio_risk_calc: PortfolioRiskCalculator for portfolio fit scoring
        scoring_weights: Weights for composite scoring
        min_score_threshold: Minimum score to consider (default: 20)

    Example:
        ```python
        from v6.strategy_builder.decision_engine.scoring_engine import ScoringEngine
        from v6.strategy_builder.decision_engine.portfolio_risk import PortfolioRiskCalculator

        portfolio_calc = PortfolioRiskCalculator()
        engine = ScoringEngine(rules, portfolio_calc)

        ranked = await engine.evaluate_and_rank(snapshot, market_data)

        if ranked.selected:
            decision = ranked.selected.decision
            logger.info(f"Selected {decision.rule} with score {ranked.selected.score}")
        ```
    """

    # Default scoring weights (must sum to 1.0)
    DEFAULT_WEIGHTS = {
        "expected_value": 0.40,
        "portfolio_fit": 0.25,
        "regime_alignment": 0.20,
        "risk_adjusted": 0.15,
    }

    def __init__(
        self,
        rules: list,
        portfolio_risk_calc=None,
        scoring_weights: Optional[dict[str, float]] = None,
        min_score_threshold: float = 20.0,
    ):
        """
        Initialize the scoring engine.

        Args:
            rules: List of rules to evaluate (must have evaluate() method)
            portfolio_risk_calc: PortfolioRiskCalculator for portfolio fit scoring
            scoring_weights: Optional custom weights for composite scoring
            min_score_threshold: Minimum score to consider a candidate viable
        """
        self.rules = rules
        self.portfolio_risk_calc = portfolio_risk_calc
        self.scoring_weights = scoring_weights or self.DEFAULT_WEIGHTS.copy()
        self.min_score_threshold = min_score_threshold

        # Validate weights sum to 1.0
        weight_sum = sum(self.scoring_weights.values())
        if abs(weight_sum - 1.0) > 0.01:
            raise ValueError(
                f"Scoring weights must sum to 1.0, got {weight_sum:.3f}"
            )

        logger.debug(
            f"ScoringEngine initialized with {len(rules)} rules, "
            f"min_score_threshold={min_score_threshold}"
        )

    async def evaluate_and_rank(
        self,
        snapshot,
        market_data: Optional[dict] = None,
    ) -> RankedDecision:
        """
        Evaluate all applicable rules and return ranked list.

        Args:
            snapshot: Position snapshot with live Greeks and P&L
            market_data: Optional market data (VIX, IV, underlying, etc.)

        Returns:
            RankedDecision with candidates ranked by score
        """
        candidates: list[ScoredCandidate] = []
        total_evaluated = 0

        # Get portfolio risk for portfolio fit scoring
        portfolio_risk: Optional[PortfolioRisk] = None
        if self.portfolio_risk_calc:
            try:
                portfolio_risk = await self.portfolio_risk_calc.calculate_portfolio_risk()
            except Exception as e:
                logger.warning(f"Failed to calculate portfolio risk: {e}")

        # Evaluate ALL rules (not stopped at first match)
        for rule in self.rules:
            total_evaluated += 1
            try:
                # Check if rule is applicable
                decision = await rule.evaluate(snapshot, market_data)

                if decision is not None and decision.action == DecisionAction.ENTER:
                    # Rule is applicable, calculate score
                    score, breakdown = await self._calculate_score(
                        rule=rule,
                        decision=decision,
                        snapshot=snapshot,
                        market_data=market_data or {},
                        portfolio_risk=portfolio_risk,
                    )

                    candidate = ScoredCandidate(
                        rule_name=rule.name,
                        score=score,
                        decision=decision,
                        score_breakdown=breakdown,
                        priority=getattr(rule, "priority", 99),
                    )
                    candidates.append(candidate)

                    logger.debug(
                        f"Candidate {rule.name}: score={score:.2f} "
                        f"(EV={breakdown.get('expected_value', 0):.1f}, "
                        f"fit={breakdown.get('portfolio_fit', 0):.1f}, "
                        f"regime={breakdown.get('regime_alignment', 0):.1f}, "
                        f"risk={breakdown.get('risk_adjusted', 0):.1f})"
                    )

            except Exception as e:
                # Log error but continue evaluating other rules
                logger.error(f"Error evaluating rule {getattr(rule, 'name', 'unknown')}: {e}")
                continue

        # Sort candidates by score (descending), then by priority (ascending)
        candidates.sort(
            key=lambda c: (c.score, -c.priority),  # Higher score wins, then lower priority
            reverse=True,
        )

        # Separate selected from rejected
        selected: Optional[ScoredCandidate] = None
        rejected: list[ScoredCandidate] = []

        if candidates:
            # Select highest-scoring candidate above threshold
            top_candidate = candidates[0]
            if top_candidate.score >= self.min_score_threshold:
                selected = top_candidate
                rejected = candidates[1:]
            else:
                # All candidates below threshold
                rejected = candidates

        return RankedDecision(
            selected=selected,
            candidates=candidates,
            rejected=rejected,
            total_evaluated=total_evaluated,
            scoring_method="composite_v1",
        )

    async def _calculate_score(
        self,
        rule: Any,
        decision: Decision,
        snapshot: Any,
        market_data: dict,
        portfolio_risk: Optional[PortfolioRisk],
    ) -> tuple[float, dict[str, float]]:
        """
        Calculate composite score for a candidate.

        Args:
            rule: The rule being evaluated
            decision: The decision returned by the rule
            snapshot: Position snapshot
            market_data: Market data dict
            portfolio_risk: Portfolio risk assessment

        Returns:
            Tuple of (total_score, score_breakdown)
        """
        # Import scoring functions
        from v6.strategy_builder.decision_engine.scoring_functions import (
            calculate_expected_value,
            calculate_portfolio_fit,
            calculate_regime_alignment,
            calculate_risk_adjusted_return,
        )

        # Get strategy type from decision metadata
        strategy_type = decision.metadata.get("strategy_type", "unknown")

        # Calculate component scores
        ev_score = await calculate_expected_value(
            strategy_type=strategy_type,
            regime=market_data.get("outlook", "neutral"),
            dte=market_data.get("dte", 30),
            iv_rank=market_data.get("iv_rank", 50.0),
        )

        # Get position Greeks for portfolio fit
        position_delta = decision.metadata.get("delta", 0.0)
        position_gamma = decision.metadata.get("gamma", 0.0)

        fit_score = await calculate_portfolio_fit(
            position_delta=position_delta,
            position_gamma=position_gamma,
            portfolio_risk=portfolio_risk,
        )

        regime_score = await calculate_regime_alignment(
            strategy_type=strategy_type,
            current_regime=market_data.get("outlook", "neutral"),
            iv_rank=market_data.get("iv_rank", 50.0),
            vix=market_data.get("vix", 20.0),
        )

        # Risk-adjusted return (use confidence as proxy if not available)
        confidence = decision.metadata.get("confidence", 0.5)
        risk_score = await calculate_risk_adjusted_return(
            strategy_type=strategy_type,
            confidence=confidence,
            iv_rank=market_data.get("iv_rank", 50.0),
        )

        # Calculate weighted composite score
        total_score = (
            ev_score * self.scoring_weights["expected_value"]
            + fit_score * self.scoring_weights["portfolio_fit"]
            + regime_score * self.scoring_weights["regime_alignment"]
            + risk_score * self.scoring_weights["risk_adjusted"]
        )

        breakdown = {
            "expected_value": ev_score,
            "portfolio_fit": fit_score,
            "regime_alignment": regime_score,
            "risk_adjusted": risk_score,
        }

        return total_score, breakdown

    def get_stats(self) -> dict[str, Any]:
        """
        Get statistics about the scoring engine.

        Returns:
            Dict with engine configuration stats
        """
        return {
            "rule_count": len(self.rules),
            "scoring_weights": self.scoring_weights.copy(),
            "min_score_threshold": self.min_score_threshold,
        }
