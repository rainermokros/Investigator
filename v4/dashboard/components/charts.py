"""
Chart Utilities for V4 Dashboard

Reusable Plotly chart functions for KPI visualizations.
"""

import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
from typing import List, Optional


def create_probability_bar_chart(
    prob_up: float,
    prob_down: float,
    symbol: str
) -> go.Figure:
    """
    Create horizontal bar chart for UP/DOWN probabilities.

    Args:
        prob_up: UP probability (0-1)
        prob_down: DOWN probability (0-1)
        symbol: Symbol name for title

    Returns:
        Plotly figure
    """
    fig = go.Figure()

    fig.add_trace(go.Bar(
        y=['UP'],
        x=[prob_up * 100],
        orientation='h',
        name='UP',
        marker_color='#26A69A'  # Green
    ))

    fig.add_trace(go.Bar(
        y=['DOWN'],
        x=[prob_down * 100],
        orientation='h',
        name='DOWN',
        marker_color='#EF5350'  # Red
    ))

    fig.update_layout(
        title=f'{symbol} Probability Distribution',
        xaxis_title='Probability (%)',
        yaxis_title='Prediction',
        barmode='group',
        height=200,
        margin=dict(l=50, r=50, t=50, b=50)
    )

    return fig


def create_probability_trend_chart(
    predictions_df: pd.DataFrame,
    symbols: List[str]
) -> go.Figure:
    """
    Create line chart showing UP probability over time.

    Args:
        predictions_df: DataFrame with date, symbol, prob_UP
        symbols: List of symbols to plot

    Returns:
        Plotly figure
    """
    if predictions_df.empty:
        # Return empty figure with message
        fig = go.Figure()
        fig.add_annotation(
            text="No data available",
            xref="paper", yref="paper",
            x=0.5, y=0.5, showarrow=False
        )
        return fig

    filtered = predictions_df[predictions_df['symbol'].isin(symbols)].copy()

    # Convert probabilities to percentages
    filtered['prob_UP_pct'] = filtered['prob_UP'] * 100

    fig = px.line(
        filtered,
        x='date',
        y='prob_UP_pct',
        color='symbol',
        title='UP Probability Trend',
        labels={'prob_UP_pct': 'UP Probability (%)', 'date': 'Date'},
        color_discrete_map={
            'SPY': '#1f77b4',
            'QQQ': '#ff7f0e',
            'IWM': '#2ca02c'
        }
    )

    fig.update_layout(
        height=400,
        xaxis_title='Date',
        yaxis_title='UP Probability (%)',
        hovermode='x unified'
    )

    return fig


def create_freshness_gauge(fresh_percentage: float) -> go.Figure:
    """
    Create gauge chart showing data freshness percentage.

    Args:
        fresh_percentage: Percentage of data views that are fresh (< 24h)

    Returns:
        Plotly figure
    """
    fig = go.Figure(go.Indicator(
        mode = "gauge+number",
        value = fresh_percentage,
        domain = {'x': [0, 1], 'y': [0, 1]},
        title = {'text': "Fresh Data (%)"},
        gauge = {
            'axis': {'range': [None, 100]},
            'bar': {'color': "#26A69A"},
            'steps': [
                {'range': [0, 50], 'color': "#EF5350"},
                {'range': [50, 80], 'color': "#FFCA28"},
                {'range': [80, 100], 'color': "#26A69A"}
            ],
            'threshold': {
                'line': {'color': "red", 'width': 4},
                'thickness': 0.75,
                'value': 90
            }
        }
    ))

    fig.update_layout(height=300, margin=dict(l=20, r=20, t=50, b=20))

    return fig


def create_greeks_heatmap(
    grouped_df: pd.DataFrame
) -> go.Figure:
    """
    Create heatmap showing Greeks exposure by strategy group.

    Args:
        grouped_df: DataFrame from group_strategies_by_date_and_type()
            Must have columns: delta, gamma, theta, vega per group

    Returns:
        Plotly heatmap figure
    """
    # Prepare data for heatmap
    greeks_data = {
        'Delta': grouped_df['net_delta'].values,
        'Gamma': (grouped_df['count'] * 0.01).values,  # Placeholder
        'Theta': (grouped_df['count'] * -10).values,  # Placeholder
        'Vega': (grouped_df['count'] * 5).values  # Placeholder
    }

    labels = [
        f"{row['execution_date'].strftime('%Y-%m-%d')}\n{row['strategy_type']}\n{row['symbol']}"
        for _, row in grouped_df.iterrows()
    ]

    fig = go.Figure(data=go.Heatmap(
        z=list(greeks_data.values()),
        x=labels,
        y=list(greeks_data.keys()),
        colorscale='RdBu',  # Red for negative, Blue for positive
        zmid=0,
        text=[[f'{val:.2f}' for val in row] for row in greeks_data.values()],
        texttemplate='%{text}',
        textfont={"size": 10},
        colorbar=dict(title="Exposure")
    ))

    fig.update_layout(
        title='Greeks Exposure by Strategy',
        xaxis_title='Strategy Group',
        yaxis_title='Greek',
        height=400
    )

    return fig


def create_pnl_by_strategy_chart(
    grouped_df: pd.DataFrame
) -> go.Figure:
    """
    Create bar chart showing P&L by strategy group.

    Args:
        grouped_df: DataFrame with total_pnl column

    Returns:
        Plotly bar chart
    """
    labels = [
        f"{row['strategy_type']}\n{row['symbol']}\n{row['execution_date'].strftime('%m-%d')}"
        for _, row in grouped_df.iterrows()
    ]

    colors = ['#26A69A' if pnl >= 0 else '#EF5350' for pnl in grouped_df['total_pnl']]

    fig = go.Figure(data=go.Bar(
        x=labels,
        y=grouped_df['total_pnl'],
        marker_color=colors,
        text=[f'${pnl:.0f}' for pnl in grouped_df['total_pnl']],
        textposition='outside'
    ))

    fig.update_layout(
        title='P&L by Strategy Group',
        xaxis_title='Strategy',
        yaxis_title='Total P&L ($)',
        height=400,
        xaxis={'tickangle': -45}
    )

    return fig


def create_delta_exposure_chart(
    grouped_df: pd.DataFrame
) -> go.Figure:
    """
    Create bar chart showing delta exposure by strategy.

    Args:
        grouped_df: DataFrame with net_delta column

    Returns:
        Plotly bar chart
    """
    labels = [
        f"{row['strategy_type']}\n{row['symbol']}"
        for _, row in grouped_df.iterrows()
    ]

    colors = ['#26A69A' if delta >= 0 else '#EF5350' for delta in grouped_df['net_delta']]

    fig = go.Figure(data=go.Bar(
        x=labels,
        y=grouped_df['net_delta'],
        marker_color=colors,
        text=[f'{delta:.2f}' for delta in grouped_df['net_delta']],
        textposition='outside'
    ))

    fig.update_layout(
        title='Delta Exposure by Strategy',
        xaxis_title='Strategy',
        yaxis_title='Net Delta',
        height=400
    )

    return fig
