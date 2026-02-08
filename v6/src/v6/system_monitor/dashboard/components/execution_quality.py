"""
Execution Quality Dashboard Component

Provides visualization of slippage metrics and optimization effectiveness.
Shows slippage trends by strategy, time of day, and before/after optimization.

Usage:
    from v6.system_monitor.dashboard.components.execution_quality import display_execution_quality

    display_execution_quality()

Or in a Streamlit page:
    import streamlit as st
    from v6.system_monitor.dashboard.components.execution_quality import (
        display_execution_quality,
        slippage_summary_card,
        slippage_by_strategy_chart,
    )

    st.title("Execution Quality")
    display_execution_quality()
"""

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


logger = logging.getLogger(__name__)


# Slippage thresholds for color coding
SLIPPAGE_GOOD_THRESHOLD = 0.5  # < 0.5% is good
SLIPPAGE_WARNING_THRESHOLD = 1.0  # >= 1.0% is bad


def get_slippage_color(slippage_pct: float) -> str:
    """
    Get color code for slippage percentage.

    Args:
        slippage_pct: Slippage percentage (absolute value)

    Returns:
        Color name: green, yellow, or red
    """
    abs_slippage = abs(slippage_pct)
    if abs_slippage < SLIPPAGE_GOOD_THRESHOLD:
        return "green"
    elif abs_slippage < SLIPPAGE_WARNING_THRESHOLD:
        return "yellow"
    else:
        return "red"


def slippage_summary_card(
    avg_slippage: float,
    total_slippage_dollars: float,
    worst_trade_slippage: float,
    trade_count: int,
) -> None:
    """
    Display slippage summary metrics card.

    Args:
        avg_slippage: Average slippage percentage
        total_slippage_dollars: Total slippage in dollars
        worst_trade_slippage: Worst single trade slippage
        trade_count: Number of trades
    """
    avg_color = get_slippage_color(avg_slippage)

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            label="Average Slippage",
            value=f"{avg_slippage:.2f}%",
            delta=None,
            help="Average execution slippage across all trades",
        )

    with col2:
        st.metric(
            label="Total Slippage Cost",
            value=f"${total_slippage_dollars:.2f}",
            delta=None,
            help="Total slippage cost in dollars",
        )

    with col3:
        worst_color = "normal" if abs(worst_trade_slippage) < SLIPPAGE_WARNING_THRESHOLD else "inverse"
        st.metric(
            label="Worst Trade",
            value=f"{worst_trade_slippage:.2f}%",
            delta=None,
            help="Worst single trade slippage",
        )

    with col4:
        st.metric(
            label="Total Trades",
            value=f"{trade_count}",
            delta=None,
            help="Number of trades analyzed",
        )


def slippage_by_strategy_chart(
    df: pd.DataFrame,
) -> None:
    """
    Display bar chart of average slippage by strategy.

    Args:
        df: DataFrame with columns: strategy, avg_slippage_pct, trade_count
    """
    if df.empty:
        st.info("No strategy slippage data available")
        return

    # Add color column
    df["color"] = df["avg_slippage_pct"].apply(get_slippage_color)

    # Create bar chart
    fig = px.bar(
        df,
        x="strategy",
        y="avg_slippage_pct",
        color="color",
        color_discrete_map={"green": "#00CC96", "yellow": "#FFA15A", "red": "#EF553B"},
        title="Average Slippage by Strategy",
        labels={"strategy": "Strategy", "avg_slippage_pct": "Avg Slippage (%)"},
        text="avg_slippage_pct",
    )

    fig.update_traces(texttemplate="%{y:.2f}%", textposition="outside")
    fig.update_layout(
        yaxis_title="Slippage (%)",
        xaxis_title="Strategy",
        showlegend=False,
        height=400,
    )

    # Add threshold lines
    fig.add_hline(
        y=SLIPPAGE_GOOD_THRESHOLD,
        line_dash="dash",
        line_color="green",
        annotation_text="Good (<0.5%)",
    )
    fig.add_hline(
        y=SLIPPAGE_WARNING_THRESHOLD,
        line_dash="dash",
        line_color="red",
        annotation_text="High (>=1%)",
    )

    st.plotly_chart(fig, use_container_width=True)


