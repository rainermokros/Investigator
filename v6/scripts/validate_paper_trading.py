#!/usr/bin/env python3
"""
Paper Trading Validation CLI Script

Command-line interface for running paper trading validation and
generating go/no-go decision reports.

Usage:
    python v6/scripts/validate_paper_trading.py --min-trades 30
    python v6/scripts/validate_paper_trading.py --output-format json
    python v6/scripts/validate_paper_trading.py --min-sharpe 0.5 --min-win-rate 0.55

Features:
- Load paper trading metrics from PaperMetricsTracker
- Load backtest baseline from BacktestResultsTable
- Run comparison using BacktestComparator
- Evaluate go/no-go using GoNoGoEvaluator
- Generate formatted report (text, JSON, HTML)
- Exit with 0 (GO) or 1 (NO-GO)
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Dict, Any, Optional

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from loguru import logger

from v6.risk_manager.performance_tracker.paper_metrics import PaperMetricsTracker
from v6.backtesting.storage import BacktestResultsTable
from v6.paper_trading import (
    BacktestComparator,
    GoNoGoEvaluator,
    PsychologyTracker,
)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Validate paper trading performance and generate go/no-go decision",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    # Quantitative criteria
    parser.add_argument(
        "--min-trades",
        type=int,
        default=30,
        help="Minimum number of trades required",
    )
    parser.add_argument(
        "--min-sharpe",
        type=float,
        default=0.5,
        help="Minimum Sharpe ratio required",
    )
    parser.add_argument(
        "--min-win-rate",
        type=float,
        default=0.55,
        help="Minimum win rate required (0-1)",
    )
    parser.add_argument(
        "--max-drawdown",
        type=float,
        default=0.15,
        help="Maximum acceptable drawdown (0-1)",
    )

    # Qualitative criteria
    parser.add_argument(
        "--max-override-rate",
        type=float,
        default=0.10,
        help="Maximum manual override rate (0-1)",
    )
    parser.add_argument(
        "--min-fill-rate",
        type=float,
        default=0.95,
        help="Minimum acceptable fill rate (0-1)",
    )

    # Output options
    parser.add_argument(
        "--output-format",
        type=str,
        choices=["text", "json", "html"],
        default="text",
        help="Output format for report",
    )
    parser.add_argument(
        "--output-file",
        type=str,
        default=None,
        help="Write report to file instead of stdout",
    )

    # Backtest comparison
    parser.add_argument(
        "--strategy-type",
        type=str,
        default=None,
        help="Filter backtests by strategy type",
    )
    parser.add_argument(
        "--symbol",
        type=str,
        default=None,
        help="Filter backtests by symbol",
    )

    return parser.parse_args()


def load_paper_metrics() -> Dict[str, Any]:
    """Load paper trading metrics."""
    logger.info("Loading paper trading metrics...")

    tracker = PaperMetricsTracker()

    # Get basic metrics
    trade_summary = tracker.get_trade_summary()
    sharpe = tracker.get_sharpe_ratio()
    max_dd = tracker.get_max_drawdown()

    # Calculate total return from equity curve
    equity_curve = tracker.get_equity_curve()
    total_return = 0.0
    if equity_curve.height > 0:
        final_equity = equity_curve["equity"][-1]
        # Assuming $5k starting capital
        total_return = final_equity / 5000 - 1

    # Handle case where avg_winning_pnl or avg_losing_pnl might be None
    avg_winning_pnl = trade_summary.get("avg_winning_pnl") or 0
    avg_losing_pnl = trade_summary.get("avg_losing_pnl") or 0
    profit_factor = (
        avg_winning_pnl / abs(avg_losing_pnl)
        if avg_losing_pnl and avg_losing_pnl != 0 else 0
    )

    metrics = {
        "num_trades": trade_summary["total_trades"],
        "sharpe": sharpe,
        "win_rate": trade_summary["win_rate"],
        "max_dd": max_dd["max_drawdown"],
        "total_return": total_return,
        "avg_pnl": trade_summary["avg_pnl"],
        "profit_factor": profit_factor,
    }

    logger.info(f"Loaded {metrics['num_trades']} trades")
    return metrics


def load_backtest_baseline(
    strategy_type: Optional[str] = None,
    symbol: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Load backtest baseline for comparison."""
    logger.info("Loading backtest baseline...")

    try:
        table = BacktestResultsTable()
        df = table.load_backtest_history(
            strategy_type=strategy_type,
            symbol=symbol,
        )

        if df.height == 0:
            logger.warning("No backtest baseline found")
            return None

        # Get most recent
        row = df.row(0, named=True)

        baseline = {
            "total_return": row["total_return"],
            "sharpe": row["sharpe_ratio"],
            "win_rate": row["win_rate"],
            "max_dd": row["max_drawdown"],
            "profit_factor": row["profit_factor"],
            "num_trades": row["num_trades"],
            "backtest_id": row["backtest_id"],
        }

        logger.info(f"Loaded backtest {baseline['backtest_id']}")
        return baseline

    except Exception as e:
        logger.error(f"Failed to load backtest baseline: {e}")
        return None


