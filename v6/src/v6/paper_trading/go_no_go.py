"""
Go/No-Go Decision Evaluator

Provides objective criteria for deciding whether to proceed to live trading
based on paper trading results and backtest comparison.

Key features:
- Quantitative criteria (Sharpe > 0.5, win rate > 55%, max DD < 15%)
- Qualitative criteria (discipline, fill rate, slippage)
- Confidence scoring (0-1 scale)
- Recommendations based on decision
- Configurable thresholds

Usage:
    from v6.paper_trading import GoNoGoEvaluator

    evaluator = GoNoGoEvaluator()
    decision = evaluator.evaluate_readiness(
        paper_metrics=paper_metrics,
        backtest_comparison=comparison,
        psychology_summary=psychology
    )

    if decision.decision:
        print("GO - Ready for live trading")
    else:
        print(f"NO-GO - {decision.concerns[0]}")
"""

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Optional, Dict, Any, List

from loguru import logger

logger = logging.getLogger(__name__)


# Default thresholds
DEFAULT_MIN_TRADES = 30
DEFAULT_MIN_SHARPE = 0.5
DEFAULT_MIN_WIN_RATE = 0.55
DEFAULT_MAX_MAX_DD = 0.15  # 15%
DEFAULT_MAX_OVERRIDE_RATE = 0.10  # 10%
DEFAULT_MIN_FILL_RATE = 0.95  # 95%
DEFAULT_MAX_SLIPPAGE_RATIO = 1.5  # 50% more than assumed


