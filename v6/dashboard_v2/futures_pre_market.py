"""
Futures Pre-Market Dashboard Component

Displays pre-market futures movement (ES/NQ/RTY) with % change from previous close,
5-day moving average context, and color-coded indicators.

Purpose: Provide early signals about market direction before ETFs open at 9:30 AM ET.
"""

from datetime import datetime
from typing import Dict, Optional

import polars as pl
import plotly.graph_objects as go
import streamlit as st
from deltalake import DeltaTable


@st.cache_data(ttl=30)
def load_futures_pre_market_data(
    table_path: str = "data/lake/futures_snapshots"
) -> Dict[str, Dict]:
    """
    Load latest futures pre-market data from Delta Lake.

    Args:
        table_path: Path to Delta Lake table

    Returns:
        Dictionary with symbol data including current price, % change, 5-day MA

    Note:
        Cached for 30 seconds to avoid repeated reads.
    """
    try:
        # Check if table exists
        if not DeltaTable.is_deltatable(table_path):
            return {}

        # Read from Delta Lake
        dt = DeltaTable(table_path)
        df = pl.from_pandas(dt.to_pandas())

        if df.is_empty():
            return {}

        # Get latest snapshot for each symbol
        latest = df.sort("timestamp", descending=True).group_by("symbol").first()

        # Calculate 5-day MA for each symbol
        result = {}
        for row in latest.iter_rows(named=True):
            symbol = row["symbol"]

            # Get 5-day MA
            ma_5day = calculate_5day_ma_from_df(df, symbol)

            # Calculate % change from previous close
            current = row.get("last")
            previous_close = row.get("previous_close", current)

            if current and previous_close and previous_close > 0:
                pct_change = ((current - previous_close) / previous_close) * 100
            else:
                pct_change = 0.0

            result[symbol] = {
                "symbol": symbol,
                "current_price": current,
                "previous_close": previous_close,
                "pct_change": round(pct_change, 2),
                "ma_5day": ma_5day,
                "timestamp": row["timestamp"],
                "bid": row.get("bid"),
                "ask": row.get("ask"),
                "volume": row.get("volume", 0),
            }

        return result

    except Exception as e:
        st.error(f"Error loading futures data: {e}")
        return {}


def calculate_5day_ma_from_df(df: pl.DataFrame, symbol: str) -> Optional[float]:
    """
    Calculate 5-day moving average from DataFrame.

    Args:
        df: Polars DataFrame with futures data
        symbol: Futures symbol

    Returns:
        5-day MA or None if insufficient data
    """
    try:
        # Filter by symbol
        symbol_df = df.filter(pl.col("symbol") == symbol)

        if symbol_df.is_empty():
            return None

        # Get last 5 days of data (use last snapshot per day)
        symbol_df = symbol_df.with_columns(
            pl.col("timestamp").dt.date().alias("date")
        )

        daily_closes = symbol_df.group_by("date").agg(
            pl.col("last").last()
        ).sort("date", descending=True).head(5)

        if len(daily_closes) < 2:
            return None

        # Calculate MA
        ma_5day = daily_closes.select(pl.col("last").mean()).item()
        return round(ma_5day, 2)

    except Exception:
        return None


def create_sparkline(
    df: pl.DataFrame,
    symbol: str,
    days: int = 5
) -> go.Figure:
    """
    Create sparkline chart showing price history.

    Args:
        df: Polars DataFrame with futures data
        symbol: Futures symbol
        days: Number of days to show

    Returns:
        Plotly figure
    """
    try:
        # Filter by symbol and recent days
        symbol_df = df.filter(
            (pl.col("symbol") == symbol) &
            (pl.col("timestamp") >= pl.datetime("now") - pl.duration(days=days))
        ).sort("timestamp")

        if symbol_df.is_empty() or len(symbol_df) < 2:
            # Return empty figure
            fig = go.Figure()
            fig.update_layout(
                showlegend=False,
                margin=dict(l=0, r=0, t=0, b=0),
                height=60,
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
            )
            return fig

        # Create sparkline
        fig = go.Figure()

        # Determine color based on trend
        first_price = symbol_df.row(0)["last"]
        last_price = symbol_df.row(-1)["last"]
        line_color = "#22c55e" if last_price >= first_price else "#ef4444"

        fig.add_trace(
            go.Scatter(
                x=symbol_df["timestamp"],
                y=symbol_df["last"],
                mode="lines",
                line=dict(color=line_color, width=2),
                fill="tozeroy",
                fillcolor=f"rgba({34 if last_price >= first_price else 239}, {197 if last_price >= first_price else 68}, {94 if last_price >= first_price else 68}, 0.1)",
            )
        )

        fig.update_layout(
            showlegend=False,
            margin=dict(l=0, r=0, t=0, b=0),
            height=60,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            xaxis=dict(showgrid=False, showticklabels=False),
            yaxis=dict(showgrid=False, showticklabels=False),
        )

        return fig

    except Exception:
        # Return empty figure on error
        fig = go.Figure()
        fig.update_layout(
            showlegend=False,
            margin=dict(l=0, r=0, t=0, b=0),
            height=60,
        )
        return fig


