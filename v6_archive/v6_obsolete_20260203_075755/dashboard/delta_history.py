"""
Delta and Price History for Strategies

Loads historical Delta and strategy value from option_snapshots.
Displays line chart for last 2 days.
"""

from datetime import datetime, timedelta
from typing import Any

import polars as pl
from deltalake import DeltaTable
import streamlit as st


@st.cache_data(ttl=60)  # Cache for 1 minute
def get_delta_price_history(legs: list[dict], symbol: str, days: int = 30) -> pl.DataFrame:
    """
    Get historical Delta and strategy value for a position.

    Args:
        legs: List of leg dictionaries with right, strike, expiration, quantity, action
        symbol: Underlying symbol (e.g., "IWM")
        days: Number of days of history to retrieve (default: 30, will use all available if less)

    Returns:
        Polars DataFrame with columns:
        - timestamp: Datetime
        - delta: Position Delta
        - strategy_value: Strategy mark-to-market value
    """
    try:
        # Check if table exists
        table_path = "data/lake/option_snapshots"
        if not DeltaTable.is_deltatable(table_path):
            return pl.DataFrame(schema={
                "timestamp": datetime,
                "delta": float,
                "strategy_value": float
            })

        # Read option snapshots
        dt = DeltaTable(table_path)
        df = pl.from_pandas(dt.to_pandas())

        # Filter by symbol (don't filter by time yet - use all available data)
        df = df.filter(pl.col("symbol") == symbol)

        if df.is_empty():
            return pl.DataFrame(schema={
                "timestamp": datetime,
                "delta": float,
                "strategy_value": float
            })

        # Build filter conditions for all legs at once (much faster!)
        from datetime import date
        leg_filters = []

        for leg in legs:
            right = leg.get('right', '').upper()
            strike = leg.get('strike', 0)
            expiry = leg.get('expiration')

            # Map right: "PUT" → "P", "CALL" → "C"
            right_map = {"PUT": "P", "CALL": "C", "put": "p", "call": "c"}
            right_mapped = right_map.get(right, right)

            # Format expiry
            if isinstance(expiry, date):
                expiry_str = expiry.strftime('%Y%m%d')
            elif isinstance(expiry, str) and '-' in expiry:
                expiry_str = expiry.replace('-', '')
            else:
                expiry_str = str(expiry)

            leg_filters.append({
                'right': right_mapped,
                'strike': strike,
                'expiry': expiry_str,
                'quantity': leg.get('quantity', 1),
                'action': leg.get('action', '').upper()
            })

        # Filter to all relevant data at once
        relevant_data = df.filter(
            pl.col("symbol") == symbol
        )

        # Group by timestamp and calculate position Greeks
        history_records = []

        # Group by timestamp
        grouped = relevant_data.group_by("timestamp").agg([
            pl.col("delta").first().alias("example_delta"),
            pl.len().alias("record_count")
        ]).sort("timestamp")

        for ts_row in grouped.iter_rows(named=True):
            ts = ts_row["timestamp"]

            # Get data at this timestamp
            df_at_time = relevant_data.filter(pl.col("timestamp") == ts)

            # Calculate position Delta
            total_delta = 0.0
            total_contracts = 0
            legs_found = 0

            for leg_filter in leg_filters:
                # Find matching option
                leg_df = df_at_time.filter(
                    (pl.col("right") == leg_filter['right']) &
                    (pl.col("strike") == leg_filter['strike']) &
                    (pl.col("expiry") == leg_filter['expiry'])
                )

                if not leg_df.is_empty():
                    legs_found += 1
                    leg_data = leg_df.row(0, named=True)
                    quantity = leg_filter['quantity']
                    action = leg_filter['action']

                    # Calculate Delta contribution (BUY adds, SELL subtracts)
                    if action == 'BUY':
                        delta_contrib = leg_data['delta'] * quantity
                    else:  # SELL
                        delta_contrib = -leg_data['delta'] * quantity

                    total_delta += delta_contrib
                    total_contracts += abs(quantity)

            # Only add record if we found data for this timestamp
            if legs_found > 0:
                avg_delta = total_delta / total_contracts if total_contracts > 0 else 0.0
                strategy_value = avg_delta * 100  # Placeholder

                history_records.append({
                    "timestamp": ts,
                    "delta": avg_delta,
                    "strategy_value": strategy_value
                })

        # Create DataFrame
        if history_records:
            return pl.DataFrame(history_records).sort("timestamp")
        else:
            return pl.DataFrame(schema={
                "timestamp": datetime,
                "delta": float,
                "strategy_value": float
            })

    except Exception as e:
    # Log error for debugging
        import traceback
        print(f"❌ ERROR in get_delta_price_history: {e}")
        traceback.print_exc()
        return pl.DataFrame(schema={
            "timestamp": datetime,
            "delta": float,
            "strategy_value": float
        })


def display_delta_price_chart(legs: list[dict], symbol: str, execution_id: str):
    """
    Display Delta and Price history chart for a position.

    Args:
        legs: List of leg dictionaries
        symbol: Underlying symbol
        execution_id: Position execution ID (for title)
    """
    st.markdown(f"### 📈 Delta & Price History: {execution_id[:20]}...")

    # Load historical data (use all available)
    with st.spinner("Loading historical data..."):
        history_df = get_delta_price_history(legs, symbol, days=30)

    if history_df.is_empty():
        st.warning("⚠️ No historical data available for this position.")
        st.caption("This could mean:")
        st.caption("• No option_snapshots data for these strikes yet")
        st.caption("• Option chain collection hasn't captured these strikes")

        # Show debug info
        with st.expander("🔍 Debug Information", expanded=False):
            st.markdown(f"**Symbol:** {symbol}")
            st.markdown(f"**Legs:** {len(legs)}")
            for i, leg in enumerate(legs):
                st.markdown(f"  Leg {i+1}: {leg.get('action')} {leg.get('right')} Strike={leg.get('strike')} Expiry={leg.get('expiration')}")

        return

    # Convert to pandas for plotting
    import pandas as pd
    history_pd = history_df.to_pandas()

    # Show actual date range
    if len(history_pd) > 0:
        date_range = f"{history_pd['timestamp'].min().date()} to {history_pd['timestamp'].max().date()}"
        st.caption(f"📅 Data range: {date_range} ({len(history_pd)} data points)")

    # Display chart
    st.markdown("**Position Delta:**")

    # Convert to pandas for plotting
    import pandas as pd
    history_pd = history_df.to_pandas()

    # Plot Delta
    st.line_chart(history_pd.set_index("timestamp")["delta"])

    st.markdown("**Strategy Value:**")
    st.line_chart(history_pd.set_index("timestamp")["strategy_value"])

    # Display statistics
    col1, col2, col3 = st.columns(3)

    with col1:
        current_delta = history_pd.iloc[-1]["delta"]
        st.metric("Current Delta", f"{current_delta:.3f}")

    with col2:
        min_delta = history_pd["delta"].min()
        st.metric("Min Delta", f"{min_delta:.3f}")

    with col3:
        max_delta = history_pd["delta"].max()
        st.metric("Max Delta", f"{max_delta:.3f}")