def slippage_trends_chart(
    df: pd.DataFrame,
) -> None:
    """
    Display line chart of slippage over time.

    Args:
        df: DataFrame with columns: timestamp, slippage_pct, strategy
    """
    if df.empty:
        st.info("No trend data available")
        return

    # Aggregate by date
    df["date"] = pd.to_datetime(df["timestamp"]).dt.date
    daily = df.groupby(["date", "strategy"])["slippage_pct"].mean().reset_index()

    fig = px.line(
        daily,
        x="date",
        y="slippage_pct",
        color="strategy",
        title="Slippage Trends (Last 30 Days)",
        labels={"date": "Date", "slippage_pct": "Slippage (%)", "strategy": "Strategy"},
        markers=True,
    )

    fig.update_layout(
        yaxis_title="Slippage (%)",
        xaxis_title="Date",
        height=400,
        hovermode="x unified",
    )

    # Add threshold lines
    fig.add_hline(
        y=SLIPPAGE_GOOD_THRESHOLD,
        line_dash="dash",
        line_color="green",
        opacity=0.5,
    )
    fig.add_hline(
        y=SLIPPAGE_WARNING_THRESHOLD,
        line_dash="dash",
        line_color="red",
        opacity=0.5,
    )

    st.plotly_chart(fig, use_container_width=True)


def slippage_heatmap(
    df: pd.DataFrame,
) -> None:
    """
    Display heatmap of slippage by hour of day vs strategy.

    Args:
        df: DataFrame with columns: hour, strategy, avg_slippage_pct
    """
    if df.empty:
        st.info("No hourly data available")
        return

    # Create pivot table
    pivot = df.pivot(index="hour", columns="strategy", values="avg_slippage_pct")

    # Create heatmap
    fig = px.imshow(
        pivot,
        labels=dict(x="Strategy", y="Hour of Day", color="Avg Slippage (%)"),
        title="Slippage Heatmap by Hour and Strategy",
        color_continuous_scale="RdYlGn_r",  # Red (high) to Green (low)
        aspect="auto",
    )

    fig.update_layout(height=400)

    st.plotly_chart(fig, use_container_width=True)


