"""
Crowding and Correlation Dashboard Component

This module provides Streamlit dashboard components for visualizing market crowding
and correlation metrics. Shows trade popularity, correlation heatmaps, and divergence
alerts to help identify crowded trades and market regime changes.

Key features:
- display_crowding_metrics(): Show crowding score by symbol
- Correlation heatmap with symbol clustering (70+ symbols)
- Divergence alerts for correlation breakdown
- Auto-refresh every 5 minutes
- Interactive charts with plotly
"""

from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from loguru import logger

from v6.analysis.crowding_detector import CrowdingDetector
from v6.data.correlation_matrix import CorrelationMatrix


def display_crowding_metrics(
    symbols: Optional[List[str]] = None,
    delta_lake_path: str = "v6/data/lake",
) -> None:
    """
    Display crowding metrics dashboard.

    Shows:
    - Crowding score by symbol (0-100, color-coded)
    - Put/call ratio with percentile bands
    - Volume spike indicators
    - Overall market crowding gauge

    Args:
        symbols: List of symbols to analyze (default: SPY, QQQ, IWM)
        delta_lake_path: Path to Delta Lake data lake
    """
    st.subheader("🚦 Market Crowding Metrics")

    # Initialize detector
    detector = CrowdingDetector(delta_lake_path=delta_lake_path)

    # Load crowding data with cache
    @st.cache_data(ttl=300)  # 5-minute cache
    def load_crowding_data(syms: List[str]) -> Dict:
        return detector.detect_crowded_trades(symbols=syms)

    if symbols is None:
        symbols = detector.DEFAULT_SYMBOLS

    crowding_data = load_crowding_data(symbols)

    if not crowding_data:
        st.info("No crowding data available. Check Delta Lake data.")
        return

    # Convert to DataFrame
    df = pd.DataFrame.from_dict(crowding_data, orient='index')
    df = df.sort_values('crowding_score', ascending=False)

    # Overall market crowding gauge
    avg_crowding = df['crowding_score'].mean()
    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            label="Overall Market Crowding",
            value=f"{avg_crowding:.1f}",
            help="Average crowding score across all symbols (0-100)"
        )

    with col2:
        crowded_calls = len(df[df['signal'] == 'crowded_call'])
        st.metric(
            label="Crowded Calls",
            value=crowded_calls,
            help="Symbols with extreme bullish positioning"
        )

    with col3:
        crowded_puts = len(df[df['signal'] == 'crowded_put'])
        st.metric(
            label="Crowded Puts",
            value=crowded_puts,
            help="Symbols with extreme bearish positioning"
        )

    st.markdown("---")

    # Crowding score bar chart (top 20)
    st.subheader("Crowding Score by Symbol")

    top_symbols = df.head(20)

    # Color by signal type
    color_map = {
        'crowded_call': '#ff6b6b',  # Red
        'crowded_put': '#4ecdc4',   # Cyan
        'neutral': '#95e1d3',        # Green
    }

    fig = px.bar(
        top_symbols,
        x='crowding_score',
        y=top_symbols.index,
        orientation='h',
        color='signal',
        color_discrete_map=color_map,
        title="Crowding Score (Top 20 Symbols)",
        labels={'crowding_score': 'Score (0-100)', 'index': 'Symbol'},
        height=400,
    )

    fig.update_layout(
        yaxis={'categoryorder': 'total ascending'},
        xaxis_title="Crowding Score",
        yaxis_title="Symbol",
        showlegend=True,
    )

    st.plotly_chart(fig, use_container_width=True)

    # Detailed metrics table
    st.subheader("Detailed Metrics")

    # Format for display
    display_df = df.copy()
    display_df['put_call_ratio'] = display_df['put_call_ratio'].round(2)
    display_df['volume_ratio'] = display_df['volume_ratio'].round(2)
    display_df['oi_skew'] = display_df['oi_skew'].round(3)

    # Color-coded signal
    def style_signal(val):
        if val == 'crowded_call':
            return 'background-color: #ffcccc'
        elif val == 'crowded_put':
            return 'background-color: #ccfffd'
        return ''

    display_df = display_df.style.applymap(
        style_signal,
        subset=['signal']
    )

    st.dataframe(
        display_df,
        use_container_width=True,
        height=300,
    )

    # Interpretation guide
    with st.expander("📖 How to Interpret Crowding Metrics"):
        st.markdown("""
        **Crowding Score (0-100):**
        - Higher scores indicate more crowded trades
        - 0-30: Low crowding (normal positioning)
        - 30-70: Moderate crowding (watch for reversals)
        - 70-100: High crowding (exit risk elevated)

        **Signal Types:**
        - **Crowded Call**: Put/call ratio below 5th percentile (everyone bullish)
        - **Crowded Put**: Put/call ratio above 95th percentile (everyone bearish)
        - **Neutral**: Normal positioning

        **Key Metrics:**
        - **Put/Call Ratio**: Ratio of put OI to call OI
        - **Volume Ratio**: Current volume / 30-day average (>2 = spike)
        - **OI Skew**: (Put OI - Call OI) / Total OI (negative = call-heavy)

        **Usage:**
        - Crowding signals inform position sizing (not entry/exit decisions)
        - Avoid entering new positions when crowding > 70
        - Consider reducing size when multiple symbols show extreme crowding
        """)


