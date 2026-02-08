"""
Tests for Go/No-Go Evaluator

Tests the GoNoGoEvaluator class functionality including:
- Go decision when all criteria pass
- No-go decision when criteria fail
- Confidence scoring
- Recommendations generation
- Various edge cases
"""

import pytest
from datetime import date

from v6.paper_trading.go_no_go import (
    GoNoGoEvaluator,
    GoNoGoDecision,
    evaluate_readiness,
    DEFAULT_MIN_TRADES,
    DEFAULT_MIN_SHARPE,
    DEFAULT_MIN_WIN_RATE,
    DEFAULT_MAX_MAX_DD,
)


class TestGoNoGoEvaluator:
    """Test GoNoGoEvaluator functionality."""

    def test_evaluator_initialization(self):
        """Test evaluator initialization with default parameters."""
        evaluator = GoNoGoEvaluator()

        assert evaluator.min_trades == DEFAULT_MIN_TRADES
        assert evaluator.min_sharpe == DEFAULT_MIN_SHARPE
        assert evaluator.min_win_rate == DEFAULT_MIN_WIN_RATE
        assert evaluator.max_max_dd == DEFAULT_MAX_MAX_DD

    def test_evaluator_custom_initialization(self):
        """Test evaluator initialization with custom parameters."""
        evaluator = GoNoGoEvaluator(
            min_trades=50,
            min_sharpe=1.0,
            min_win_rate=0.60,
            max_max_dd=0.10,
        )

        assert evaluator.min_trades == 50
        assert evaluator.min_sharpe == 1.0
        assert evaluator.min_win_rate == 0.60
        assert evaluator.max_max_dd == 0.10

    def test_go_decision_all_pass(self):
        """Test go decision when all quantitative criteria pass."""
        evaluator = GoNoGoEvaluator()

        paper_metrics = {
            "num_trades": 50,  # > 30
            "sharpe": 0.8,  # > 0.5
            "win_rate": 0.60,  # > 0.55
            "max_dd": 0.10,  # < 0.15
            "fill_rate": 0.98,
            "avg_slippage": 0.02,
        }

        decision = evaluator.evaluate_readiness(paper_metrics)

        assert decision.decision is True
        assert decision.confidence > 0.8
        assert len(decision.concerns) == 0
        assert decision.criteria_passed["min_trades"] is True
        assert decision.criteria_passed["min_sharpe"] is True
        assert decision.criteria_passed["min_win_rate"] is True
        assert decision.criteria_passed["max_max_dd"] is True

    def test_no_go_insufficient_trades(self):
        """Test no-go decision when trades below minimum."""
        evaluator = GoNoGoEvaluator()

        paper_metrics = {
            "num_trades": 10,  # < 30
            "sharpe": 0.8,
            "win_rate": 0.60,
            "max_dd": 0.10,
        }

        decision = evaluator.evaluate_readiness(paper_metrics)

        assert decision.decision is False
        assert decision.criteria_passed["min_trades"] is False
        assert any("Insufficient trades" in c for c in decision.concerns)

    def test_no_go_low_sharpe(self):
        """Test no-go decision when Sharpe below minimum."""
        evaluator = GoNoGoEvaluator()

        paper_metrics = {
            "num_trades": 50,
            "sharpe": 0.3,  # < 0.5
            "win_rate": 0.60,
            "max_dd": 0.10,
        }

        decision = evaluator.evaluate_readiness(paper_metrics)

        assert decision.decision is False
        assert decision.criteria_passed["min_sharpe"] is False
        assert any("Sharpe ratio" in c for c in decision.concerns)

    def test_no_go_low_win_rate(self):
        """Test no-go decision when win rate below minimum."""
        evaluator = GoNoGoEvaluator()

        paper_metrics = {
            "num_trades": 50,
            "sharpe": 0.8,
            "win_rate": 0.45,  # < 0.55
            "max_dd": 0.10,
        }

        decision = evaluator.evaluate_readiness(paper_metrics)

        assert decision.decision is False
        assert decision.criteria_passed["min_win_rate"] is False
        assert any("Win rate" in c for c in decision.concerns)

    def test_no_go_high_drawdown(self):
        """Test no-go decision when max drawdown exceeds limit."""
        evaluator = GoNoGoEvaluator()

        paper_metrics = {
            "num_trades": 50,
            "sharpe": 0.8,
            "win_rate": 0.60,
            "max_dd": 0.25,  # > 0.15
        }

        decision = evaluator.evaluate_readiness(paper_metrics)

        assert decision.decision is False
        assert decision.criteria_passed["max_max_dd"] is False
        assert any("drawdown" in c.lower() for c in decision.concerns)

    def test_confidence_scoring(self):
        """Test confidence calculation based on criteria."""
        evaluator = GoNoGoEvaluator()

        # Bare minimum pass
        paper_metrics = {
            "num_trades": 30,  # Exactly minimum
            "sharpe": 0.5,  # Exactly minimum
            "win_rate": 0.55,  # Exactly minimum
            "max_dd": 0.15,  # Exactly at limit
            "fill_rate": 0.95,
            "avg_slippage": 0.02,
        }

        decision = evaluator.evaluate_readiness(paper_metrics)

        # Should pass with good confidence
        assert decision.decision is True
        assert decision.confidence >= 0.6

        # Strong pass
        paper_metrics_strong = {
            "num_trades": 100,
            "sharpe": 1.5,
            "win_rate": 0.70,
            "max_dd": 0.08,
            "fill_rate": 0.99,
            "avg_slippage": 0.01,
        }

        decision_strong = evaluator.evaluate_readiness(paper_metrics_strong)

        # Higher confidence
        assert decision_strong.decision is True
        assert decision_strong.confidence > 0.8

    def test_confidence_scoring_with_backtest_comparison(self):
        """Test confidence scoring includes backtest comparison."""
        evaluator = GoNoGoEvaluator()

        paper_metrics = {
            "num_trades": 50,
            "sharpe": 0.8,
            "win_rate": 0.60,
            "max_dd": 0.10,
        }

        # Paper exceeds backtest
        backtest_comparison = {
            "backtest": {"sharpe": 0.6},
            "paper": {"sharpe": 0.8},
        }

        decision = evaluator.evaluate_readiness(
            paper_metrics,
            backtest_comparison=backtest_comparison,
        )

        # Should have higher confidence due to beating backtest
        assert decision.decision is True
        assert any("exceeds backtest" in r.lower() for r in decision.reasons)

    def test_confidence_scoring_with_psychology(self):
        """Test confidence scoring includes psychology discipline."""
        evaluator = GoNoGoEvaluator()

        paper_metrics = {
            "num_trades": 50,
            "sharpe": 0.8,
            "win_rate": 0.60,
            "max_dd": 0.10,
        }

        # Good discipline
        psychology_summary = {
            "total_overrides": 2,
            "total_events": 50,
            "discipline_score": 90,
        }

        decision = evaluator.evaluate_readiness(
            paper_metrics,
            psychology_summary=psychology_summary,
        )

        assert decision.decision is True
        assert any("discipline" in r.lower() for r in decision.reasons)

        # Poor discipline
        psychology_poor = {
            "total_overrides": 15,
            "total_events": 50,
            "discipline_score": 50,
        }

        decision_poor = evaluator.evaluate_readiness(
            paper_metrics,
            psychology_summary=psychology_poor,
        )

        # Still GO (quantitative passes) but with concerns
        assert decision_poor.decision is True
        assert any("override" in c.lower() for c in decision_poor.concerns)

    def test_recommendations_generation(self):
        """Test recommendations are appropriate for decision."""
        evaluator = GoNoGoEvaluator()

        # GO recommendations
        paper_go = {
            "num_trades": 50,
            "sharpe": 0.8,
            "win_rate": 0.60,
            "max_dd": 0.10,
        }

        decision_go = evaluator.evaluate_readiness(paper_go)

        assert decision_go.decision is True
        assert len(decision_go.recommendations) > 0
        assert any("small position" in r.lower() for r in decision_go.recommendations)

        # NO-GO recommendations
        paper_no_go = {
            "num_trades": 10,  # Too few trades
            "sharpe": 0.8,
            "win_rate": 0.60,
            "max_dd": 0.10,
        }

        decision_no_go = evaluator.evaluate_readiness(paper_no_go)

        assert decision_no_go.decision is False
        assert len(decision_no_go.recommendations) > 0
        assert any("continue paper trading" in r.lower() for r in decision_no_go.recommendations)

    def test_generate_report(self):
        """Test report generation."""
        evaluator = GoNoGoEvaluator()

        paper_metrics = {
            "num_trades": 50,
            "sharpe": 0.8,
            "win_rate": 0.60,
            "max_dd": 0.10,
        }

        decision = evaluator.evaluate_readiness(paper_metrics)
        report = evaluator.generate_report(decision)

        assert "GO/NO-GO DECISION REPORT" in report
        assert "GO - Ready for Live Trading" in report
        assert "CRITERIA PASSED" in report
        assert "RECOMMENDATIONS" in report

    def test_go_no_go_decision_to_dict(self):
        """Test GoNoGoDecision to_dict conversion."""
        decision = GoNoGoDecision(
            decision=True,
            confidence=0.85,
            reasons=["Good Sharpe", "High win rate"],
            concerns=[],
            recommendations=["Start small", "Monitor closely"],
            criteria_passed={
                "min_trades": True,
                "min_sharpe": True,
                "min_win_rate": True,
                "max_max_dd": True,
            },
        )

        result_dict = decision.to_dict()

        assert result_dict["decision"] == "GO"
        assert result_dict["confidence"] == 0.85
        assert result_dict["confidence_pct"] == 85.0
        assert len(result_dict["reasons"]) == 2
        assert len(result_dict["recommendations"]) == 2


class TestConvenienceFunctions:
    """Test convenience functions."""

    def test_evaluate_readiness_function(self):
        """Test evaluate_readiness convenience function."""
        paper_metrics = {
            "num_trades": 50,
            "sharpe": 0.8,
            "win_rate": 0.60,
            "max_dd": 0.10,
        }

        decision = evaluate_readiness(paper_metrics)

        assert isinstance(decision, GoNoGoDecision)
        assert decision.decision is True