def get_time_badge() -> str:
    """
    Get time-based badge for market status.

    Returns:
        Badge text: "Pre-Market" or "Regular Hours"
    """
    now = datetime.now()
    # 9:30 AM ET = 14:30 UTC (roughly, accounting for DST)
    # For simplicity, using 14:30 UTC
    if now.hour < 14 or (now.hour == 14 and now.minute < 30):
        return "🌙 Pre-Market"
    else:
        return "☀️ Regular Hours"


def display_futures_pre_market(
    futures_data: Optional[Dict[str, Dict]] = None,
    table_path: str = "data/lake/futures_snapshots"
) -> None:
    """
    Display futures pre-market data in 3-column layout.

    Shows ES, NQ, RTY with current price, % change, 5-day MA, and sparkline.

    Args:
        futures_data: Pre-loaded futures data (optional, loads from table if None)
        table_path: Path to Delta Lake table
    """
    # Load data if not provided
    if futures_data is None:
        futures_data = load_futures_pre_market_data(table_path)

    # Section header with time badge
    col1, col2 = st.columns([3, 1])
    with col1:
        st.markdown("### 📊 Pre-Market Futures Movement")
    with col2:
        st.markdown(f"<div style='text-align: right; padding: 8px 0;'>{get_time_badge()}</div>",
                   unsafe_allow_html=True)

    st.markdown("*Early signals about market direction before ETFs open at 9:30 AM ET*")

    # Check if data available
    if not futures_data:
        st.info("No futures data available. Ensure data collection is running.")
        return

    # Load historical data for sparklines
    try:
        dt = DeltaTable(table_path)
        hist_df = pl.from_pandas(dt.to_pandas())
    except Exception:
        hist_df = pl.DataFrame()

    # Define symbols to display
    symbols = ["ES", "NQ", "RTY"]
    symbol_names = {
        "ES": "E-mini S&P 500",
        "NQ": "E-mini Nasdaq 100",
        "RTY": "E-mini Russell 2000"
    }

    # Create 3 columns
    cols = st.columns(3)

    for idx, symbol in enumerate(symbols):
        col = cols[idx]
        data = futures_data.get(symbol)

        if not data:
            col.warning(f"No data for {symbol}")
            continue

        # Extract values
        current = data.get("current_price")
        pct_change = data.get("pct_change", 0.0)
        ma_5day = data.get("ma_5day")

        # Determine color
        if pct_change > 0:
            color = "#22c55e"  # green
            arrow = "↑"
        elif pct_change < 0:
            color = "#ef4444"  # red
            arrow = "↓"
        else:
            color = "#64748b"  # gray
            arrow = "→"

        # Display in column
        with col:
            # Symbol name
            st.markdown(f"<h4 style='margin: 0;'>{symbol}</h4>",
                       unsafe_allow_html=True)
            st.caption(symbol_names.get(symbol, ""))

            # Current price
            if current:
                st.metric(
                    label="Current",
                    value=f"{current:.2f}",
                    delta=f"{arrow} {abs(pct_change):.2f}%" if pct_change != 0 else "0.00%",
                    delta_color="normal" if pct_change >= 0 else "inverse"
                )
            else:
                st.metric("Current", "N/A")

            # 5-day MA
            if ma_5day:
                st.caption(f"5-day MA: {ma_5day:.2f}")
            else:
                st.caption("5-day MA: N/A")

            # Sparkline
            if not hist_df.is_empty():
                sparkline = create_sparkline(hist_df, symbol, days=5)
                st.plotly_chart(sparkline, use_container_width=True)

            # Timestamp
            if data.get("timestamp"):
                ts = data["timestamp"]
                if isinstance(ts, datetime):
                    ts_str = ts.strftime("%H:%M:%S")
                else:
                    ts_str = str(ts)
                st.caption(f"Updated: {ts_str}")

    # Add refresh hint
    st.caption("🔄 Data refreshes every 30 seconds")
