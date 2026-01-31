"""
Portfolio Dashboard Page with Unrealized P&L

Displays portfolio overview with unrealized P&L metrics, performance trends,
and strategy breakdown. Integrates with UnrealizedPnLCalculator for real-time
P&L calculations.

Usage:
    streamlit run src/v6/dashboard/pages/2_portfolio.py
"""

import time
from datetime import datetime, timedelta
from typing import Any, Dict, List

import polars as pl
import streamlit as st

from v6.dashboard.components.pnl_display import UnrealizedPnLCalculator
from v6.dashboard.config import DashboardConfig
from v6.dashboard.data.positions import load_positions


def main():
    """Portfolio dashboard main function."""
    st.set_page_config(
        page_title="Portfolio",
        page_icon="💼",
        layout="wide"
    )

    # Load configuration
    config = DashboardConfig()

    # Initialize P&L calculator
    pnl_calc = UnrealizedPnLCalculator()

    st.markdown("<h2 style='font-size: 1.5rem;'>💼 Portfolio Overview</h2>", unsafe_allow_html=True)

    # Auto-refresh setup
    if "portfolio_auto_refresh" not in st.session_state:
        st.session_state.portfolio_auto_refresh = False

    # Sidebar for controls
    with st.sidebar:
        st.markdown("### Controls")

        # Auto-refresh
        auto_refresh = st.checkbox("Auto-Refresh (30s)", value=False)
        st.session_state.portfolio_auto_refresh = auto_refresh

        if st.button("🔄 Refresh Now"):
            st.cache_data.clear()
            st.rerun()

        st.markdown("---")
        st.caption("Last refresh: {}".format(datetime.now().strftime("%H:%M:%S")))

    # Load positions
    with st.spinner("Loading portfolio data..."):
        positions_df = load_positions(status="OPEN")

    if positions_df.is_empty():
        st.info("No open positions found.")
        return

    # Get current underlying prices
    current_prices = get_current_underlying_prices(positions_df)

    # Convert DataFrame to position dicts for calculator
    positions = convert_df_to_positions(positions_df)

    # Display portfolio overview section
    display_portfolio_overview(positions, current_prices, pnl_calc)

    st.markdown("---")

    # Display performance trend section
    display_performance_trend(pnl_calc)

    st.markdown("---")

    # Display per-strategy breakdown
    display_strategy_breakdown(positions, current_prices, pnl_calc)

    # Auto-refresh loop
    if st.session_state.portfolio_auto_refresh:
        time.sleep(30)  # 30 seconds
        st.cache_data.clear()
        st.rerun()


def get_current_underlying_prices(positions_df: pl.DataFrame) -> Dict[str, float]:
    """
    Get current underlying prices from market_bars table.

    Args:
        positions_df: Positions DataFrame

    Returns:
        {symbol: current_price}
    """
    prices = {}

    for symbol in positions_df['symbol'].unique().to_list():
        try:
            df = pl.read_delta("data/lake/market_bars")
            latest = df.filter(
                (pl.col("symbol") == symbol) &
                (pl.col("interval") == "1d")
            ).sort("timestamp", descending=True).head(1)

            if not latest.is_empty():
                prices[symbol] = latest.select(pl.col("close")).item()
        except Exception as e:
            st.warning(f"Could not load price for {symbol}: {e}")
            prices[symbol] = 0.0

    return prices


def convert_df_to_positions(positions_df: pl.DataFrame) -> List[Dict[str, Any]]:
    """
    Convert positions DataFrame to list of position dicts.

    Args:
        positions_df: Positions DataFrame

    Returns:
        List of position dicts
    """
    import json

    positions = []

    for row in positions_df.iter_rows(named=True):
        # Parse legs JSON
        try:
            legs = json.loads(row.get('legs_json', '[]'))
        except:
            legs = []

        # Parse entry params
        try:
            entry_params = json.loads(row.get('entry_params', '{}'))
        except:
            entry_params = {}

        position = {
            'trade_id': row.get('execution_id', ''),
            'strategy_id': row.get('strategy_id', ''),
            'symbol': row.get('symbol', ''),
            'legs': legs,
            'entry_params': entry_params,
            'strategy_type': row.get('strategy_type', ''),
            'entry_time': row.get('entry_time', None)
        }

        positions.append(position)

    return positions