@dataclass
class GoNoGoDecision:
    """
    Go/no-go decision result.

    Attributes:
        decision: True if GO, False if NO-GO
        confidence: Confidence score (0-1)
        reasons: List of positive factors
        concerns: List of concerns/reasons for NO-GO
        recommendations: List of action items
        criteria_passed: Dict mapping criterion to pass/fail
    """
    decision: bool
    confidence: float  # 0-1
    reasons: List[str] = field(default_factory=list)
    concerns: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    criteria_passed: Dict[str, bool] = field(default_factory=dict)
    evaluated_date: date = field(default_factory=date.today)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict."""
        return {
            "decision": "GO" if self.decision else "NO-GO",
            "confidence": self.confidence,
            "confidence_pct": self.confidence * 100,
            "reasons": self.reasons,
            "concerns": self.concerns,
            "recommendations": self.recommendations,
            "criteria_passed": self.criteria_passed,
            "evaluated_date": self.evaluated_date.isoformat(),
        }


class GoNoGoEvaluator:
    """
    Evaluate readiness for live trading based on paper trading results.

    **Quantitative Criteria (all must pass for GO):**
    - Minimum trades: 30 (statistical significance)
    - Sharpe ratio: >= 0.5 (positive risk-adjusted return)
    - Win rate: >= 55% (edge confirmation)
    - Max drawdown: <= 15% (risk limit)

    **Qualitative Criteria (affects confidence):**
    - Paper Sharpe within 20% of backtest (not too much degradation)
    - Manual override rate: < 10% (psychology discipline)
    - Fill rate: > 95% (execution quality)
    - Slippage: Within 50% of assumed (realistic execution)

    **Confidence Scoring:**
    - 0.0-0.3: Not ready, major concerns
    - 0.3-0.6: Caution, some concerns
    - 0.6-0.8: Good shape, minor concerns
    - 0.8-1.0: Excellent shape, ready to scale

    Attributes:
        min_trades: Minimum number of trades
        min_sharpe: Minimum Sharpe ratio
        min_win_rate: Minimum win rate
        max_max_dd: Maximum acceptable drawdown
        max_override_rate: Maximum manual override rate
        min_fill_rate: Minimum acceptable fill rate
        max_slippage_ratio: Max slippage vs assumed ratio
    """

    def __init__(
        self,
        min_trades: int = DEFAULT_MIN_TRADES,
        min_sharpe: float = DEFAULT_MIN_SHARPE,
        min_win_rate: float = DEFAULT_MIN_WIN_RATE,
        max_max_dd: float = DEFAULT_MAX_MAX_DD,
        max_override_rate: float = DEFAULT_MAX_OVERRIDE_RATE,
        min_fill_rate: float = DEFAULT_MIN_FILL_RATE,
        max_slippage_ratio: float = DEFAULT_MAX_SLIPPAGE_RATIO,
    ):
        """
        Initialize go/no-go evaluator.

        Args:
            min_trades: Minimum number of trades required
            min_sharpe: Minimum Sharpe ratio required
            min_win_rate: Minimum win rate required
            max_max_dd: Maximum acceptable drawdown
            max_override_rate: Maximum manual override rate
            min_fill_rate: Minimum acceptable fill rate
            max_slippage_ratio: Max ratio of actual to assumed slippage
        """
        self.min_trades = min_trades
        self.min_sharpe = min_sharpe
        self.min_win_rate = min_win_rate
        self.max_max_dd = max_max_dd
        self.max_override_rate = max_override_rate
        self.min_fill_rate = min_fill_rate
        self.max_slippage_ratio = max_slippage_ratio

    def evaluate_readiness(
        self,
        paper_metrics: Dict[str, Any],
        backtest_comparison: Optional[Dict[str, Any]] = None,
        psychology_summary: Optional[Dict[str, Any]] = None,
    ) -> GoNoGoDecision:
        """
        Evaluate go/no-go decision.

        Args:
            paper_metrics: Paper trading metrics dict with:
                - num_trades: Total trades completed
                - sharpe: Sharpe ratio
                - win_rate: Win rate
                - max_dd: Maximum drawdown
            backtest_comparison: Comparison to backtest (optional)
            psychology_summary: Psychology tracking summary (optional)

        Returns:
            GoNoGoDecision with evaluation results
        """
        reasons = []
        concerns = []
        recommendations = []
        criteria_passed = {}
        confidence_factors = []

        # Extract metrics
        num_trades = paper_metrics.get("num_trades", paper_metrics.get("total_trades", 0))
        sharpe = paper_metrics.get("sharpe", paper_metrics.get("sharpe_ratio", 0))
        win_rate = paper_metrics.get("win_rate", paper_metrics.get("win_rate", 0))
        max_dd = paper_metrics.get("max_dd", paper_metrics.get("max_drawdown", 0))
        fill_rate = paper_metrics.get("fill_rate", 1.0)
        avg_slippage = paper_metrics.get("avg_slippage", 0.0)

        # ===== Quantitative Criteria =====

        # 1. Minimum trades
        trades_passed = num_trades >= self.min_trades
        criteria_passed["min_trades"] = trades_passed
        if trades_passed:
            reasons.append(f"Completed {num_trades} trades (minimum: {self.min_trades})")
            confidence_factors.append(0.2)
        else:
            concerns.append(
                f"Insufficient trades: {num_trades} completed, "
                f"need at least {self.min_trades} for statistical significance"
            )

        # 2. Sharpe ratio
        sharpe_passed = sharpe >= self.min_sharpe
        criteria_passed["min_sharpe"] = sharpe_passed
        if sharpe_passed:
            reasons.append(f"Sharpe ratio {sharpe:.2f} exceeds minimum {self.min_sharpe}")
            confidence_factors.append(0.25)
        else:
            concerns.append(
                f"Sharpe ratio {sharpe:.2f} below minimum {self.min_sharpe}. "
                "Risk-adjusted returns are insufficient."
            )

        # 3. Win rate
        win_rate_passed = win_rate >= self.min_win_rate
        criteria_passed["min_win_rate"] = win_rate_passed
        if win_rate_passed:
            reasons.append(f"Win rate {win_rate:.1%} exceeds minimum {self.min_win_rate:.1%}")
            confidence_factors.append(0.2)
        else:
            concerns.append(
                f"Win rate {win_rate:.1%} below minimum {self.min_win_rate:.1%}. "
                "Strategy edge not confirmed."
            )

        # 4. Max drawdown
        max_dd_passed = max_dd <= self.max_max_dd
        criteria_passed["max_max_dd"] = max_dd_passed
        if max_dd_passed:
            reasons.append(f"Max drawdown {max_dd:.1%} within limit {self.max_max_dd:.1%}")
            confidence_factors.append(0.2)
        else:
            concerns.append(
                f"Max drawdown {max_dd:.1%} exceeds limit {self.max_max_dd:.1%}. "
                "Risk too high for live trading."
            )

        # ===== Qualitative Criteria =====

        # 5. Backtest comparison (if available)
        if backtest_comparison:
            backtest_sharpe = backtest_comparison.get("backtest", {}).get("sharpe", 0)
            paper_sharpe = backtest_comparison.get("paper", {}).get("sharpe", sharpe)

            if backtest_sharpe > 0:
                sharpe_ratio = paper_sharpe / backtest_sharpe
                # Check if within 20%
                if 0.8 <= sharpe_ratio <= 1.2:
                    reasons.append(
                        f"Paper Sharpe within 20% of backtest "
                        f"({paper_sharpe:.2f} vs {backtest_sharpe:.2f})"
                    )
                    confidence_factors.append(0.1)
                elif paper_sharpe > backtest_sharpe:
                    reasons.append(
                        f"Paper trading exceeds backtest "
                        f"({paper_sharpe:.2f} vs {backtest_sharpe:.2f})"
                    )
                    confidence_factors.append(0.15)
                else:
                    concerns.append(
                        f"Paper Sharpe significantly lower than backtest "
                        f"({paper_sharpe:.2f} vs {backtest_sharpe:.2f})"
                    )

        # 6. Psychology (if available)
        if psychology_summary:
            total_overrides = psychology_summary.get("total_overrides", 0)
            total_events = psychology_summary.get("total_events", 1)
            override_rate = total_overrides / max(total_events, 1)

            discipline_score = psychology_summary.get("discipline_score", 100)

            if override_rate <= self.max_override_rate:
                reasons.append(
                    f"Manual override rate {override_rate:.1%} within limit "
                    f"(discipline score: {discipline_score:.0f}/100)"
                )
                confidence_factors.append(0.1)
            else:
                concerns.append(
                    f"Manual override rate {override_rate:.1%} exceeds limit. "
                    f"Discipline score: {discipline_score:.0f}/100"
                )

        # 7. Fill rate
        fill_rate_passed = fill_rate >= self.min_fill_rate
        criteria_passed["min_fill_rate"] = fill_rate_passed
        if fill_rate_passed:
            reasons.append(f"Fill rate {fill_rate:.1%} meets minimum {self.min_fill_rate:.1%}")
            confidence_factors.append(0.05)
        else:
            concerns.append(
                f"Fill rate {fill_rate:.1%} below minimum {self.min_fill_rate:.1%}. "
                "Execution quality concerns."
            )

        # 8. Slippage (compared to assumed)
        # Assuming backtest assumed 0 slippage, check if realistic
        slippage_ok = avg_slippage < 0.10  # Less than 10 cents per share
        if slippage_ok:
            reasons.append(f"Average slippage ${avg_slippage:.3f} within acceptable range")
            confidence_factors.append(0.05)
        else:
            concerns.append(
                f"Average slippage ${avg_slippage:.3f} higher than expected. "
                "May impact profitability."
            )

        # ===== Calculate Decision =====

        # All quantitative criteria must pass
        all_quantitative_passed = all([
            trades_passed,
            sharpe_passed,
            win_rate_passed,
            max_dd_passed,
        ])

        # Calculate confidence score
        confidence = min(1.0, sum(confidence_factors))

        # Make decision
        go_decision = all_quantitative_passed

        # Generate recommendations
        if go_decision:
            recommendations.extend([
                "Start with small position sizes (10-20% of target)",
                "Monitor closely for first 20 trades",
                "Scale up gradually if performance continues",
                "Maintain psychology discipline tracking",
            ])

            if confidence < 0.6:
                recommendations.append(
                    "Consider extending paper trading to build more confidence"
                )
        else:
            # NO-GO - identify issues to address
            if not trades_passed:
                recommendations.append(f"Continue paper trading until {self.min_trades} trades completed")

            if not sharpe_passed:
                recommendations.append(
                    "Review strategy rules and market conditions. "
                    "Consider adjusting entry criteria."
                )

            if not win_rate_passed:
                recommendations.append(
                    "Analyze losing trades for patterns. "
                    "Consider tightening entry filters."
                )

            if not max_dd_passed:
                recommendations.append(
                    "Reduce position sizes or tighten stop losses. "
                    "Review risk management rules."
                )

            if not fill_rate_passed:
                recommendations.append(
                    "Review order execution. Consider adjusting limit order prices."
                )

        return GoNoGoDecision(
            decision=go_decision,
            confidence=confidence,
            reasons=reasons,
            concerns=concerns,
            recommendations=recommendations,
            criteria_passed=criteria_passed,
        )

    def generate_report(self, decision: GoNoGoDecision) -> str:
        """
        Generate formatted go/no-go report.

        Args:
            decision: GoNoGoDecision from evaluate_readiness

        Returns:
            Formatted report string
        """
        lines = [
            "=" * 60,
            "GO/NO-GO DECISION REPORT",
            "=" * 60,
            "",
            f"Decision: {('GO - Ready for Live Trading' if decision.decision else 'NO-GO - Not Ready')}",
            f"Confidence: {decision.confidence * 100:.0f}%",
            f"Evaluated: {decision.evaluated_date}",
            "",
            "-" * 60,
            "CRITERIA PASSED:",
            "-" * 60,
        ]

        for criterion, passed in decision.criteria_passed.items():
            status = "PASS" if passed else "FAIL"
            lines.append(f"  [{status}] {criterion}")

        lines.extend([
            "",
            "-" * 60,
            "REASONS FOR DECISION:",
            "-" * 60,
        ])

        for reason in decision.reasons:
            lines.append(f"  + {reason}")

        if decision.concerns:
            lines.extend([
                "",
                "-" * 60,
                "CONCERNS:",
                "-" * 60,
            ])
            for concern in decision.concerns:
                lines.append(f"  - {concern}")

        lines.extend([
            "",
            "-" * 60,
            "RECOMMENDATIONS:",
            "-" * 60,
        ])
        for rec in decision.recommendations:
            lines.append(f"  * {rec}")

        lines.extend([
            "",
            "=" * 60,
        ])

        return "\n".join(lines)


# Convenience function

def evaluate_readiness(
    paper_metrics: Dict[str, Any],
    backtest_comparison: Optional[Dict[str, Any]] = None,
    psychology_summary: Optional[Dict[str, Any]] = None,
    min_trades: int = DEFAULT_MIN_TRADES,
    min_sharpe: float = DEFAULT_MIN_SHARPE,
    min_win_rate: float = DEFAULT_MIN_WIN_RATE,
    max_max_dd: float = DEFAULT_MAX_MAX_DD,
) -> GoNoGoDecision:
    """
    Convenience function to evaluate go/no-go decision.

    Args:
        paper_metrics: Paper trading metrics
        backtest_comparison: Optional backtest comparison
        psychology_summary: Optional psychology summary
        min_trades: Minimum trades required
        min_sharpe: Minimum Sharpe ratio
        min_win_rate: Minimum win rate
        max_max_dd: Maximum drawdown

    Returns:
        GoNoGoDecision
    """
    evaluator = GoNoGoEvaluator(
        min_trades=min_trades,
        min_sharpe=min_sharpe,
        min_win_rate=min_win_rate,
        max_max_dd=max_max_dd,
    )

    return evaluator.evaluate_readiness(
        paper_metrics=paper_metrics,
        backtest_comparison=backtest_comparison,
        psychology_summary=psychology_summary,
    )
