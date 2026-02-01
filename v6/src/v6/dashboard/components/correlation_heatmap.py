"""Correlation heatmap dashboard component.

Displays real-time correlation heatmap showing futures (ES/NQ/RTY) vs ETFs (SPY/QQQ/IWM)
with color-coded correlation strength, time-series charts with threshold lines, and divergence alerts.
"""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from loguru import logger

from v6.monitoring.correlation_tracker import CorrelationTracker


@st.cache_data(ttl=30)  # Cache for 30 seconds (matches dashboard auto-refresh)
def load_correlation_data(
    hours_back: int = 2,
) -> dict[str, pd.DataFrame]:
    """
    Load correlation data for all futures-ETF pairs.

    Args:
        hours_back: Number of hours to look back (default 2)

    Returns:
        Dictionary mapping pair names to correlation DataFrames
    """
    end_time = datetime.now()
    start_time = end_time - timedelta(hours=hours_back)

    correlation_data = {}

    # Load data for all pairs
    for futures_symbol, etf_symbol in CorrelationTracker.ALL_PAIRS:
        tracker = CorrelationTracker(
            futures_symbol=futures_symbol,
            etf_symbol=etf_symbol,
        )

        pair_data = tracker.get_correlation_data(start_time, end_time)
        if not pair_data.empty:
            pair_name = tracker.pair_name
            correlation_data[pair_name] = pair_data

    logger.info(f"Loaded correlation data for {len(correlation_data)} pairs")
    return correlation_data


@st.cache_data(ttl=30)
def calculate_correlation_matrix(
    correlation_data: dict[str, pd.DataFrame],
) -> tuple[pd.DataFrame, dict[str, float]]:
    """
    Calculate 3x3 correlation matrix for futures-ETF pairs.

    Args:
        correlation_data: Dictionary of pair correlation DataFrames

    Returns:
        Tuple of (correlation matrix, z-scores dictionary)
    """
    # Futures symbols (rows)
    futures_symbols = ["ES", "NQ", "RTY"]
    # ETF symbols (columns)
    etf_symbols = ["SPY", "QQQ", "IWM"]

    # Initialize matrix and z-scores
    corr_matrix = pd.DataFrame(
        index=futures_symbols,
        columns=etf_symbols,
        dtype=float,
    )
    z_scores = {}

    # Calculate current correlation for each pair
    for pair_name, data in correlation_data.items():
        if len(data) == 0:
            continue

        # Get current correlation (most recent)
        current_corr = data["correlation"].iloc[-1]

        # Calculate z-score
        mean_corr = data["correlation"].mean()
        std_corr = data["correlation"].std()

        if std_corr > 0:
            z_score = (current_corr - mean_corr) / std_corr
        else:
            z_score = 0.0

        # Parse pair name (format: "ES-SPY")
        parts = pair_name.split("-")
        if len(parts) == 2:
            futures_sym, etf_sym = parts
            if futures_sym in futures_symbols and etf_sym in etf_symbols:
                corr_matrix.loc[futures_sym, etf_sym] = current_corr
                z_scores[pair_name] = z_score

    return corr_matrix, z_scores