def display_correlation_heatmap(
    symbols: Optional[List[str]] = None,
    delta_lake_path: str = "v6/data/lake",
    n_clusters: int = 10,
) -> None:
    """
    Display correlation heatmap with symbol clustering.

    Shows:
    - Clustered heatmap (70+ symbols grouped into clusters)
    - Color scale: green (low corr) to red (high corr)
    - Divergence alerts
    - Cluster analysis

    Args:
        symbols: List of symbols to analyze (default: all tracked)
        delta_lake_path: Path to Delta Lake data lake
        n_clusters: Number of clusters for grouping
    """
    st.subheader("🔗 Correlation Matrix")

    # Initialize correlation matrix
    corr_matrix = CorrelationMatrix(delta_lake_path=delta_lake_path)

    if symbols is not None:
        corr_matrix.symbols = symbols

    # Load correlation data with cache
    @st.cache_data(ttl=300)  # 5-minute cache
    def load_correlation_data(window: int, clusters: int):
        return (
            corr_matrix.calculate_correlation_matrix(window_days=window),
            corr_matrix.cluster_symbols(window_days=window, n_clusters=clusters),
        )

    corr_df, clusters = load_correlation_data(
        window=corr_matrix.CORRELATION_WINDOW,
        clusters=n_clusters,
    )

    if corr_df.empty:
        st.info("No correlation data available. Check Delta Lake data.")
        return

    # Detect divergences
    @st.cache_data(ttl=300)
    def load_divergences():
        return corr_matrix.detect_divergences()

    divergences = load_divergences()

    # Show divergence alerts
    if divergences:
        st.warning("⚠️ **Correlation Divergences Detected**")

        for div in divergences[:5]:  # Show top 5
            st.markdown(
                f"- **{div.symbol1}-{div.symbol2}**: "
                f"Correlation dropped to {div.correlation:.2f} "
                f"(z-score: {div.z_score:.2f})"
            )

        st.markdown("---")

    # Cluster summary
    st.markdown(f"**{len(corr_df)} symbols grouped into {len(clusters)} clusters**")

    # Show cluster details
    cluster_tabs = st.tabs([f"Cluster {c.cluster_id}" for c in clusters[:5]])

    for tab, cluster in zip(cluster_tabs, clusters[:5]):
        with tab:
            st.markdown(f"**{len(cluster.symbols)} symbols** | Avg correlation: {cluster.avg_correlation:.2f}")
            st.write(", ".join(cluster.symbols))

    st.markdown("---")

    # Create clustered heatmap
    st.subheader("Correlation Heatmap (Clustered)")

    # For 70+ symbols, show aggregate correlation by cluster
    if len(corr_df) > 30:
        # Aggregate by cluster
        cluster_corr = pd.DataFrame(
            index=range(len(clusters)),
            columns=range(len(clusters)),
            dtype=float,
        )

        for i, c1 in enumerate(clusters):
            for j, c2 in enumerate(clusters):
                if i == j:
                    # Average correlation within cluster
                    cluster_corr.iloc[i, j] = c1.avg_correlation
                else:
                    # Average correlation between clusters
                    symbols_1 = [s for s in c1.symbols if s in corr_df.columns]
                    symbols_2 = [s for s in c2.symbols if s in corr_df.columns]

                    if symbols_1 and symbols_2:
                        cross_corr = corr_df.loc[symbols_1, symbols_2]
                        cluster_corr.iloc[i, j] = cross_corr.values.mean()
                    else:
                        cluster_corr.iloc[i, j] = 0.0

        # Create heatmap
        cluster_labels = [f"C{c.cluster_id} ({c.size})" for c in clusters]

        fig = px.imshow(
            cluster_corr,
            labels=dict(x="Cluster", y="Cluster", color="Correlation"),
            x=cluster_labels,
            y=cluster_labels,
            color_continuous_scale='RdYlGn',
            color_continuous_midpoint=0.0,
            aspect="auto",
            title="Cluster Correlation Matrix",
        )

        fig.update_layout(
            xaxis_title="Cluster",
            yaxis_title="Cluster",
            height=500,
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        # Show full heatmap for smaller symbol sets
        fig = px.imshow(
            corr_df,
            labels=dict(x="Symbol", y="Symbol", color="Correlation"),
            x=corr_df.columns,
            y=corr_df.columns,
            color_continuous_scale='RdYlGn',
            color_continuous_midpoint=0.0,
            aspect="auto",
            title="Symbol Correlation Matrix",
        )

        fig.update_layout(
            xaxis_title="Symbol",
            yaxis_title="Symbol",
            height=600,
        )

        st.plotly_chart(fig, use_container_width=True)

    # Interpretation guide
    with st.expander("📖 How to Interpret Correlation Metrics"):
        st.markdown("""
        **Correlation Coefficient:**
        - **+1.0**: Perfect positive correlation (move together)
        - **0.0**: No correlation (independent movement)
        - **-1.0**: Perfect negative correlation (move opposite)

        **Color Scale:**
        - **Red**: High positive correlation (> 0.7)
        - **Yellow**: Moderate correlation (0.3 to 0.7)
        - **Green**: Low/negative correlation (< 0.3)

        **Correlation Spikes:**
        - Assets moving together (> 0.9 correlation)
        - Indicates risk-on or risk-off regime
        - Reduced diversification benefits

        **Correlation Divergences:**
        - Normally correlated assets breaking down
        - Signals regime change, news event, or data issue
        - Create opportunities for pairs trading

        **Usage:**
        - Monitor correlation spikes for crowding risk
        - Use divergences for mean reversion opportunities
        - Ensure portfolio diversification across clusters
        """)


def display_correlation_spikes(
    symbols: Optional[List[str]] = None,
    delta_lake_path: str = "v6/data/lake",
    top_n: int = 10,
) -> None:
    """
    Display correlation spikes (highly correlated pairs).

    Args:
        symbols: List of symbols to analyze
        delta_lake_path: Path to Delta Lake data lake
        top_n: Number of top pairs to show
    """
    st.subheader("📈 Correlation Spikes")

    # Initialize correlation matrix
    corr_matrix = CorrelationMatrix(delta_lake_path=delta_lake_path)

    if symbols is not None:
        corr_matrix.symbols = symbols

    # Load spike data with cache
    @st.cache_data(ttl=300)
    def load_spike_data(n: int):
        return corr_matrix.detect_correlation_spike(top_n=n)

    spikes = load_spike_data(top_n)

    if not spikes:
        st.info("No correlation spikes detected.")
        return

    # Create DataFrame
    spike_data = pd.DataFrame([
        {
            'Pair': f"{s.symbol1}-{s.symbol2}",
            'Correlation': s.correlation,
            'Z-Score': s.z_score,
        }
        for s in spikes
    ])

    # Display table
    st.dataframe(
        spike_data,
        use_container_width=True,
        hide_index=True,
    )

    # Highlight top spike
    top_spike = spikes[0]
    st.warning(
        f"⚠️ **Highest Correlation**: {top_spike.symbol1}-{top_spike.symbol2} "
        f"at {top_spike.correlation:.3f} (z-score: {top_spike.z_score:.2f})"
    )


def display_crowding_and_correlation(
    symbols: Optional[List[str]] = None,
    delta_lake_path: str = "v6/data/lake",
) -> None:
    """
    Display full crowding and correlation dashboard.

    Combines all components into a single view with tabs.

    Args:
        symbols: List of symbols to analyze
        delta_lake_path: Path to Delta Lake data lake
    """
    st.title("🚦 Market Crowding & Correlation Analysis")

    # Auto-refresh info
    st.caption("Data refreshes every 5 minutes | Correlations based on 20-day rolling window")

    # Tabs
    tab1, tab2, tab3 = st.tabs([
        "🚦 Crowding Metrics",
        "🔗 Correlation Matrix",
        "📈 Correlation Spikes"
    ])

    with tab1:
        display_crowding_metrics(symbols=symbols, delta_lake_path=delta_lake_path)

    with tab2:
        display_correlation_heatmap(symbols=symbols, delta_lake_path=delta_lake_path)

    with tab3:
        display_correlation_spikes(symbols=symbols, delta_lake_path=delta_lake_path)

    # Footer
    st.markdown("---")
    st.caption(
        "💡 **Tip**: Crowding signals are informational only. "
        "Use them to inform position sizing, not entry/exit decisions."
    )