def display_portfolio_overview(
    positions: List[Dict[str, Any]],
    current_prices: Dict[str, float],
    pnl_calc: UnrealizedPnLCalculator
) -> None:
    """
    Display portfolio overview with unrealized P&L metrics.

    Args:
        positions: List of position dicts
        current_prices: Current underlying prices
        pnl_calc: P&L calculator instance
    """
    st.markdown("### 📊 Portfolio Overview")

    # Calculate total unrealized P&L across all positions
    total_unrealized_pnl = 0.0
    total_entry_value = 0.0

    position_details = []

    for position in positions:
        try:
            result = pnl_calc.calculate_position_unrealized_pnl(position, current_prices)
            total_unrealized_pnl += result['unrealized_pnl']

            # Estimate entry value
            entry_params = position.get('entry_params', {})
            net_premium = entry_params.get('net_credit', entry_params.get('net_premium', 0.0))
            total_entry_value += abs(net_premium) * 100

            position_details.append(result)
        except Exception as e:
            st.warning(f"Error calculating P&L for {position.get('trade_id', 'unknown')}: {e}")

    # Calculate P&L percentage
    if total_entry_value > 0:
        total_pnl_pct = (total_unrealized_pnl / total_entry_value) * 100
    else:
        total_pnl_pct = 0.0

    # Metrics cards
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            label="Total Unrealized P&L",
            value=f"${total_unrealized_pnl:,.2f}",
            delta=f"{total_pnl_pct:+.2f}%",
            delta_color="normal" if total_unrealized_pnl >= 0 else "inverse"
        )

    with col2:
        st.metric(
            label="Active Positions",
            value=len(positions)
        )

    with col3:
        # Calculate best position
        if position_details:
            best = max(position_details, key=lambda x: x['unrealized_pnl'])
            st.metric(
                label="Best Position",
                value=f"${best['unrealized_pnl']:,.2f}",
                delta=best['trade_id'][:10]
            )
        else:
            st.metric(label="Best Position", value="$0.00")

    with col4:
        # Calculate worst position
        if position_details:
            worst = min(position_details, key=lambda x: x['unrealized_pnl'])
            st.metric(
                label="Worst Position",
                value=f"${worst['unrealized_pnl']:,.2f}",
                delta=worst['trade_id'][:10]
            )
        else:
            st.metric(label="Worst Position", value="$0.00")

    # Unrealized P&L bar chart by strategy
    st.markdown("#### Unrealized P&L by Strategy")

    if position_details:
        # Group by strategy
        strategy_pnl = {}
        for result in position_details:
            strategy_id = result['strategy_id']
            if strategy_id not in strategy_pnl:
                strategy_pnl[strategy_id] = 0.0
            strategy_pnl[strategy_id] += result['unrealized_pnl']

        # Create bar chart data
        strategies = list(strategy_pnl.keys())
        pnl_values = [strategy_pnl[s] for s in strategies]

        # Color by profitability
        colors = ['#00cc00' if pnl >= 0 else '#ff4444' for pnl in pnl_values]

        st.bar_chart(
            data={strategies[i]: pnl_values[i] for i in range(len(strategies))},
            use_container_width=True
        )

    # Top 5 best/worst positions list
    col1, col2 = st.columns(2)

    with col1:
        st.markdown("##### 🟢 Top 5 Best Positions")

        if position_details:
            sorted_positions = sorted(position_details, key=lambda x: x['unrealized_pnl'], reverse=True)
            for i, pos in enumerate(sorted_positions[:5], 1):
                st.success(f"{i}. {pos['trade_id'][:15]}... - ${pos['unrealized_pnl']:,.2f} ({pos['unrealized_pnl_pct']:+.2f}%)")

    with col2:
        st.markdown("##### 🔴 Top 5 Worst Positions")

        if position_details:
            sorted_positions = sorted(position_details, key=lambda x: x['unrealized_pnl'])
            for i, pos in enumerate(sorted_positions[:5], 1):
                st.error(f"{i}. {pos['trade_id'][:15]}... - ${pos['unrealized_pnl']:,.2f} ({pos['unrealized_pnl_pct']:+.2f}%)")


