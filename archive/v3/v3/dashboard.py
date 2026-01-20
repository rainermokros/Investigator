#!/usr/bin/env python3
"""
V3 Trading Dashboard

Real-time monitoring dashboard for V3 Tasty Strategy.
Built with Streamlit for easy deployment and updates.

Features:
- Current positions with real-time P&L
- Model predictions and confidence
- Portfolio Greeks aggregation
- Daily/weekly/monthly performance
- System health metrics
- Trade history and win rate

Usage:
    streamlit run v3/dashboard.py

Requirements:
    pip install streamlit plotly pandas numpy
"""

import streamlit as st
import sqlite3
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
from typing import Dict, List
import json

# Page config
st.set_page_config(
    page_title="V3 Trading Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Database paths
DB_PATH = 'v3/database/trading.db'


@st.cache_data(ttl=300)  # Cache for 5 minutes
def load_open_positions() -> pd.DataFrame:
    """Load open positions from database."""
    conn = sqlite3.connect(DB_PATH)

    query = """
        SELECT
            id,
            symbol,
            action,
            entry_date,
            dte,
            strike,
            premium,
            entry_price,
            current_price,
            delta,
            theta,
            vega,
            gamma,
            unrealized_pnl,
            unrealized_pnl_percent,
            last_updated
        FROM positions
        WHERE exit_date IS NULL
        ORDER BY entry_date
    """

    df = pd.read_sql_query(query, conn)
    conn.close()

    return df


@st.cache_data(ttl=60)  # Cache for 1 minute
def load_latest_predictions() -> pd.DataFrame:
    """Load latest model predictions."""
    conn = sqlite3.connect(DB_PATH)

    query = """
        SELECT
            date,
            symbol,
            zone,
            probability,
            action,
            confidence
        FROM model_predictions
        WHERE date >= date('now', '-7 days')
        ORDER BY date DESC, symbol
    """

    df = pd.read_sql_query(query, conn)
    conn.close()

    return df


@st.cache_data(ttl=300)
def load_portfolio_greeks() -> Dict:
    """Load portfolio Greeks aggregation."""
    conn = sqlite3.connect(DB_PATH)

    query = """
        SELECT
            delta,
            vega,
            theta,
            gamma,
            position_count,
            status,
            timestamp
        FROM portfolio_greeks_history
        ORDER BY timestamp DESC
        LIMIT 1
    """

    df = pd.read_sql_query(query, conn)
    conn.close()

    if len(df) > 0:
        return df.iloc[0].to_dict()
    else:
        return {
            'delta': 0, 'vega': 0, 'theta': 0, 'gamma': 0,
            'position_count': 0, 'status': 'UNKNOWN'
        }


@st.cache_data(ttl=600)  # Cache for 10 minutes
def load_performance_metrics() -> Dict:
    """Load performance metrics."""
    conn = sqlite3.connect(DB_PATH)

    # Get closed trades performance
    query = """
        SELECT
            COUNT(*) as total_trades,
            SUM(CASE WHEN win_loss = 'WIN' THEN 1 ELSE 0 END) as wins,
            AVG(CASE WHEN profit_loss IS NOT NULL THEN profit_loss END) as avg_pnl,
            SUM(profit_loss) as total_pnl
        FROM trades
        WHERE status = 'CLOSED'
    """

    df = pd.read_sql_query(query, conn)
    conn.close()

    if len(df) > 0:
        row = df.iloc[0]
        total_trades = int(row['total_trades']) if row['total_trades'] else 0
        wins = int(row['wins']) if row['wins'] else 0
        win_rate = wins / total_trades if total_trades > 0 else 0

        return {
            'total_trades': total_trades,
            'wins': wins,
            'losses': total_trades - wins,
            'win_rate': win_rate,
            'avg_pnl': row['avg_pnl'] if row['avg_pnl'] else 0,
            'total_pnl': row['total_pnl'] if row['total_pnl'] else 0
        }
    else:
        return {
            'total_trades': 0, 'wins': 0, 'losses': 0,
            'win_rate': 0, 'avg_pnl': 0, 'total_pnl': 0
        }


@st.cache_data(ttl=300)
def load_system_health() -> Dict:
    """Load system health status."""
    conn = sqlite3.connect(DB_PATH)

    query = """
        SELECT * FROM system_health
        ORDER BY timestamp DESC
        LIMIT 1
    """

    df = pd.read_sql_query(query, conn)
    conn.close()

    if len(df) > 0:
        return df.iloc[0].to_dict()
    else:
        return {
            'overall_healthy': 'UNKNOWN',
            'database_healthy': 'UNKNOWN',
            'models_healthy': 'UNKNOWN',
            'disk_space_healthy': 'UNKNOWN'
        }


def render_positions_section(df_positions):
    """Render open positions section."""
    st.subheader("📈 Open Positions")

    if len(df_positions) == 0:
        st.info("No open positions")
        return

    # Summary metrics
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        total_pnl = df_positions['unrealized_pnl'].sum()
        st.metric(
            "Total Unrealized P&L",
            f"${total_pnl:.2f}",
            delta_color="normal" if total_pnl >= 0 else "inverse"
        )

    with col2:
        count = len(df_positions)
        st.metric("Open Positions", count)

    with col3:
        avg_pnl_pct = df_positions['unrealized_pnl_percent'].mean()
        st.metric(
            "Avg P&L %",
            f"{avg_pnl_pct:.1%}",
            delta_color="normal" if avg_pnl_pct >= 0 else "inverse"
        )

    with col4:
        total_delta = df_positions['delta'].sum()
        st.metric("Portfolio Delta", f"{total_delta:.2f}")

    # Positions table
    st.dataframe(
        df_positions[[
            'symbol', 'action', 'entry_date', 'dte',
            'premium', 'current_price', 'unrealized_pnl',
            'unrealized_pnl_percent', 'delta', 'theta'
        ]].style.format({
            'premium': '${:.2f}',
            'current_price': '${:.2f}',
            'unrealized_pnl': '${:.2f}',
            'unrealized_pnl_percent': '{:.1%}',
            'delta': '{:.2f}',
            'theta': '{:.2f}'
        }),
        use_container_width=True
    )

    # P&L bar chart
    st.subheader("Position P&L")

    fig = go.Figure(data=[
        go.Bar(
            x=df_positions['symbol'] + ' ' + df_positions['action'],
            y=df_positions['unrealized_pnl'],
            marker_color=[
                'green' if x >= 0 else 'red'
                for x in df_positions['unrealized_pnl']
            ]
        )
    ])

    fig.update_layout(
        title="Unrealized P&L by Position",
        xaxis_title="Position",
        yaxis_title="P&L ($)",
        height=400
    )

    st.plotly_chart(fig, use_container_width=True)


def render_greeks_section(greeks_data):
    """Render portfolio Greeks section."""
    st.subheader("📊 Portfolio Greeks")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        delta = greeks_data.get('delta', 0)
        st.metric("Delta", f"{delta:.2f}")

    with col2:
        vega = greeks_data.get('vega', 0)
        st.metric("Vega", f"{vega:.2f}")

    with col3:
        theta = greeks_data.get('theta', 0)
        st.metric("Theta", f"{theta:.2f}")

    with col4:
        gamma = greeks_data.get('gamma', 0)
        st.metric("Gamma", f"{gamma:.2f}")

    # Greeks gauge chart
    st.subheader("Greeks Utilization")

    # Assuming limits
    limits = {
        'delta': 50,
        'vega': 500,
        'theta': 100,
        'gamma': 100
    }

    fig = go.Figure()

    greeks_list = ['delta', 'vega', 'theta', 'gamma']
    values = [abs(greeks_data.get(g, 0)) for g in greeks_list]
    limit_values = [limits[g] for g in greeks_list]

    fig.add_trace(go.Bar(
        x=greeks_list,
        y=values,
        name='Current',
        marker_color='blue'
    ))

    fig.add_trace(go.Bar(
        x=greeks_list,
        y=limit_values,
        name='Limit',
        marker_color='lightgray',
        opacity=0.5
    ))

    fig.update_layout(
        title="Greeks vs Limits",
        xaxis_title="Greek",
        yaxis_title="Value",
        barmode='overlay',
        height=400
    )

    st.plotly_chart(fig, use_container_width=True)


def render_predictions_section(df_predictions):
    """Render model predictions section."""
    st.subheader("🤖 Model Predictions")

    if len(df_predictions) == 0:
        st.warning("No recent predictions")
        return

    # Latest predictions
    latest_date = df_predictions['date'].max()
    latest_preds = df_predictions[df_predictions['date'] == latest_date]

    st.write(f"**Latest Predictions ({latest_date})**")

    for _, row in latest_preds.iterrows():
        zone_color = {
            'STRONG_UP': '🟢',
            'WEAK_UP': '🟡',
            'SIDEWAYS': '⚪',
            'WEAK_DOWN': '🟠',
            'STRONG_DOWN': '🔴'
        }.get(row['zone'], '⚪')

        st.write(
            f"{zone_color} **{row['symbol']}**: {row['zone']} "
            f"({row['probability']:.1%} confidence)"
        )

    # Prediction history chart
    st.subheader("Prediction Confidence (Last 7 Days)")

    fig = px.line(
        df_predictions,
        x='date',
        y='probability',
        color='symbol',
        markers=True,
        title="Model Prediction Confidence Over Time"
    )

    fig.update_layout(
        xaxis_title="Date",
        yaxis_title="Probability",
        height=400
    )

    st.plotly_chart(fig, use_container_width=True)


def render_performance_section(performance):
    """Render performance metrics section."""
    st.subheader("📈 Performance Metrics")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Total Trades", performance['total_trades'])

    with col2:
        st.metric(
            "Win Rate",
            f"{performance['win_rate']:.1%}",
            delta=f"{performance['wins']}W / {performance['losses']}L"
        )

    with col3:
        st.metric(
            "Total P&L",
            f"${performance['total_pnl']:.2f}",
            delta_color="normal" if performance['total_pnl'] >= 0 else "inverse"
        )

    with col4:
        st.metric(
            "Avg P&L per Trade",
            f"${performance['avg_pnl']:.2f}",
            delta_color="normal" if performance['avg_pnl'] >= 0 else "inverse"
        )

    # Win rate gauge
    if performance['total_trades'] > 0:
        fig = go.Figure(go.Indicator(
            mode="gauge+number",
            value=performance['win_rate'] * 100,
            title={'text': "Win Rate %"},
            gauge={
                'axis': {'range': [0, 100]},
                'bar': {'color': "darkblue"},
                'steps': [
                    {'range': [0, 50], 'color': "lightgray"},
                    {'range': [50, 65], 'color': "gray"},
                    {'range': [65, 100], 'color': "lightgreen"}
                ],
                'threshold': {
                    'line': {'color': "red", 'width': 4},
                    'thickness': 0.75,
                    'value': 65
                }
            }
        ))

        fig.update_layout(height=300)
        st.plotly_chart(fig, use_container_width=True)


def render_system_health_section(health):
    """Render system health section."""
    st.subheader("🏥 System Health")

    # Overall health
    overall = health.get('overall_healthy', 'UNKNOWN')

    if overall == 'TRUE':
        st.success("✅ System Healthy")
    elif overall == 'FALSE':
        st.error("❌ System Unhealthy")
    else:
        st.warning("⚠️ System Health Unknown")

    # Component health
    col1, col2, col3 = st.columns(3)

    with col1:
        db_healthy = health.get('database_healthy', 'UNKNOWN')
        if db_healthy == 'TRUE':
            st.success("Database: ✅")
        else:
            st.error("Database: ❌")

    with col2:
        model_healthy = health.get('models_healthy', 'UNKNOWN')
        if model_healthy == 'TRUE':
            st.success("Models: ✅")
        else:
            st.error("Models: ❌")

    with col3:
        disk_healthy = health.get('disk_space_healthy', 'UNKNOWN')
        if disk_healthy == 'TRUE':
            st.success("Disk Space: ✅")
        else:
            st.error("Disk Space: ❌")


def main():
    """Main dashboard application."""
    st.title("🤖 V3 Tasty Strategy Trading Dashboard")

    # Auto-refresh
    auto_refresh = st.sidebar.checkbox("Auto-refresh (30s)", value=False)

    # Load data
    with st.spinner("Loading data..."):
        df_positions = load_open_positions()
        df_predictions = load_latest_predictions()
        portfolio_greeks = load_portfolio_greeks()
        performance = load_performance_metrics()
        system_health = load_system_health()

    # Sidebar navigation
    st.sidebar.title("Navigation")
    page = st.sidebar.radio(
        "Go to",
        ["Dashboard", "Positions", "Greeks", "Predictions", "Performance", "System Health"]
    )

    # Render selected page
    if page == "Dashboard":
        # Overview dashboard
        st.header("📊 Overview")

        # Key metrics at top
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Open Positions", len(df_positions))

        with col2:
            total_pnl = df_positions['unrealized_pnl'].sum() if len(df_positions) > 0 else 0
            st.metric("Unrealized P&L", f"${total_pnl:.2f}")

        with col3:
            st.metric("Win Rate", f"{performance['win_rate']:.1%}")

        with col4:
            overall = system_health.get('overall_healthy', 'UNKNOWN')
            health_emoji = "✅" if overall == 'TRUE' else "❌" if overall == 'FALSE' else "⚠️"
            st.metric("System Health", health_emoji)

        # Mini sections
        st.write("---")

        # Recent positions (top 5)
        st.subheader("Recent Positions")
        if len(df_positions) > 0:
            st.dataframe(
                df_positions.head(5)[[
                    'symbol', 'action', 'unrealized_pnl', 'unrealized_pnl_percent'
                ]].style.format({
                    'unrealized_pnl': '${:.2f}',
                    'unrealized_pnl_percent': '{:.1%}'
                }),
                use_container_width=True
            )

        # Latest predictions
        st.subheader("Latest Predictions")
        if len(df_predictions) > 0:
            latest_date = df_predictions['date'].max()
            latest_preds = df_predictions[df_predictions['date'] == latest_date]

            cols = st.columns(min(3, len(latest_preds)))
            for i, (_, row) in enumerate(latest_preds.iterrows()):
                if i < len(cols):
                    with cols[i]:
                        st.metric(
                            f"{row['symbol']}",
                            f"{row['zone']}",
                            f"{row['probability']:.1%}"
                        )

    elif page == "Positions":
        render_positions_section(df_positions)

    elif page == "Greeks":
        render_greeks_section(portfolio_greeks)

    elif page == "Predictions":
        render_predictions_section(df_predictions)

    elif page == "Performance":
        render_performance_section(performance)

    elif page == "System Health":
        render_system_health_section(system_health)

    # Footer
    st.sidebar.write("---")
    st.sidebar.write(f"Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    if auto_refresh:
        st.rerun()


if __name__ == "__main__":
    main()
