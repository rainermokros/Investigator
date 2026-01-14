"""Open Strategies Page: Greeks + P&L monitoring."""

import streamlit as st
import pandas as pd
from typing import Optional


@st.cache_data(ttl=60)
def load_open_strategies():
    """Load open strategies from database (1-minute cache for real-time monitoring)."""
    from v4.dashboard.components.data_loader import DashboardDataLoader
    from v4.dashboard.components.kpi_calculator import KPICalculator

    loader = DashboardDataLoader()
    strategies_df = loader.get_open_strategies()
    legs_df = loader.get_option_legs(status='OPEN')

    return strategies_df, legs_df


def show():
    """Display open strategies page."""
    st.header("💼 Open Strategies")

    # Load data
    strategies_df, legs_df = load_open_strategies()

    if strategies_df.empty:
        st.warning("No open strategies found.")
        st.info("Strategies will appear here once they are executed.")
        return

    # Group strategies by date and type
    from v4.dashboard.components.kpi_calculator import KPICalculator
    calculator = KPICalculator()
    grouped_df = calculator.group_strategies_by_date_and_type(strategies_df, legs_df)

    if grouped_df.empty:
        st.warning("No strategy data available.")
        return

    # KPI Cards
    st.subheader("Portfolio Overview")
    col1, col2, col3, col4, col5, col6 = st.columns(6)

    total_strategies = grouped_df['count'].sum()
    total_delta = grouped_df['net_delta'].sum()
    total_unrealized_pnl = grouped_df['total_unrealized_pnl'].sum()
    legs_at_tp = grouped_df['tp_triggered'].sum()
    legs_at_sl = grouped_df['sl_triggered'].sum()
    legs_near_dte = grouped_df['dte_triggered'].sum()

    with col1:
        st.metric(
            label="Open Strategies",
            value=total_strategies
        )

    with col2:
        st.metric(
            label="Net Delta",
            value=f"{total_delta:.2f}",
            delta=f"Bullish" if total_delta > 0 else "Bearish"
        )

    with col3:
        st.metric(
            label="Unrealized P&L",
            value=f"${total_unrealized_pnl:,.0f}",
            delta=f"{'+' if total_unrealized_pnl >= 0 else ''}${total_unrealized_pnl:,.0f}"
        )

    with col4:
        st.metric(
            label="At TP",
            value=int(legs_at_tp),
            delta="Take Profit"
        )

    with col5:
        st.metric(
            label="At SL",
            value=int(legs_at_sl),
            delta="Stop Loss",
            delta_color="inverse"
        )

    with col6:
        st.metric(
            label="Near DTE",
            value=int(legs_near_dte),
            delta="Days to Expiration"
        )

    st.markdown("---")

    # Filters
    st.subheader("Filters")
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        symbol_filter = st.multiselect(
            "Filter by Symbol",
            options=grouped_df['symbol'].unique().tolist(),
            default=grouped_df['symbol'].unique().tolist()
        )

    with col2:
        strategy_filter = st.multiselect(
            "Filter by Strategy",
            options=grouped_df['strategy_type'].unique().tolist(),
            default=grouped_df['strategy_type'].unique().tolist()
        )

    with col3:
        status_filter = st.selectbox(
            "Filter by Status",
            options=["All", "At TP", "At SL", "Near DTE"],
            index=0
        )

    with col4:
        date_range = st.date_input(
            "Date Range",
            value=(grouped_df['execution_date'].min().date(),
                   grouped_df['execution_date'].max().date())
        )

    # Apply filters
    filtered_df = grouped_df.copy()

    if symbol_filter:
        filtered_df = filtered_df[filtered_df['symbol'].isin(symbol_filter)]

    if strategy_filter:
        filtered_df = filtered_df[filtered_df['strategy_type'].isin(strategy_filter)]

    if status_filter == "At TP":
        filtered_df = filtered_df[filtered_df['tp_triggered'] > 0]
    elif status_filter == "At SL":
        filtered_df = filtered_df[filtered_df['sl_triggered'] > 0]
    elif status_filter == "Near DTE":
        filtered_df = filtered_df[filtered_df['dte_triggered'] > 0]

    if len(date_range) == 2:
        start_date, end_date = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
        filtered_df = filtered_df[
            (filtered_df['execution_date'] >= start_date) &
            (filtered_df['execution_date'] <= end_date)
        ]

    st.markdown("---")

    # Summary Table
    st.subheader(f"Strategy Summary ({len(filtered_df)} groups)")

    if not filtered_df.empty:
        # Sort by date descending, then strategy
        filtered_df = filtered_df.sort_values(['execution_date', 'strategy_type'], ascending=[False, True])

        # Display table
        for idx, row in filtered_df.iterrows():
            # Format P&L with color
            total_pnl = row['total_pnl']
            pnl_color = "🟢" if total_pnl >= 0 else "🔴"

            # Status indicators
            tp_status = "🎯" if row['tp_triggered'] > 0 else "✅"
            sl_status = "⚠️" if row['sl_triggered'] > 0 else "✅"
            dte_status = "⏰" if row['dte_triggered'] > 0 else "✅"

            with st.expander(
                f"{row['execution_date'].strftime('%Y-%m-%d')} | "
                f"{row['strategy_type']} | "
                f"{row['symbol']} | "
                f"Count: {row['count']} | "
                f"Delta: {row['net_delta']:.2f} | "
                f"P&L: {pnl_color} ${total_pnl:,.0f}",
                expanded=False
            ):
                # KPIs for this group
                col1, col2, col3, col4 = st.columns(4)

                with col1:
                    st.write("**Realized P&L:**")
                    st.write(f"${row['total_realized_pnl']:,.0f}")

                with col2:
                    st.write("**Unrealized P&L:**")
                    st.write(f"${row['total_unrealized_pnl']:,.0f}")

                with col3:
                    st.write("**Net Delta:**")
                    st.write(f"{row['net_delta']:.2f}")

                with col4:
                    st.write("**Status:**")
                    st.write(f"TP: {tp_status} | SL: {sl_status} | DTE: {dte_status}")

                st.markdown("---")

                # Show individual legs
                st.write("**Option Legs:**")

                # Get legs for this strategy group
                group_legs = legs_df[
                    (legs_df['strategy_id'] == row['strategy_id'])
                ]

                if not group_legs.empty:
                    for _, leg in group_legs.iterrows():
                        leg_col1, leg_col2, leg_col3 = st.columns(3)

                        with leg_col1:
                            st.write(f"**Leg {leg['leg_number']}**: {leg['action']} {leg['right']} {leg['strike']}")

                        with leg_col2:
                            leg_pnl = leg.get('unrealized_pnl', 0)
                            st.write(f"P&L: ${leg_pnl:,.0f}")

                        with leg_col3:
                            st.write(f"Delta: {leg.get('delta', 0):.2f}")

                        # Greeks
                        greek_col1, greek_col2, greek_col3, greek_col4 = st.columns(4)
                        with greek_col1:
                            st.caption(f"Delta: {leg.get('delta', 0):.3f}")
                        with greek_col2:
                            st.caption(f"Gamma: {leg.get('gamma', 0):.3f}")
                        with greek_col3:
                            st.caption(f"Theta: {leg.get('theta', 0):.2f}")
                        with greek_col4:
                            st.caption(f"Vega: {leg.get('vega', 0):.2f}")

                        st.markdown("---")
                else:
                    st.info("No leg details available")

    else:
        st.info("No strategies match the current filters.")

    st.markdown("---")

    # Greeks Heatmap
    st.subheader("Greeks Exposure Heatmap")

    if not filtered_df.empty:
        from v4.dashboard.components.charts import create_greeks_heatmap
        fig = create_greeks_heatmap(filtered_df)
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("---")

    # Charts section with tabs
    st.subheader("Charts")
    tab1, tab2, tab3 = st.tabs(["P&L by Strategy", "Delta Exposure", "Greeks Distribution"])

    with tab1:
        if not filtered_df.empty:
            from v4.dashboard.components.charts import create_pnl_by_strategy_chart
            fig = create_pnl_by_strategy_chart(filtered_df)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No data to display")

    with tab2:
        if not filtered_df.empty:
            from v4.dashboard.components.charts import create_delta_exposure_chart
            fig = create_delta_exposure_chart(filtered_df)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No data to display")

    with tab3:
        if not filtered_df.empty:
            st.info("Greeks distribution chart coming soon")
        else:
            st.info("No data to display")