def load_psychology_summary() -> Dict[str, Any]:
    """Load psychology tracking summary."""
    logger.info("Loading psychology tracking...")

    try:
        tracker = PsychologyTracker()
        summary = tracker.get_override_summary()
        return summary
    except Exception as e:
        logger.warning(f"Could not load psychology data: {e}")
        return {}


def run_comparison(
    paper_metrics: Dict[str, Any],
    backtest_baseline: Optional[Dict[str, Any]],
    strategy_type: Optional[str] = None,
    symbol: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Run paper vs backtest comparison."""
    if backtest_baseline is None:
        return None

    logger.info("Running paper vs backtest comparison...")

    comparator = BacktestComparator()
    comparison = comparator.generate_comparison_report(
        strategy_type=strategy_type,
        symbol=symbol,
    )

    return comparison.to_dict() if comparison else None


def evaluate_go_no_go(
    args: argparse.Namespace,
    paper_metrics: Dict[str, Any],
    comparison: Optional[Dict[str, Any]] = None,
    psychology_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate go/no-go decision."""
    logger.info("Evaluating go/no-go decision...")

    evaluator = GoNoGoEvaluator(
        min_trades=args.min_trades,
        min_sharpe=args.min_sharpe,
        min_win_rate=args.min_win_rate,
        max_max_dd=args.max_drawdown,
        max_override_rate=args.max_override_rate,
        min_fill_rate=args.min_fill_rate,
    )

    decision = evaluator.evaluate_readiness(
        paper_metrics=paper_metrics,
        backtest_comparison=comparison,
        psychology_summary=psychology_summary,
    )

    return decision.to_dict()


def generate_validation_report(
    args: argparse.Namespace,
    paper_metrics: Dict[str, Any],
    backtest_baseline: Optional[Dict[str, Any]],
    comparison: Optional[Dict[str, Any]],
    psychology_summary: Dict[str, Any],
    decision: Dict[str, Any],
) -> str:
    """Generate formatted validation report."""
    lines = [
        "=" * 70,
        "PAPER TRADING VALIDATION REPORT",
        "=" * 70,
        "",
        f"Generated: {date.today().isoformat()}",
        "",
        "-" * 70,
        "EXECUTIVE SUMMARY",
        "-" * 70,
        "",
        f"Decision: {decision['decision'].upper()}",
        f"Confidence: {decision['confidence_pct']:.0f}%",
        "",
    ]

    # Quantitative metrics
    lines.extend([
        "-" * 70,
        "QUANTITATIVE METRICS",
        "-" * 70,
        "",
        f"Total Trades:     {paper_metrics['num_trades']} (minimum: {args.min_trades})",
        f"Sharpe Ratio:     {paper_metrics['sharpe']:.2f} (minimum: {args.min_sharpe})",
        f"Win Rate:         {paper_metrics['win_rate']:.1%} (minimum: {args.min_win_rate:.1%})",
        f"Max Drawdown:     {paper_metrics['max_dd']:.1%} (maximum: {args.max_drawdown:.1%})",
        f"Total Return:     {paper_metrics['total_return']:+.1%}",
        f"Profit Factor:    {paper_metrics['profit_factor']:.2f}",
        "",
    ])

    # Paper vs backtest comparison
    if backtest_baseline and comparison:
        lines.extend([
            "-" * 70,
            "PAPER TRADING VS BACKTEST",
            "-" * 70,
            "",
            f"{'Metric':<20} {'Paper':<12} {'Backtest':<12} {'Delta':<12}",
            "-" * 70,
        ])

        metrics_to_compare = [
            ("Sharpe Ratio", "sharpe", "sharpe"),
            ("Win Rate", "win_rate", "win_rate"),
            ("Max Drawdown", "max_dd", "max_drawdown"),
            ("Total Return", "total_return", "total_return"),
        ]

        for label, paper_key, backtest_key in metrics_to_compare:
            paper_val = paper_metrics.get(paper_key, 0)
            backtest_val = backtest_baseline.get(backtest_key, 0)
            delta = paper_val - backtest_val

            # Format based on type
            if "rate" in paper_key or "dd" in paper_key:
                paper_str = f"{paper_val:.1%}"
                backtest_str = f"{backtest_val:.1%}"
                delta_str = f"{delta:+.1%}"
            else:
                paper_str = f"{paper_val:.2f}"
                backtest_str = f"{backtest_val:.2f}"
                delta_str = f"{delta:+.2f}"

            lines.append(f"{label:<20} {paper_str:<12} {backtest_str:<12} {delta_str:<12}")

        lines.append("")

        # Deviations
        deviations = comparison.get("assessment", {}).get("deviations", [])
        if deviations:
            lines.extend([
                "Significant Deviations (>20%):",
            ])
            for dev in deviations:
                lines.append(f"  - {dev}")
            lines.append("")

    # Psychology assessment
    if psychology_summary and psychology_summary.get("total_events", 0) > 0:
        lines.extend([
            "-" * 70,
            "PSYCHOLOGY ASSESSMENT",
            "-" * 70,
            "",
            f"Total Events:      {psychology_summary['total_events']}",
            f"Manual Overrides:  {psychology_summary['total_overrides']}",
            f"Rule Violations:   {psychology_summary['total_violations']}",
            f"Discipline Wins:   {psychology_summary['discipline_wins']}",
            f"Discipline Score:  {psychology_summary['discipline_score']:.0f}/100",
            "",
        ])

    # Criteria results
    lines.extend([
        "-" * 70,
        "GO/NO-GO CRITERIA",
        "-" * 70,
        "",
    ])

    for criterion, passed in decision["criteria_passed"].items():
        status = "PASS" if passed else "FAIL"
        lines.append(f"  [{status}] {criterion}")

    lines.append("")

    # Reasons and concerns
    if decision["reasons"]:
        lines.extend([
            "-" * 70,
            "POSITIVE FACTORS",
            "-" * 70,
            "",
        ])
        for reason in decision["reasons"]:
            lines.append(f"  + {reason}")
        lines.append("")

    if decision["concerns"]:
        lines.extend([
            "-" * 70,
            "CONCERNS",
            "-" * 70,
            "",
        ])
        for concern in decision["concerns"]:
            lines.append(f"  - {concern}")
        lines.append("")

    # Recommendations
    lines.extend([
        "-" * 70,
        "RECOMMENDATIONS",
        "-" * 70,
        "",
    ])
    for rec in decision["recommendations"]:
        lines.append(f"  * {rec}")

    lines.extend([
        "",
        "=" * 70,
    ])

    return "\n".join(lines)


def generate_json_report(
    paper_metrics: Dict[str, Any],
    backtest_baseline: Optional[Dict[str, Any]],
    comparison: Optional[Dict[str, Any]],
    psychology_summary: Dict[str, Any],
    decision: Dict[str, Any],
) -> str:
    """Generate JSON format report."""
    report = {
        "generated_date": date.today().isoformat(),
        "decision": decision["decision"],
        "confidence": decision["confidence"],
        "paper_metrics": paper_metrics,
        "backtest_baseline": backtest_baseline,
        "comparison": comparison,
        "psychology": psychology_summary,
        "criteria_passed": decision["criteria_passed"],
        "reasons": decision["reasons"],
        "concerns": decision["concerns"],
        "recommendations": decision["recommendations"],
    }

    return json.dumps(report, indent=2)


def generate_html_report(
    paper_metrics: Dict[str, Any],
    backtest_baseline: Optional[Dict[str, Any]],
    comparison: Optional[Dict[str, Any]],
    psychology_summary: Dict[str, Any],
    decision: Dict[str, Any],
) -> str:
    """Generate HTML format report."""
    decision_color = "#28a745" if decision["decision"] == "GO" else "#dc3545"
    decision_icon = "✓" if decision["decision"] == "GO" else "✗"

    html = f"""
<!DOCTYPE html>
<html>
<head>
    <title>Paper Trading Validation Report</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; }}
        h1 {{ color: #333; }}
        h2 {{ color: #666; border-bottom: 2px solid #ddd; padding-bottom: 10px; }}
        .decision {{ font-size: 24px; font-weight: bold; color: {decision_color}; }}
        .metrics {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; }}
        .metric {{ background: #f8f9fa; padding: 15px; border-radius: 5px; }}
        .metric-label {{ font-size: 12px; color: #666; }}
        .metric-value {{ font-size: 24px; font-weight: bold; }}
        .pass {{ color: #28a745; }}
        .fail {{ color: #dc3545; }}
        .reason {{ padding: 5px 0; }}
        .concern {{ padding: 5px 0; color: #dc3545; }}
        .recommendation {{ padding: 5px 0; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th, td {{ padding: 10px; text-align: left; border-bottom: 1px solid #ddd; }}
        th {{ background: #f8f9fa; }}
    </style>
</head>
<body>
    <h1>Paper Trading Validation Report</h1>
    <p>Generated: {date.today().isoformat()}</p>

    <h2>Executive Summary</h2>
    <div class="decision">{decision_icon} {decision['decision']} - Confidence: {decision['confidence_pct']:.0f}%</div>

    <h2>Quantitative Metrics</h2>
    <div class="metrics">
        <div class="metric">
            <div class="metric-label">Total Trades</div>
            <div class="metric-value">{paper_metrics['num_trades']}</div>
        </div>
        <div class="metric">
            <div class="metric-label">Sharpe Ratio</div>
            <div class="metric-value">{paper_metrics['sharpe']:.2f}</div>
        </div>
        <div class="metric">
            <div class="metric-label">Win Rate</div>
            <div class="metric-value">{paper_metrics['win_rate']:.1%}</div>
        </div>
        <div class="metric">
            <div class="metric-label">Max Drawdown</div>
            <div class="metric-value">{paper_metrics['max_dd']:.1%}</div>
        </div>
        <div class="metric">
            <div class="metric-label">Total Return</div>
            <div class="metric-value">{paper_metrics['total_return']:+.1%}</div>
        </div>
        <div class="metric">
            <div class="metric-label">Profit Factor</div>
            <div class="metric-value">{paper_metrics['profit_factor']:.2f}</div>
        </div>
    </div>

    <h2>Go/No-Go Criteria</h2>
    <table>
        <tr><th>Criterion</th><th>Result</th></tr>
"""

    for criterion, passed in decision["criteria_passed"].items():
        status_class = "pass" if passed else "fail"
        status_text = "PASS" if passed else "FAIL"
        html += f'        <tr><td>{criterion}</td><td class="{status_class}">{status_text}</td></tr>\n'

    html += """    </table>

    <h2>Recommendations</h2>
"""

    for rec in decision["recommendations"]:
        html += f'    <div class="recommendation">* {rec}</div>\n'

    html += """
</body>
</html>
"""

    return html


def main() -> int:
    """Main entry point."""
    args = parse_args()

    # Load data
    paper_metrics = load_paper_metrics()
    backtest_baseline = load_backtest_baseline(args.strategy_type, args.symbol)
    psychology_summary = load_psychology_summary()

    # Run comparison
    comparison = None
    if backtest_baseline:
        comparison = run_comparison(
            paper_metrics,
            backtest_baseline,
            args.strategy_type,
            args.symbol,
        )

    # Evaluate go/no-go
    decision = evaluate_go_no_go(
        args,
        paper_metrics,
        comparison,
        psychology_summary,
    )

    # Generate report
    if args.output_format == "text":
        report = generate_validation_report(
            args,
            paper_metrics,
            backtest_baseline,
            comparison,
            psychology_summary,
            decision,
        )
    elif args.output_format == "json":
        report = generate_json_report(
            paper_metrics,
            backtest_baseline,
            comparison,
            psychology_summary,
            decision,
        )
    else:  # html
        report = generate_html_report(
            paper_metrics,
            backtest_baseline,
            comparison,
            psychology_summary,
            decision,
        )

    # Output report
    if args.output_file:
        with open(args.output_file, "w") as f:
            f.write(report)
        logger.info(f"Report written to {args.output_file}")
    else:
        print(report)

    # Exit with appropriate code
    return 0 if decision["decision"] == "GO" else 1


if __name__ == "__main__":
    sys.exit(main())
