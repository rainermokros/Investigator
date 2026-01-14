"""Planned Orders Page: Strategy execution planning + margin."""

import streamlit as st
import pandas as pd
from typing import Optional


@st.cache_data(ttl=300)
def load_todays_predictions():
    """Load today's ML predictions for strategy planning."""
    from v4.dashboard.components.data_loader import DashboardDataLoader
    loader = DashboardDataLoader()
    return loader.get_latest_predictions()


def show():
    """Display planned orders page."""
    st.header("📋 Planned Orders")

    # Load predictions
    predictions_df = load_todays_predictions()

    if predictions_df.empty:
        st.warning("No predictions available for today.")
        st.info("Predictions will appear once the ML pipeline runs.")
        return

    # Plan strategies
    from v4.dashboard.components.strategy_planner import StrategyPlanner
    planner = StrategyPlanner()
    planned_df = planner.plan_strategies(predictions_df)

    # Calculate margin for each strategy
    planned_df['margin_required'] = planned_df.apply(
        lambda row: planner.estimate_margin_requirement(
            row['strategy_type'],
            row['symbol']
        ),
        axis=1
    )

    # Filter out NONE strategies
    active_strategies = planned_df[planned_df['strategy_type'] != 'NONE'].copy()
    skipped_strategies = planned_df[planned_df['strategy_type'] == 'NONE'].copy()

    # Margin Summary Cards
    st.subheader("Margin Summary")
    col1, col2, col3, col4 = st.columns(4)

    total_margin = active_strategies['margin_required'].sum()
    strategies_count = len(active_strategies)
    skipped_count = len(skipped_strategies)
    avg_confidence = active_strategies['confidence'].mean() if strategies_count > 0 else 0

    with col1:
        st.metric(
            label="Total Margin Required",
            value=f"${total_margin:,.0f}"
        )

    with col2:
        st.metric(
            label="Strategies to Execute",
            value=strategies_count
        )

    with col3:
        st.metric(
            label="Strategies to Skip",
            value=skipped_count,
            delta=f"Low confidence"
        )

    with col4:
        st.metric(
            label="Average Confidence",
            value=f"{avg_confidence:.1%}" if avg_confidence > 0 else "N/A"
        )

    st.markdown("---")

    # Active Strategies Table
    if strategies_count > 0:
        st.subheader("Planned Orders")

        # Sort by confidence descending
        active_strategies = active_strategies.sort_values('confidence', ascending=False)

        # Display table with styling
        for idx, row in active_strategies.iterrows():
            # Color-code based on strategy type
            strategy_type = row['strategy_type']

            if strategy_type == 'CALL_SPREAD':
                bg_color = '#d4edda'
                icon = '📈'
            elif strategy_type == 'PUT_SPREAD':
                bg_color = '#f8d7da'
                icon = '📉'
            else:  # IRON_CONDOR
                bg_color = '#d1ecf1'
                icon = '⚖️'

            # Create expandable section for each strategy
            with st.expander(
                f"{icon} {row['symbol']} - {strategy_type} (Confidence: {row['confidence']:.1%})",
                expanded=False
            ):
                col1, col2, col3 = st.columns(3)

                with col1:
                    st.write("**Strategy:**")
                    st.write(strategy_type)

                with col2:
                    st.write("**Margin Required:**")
                    st.write(f"${row['margin_required']:,.0f}")

                with col3:
                    st.write("**Reason:**")
                    st.write(row['reason'])

                st.markdown("---")

                # Detailed prediction info
                pred_row = predictions_df[predictions_df['symbol'] == row['symbol']].iloc[0]

                col4, col5, col6 = st.columns(3)

                with col4:
                    st.write("**Probability UP:**")
                    st.write(f"{pred_row.get('prob_UP', 0):.1%}")

                with col5:
                    st.write("**Probability DOWN:**")
                    st.write(f"{pred_row.get('prob_DOWN', 0):.1%}")

                with col6:
                    # Determine risk level
                    conf = row['confidence']
                    if conf >= 0.70:
                        risk_level = "Low"
                        risk_color = "🟢"
                    elif conf >= 0.50:
                        risk_level = "Medium"
                        risk_color = "🟡"
                    else:
                        risk_level = "High"
                        risk_color = "🔴"

                    st.write("**Risk Level:**")
                    st.write(f"{risk_color} {risk_level}")

                # Strategy parameters (placeholder for future implementation)
                st.info("Strategy parameters (strike width, expiration) will be calculated during execution")

        # Execution controls
        st.markdown("---")
        st.subheader("Execution Controls")

        col1, col2 = st.columns(2)

        with col1:
            st.button(
                "⚡ Execute All Strategies",
                type="primary",
                disabled=True,
                help="Execution not implemented in dashboard. Use v4/scripts/execute_ml_strategies.py"
            )

        with col2:
            st.button(
                "✅ Execute Selected Strategies",
                type="secondary",
                disabled=True,
                help="Execution not implemented in dashboard. Use v4/scripts/execute_ml_strategies.py"
            )

        st.warning(
            "⚠️ **Execution not implemented in dashboard**. "
            "Please use `v4/scripts/execute_ml_strategies.py` to execute strategies."
        )

    else:
        st.info("No strategies to execute today. All predictions are below the confidence threshold.")

    # Show skipped strategies if any
    if skipped_count > 0:
        st.markdown("---")
        st.subheader("Skipped Strategies")

        for idx, row in skipped_strategies.iterrows():
            st.write(f"**{row['symbol']}**: {row['reason']}")
