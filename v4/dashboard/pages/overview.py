"""Overview Page: Data collection health + ML predictions."""

import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import plotly.graph_objects as go

from v4.dashboard.components.data_loader import DashboardDataLoader
from v4.dashboard.components.charts import (
    create_probability_bar_chart,
    create_probability_trend_chart,
    create_freshness_gauge
)


@st.cache_data(ttl=300)  # 5-minute cache
def load_data():
    """Load data for overview page with caching."""
    loader = DashboardDataLoader()
    return {
        'last_updates': loader.get_last_updates(),
        'predictions': loader.get_ml_predictions(days_back=7),
        'latest': loader.get_latest_predictions(),
        'accuracy': loader.get_prediction_accuracy(days_back=60)
    }


def calculate_freshness(last_update: datetime):
    """
    Calculate freshness status for a timestamp.

    Args:
        last_update: Datetime of last update

    Returns:
        Tuple of (status, emoji, hours_ago)
    """
    hours_ago = (datetime.now() - last_update).total_seconds() / 3600
    if hours_ago < 24:
        return 'Fresh', '🟢', hours_ago
    elif hours_ago < 48:
        return 'Stale', '🟡', hours_ago
    else:
        return 'Critical', '🔴', hours_ago


def render_data_health(last_updates_df: pd.DataFrame, selected_symbols: list):
    """
    Render Data Collection Health section.

    Args:
        last_updates_df: DataFrame with last_updates data
        selected_symbols: List of selected symbols to filter by
    """
    st.subheader("📡 Data Collection Health")

    if last_updates_df.empty:
        st.warning("No data available")
        return

    # Calculate freshness for all rows
    df = last_updates_df.copy()
    freshness_data = df['last_update'].apply(calculate_freshness)
    df['status'] = [x[0] for x in freshness_data]
    df['emoji'] = [x[1] for x in freshness_data]
    df['hours_ago'] = [x[2] for x in freshness_data]

    # Filter by selected symbols
    df = df[df['symbol'].isin(selected_symbols)]

    # KPI Metrics
    col1, col2, col3, col4 = st.columns(4)
    total_views = len(df)
    fresh_count = len(df[df['status'] == 'Fresh'])
    stale_count = len(df[df['status'] == 'Stale'])
    critical_count = len(df[df['status'] == 'Critical'])

    with col1:
        st.metric("Total Data Views", total_views)
    with col2:
        st.metric("Fresh (< 24h)", fresh_count, delta_color="normal")
    with col3:
        st.metric("Stale (24-48h)", stale_count, delta_color="off")
    with col4:
        st.metric("Critical (> 48h)", critical_count, delta_color="inverse")

    st.markdown("---")

    # Freshness gauge
    fresh_pct = (fresh_count / total_views * 100) if total_views > 0 else 0
    col1, col2 = st.columns([1, 2])
    with col1:
        fig = create_freshness_gauge(fresh_pct)
        st.plotly_chart(fig, width="stretch")
    with col2:
        st.info(f"""
        **Freshness Summary:**
        - {fresh_pct:.1f}% of data views are fresh (updated in last 24 hours)
        - {stale_count} views need attention (updated 24-48 hours ago)
        - {critical_count} views are critical (updated more than 48 hours ago)
        """)

    st.markdown("---")

    # Freshness filter
    status_filter = st.selectbox(
        "Filter by Status",
        ["All", "Fresh", "Stale", "Critical"],
        key="health_status_filter"
    )

    if status_filter != "All":
        df = df[df['status'] == status_filter]

    # Display table
    display_df = df[[
        'symbol', 'what_to_show', 'sec_type',
        'last_update', 'hours_ago', 'emoji'
    ]].copy()

    display_df['last_update'] = display_df['last_update'].dt.strftime('%Y-%m-%d %H:%M:%S')
    display_df['hours_ago'] = display_df['hours_ago'].round(1)

    display_df.columns = [
        'Symbol', 'Data Type', 'Security Type',
        'Last Update', 'Hours Ago', 'Status'
    ]

    st.dataframe(
        display_df,
        width="stretch",
        hide_index=True
    )