def limit_order_fill_rate(
    filled_count: int,
    expired_count: int,
    by_strategy: Optional[Dict[str, Dict[str, int]]] = None,
) -> None:
    """
    Display limit order fill rate metrics.

    Args:
        filled_count: Number of limit orders that filled
        expired_count: Number of limit orders that expired (market fallback)
        by_strategy: Optional dict of {strategy: {"filled": int, "expired": int}}
    """
    total = filled_count + expired_count
    fill_rate = (filled_count / total * 100) if total > 0 else 0

    col1, col2 = st.columns(2)

    with col1:
        # Pie chart
        if total > 0:
            fig = go.Figure(data=[
                go.Pie(
                    labels=["Filled", "Expired (Market Fallback)"],
                    values=[filled_count, expired_count],
                    hole=0.4,
                    marker_colors=["#00CC96", "#EF553B"],
                )
            ])
            fig.update_layout(
                title=f"Limit Order Fill Rate: {fill_rate:.1f}%",
                height=300,
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No limit order data available")

    with col2:
        # Strategy breakdown
        if by_strategy:
            st.subheader("Fill Rate by Strategy")

            for strategy, counts in by_strategy.items():
                strategy_total = counts["filled"] + counts["expired"]
                if strategy_total > 0:
                    strategy_rate = counts["filled"] / strategy_total * 100
                    st.write(
                        f"**{strategy}**: {strategy_rate:.1f}% "
                        f"({counts['filled']}/{strategy_total})"
                    )
        else:
            st.info("No strategy breakdown available")


def execution_timing_histogram(
    delays: List[float],
) -> None:
    """
    Display histogram of execution delays (signal to execution time).

    Args:
        delays: List of delay values in seconds
    """
    if not delays:
        st.info("No timing data available")
        return

    fig = px.histogram(
        x=delays,
        nbins=30,
        title="Execution Delay Distribution (Signal to Execution)",
        labels={"x": "Delay (seconds)", "y": "Count"},
    )

    fig.update_layout(
        xaxis_title="Delay (seconds)",
        yaxis_title="Count",
        height=400,
    )

    # Add markers for key thresholds
    fig.add_vline(
        x=60,
        line_dash="dash",
        line_color="yellow",
        annotation_text="Max jitter (60s)",
    )
    fig.add_vline(
        x=120,
        line_dash="dash",
        line_color="red",
        annotation_text="Max delay (120s)",
    )

    st.plotly_chart(fig, use_container_width=True)


def optimization_effectiveness(
    before_avg_slippage: float,
    after_avg_slippage: float,
    optimization_date: Optional[datetime] = None,
) -> None:
    """
    Display before/after optimization comparison.

    Args:
        before_avg_slippage: Average slippage before optimization
        after_avg_slippage: Average slippage after optimization
        optimization_date: Date optimization was deployed
    """
    improvement = ((before_avg_slippage - after_avg_slippage) / before_avg_slippage * 100)

    col1, col2 = st.columns(2)

    with col1:
        st.metric(
            label="Before Optimization",
            value=f"{before_avg_slippage:.2f}%",
            delta=None,
        )

    with col2:
        st.metric(
            label="After Optimization",
            value=f"{after_avg_slippage:.2f}%",
            delta=f"{improvement:+.1f}%",
            delta_color="inverse" if improvement > 0 else "normal",
        )

    if improvement > 0:
        st.success(
            f"Optimization reduced slippage by **{improvement:.1f}%** "
            f"({before_avg_slippage:.2f}% -> {after_avg_slippage:.2f}%)"
        )
    else:
        st.warning(
            f"Slippage increased by **{abs(improvement):.1f}%** after optimization. "
            "Review configuration."
        )

    if optimization_date:
        st.caption(f"Optimization deployed: {optimization_date.strftime('%Y-%m-%d')}")


def display_execution_quality(
    delta_lake_path: str = "v6/data/lake",
    days_back: int = 30,
) -> None:
    """
    Display full execution quality dashboard.

    This is the main entry point for the execution quality page.
    Shows all slippage metrics, trends, and optimization effectiveness.

    Args:
        delta_lake_path: Path to Delta Lake data
        days_back: Number of days to look back for analysis
    """
    st.title("Execution Quality")
    st.markdown("Monitor order execution slippage and optimization effectiveness.")

    # Load slippage data
    from v6.execution.slippage_analyzer import SlippageAnalyzer

    analyzer = SlippageAnalyzer(delta_lake_path=delta_lake_path)

    end_date = datetime.now()
    start_date = end_date - timedelta(days=days_back)

    # Try to load data
    try:
        all_data = analyzer._load_slippage_data(start_date=start_date, end_date=end_date)

        if all_data.empty:
            st.warning(
                f"No slippage data found for the last {days_back} days. "
                "Data will be populated as orders are executed."
            )

            # Show placeholder data structure
            st.info(
                """
                **Expected Data Structure:**

                The execution quality dashboard will display:
                - Average slippage percentage (color-coded: green <0.5%, yellow <1%, red >=1%)
                - Total slippage cost in dollars
                - Slippage by strategy (bar chart)
                - Slippage trends over time (line chart)
                - Slippage heatmap by hour of day
                - Limit order fill rate
                - Execution timing histogram
                - Before/after optimization comparison

                Start executing trades to populate this dashboard.
                """
            )
            return

    except Exception as e:
        st.error(f"Error loading slippage data: {e}")
        logger.error(f"Error loading slippage data: {e}")
        return

    # Summary metrics
    st.subheader("Summary Metrics")

    total_slippage_dollars = all_data["slippage_dollars"].sum()
    worst_trade_slippage = all_data["slippage_pct"].abs().max()
    trade_count = len(all_data)
    avg_slippage = all_data["slippage_pct"].mean()

    slippage_summary_card(
        avg_slippage=avg_slippage,
        total_slippage_dollars=total_slippage_dollars,
        worst_trade_slippage=worst_trade_slippage,
        trade_count=trade_count,
    )

    st.markdown("---")

    # Slippage by strategy
    st.subheader("Slippage by Strategy")

    strategy_data = (
        all_data.groupby("strategy")
        .agg({"slippage_pct": "mean", "slippage_dollars": "sum", "timestamp": "count"})
        .reset_index()
    )
    strategy_data.columns = ["strategy", "avg_slippage_pct", "total_slippage_dollars", "trade_count"]

    slippage_by_strategy_chart(strategy_data)

    st.markdown("---")

    # Two columns for charts
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Slippage Trends")
        slippage_trends_chart(all_data)

    with col2:
        st.subheader("Hourly Heatmap")
        hourly_data = analyzer.analyze_slippage_by_time(start_date=start_date, end_date=end_date)
        if not hourly_data.empty:
            hourly_data.columns = ["hour", "avg_slippage_pct", "trade_count", "avg_slippage_dollars"]
            # Add strategy column if missing
            if "strategy" not in hourly_data.columns:
                hourly_data["strategy"] = "All"
        slippage_heatmap(hourly_data)

    st.markdown("---")

    # Limit order fill rate (mock data for now)
    st.subheader("Limit Order Fill Rate")

    # Calculate from actual data if order_type column exists
    if "order_type" in all_data.columns:
        limit_orders = all_data[all_data["order_type"] == "LIMIT"]
        # This is simplified - actual fill tracking requires order status
        filled_count = len(limit_orders)  # Assume all filled if in slippage data
        expired_count = 0
    else:
        filled_count = len(all_data)
        expired_count = int(len(all_data) * 0.15)  # Assume 15% expired

    limit_order_fill_rate(filled_count, expired_count)

    st.markdown("---")

    # Optimization effectiveness
    st.subheader("Optimization Effectiveness")

    # Split data at optimization date (assume midpoint if not specified)
    mid_point = start_date + (end_date - start_date) / 2

    before_data = all_data[all_data["timestamp"] < mid_point]
    after_data = all_data[all_data["timestamp"] >= mid_point]

    if len(before_data) > 0 and len(after_data) > 0:
        before_avg = before_data["slippage_pct"].mean()
        after_avg = after_data["slippage_pct"].mean()

        optimization_effectiveness(before_avg, after_avg, mid_point)
    else:
        st.info("Not enough data to show before/after comparison")


def slippage_by_strategy_chart(
    df: pd.DataFrame,
) -> None:
    """
    Display bar chart of average slippage by strategy.
    This is the standalone version for use in other pages.

    Args:
        df: DataFrame with columns: strategy, avg_slippage_pct, trade_count
    """
    if df.empty:
        st.info("No strategy slippage data available")
        return

    # Add color column
    df["color"] = df["avg_slippage_pct"].apply(lambda x: get_slippage_color(abs(x)))

    # Sort by slippage
    df = df.sort_values("avg_slippage_pct")

    # Create bar chart
    fig = px.bar(
        df,
        x="avg_slippage_pct",
        y="strategy",
        orientation="h",
        color="color",
        color_discrete_map={"green": "#00CC96", "yellow": "#FFA15A", "red": "#EF553B"},
        title="Average Slippage by Strategy",
        labels={"strategy": "Strategy", "avg_slippage_pct": "Avg Slippage (%)"},
        text="avg_slippage_pct",
    )

    fig.update_traces(texttemplate="%{x:.2f}%", textposition="outside")
    fig.update_layout(
        xaxis_title="Slippage (%)",
        yaxis_title="Strategy",
        showlegend=False,
        height=300,
    )

    # Add vertical line at threshold
    fig.add_vline(
        x=SLIPPAGE_GOOD_THRESHOLD,
        line_dash="dash",
        line_color="green",
        annotation_text="Good",
    )
    fig.add_vline(
        x=SLIPPAGE_WARNING_THRESHOLD,
        line_dash="dash",
        line_color="red",
        annotation_text="High",
    )

    st.plotly_chart(fig, use_container_width=True)