def display_performance_trend(pnl_calc: UnrealizedPnLCalculator) -> None:
    """
    Display performance trend chart showing realized + unrealized P&L over time.

    Args:
        pnl_calc: P&L calculator instance
    """
    st.markdown("### 📈 Performance Trend (30 Days)")

    # Get unique strategies
    try:
        # Load all positions to get strategy IDs
        all_positions = load_positions(status="OPEN")

        if all_positions.is_empty():
            st.info("No strategies to display.")
            return

        strategy_ids = all_positions['strategy_id'].unique().to_list()

        # Aggregate historical P&L across all strategies
        total_realized_pnl = 0.0
        total_unrealized_pnl = 0.0
        daily_series = []

        for strategy_id in strategy_ids[:5]:  # Limit to 5 strategies for performance
            try:
                result = pnl_calc.get_historical_pnl(str(strategy_id), days=30)
                total_realized_pnl += result['realized_pnl']
                total_unrealized_pnl += result['unrealized_pnl']

                # Collect daily series
                for daily in result['daily_pnl_series']:
                    daily_series.append(daily)
            except Exception as e:
                st.warning(f"Could not load historical P&L for strategy {strategy_id}: {e}")

        # Display metrics
        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric(
                label="Realized P&L (30d)",
                value=f"${total_realized_pnl:,.2f}",
                delta_color="normal" if total_realized_pnl >= 0 else "inverse"
            )

        with col2:
            st.metric(
                label="Unrealized P&L",
                value=f"${total_unrealized_pnl:,.2f}",
                delta_color="normal" if total_unrealized_pnl >= 0 else "inverse"
            )

        with col3:
            total_pnl = total_realized_pnl + total_unrealized_pnl
            st.metric(
                label="Total P&L",
                value=f"${total_pnl:,.2f}",
                delta_color="normal" if total_pnl >= 0 else "inverse"
            )

        # Line chart: Total P&L over time
        if daily_series:
            # Aggregate by date
            from collections import defaultdict
            daily_aggregated = defaultdict(float)

            for daily in daily_series:
                date = daily['date']
                cumulative_pnl = daily.get('cumulative_pnl', 0.0)
                daily_aggregated[date] += cumulative_pnl

            # Create chart data
            chart_data = {
                'date': list(daily_aggregated.keys()),
                'cumulative_pnl': list(daily_aggregated.values())
            }

            st.line_chart(
                data=chart_data,
                x='date',
                y='cumulative_pnl',
                use_container_width=True
            )

    except Exception as e:
        st.error(f"Error loading performance trend: {e}")
        st.info("Historical P&L requires performance_metrics table data.")


def display_strategy_breakdown(
    positions: List[Dict[str, Any]],
    current_prices: Dict[str, float],
    pnl_calc: UnrealizedPnLCalculator
) -> None:
    """
    Display per-strategy breakdown with unrealized P&L donut charts.

    Args:
        positions: List of position dicts
        current_prices: Current underlying prices
        pnl_calc: P&L calculator instance
    """
    st.markdown("### 🎯 Strategy Breakdown")

    # Group positions by strategy
    strategies = {}
    for position in positions:
        strategy_id = position.get('strategy_id', 'unknown')
        if strategy_id not in strategies:
            strategies[strategy_id] = []
        strategies[strategy_id].append(position)

    # Display each strategy
    for strategy_id, strategy_positions in strategies.items():
        try:
            # Calculate strategy P&L
            result = pnl_calc.calculate_strategy_unrealized_pnl(
                strategy_id,
                strategy_positions,
                current_prices
            )

            # Expandable section for each strategy
            with st.expander(f"📊 {strategy_id} (${result['total_unrealized_pnl']:,.2f}, {result['total_unrealized_pnl_pct']:+.2f}%)"):
                # Metrics
                col1, col2, col3 = st.columns(3)

                with col1:
                    st.metric("Positions", result['position_count'])

                with col2:
                    if result['best_position']:
                        st.metric(
                            "Best",
                            f"${result['best_position']['pnl']:,.2f}"
                        )

                with col3:
                    if result['worst_position']:
                        st.metric(
                            "Worst",
                            f"${result['worst_position']['pnl']:,.2f}"
                        )

                # Position breakdown table
                st.markdown("**Position Breakdown:**")

                for pos in result['positions']:
                    pnl_color = "🟢" if pos['unrealized_pnl'] >= 0 else "🔴"
                    st.text(f"{pnl_color} {pos['trade_id']}: ${pos['unrealized_pnl']:,.2f} ({pos['unrealized_pnl_pct']:+.2f}%)")

        except Exception as e:
            st.warning(f"Error displaying strategy {strategy_id}: {e}")


if __name__ == "__main__":
    main()