def display_correlation_heatmap() -> None:
    """Display correlation heatmap and time-series charts."""
    st.title("📊 Futures-ETF Correlation Monitor")

    # Load correlation data
    with st.spinner("Loading correlation data..."):
        correlation_data = load_correlation_data(hours_back=2)

    if not correlation_data:
        st.warning("No correlation data available")
        return

    # Calculate correlation matrix
    corr_matrix, z_scores = calculate_correlation_matrix(correlation_data)

    # Check for divergences
    diverging_pairs = {
        pair: z for pair, z in z_scores.items() if abs(z) > 2.0
    }

    # Display divergence alert banner
    if diverging_pairs:
        with st.container():
            st.markdown(
                """
                <div style="
                    padding: 1rem;
                    border-radius: 0.5rem;
                    background-color: #ff990020;
                    border-left: 5px solid #ff9900;
                    margin-bottom: 1rem;
                ">
                """,
                unsafe_allow_html=True,
            )
            st.markdown("⚠️ **Divergence Detected!**")
            for pair, z_score in diverging_pairs.items():
                st.markdown(
                    f"- **{pair}**: Z-score = {z_score:.2f} (threshold: ±2.0)"
                )
            st.markdown("</div>", unsafe_allow_html=True)

    # Display correlation heatmap
    st.subheader("Correlation Matrix (Last 2 Hours)")

    # Create heatmap
    fig_heatmap = go.Figure(
        data=go.Heatmap(
            z=corr_matrix.values,
            x=corr_matrix.columns,
            y=corr_matrix.index,
            colorscale="RdYlGn",  # Red-yellow-green
            reversescale=False,
            text=np.round(corr_matrix.values, 2),
            texttemplate="%{text}",
            textfont={"size": 14},
            colorbar={
                "title": "Correlation",
                "titleside": "right",
                "tickmode": "linear",
                "tick0": -1,
                "dtick": 0.2,
            },
            hoverongaps=False,
        )
    )

    # Add z-score hover information
    hover_text = []
    for i, futures_sym in enumerate(corr_matrix.index):
        row_text = []
        for j, etf_sym in enumerate(corr_matrix.columns):
            pair_name = f"{futures_sym}-{etf_sym}"
            z_score = z_scores.get(pair_name, 0.0)
            corr_value = corr_matrix.iloc[i, j]
            row_text.append(
                f"{futures_sym}/{etf_sym}<br>"
                f"Correlation: {corr_value:.3f}<br>"
                f"Z-score: {z_score:.2f}"
            )
        hover_text.append(row_text)

    fig_heatmap.update_traces(
        hovertext=hover_text,
        hoverinfo="text",
    )

    fig_heatmap.update_layout(
        title="Futures-ETF Correlation Strength",
        xaxis_title="ETF Symbol",
        yaxis_title="Futures Symbol",
        width=700,
        height=500,
        margin=dict(l=70, r=50, b=50, t=50, pad=4),
    )

    st.plotly_chart(fig_heatmap, use_container_width=True)

    # Display time-series charts for direct pairs
    st.subheader("Correlation History (Direct Pairs)")

    direct_pairs = ["ES-SPY", "NQ-QQQ", "RTY-IWM"]

    for pair_name in direct_pairs:
        if pair_name not in correlation_data:
            continue

        data = correlation_data[pair_name]

        # Create time-series chart
        fig_timeseries = go.Figure()

        # Add correlation line
        fig_timeseries.add_trace(
            go.Scatter(
                x=data["timestamp"],
                y=data["correlation"],
                mode="lines",
                name="Correlation",
                line=dict(color="#1f77b4", width=2),
            )
        )

        # Add threshold lines at ±2 z-score
        mean_corr = data["correlation"].mean()
        std_corr = data["correlation"].std()

        # Upper threshold (+2 SD)
        fig_timeseries.add_hline(
            y=mean_corr + 2 * std_corr,
            line_dash="dash",
            line_color="red",
            annotation_text="+2 SD",
            annotation_position="right",
        )

        # Lower threshold (-2 SD)
        fig_timeseries.add_hline(
            y=mean_corr - 2 * std_corr,
            line_dash="dash",
            line_color="red",
            annotation_text="-2 SD",
            annotation_position="right",
        )

        # Highlight divergence regions
        current_z = z_scores.get(pair_name, 0.0)
        if abs(current_z) > 2.0:
            fig_timeseries.add_vrect(
                x0=data["timestamp"].iloc[-1],
                x1=data["timestamp"].iloc[-1],
                fillcolor="orange",
                opacity=0.3,
                layer="below",
                line_width=0,
            )

        fig_timeseries.update_layout(
            title=f"{pair_name} Correlation (Z-score: {current_z:.2f})",
            xaxis_title="Time",
            yaxis_title="Correlation",
            hovermode="x unified",
            height=300,
            margin=dict(l=50, r=50, b=50, t=50, pad=4),
        )

        st.plotly_chart(fig_timeseries, use_container_width=True)

    # Display last update timestamp
    st.caption(
        f"Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | "
        f"Auto-refreshes every 30 seconds"
    )

    # Add refresh button
    if st.button("🔄 Refresh Now", key="refresh_correlation"):
        st.cache_data.clear()
        st.rerun()


def display_correlation_summary() -> None:
    """Display compact correlation summary for main dashboard."""
    # Load recent correlation data
    correlation_data = load_correlation_data(hours_back=1)

    if not correlation_data:
        st.warning("No correlation data available")
        return

    # Calculate current correlations for direct pairs
    direct_pairs = ["ES-SPY", "NQ-QQQ", "RTY-IWM"]

    st.markdown("### Futures-ETF Correlation")

    for pair_name in direct_pairs:
        if pair_name not in correlation_data:
            continue

        data = correlation_data[pair_name]
        current_corr = data["correlation"].iloc[-1]

        # Color coding
        if abs(current_corr) > 0.8:
            color = "#28a745"  # Green (high correlation)
        elif abs(current_corr) > 0.5:
            color = "#ffc107"  # Yellow (medium correlation)
        else:
            color = "#dc3545"  # Red (low correlation)

        st.markdown(
            f"""
            <div style="
                padding: 0.5rem;
                border-radius: 0.3rem;
                background-color: {color}20;
                border-left: 3px solid {color};
                margin-bottom: 0.5rem;
            ">
                <div style="font-size: 0.8rem; color: #666;">{pair_name}</div>
                <div style="font-size: 1.2rem; font-weight: bold; color: {color};">
                    {current_corr:.3f}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
