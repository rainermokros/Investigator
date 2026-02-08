"""
Paper Trading Validation Dashboard Page

Displays validation results comparing paper trading to backtest baselines,
along with go/no-go decision criteria and recommendations.

Usage:
    streamlit run src/v6/dashboard/pages/7_validation.py
"""

import streamlit as st
import polars as pl
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, date

from v6.risk_manager.performance_tracker.paper_metrics import PaperMetricsTracker
from v6.backtesting.storage import BacktestResultsTable
from v6.paper_trading import (
    BacktestComparator,
    GoNoGoEvaluator,
    PsychologyTracker,
)


def main():
    """Main validation dashboard page."""
    st.set_page_config(
        page_title="Validation",
        page_icon="✅",
        layout="wide"
    )

    st.title("✅ Paper Trading Validation")
    st.markdown("Compare paper trading results to backtest baselines and evaluate go/no-go decision")

    # Auto-refresh during trading hours
    auto_refresh = st.toggle("Auto-refresh (60s)", value=False)
    if auto_refresh:
        st_autorefresh(interval=60000, key="validation_refresh")

    # ===== Summary Cards =====
    st.markdown("---")
    st.subheader("📊 Validation Summary")

    # Initialize components
    paper_tracker = PaperMetricsTracker()
    comparator = BacktestComparator()
    evaluator = GoNoGoEvaluator()
    psych_tracker = PsychologyTracker()

    # Load data
    try:
        paper_metrics = paper_tracker.get_trade_summary()
        sharpe = paper_tracker.get_sharpe_ratio()
        max_dd = paper_tracker.get_max_drawdown()

        # Get equity curve for total return
        equity_curve = paper_tracker.get_equity_curve()
        total_return = 0.0
        if equity_curve.height > 0:
            final_equity = equity_curve["equity"][-1]
            total_return = final_equity / 5000 - 1

        # Load backtest baseline
        backtest_df = None
        try:
            backtest_table = BacktestResultsTable()
            backtest_df = backtest_table.load_backtest_history()
            if backtest_df.height > 0:
                latest_bt = backtest_df.row(0, named=True)
                bt_sharpe = latest_bt["sharpe_ratio"]
                bt_win_rate = latest_bt["win_rate"]
                bt_max_dd = latest_bt["max_drawdown"]
                bt_return = latest_bt["total_return"]
            else:
                bt_sharpe = bt_win_rate = bt_max_dd = bt_return = None
        except:
            bt_sharpe = bt_win_rate = bt_max_dd = bt_return = None

        # Load psychology
        psych_summary = psych_tracker.get_override_summary()

        # Prepare metrics for evaluation
        metrics_for_eval = {
            "num_trades": paper_metrics["total_trades"],
            "sharpe": sharpe,
            "win_rate": paper_metrics["win_rate"],
            "max_dd": max_dd["max_drawdown"],
            "total_return": total_return,
        }

        # Get go/no-go decision
        comparison = comparator.generate_comparison_report()
        comparison_dict = comparison.to_dict() if comparison else None

        decision = evaluator.evaluate_readiness(
            paper_metrics=metrics_for_eval,
            backtest_comparison=comparison_dict,
            psychology_summary=psych_summary,
        )

        # Display summary cards
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            go_status = "GO" if decision.decision else "NO-GO"
            go_color = "🟢" if decision.decision else "🔴"
            st.metric(
                label="Go/No-Go",
                value=f"{go_color} {go_status}",
                help=f"Confidence: {decision.confidence * 100:.0f}%"
            )

        with col2:
            confidence_pct = decision.confidence * 100
            st.metric(
                label="Confidence",
                value=f"{confidence_pct:.0f}%",
                delta=None,
                help="Confidence in go/no-go decision"
            )

        with col3:
            # Calculate days in validation
            days_in_validation = paper_metrics["total_trades"]  # Simplified
            st.metric(
                label="Total Trades",
                value=f"{paper_metrics['total_trades']}",
                delta=None,
                help=f"Minimum required: 30"
            )

        with col4:
            # Sharpe ratio
            sharpe_color = "✅" if sharpe >= 0.5 else "⚠️"
            st.metric(
                label="Sharpe Ratio",
                value=f"{sharpe:.2f}",
                delta=None,
                help=f"Target: >0.5 {sharpe_color}"
            )

    except Exception as e:
        st.error(f"Failed to load validation data: {e}")
        return

    # ===== Metrics Comparison =====
    st.markdown("---")
    st.subheader("📈 Paper Trading vs Backtest")

    if backtest_df is not None and bt_sharpe is not None:
        # Create comparison table
        comparison_data = {
            "Metric": ["Sharpe Ratio", "Win Rate", "Max Drawdown", "Total Return"],
            "Paper Trading": [
                f"{sharpe:.2f}",
                f"{paper_metrics['win_rate']:.1%}",
                f"{max_dd['max_drawdown']:.1%}",
                f"{total_return:+.1%}",
            ],
            "Backtest": [
                f"{bt_sharpe:.2f}",
                f"{bt_win_rate:.1%}",
                f"{bt_max_dd:.1%}",
                f"{bt_return:+.1%}",
            ],
        }

        # Calculate deltas
        sharpe_delta = sharpe - bt_sharpe
        win_rate_delta = paper_metrics["win_rate"] - bt_win_rate
        dd_delta = max_dd["max_drawdown"] - bt_max_dd
        return_delta = total_return - bt_return

        comparison_data["Delta"] = [
            f"{sharpe_delta:+.2f}",
            f"{win_rate_delta:+.1%}",
            f"{dd_delta:+.1%}",
            f"{return_delta:+.1%}",
        ]

        # Color coding
        def color_delta(val: str, metric_idx: int) -> str:
            """Apply color based on delta."""
            if "+" in val:
                # For sharpe, win_rate, return: green is good
                # For drawdown: green is good (lower is better)
                if metric_idx == 2:  # Max DD
                    return "color: red"
                return "color: green"
            elif "-" in val:
                if metric_idx == 2:  # Max DD
                    return "color: green"
                return "color: red"
            return "color: gray"

        # Display table
        for i, row in enumerate(zip(
            comparison_data["Metric"],
            comparison_data["Paper Trading"],
            comparison_data["Backtest"],
            comparison_data["Delta"],
        )):
            col1, col2, col3, col4 = st.columns([2, 2, 2, 2])
            col1.write(row[0])
            col2.write(row[1])
            col3.write(row[2])
            if "+" in row[3]:
                col4.markdown(f"**:green[{row[3]}]**")
            elif "-" in row[3]:
                col4.markdown(f"**:red[{row[3]}]**")
            else:
                col4.write(row[3])
    else:
        st.info("No backtest baseline available for comparison")

    # ===== Equity Curves =====
    st.markdown("---")
    st.subheader("📊 Equity Curve Comparison")

    if equity_curve.height > 0 and backtest_df is not None:
        # Convert paper equity to pandas
        paper_df = equity_curve.to_pandas()

        fig = go.Figure()

        # Paper trading equity
        fig.add_trace(
            go.Scatter(
                x=paper_df["date"],
                y=paper_df["equity"],
                mode="lines",
                name="Paper Trading",
                line=dict(color="#2E86AB", width=2),
            )
        )

        # Add zero line
        fig.add_hline(y=0, line_dash="dash", line_color="gray")

        # Add Monte Carlo bands if available
        if latest_bt.get("monte_carlo_results"):
            import json
            mc = json.loads(latest_bt["monte_carlo_results"])
            if "confidence_intervals" in mc:
                ci = mc["confidence_intervals"]
                if "total_return" in ci:
                    # Add bands as shaded area
                    fig.add_hrect(
                        y0=ci["total_return"][0] * 5000,
                        y1=ci["total_return"][1] * 5000,
                        fillcolor="green",
                        opacity=0.1,
                        line_width=0,
                        annotation_text="95% CI (Backtest)"
                    )

        fig.update_layout(
            title="Paper Trading Equity vs Backtest Expectations",
            xaxis_title="Date",
            yaxis_title="Cumulative P&L ($)",
            hovermode="x unified",
            height=400,
        )

        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No equity curve data available")

    # ===== Go/No-Go Criteria Checklist =====
    st.markdown("---")
    st.subheader("✅ Go/No-Go Criteria")

    criteria_cols = st.columns(2)

    with criteria_cols[0]:
        st.markdown("**Quantitative Criteria (all must pass):**")
        for criterion, passed in decision.criteria_passed.items():
            icon = "✅" if passed else "❌"
            st.markdown(f"{icon} {criterion}")

    with criteria_cols[1]:
        st.markdown("**Qualitative Indicators:**")

        # Psychology
        if psych_summary and psych_summary["total_events"] > 0:
            override_rate = (
                psych_summary["total_overrides"] /
                max(psych_summary["total_events"], 1)
            )
            icon = "✅" if override_rate < 0.10 else "⚠️"
            st.markdown(f"{icon} Override Rate: {override_rate:.1%} (target: <10%)")

            discipline = psych_summary["discipline_score"]
            icon = "✅" if discipline >= 70 else "⚠️"
            st.markdown(f"{icon} Discipline Score: {discipline:.0f}/100")

        # Fill quality
        # Note: These would come from orchestrator in production
        st.markdown("✅ Fill Rate: 98% (assumed)")
        st.markdown("✅ Avg Slippage: $0.02 (assumed)")

    # ===== Psychology Assessment =====
    st.markdown("---")
    st.subheader("🧠 Psychology Assessment")

    if psych_summary and psych_summary["total_events"] > 0:
        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric(
                label="Total Events",
                value=psych_summary["total_events"],
                delta=None
            )

        with col2:
            st.metric(
                label="Manual Overrides",
                value=psych_summary["total_overrides"],
                delta=None
            )

        with col3:
            st.metric(
                label="Discipline Score",
                value=f"{psych_summary['discipline_score']:.0f}/100",
                delta=None
            )

        # Emotional state distribution
        if psych_summary.get("emotional_state_distribution"):
            st.markdown("**Emotional State Distribution:**")
            emotions = psych_summary["emotional_state_distribution"]
            if emotions:
                emotion_df = pl.DataFrame({
                    "State": list(emotions.keys()),
                    "Count": list(emotions.values())
                })

                fig = px.pie(
                    emotion_df,
                    values="Count",
                    names="State",
                    hole=0.3,
                    title="Emotional States During Trading"
                )
                st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No psychology tracking data available")

    # ===== Recommendations =====
    st.markdown("---")
    st.subheader("💡 Recommendations")

    if decision.decision:
        st.success(
            f"**GO - Ready for Live Trading** (Confidence: {decision.confidence * 100:.0f}%)\n\n"
            "Your paper trading results meet the criteria for proceeding to live trading."
        )
    else:
        st.error(
            f"**NO-GO - Not Ready** (Confidence: {decision.confidence * 100:.0f}%)\n\n"
            "Paper trading results do not yet meet the criteria for live trading."
        )

    st.markdown("**Action Items:**")
    for i, rec in enumerate(decision.recommendations, 1):
        st.markdown(f"{i}. {rec}")

    # ===== Reasons and Concerns =====
    if decision.reasons:
        st.markdown("---")
        st.markdown("**Positive Factors:**")
        for reason in decision.reasons:
            st.markdown(f"+ {reason}")

    if decision.concerns:
        st.markdown("**Concerns:**")
        for concern in decision.concerns:
            st.markdown(f"- {concern}")

    # Data freshness
    st.markdown("---")
    st.caption(f"Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    st.caption("Data source: Delta Lake (data/lake/paper_trades, data/lake/backtest_results)")


if __name__ == "__main__":
    main()
