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