def render_ml_predictions(
    predictions_df: pd.DataFrame,
    latest_df: pd.DataFrame,
    accuracy_df: pd.DataFrame,
    selected_symbols: list,
    date_range
):
    """
    Render ML Predictions section.

    Args:
        predictions_df: DataFrame with historical predictions
        latest_df: DataFrame with latest predictions per symbol
        accuracy_df: DataFrame with prediction accuracy results
        selected_symbols: List of selected symbols
        date_range: Tuple of (start_date, end_date)
    """
    st.subheader("🤖 ML Predictions")

    if latest_df.empty:
        st.warning("No predictions available")
        return

    # Filter latest by selected symbols
    latest_filtered = latest_df[latest_df['symbol'].isin(selected_symbols)].copy()

    # Latest Predictions - Compact Table
    st.markdown("### Latest Predictions")

    # Format the table data
    display_df = latest_filtered[[
        'symbol', 'date', 'predicted_class', 'confidence',
        'current_price', 'volume', 'iv_close'
    ]].copy()

    # Add arrow indicators and color
    display_df['direction'] = display_df['predicted_class'].apply(
        lambda x: '↑' if x == 1 else '↓'
    )
    display_df['prediction_colored'] = display_df.apply(
        lambda row: (
            f"<span style='color: #26A69A; font-weight: bold; font-size: 1.2em;'>↑ UP</span>"
            if row['predicted_class'] == 1
            else f"<span style='color: #EF5350; font-weight: bold; font-size: 1.2em;'>↓ DOWN</span>"
        ),
        axis=1
    )

    # Format values - convert to numeric first
    display_df['date'] = display_df['date'].dt.strftime('%Y-%m-%d')
    display_df['confidence'] = pd.to_numeric(display_df['confidence'], errors='coerce') * 100
    display_df['confidence'] = display_df['confidence'].round(1)

    # Convert price to numeric, round, and format
    display_df['current_price'] = pd.to_numeric(display_df['current_price'], errors='coerce')
    display_df['current_price'] = display_df['current_price'].round(2)

    # Convert volume to numeric, format as millions
    display_df['volume'] = pd.to_numeric(display_df['volume'], errors='coerce')
    display_df['volume'] = (display_df['volume'] / 1_000_000).round(2).astype(str) + 'M'

    # Convert IV to numeric and round
    display_df['iv_close'] = pd.to_numeric(display_df['iv_close'], errors='coerce')
    display_df['iv_close'] = display_df['iv_close'].round(3)

    # Create final display dataframe
    table_df = pd.DataFrame({
        'Symbol': display_df['symbol'],
        'Date': display_df['date'],
        'Prediction': display_df['prediction_colored'],
        'Conf %': display_df['confidence'],
        'Price': display_df['current_price'],
        'Volume': display_df['volume'],
        'IV': display_df['iv_close']
    })

    # Display as table
    st.write(table_df.to_html(escape=False, index=False), unsafe_allow_html=True)

    # Summary metrics below table
    col1, col2, col3 = st.columns(3)
    with col1:
        up_count = len(display_df[display_df['predicted_class'] == 1])
        down_count = len(display_df[display_df['predicted_class'] == 0])
        st.metric("Bullish", up_count, delta_color="normal")

    with col2:
        st.metric("Bearish", down_count, delta_color="inverse")

    with col3:
        avg_conf = display_df['confidence'].mean()
        st.metric("Avg Confidence", f"{avg_conf:.1f}%")

    st.markdown("---")

    # Historical Predictions Table
    st.markdown("### Historical Predictions")

    # Filter by selected symbols and date range
    historical_df = predictions_df[
        (predictions_df['symbol'].isin(selected_symbols)) &
        (predictions_df['date'] >= date_range[0]) &
        (predictions_df['date'] <= date_range[1])
    ].copy()

    if historical_df.empty:
        st.info("No historical predictions for selected filters")
    else:
        # Format for display
        display_df = historical_df[[
            'date', 'symbol', 'predicted_class',
            'confidence', 'prob_UP', 'prob_DOWN'
        ]].copy()

        display_df['date'] = display_df['date'].dt.strftime('%Y-%m-%d')
        display_df['prediction'] = display_df['predicted_class'].apply(
            lambda x: 'UP 📈' if x == 1 else 'DOWN 📉'
        )
        display_df['confidence'] = (display_df['confidence'] * 100).round(1).astype(str) + '%'
        display_df['prob_UP'] = (display_df['prob_UP'] * 100).round(1).astype(str) + '%'
        display_df['prob_DOWN'] = (display_df['prob_DOWN'] * 100).round(1).astype(str) + '%'

        display_df = display_df[[
            'date', 'symbol', 'prediction',
            'confidence', 'prob_UP', 'prob_DOWN'
        ]]

        display_df.columns = [
            'Date', 'Symbol', 'Prediction',
            'Confidence', 'UP Prob', 'DOWN Prob'
        ]

        display_df = display_df.sort_values(['Date', 'Symbol'], ascending=[False, True])

        st.dataframe(
            display_df,
            width="stretch",
            hide_index=True
        )

        # Export button
        csv = display_df.to_csv(index=False)
        st.download_button(
            label="📥 Export Historical Predictions",
            data=csv,
            file_name=f"ml_predictions_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv"
        )

    st.markdown("---")

    # Probability Trend Chart
    st.markdown("### UP Probability Trend")

    with st.expander("📈 Show Trend Chart", expanded=False):
        fig = create_probability_trend_chart(historical_df, selected_symbols)
        st.plotly_chart(fig, width="stretch")

    st.markdown("---")

    # Prediction vs Reality - Accuracy Section
    st.markdown("### 🎯 Prediction vs Reality (Backtesting)")

    if accuracy_df.empty:
        st.info("""
        **No accuracy data available yet**

        Prediction accuracy requires at least 5 days of data to verify predictions.
        Check back after predictions have had time to materialize!
        """)
    else:
        # Filter by selected symbols
        accuracy_filtered = accuracy_df[accuracy_df['symbol'].isin(selected_symbols)].copy()

        # Summary metrics
        total_pred = len(accuracy_filtered)
        correct_pred = len(accuracy_filtered[accuracy_filtered['is_correct'] == 1])
        accuracy_pct = (correct_pred / total_pred * 100) if total_pred > 0 else 0

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total Predictions", total_pred)
        with col2:
            st.metric("Correct", correct_pred, delta_color="normal")
        with col3:
            st.metric("Accuracy", f"{accuracy_pct:.1f}%")
        with col4:
            avg_move = accuracy_filtered['actual_move_pct'].abs().mean()
            st.metric("Avg Move", f"{avg_move:.2f}%")

        st.markdown("---")

        # Filter by days ahead
        days_filter = st.selectbox(
            "Show Results For:",
            [1, 3, 5],
            index=2,
            format_func=lambda x: f"{x} Days Ahead",
            key="accuracy_days_filter"
        )

        accuracy_by_days = accuracy_filtered[accuracy_filtered['days_ahead'] == days_filter].copy()

        if accuracy_by_days.empty:
            st.info(f"No predictions available for {days_filter} days ahead")
        else:
            # Calculate accuracy by symbol
            accuracy_by_symbol = accuracy_by_days.groupby('symbol').agg({
                'is_correct': ['count', 'sum'],
                'actual_move_pct': 'mean'
            }).reset_index()
            accuracy_by_symbol.columns = ['symbol', 'total', 'correct', 'avg_move']
            accuracy_by_symbol['accuracy'] = (accuracy_by_symbol['correct'] / accuracy_by_symbol['total'] * 100).round(1)

            # Display accuracy table
            display_acc = accuracy_by_days[[
                'symbol', 'prediction_date', 'predicted_direction',
                'pred_price', 'target_price', 'actual_move_pct', 'is_correct'
            ]].copy()

            display_acc['prediction_date'] = display_acc['prediction_date'].dt.strftime('%Y-%m-%d')
            display_acc['pred_price'] = display_acc['pred_price'].round(2)
            display_acc['target_price'] = display_acc['target_price'].round(2)
            display_acc['actual_move_pct'] = display_acc['actual_move_pct'].round(2)
            display_acc['result'] = display_acc['is_correct'].apply(
                lambda x: "✅ Correct" if x == 1 else "❌ Wrong"
            )

            # Color the result
            display_acc['result_colored'] = display_acc.apply(
                lambda row: (
                    f"<span style='color: #26A69A; font-weight: bold;'>✅ Correct</span>"
                    if row['is_correct'] == 1
                    else f"<span style='color: #EF5350; font-weight: bold;'>❌ Wrong</span>"
                ),
                axis=1
            )

            display_acc = display_acc[[
                'symbol', 'prediction_date', 'predicted_direction',
                'pred_price', 'target_price', 'actual_move_pct', 'result_colored'
            ]]

            display_acc.columns = [
                'Symbol', 'Date', 'Prediction',
                'Pred Price', 'Target Price', 'Move %', 'Result'
            ]

            st.dataframe(
                display_acc,
                width="stretch",
                hide_index=True
            )

            # Accuracy by symbol summary
            st.markdown("#### Accuracy Summary")

            summary_acc = accuracy_by_symbol[[
                'symbol', 'total', 'correct', 'accuracy', 'avg_move'
            ]].copy()

            summary_acc.columns = ['Symbol', 'Total', 'Correct', 'Accuracy %', 'Avg Move %']
            st.dataframe(
                summary_acc,
                width="stretch",
                hide_index=True
            )


