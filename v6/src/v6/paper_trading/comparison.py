"""
Backtest Comparator for Paper Trading

Compares paper trading results against backtest baselines to identify
performance deviations and validate backtest assumptions.

Key features:
- Load backtest results from Delta Lake
- Load paper trades from PaperMetricsTracker
- Calculate deltas for all key metrics
- Identify significant deviations (>20% difference)
- Generate comparison reports
- Calculate confidence intervals from Monte Carlo results

Usage:
    from v6.paper_trading import BacktestComparator

    comparator = BacktestComparator()
    report = comparator.generate_comparison_report()

    # Check for deviations
    deviations = comparator.identify_deviations()
    for metric, deviation in deviations.items():
        print(f"{metric}: {deviation['paper']} vs {deviation['backtest']}")
"""

import json
import logging
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

import numpy as np
import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger

from v6.backtesting.storage import BacktestResultsTable
from v6.risk_manager.performance_tracker.paper_metrics import PaperMetricsTracker

logger = logging.getLogger(__name__)


@dataclass
class ComparisonResult:
    """Result of paper vs backtest comparison."""
    # Metrics
    paper_sharpe: float = 0.0
    backtest_sharpe: float = 0.0
    sharpe_delta: float = 0.0
    sharpe_deviation: float = 0.0  # % difference

    paper_win_rate: float = 0.0
    backtest_win_rate: float = 0.0
    win_rate_delta: float = 0.0
    win_rate_deviation: float = 0.0

    paper_max_dd: float = 0.0
    backtest_max_dd: float = 0.0
    max_dd_delta: float = 0.0
    max_dd_deviation: float = 0.0

    paper_return: float = 0.0
    backtest_return: float = 0.0
    return_delta: float = 0.0
    return_deviation: float = 0.0

    # Execution quality
    fill_rate: float = 0.0
    avg_slippage: float = 0.0
    assumed_fill_rate: float = 1.0  # Backtests assume 100% fills
    assumed_slippage: float = 0.0  # Varies by model

    # Trades
    paper_trades: int = 0
    backtest_trades: int = 0

    # Assessment
    overall_assessment: str = "within_expected_range"
    deviations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict."""
        return {
            "sharpe": {
                "paper": self.paper_sharpe,
                "backtest": self.backtest_sharpe,
                "delta": self.sharpe_delta,
                "deviation_pct": self.sharpe_deviation * 100,
            },
            "win_rate": {
                "paper": self.paper_win_rate,
                "backtest": self.backtest_win_rate,
                "delta": self.win_rate_delta,
                "deviation_pct": self.win_rate_deviation * 100,
            },
            "max_drawdown": {
                "paper": self.paper_max_dd,
                "backtest": self.backtest_max_dd,
                "delta": self.max_dd_delta,
                "deviation_pct": self.max_dd_deviation * 100,
            },
            "total_return": {
                "paper": self.paper_return,
                "backtest": self.backtest_return,
                "delta": self.return_delta,
                "deviation_pct": self.return_deviation * 100,
            },
            "execution": {
                "fill_rate": self.fill_rate,
                "avg_slippage": self.avg_slippage,
                "assumed_fill_rate": self.assumed_fill_rate,
                "assumed_slippage": self.assumed_slippage,
            },
            "trades": {
                "paper": self.paper_trades,
                "backtest": self.backtest_trades,
            },
            "assessment": {
                "overall": self.overall_assessment,
                "deviations": self.deviations,
            },
        }


class BacktestComparator:
    """
    Compare paper trading results to backtest baselines.

    Loads historical backtest results and current paper trading performance,
    then calculates deltas and identifies significant deviations.

    **Comparison Metrics:**
    - Sharpe ratio: Risk-adjusted return
    - Win rate: Percentage of profitable trades
    - Max drawdown: Largest peak-to-trough decline
    - Total return: Overall profitability
    - Fill rate: Order execution quality
    - Slippage: Price execution vs expected

    **Deviation Threshold:**
    - 20% difference is considered significant
    - Flags metrics that deviate beyond expectations

    Attributes:
        backtest_path: Path to backtest results Delta Lake
        paper_trades_path: Path to paper trades Delta Lake
        deviation_threshold: % difference to flag as deviation (default 0.20)
    """

    DEFAULT_DEVIATION_THRESHOLD = 0.20  # 20%

    def __init__(
        self,
        backtest_path: str = "data/lake/backtest_results",
        paper_trades_path: str = "data/lake/paper_trades",
        deviation_threshold: float = DEFAULT_DEVIATION_THRESHOLD,
    ):
        """
        Initialize backtest comparator.

        Args:
            backtest_path: Path to backtest results Delta Lake
            paper_trades_path: Path to paper trades Delta Lake
            deviation_threshold: % difference to flag as deviation
        """
        self.backtest_path = Path(backtest_path)
        self.paper_trades_path = Path(paper_trades_path)
        self.deviation_threshold = deviation_threshold

        # Initialize tables
        self.backtest_table = BacktestResultsTable(table_path=str(backtest_path))
        self.paper_tracker = PaperMetricsTracker(table_path=str(paper_trades_path))

    def load_backtest_results(
        self,
        strategy_type: Optional[str] = None,
        symbol: Optional[str] = None,
        most_recent: bool = True,
    ) -> Optional[Dict[str, Any]]:
        """
        Load backtest results for comparison.

        Args:
            strategy_type: Filter by strategy type
            symbol: Filter by symbol
            most_recent: If True, load only most recent backtest

        Returns:
            Backtest results dict or None if not found
        """
        try:
            df = self.backtest_table.load_backtest_history(
                strategy_type=strategy_type,
                symbol=symbol,
            )

            if df.height == 0:
                logger.warning("No backtest results found")
                return None

            if most_recent:
                # Get most recent backtest
                row = df.row(0, named=True)

                # Parse Monte Carlo results if available
                mc_results = None
                if row["monte_carlo_results"]:
                    mc_results = json.loads(row["monte_carlo_results"])

                return {
                    "total_return": row["total_return"],
                    "sharpe_ratio": row["sharpe_ratio"],
                    "max_drawdown": row["max_drawdown"],
                    "win_rate": row["win_rate"],
                    "profit_factor": row["profit_factor"],
                    "num_trades": row["num_trades"],
                    "monte_carlo": mc_results,
                    "backtest_id": row["backtest_id"],
                }
            else:
                # Return all for aggregate comparison
                return {
                    "data": df.to_dict(as_series=False),
                    "count": len(df),
                }

        except Exception as e:
            logger.error(f"Failed to load backtest results: {e}")
            return None

    def load_paper_trades(self) -> Optional[Dict[str, Any]]:
        """
        Load paper trading results.

        Returns:
            Paper trading metrics dict or None if no trades
        """
        try:
            summary = self.paper_tracker.get_trade_summary()

            if summary["total_trades"] == 0:
                logger.warning("No paper trades found")
                return None

            # Get additional metrics
            sharpe = self.paper_tracker.get_sharpe_ratio()
            max_dd = self.paper_tracker.get_max_drawdown()

            # Calculate total return from equity curve
            equity_curve = self.paper_tracker.get_equity_curve()
            total_return = 0.0
            if equity_curve.height > 0:
                final_equity = equity_curve["equity"][-1]
                total_return = final_equity / 5000 - 1  # Assuming $5k capital

            return {
                "total_trades": summary["total_trades"],
                "winning_trades": summary["winning_trades"],
                "losing_trades": summary["losing_trades"],
                "win_rate": summary["win_rate"],
                "avg_pnl": summary["avg_pnl"],
                "avg_winning_pnl": summary["avg_winning_pnl"],
                "avg_losing_pnl": summary["avg_losing_pnl"],
                "sharpe_ratio": sharpe,
                "max_drawdown": max_dd["max_drawdown"],
                "total_return": total_return,
            }

        except Exception as e:
            logger.error(f"Failed to load paper trades: {e}")
            return None

    def calculate_deltas(
        self,
        paper_metrics: Dict[str, Any],
        backtest_metrics: Dict[str, Any],
    ) -> Dict[str, float]:
        """
        Calculate deltas between paper and backtest metrics.

        Args:
            paper_metrics: Paper trading metrics dict
            backtest_metrics: Backtest metrics dict

        Returns:
            Dict with metric deltas (paper - backtest)
        """
        return {
            "sharpe_delta": paper_metrics.get("sharpe_ratio", 0) - backtest_metrics.get("sharpe_ratio", 0),
            "win_rate_delta": paper_metrics.get("win_rate", 0) - backtest_metrics.get("win_rate", 0),
            "drawdown_delta": paper_metrics.get("max_drawdown", 0) - backtest_metrics.get("max_drawdown", 0),
            "return_delta": paper_metrics.get("total_return", 0) - backtest_metrics.get("total_return", 0),
        }

    def generate_comparison_report(
        self,
        strategy_type: Optional[str] = None,
        symbol: Optional[str] = None,
    ) -> Optional[ComparisonResult]:
        """
        Generate comprehensive comparison report.

        Args:
            strategy_type: Filter by strategy type
            symbol: Filter by symbol

        Returns:
            ComparisonResult with all metrics and assessment
        """
        # Load data
        backtest = self.load_backtest_results(strategy_type, symbol)
        paper = self.load_paper_trades()

        if backtest is None:
            logger.warning("No backtest data available for comparison")
            return None

        if paper is None:
            logger.warning("No paper trading data available for comparison")
            return None

        # Extract metrics
        paper_sharpe = paper.get("sharpe_ratio", 0)
        backtest_sharpe = backtest.get("sharpe_ratio", 0)
        sharpe_delta = paper_sharpe - backtest_sharpe

        paper_win_rate = paper.get("win_rate", 0)
        backtest_win_rate = backtest.get("win_rate", 0)
        win_rate_delta = paper_win_rate - backtest_win_rate

        paper_max_dd = paper.get("max_drawdown", 0)
        backtest_max_dd = backtest.get("max_drawdown", 0)
        max_dd_delta = paper_max_dd - backtest_max_dd

        paper_return = paper.get("total_return", 0)
        backtest_return = backtest.get("total_return", 0)
        return_delta = paper_return - backtest_return

        # Calculate deviations (avoid division by zero)
        sharpe_deviation = (
            abs(sharpe_delta / backtest_sharpe) if backtest_sharpe != 0 else 0
        )
        win_rate_deviation = (
            abs(win_rate_delta / backtest_win_rate) if backtest_win_rate != 0 else 0
        )
        max_dd_deviation = (
            abs(max_dd_delta / backtest_max_dd) if backtest_max_dd != 0 else 0
        )
        return_deviation = (
            abs(return_delta / backtest_return) if backtest_return != 0 else 0
        )

        # Identify deviations
        deviations = []
        if sharpe_deviation > self.deviation_threshold:
            deviations.append("sharpe")
        if win_rate_deviation > self.deviation_threshold:
            deviations.append("win_rate")
        if max_dd_deviation > self.deviation_threshold:
            deviations.append("max_drawdown")
        if return_deviation > self.deviation_threshold:
            deviations.append("total_return")

        # Overall assessment
        if len(deviations) == 0:
            overall = "within_expected_range"
        elif paper_sharpe >= backtest_sharpe and paper_return >= backtest_return:
            overall = "better"
        else:
            overall = "worse"

        return ComparisonResult(
            paper_sharpe=paper_sharpe,
            backtest_sharpe=backtest_sharpe,
            sharpe_delta=sharpe_delta,
            sharpe_deviation=sharpe_deviation,
            paper_win_rate=paper_win_rate,
            backtest_win_rate=backtest_win_rate,
            win_rate_delta=win_rate_delta,
            win_rate_deviation=win_rate_deviation,
            paper_max_dd=paper_max_dd,
            backtest_max_dd=backtest_max_dd,
            max_dd_delta=max_dd_delta,
            max_dd_deviation=max_dd_deviation,
            paper_return=paper_return,
            backtest_return=backtest_return,
            return_delta=return_delta,
            return_deviation=return_deviation,
            fill_rate=1.0,  # Would come from orchestrator
            avg_slippage=0.0,  # Would come from orchestrator
            paper_trades=paper.get("total_trades", 0),
            backtest_trades=backtest.get("num_trades", 0),
            overall_assessment=overall,
            deviations=deviations,
        )

    def identify_deviations(
        self,
        comparison: Optional[ComparisonResult] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Identify metrics with significant deviations.

        Args:
            comparison: ComparisonResult from generate_comparison_report

        Returns:
            Dict mapping metric name to deviation details
        """
        if comparison is None:
            comparison = self.generate_comparison_report()

        if comparison is None:
            return {}

        deviations = {}

        for metric in comparison.deviations:
            if metric == "sharpe":
                deviations[metric] = {
                    "paper": comparison.paper_sharpe,
                    "backtest": comparison.backtest_sharpe,
                    "delta": comparison.sharpe_delta,
                    "deviation_pct": comparison.sharpe_deviation * 100,
                }
            elif metric == "win_rate":
                deviations[metric] = {
                    "paper": comparison.paper_win_rate,
                    "backtest": comparison.backtest_win_rate,
                    "delta": comparison.win_rate_delta,
                    "deviation_pct": comparison.win_rate_deviation * 100,
                }
            elif metric == "max_drawdown":
                deviations[metric] = {
                    "paper": comparison.paper_max_dd,
                    "backtest": comparison.backtest_max_dd,
                    "delta": comparison.max_dd_delta,
                    "deviation_pct": comparison.max_dd_deviation * 100,
                }
            elif metric == "total_return":
                deviations[metric] = {
                    "paper": comparison.paper_return,
                    "backtest": comparison.backtest_return,
                    "delta": comparison.return_delta,
                    "deviation_pct": comparison.return_deviation * 100,
                }

        return deviations

    def calculate_confidence_intervals(
        self,
        paper_metrics: Dict[str, Any],
        backtest_metrics: Dict[str, Any],
    ) -> Dict[str, Dict[str, float]]:
        """
        Check if paper results fall within backtest Monte Carlo confidence intervals.

        Args:
            paper_metrics: Paper trading metrics
            backtest_metrics: Backtest metrics (must include monte_carlo data)

        Returns:
            Dict with in_ci boolean for each metric
        """
        mc = backtest_metrics.get("monte_carlo")
        if not mc or "confidence_intervals" not in mc:
            logger.warning("No Monte Carlo confidence intervals available")
            return {}

        ci = mc["confidence_intervals"]
        result = {}

        # Check Sharpe ratio
        if "sharpe_ratio" in ci:
            lower, upper = ci["sharpe_ratio"]
            paper_sharpe = paper_metrics.get("sharpe_ratio", 0)
            result["sharpe_in_ci"] = lower <= paper_sharpe <= upper
            result["sharpe_ci"] = {"lower": lower, "upper": upper, "paper": paper_sharpe}

        # Check total return
        if "total_return" in ci:
            lower, upper = ci["total_return"]
            paper_return = paper_metrics.get("total_return", 0)
            result["return_in_ci"] = lower <= paper_return <= upper
            result["return_ci"] = {"lower": lower, "upper": upper, "paper": paper_return}

        # Check max drawdown
        if "max_drawdown" in ci:
            lower, upper = ci["max_drawdown"]
            paper_dd = paper_metrics.get("max_drawdown", 0)
            result["dd_in_ci"] = lower <= paper_dd <= upper
            result["dd_ci"] = {"lower": lower, "upper": upper, "paper": paper_dd}

        return result


# Convenience functions

def compare_performance(
    strategy_type: Optional[str] = None,
    symbol: Optional[str] = None,
    deviation_threshold: float = 0.20,
) -> Optional[Dict[str, Any]]:
    """
    Convenience function to compare paper vs backtest performance.

    Args:
        strategy_type: Filter by strategy type
        symbol: Filter by symbol
        deviation_threshold: % difference to flag as deviation

    Returns:
        Comparison dict or None
    """
    comparator = BacktestComparator(deviation_threshold=deviation_threshold)
    result = comparator.generate_comparison_report(strategy_type, symbol)

    return result.to_dict() if result else None


def calculate_deltas(
    paper_metrics: Dict[str, Any],
    backtest_metrics: Dict[str, Any],
) -> Dict[str, float]:
    """
    Convenience function to calculate metric deltas.

    Args:
        paper_metrics: Paper trading metrics
        backtest_metrics: Backtest metrics

    Returns:
        Dict with metric deltas
    """
    comparator = BacktestComparator()
    return comparator.calculate_deltas(paper_metrics, backtest_metrics)