def show():
    """Display overview page."""
    st.header("📊 Overview")

    # Load data
    data = load_data()
    last_updates_df = data['last_updates']
    predictions_df = data['predictions']
    latest_df = data['latest']
    accuracy_df = data['accuracy']

    # Sidebar filters
    st.sidebar.markdown("### Filters")

    # Symbol filter - get all unique symbols from database
    all_symbols = sorted(last_updates_df['symbol'].unique().tolist())
    if not all_symbols:
        all_symbols = ['SPY', 'QQQ', 'IWM']  # Fallback

    selected_symbols = st.sidebar.multiselect(
        "Select Symbols",
        all_symbols,
        default=all_symbols  # Show all by default
    )

    # Date range filter for predictions
    st.sidebar.markdown("### Prediction Date Range")
    days_back = st.sidebar.slider(
        "Days to show",
        min_value=1,
        max_value=30,
        value=7,
        help="Number of days of historical predictions to show"
    )

    end_date = pd.Timestamp(datetime.now())
    start_date = end_date - timedelta(days=days_back)

    # Auto-refresh
    st.sidebar.markdown("### Auto-Refresh")
    auto_refresh = st.sidebar.checkbox("Enable auto-refresh (60s)", value=False)

    if auto_refresh:
        st.sidebar.info("🔄 Auto-refresh enabled")

        # Check if 60 seconds have passed since last refresh
        if 'last_auto_refresh' not in st.session_state:
            st.session_state.last_auto_refresh = datetime.now()

        time_since_refresh = (datetime.now() - st.session_state.last_auto_refresh).total_seconds()

        if time_since_refresh >= 60:
            st.session_state.last_auto_refresh = datetime.now()
            st.rerun()

    # Last refresh timestamp
    if 'last_refresh' not in st.session_state:
        st.session_state.last_refresh = datetime.now()
    st.sidebar.caption(f"Last refresh: {st.session_state.last_refresh.strftime('%H:%M:%S')}")

    # Reset filters button
    if st.sidebar.button("Reset Filters"):
        st.session_state.selected_symbols = all_symbols
        st.session_state.days_back = 7
        st.rerun()

    # Create tabs
    tab1, tab2 = st.tabs(["📡 Data Collection Health", "🤖 ML Predictions"])

    with tab1:
        render_data_health(last_updates_df, selected_symbols)

    with tab2:
        render_ml_predictions(predictions_df, latest_df, accuracy_df, selected_symbols, (start_date, end_date))
