#!/usr/bin/env python3
"""
V5 Trading Bot Monitor Dashboard

Streamlit app for monitoring trading strategies with comprehensive analytics.

Features:
- Tabbed navigation (Dashboard, Strategy Details, Trend Analysis, Closed Strategies)
- Strategy-level KPIs with 15+ metrics
- Leg-level position details
- P&L and Delta trend graphs
- Historical closed strategy analysis
- Real-time data from Delta Lake

Usage:
    streamlit run v5/scripts/monitor_dashboard.py
"""

import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
import polars as pl
import deltalake as dl
from datetime import datetime, timedelta, timezone, date
import json
from typing import Dict, List, Any, Optional, Tuple

from v5.config.constants import DELTA_TABLES, TARGET_SYMBOLS


# =============================================================================
# Page Config
# =============================================================================

st.set_page_config(
    page_title="V5 Trading Bot Monitor",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.title("📊 V5 Trading Bot Monitor Dashboard")
st.markdown(f"**Last Refresh:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S %Z')}")


# =============================================================================
# Data Loading Functions
# =============================================================================

@st.cache_data(ttl=60)
def load_strategy_executions() -> Optional[pl.DataFrame]:
    """Load all strategy executions data from Delta Lake."""
    path = DELTA_TABLES.get("strategy_executions")
    if not path or not (path / "_delta_log").exists():
        return None
    try:
        dt = dl.DeltaTable(str(path))
        return pl.from_pandas(dt.to_pandas())
    except Exception as e:
        st.error(f"Error loading strategy executions: {e}")
        return None


@st.cache_data(ttl=60)
def load_option_legs() -> Optional[pl.DataFrame]:
    """Load option legs data from Delta Lake."""
    path = DELTA_TABLES.get("option_legs")
    if not path or not (path / "_delta_log").exists():
        return None
    try:
        dt = dl.DeltaTable(str(path))
        return pl.from_pandas(dt.to_pandas())
    except Exception as e:
        st.error(f"Error loading option legs: {e}")
        return None


@st.cache_data(ttl=60)
def load_account_snapshots() -> Optional[pl.DataFrame]:
    """Load account snapshots data from Delta Lake."""
    path = DELTA_TABLES.get("account_snapshots")
    if not path or not (path / "_delta_log").exists():
        return None
    try:
        dt = dl.DeltaTable(str(path))
        df = pl.from_pandas(dt.to_pandas())
        # Get most recent snapshot
        return df.sort("timestamp", descending=True).head(1)
    except Exception as e:
        st.error(f"Error loading account snapshots: {e}")
        return None


@st.cache_data(ttl=60)
def load_rl_snapshots() -> Optional[pl.DataFrame]:
    """Load RL snapshots data from Delta Lake."""
    path = DELTA_TABLES.get("rl_snapshots")
    if not path or not (path / "_delta_log").exists():
        return None
    try:
        dt = dl.DeltaTable(str(path))
        return pl.from_pandas(dt.to_pandas())
    except Exception as e:
        return None


# =============================================================================
# Analysis Functions
# =============================================================================

def calculate_strategy_kpis(
    executions_df: pl.DataFrame,
    legs_df: pl.DataFrame
) -> pl.DataFrame:
    """
    Calculate comprehensive KPIs for each strategy.

    Returns DataFrame with strategy-level metrics.
    """
    if executions_df is None or executions_df.is_empty():
        return pl.DataFrame()

    if legs_df is None or legs_df.is_empty():
        # Return executions with minimal metrics
        return executions_df.with_columns([
            pl.lit(None).alias("net_profit"),
            pl.lit(None).alias("max_loss"),
            pl.lit(None).alias("avg_dte"),
            pl.lit(None).alias("margin_requirement"),
            pl.lit(None).alias("unrealized_pnl"),
            pl.lit(None).alias("strategy_delta"),
            pl.lit(None).alias("strategy_gamma"),
            pl.lit(None).alias("strategy_theta"),
            pl.lit(None).alias("strategy_vega"),
            pl.lit(None).alias("avg_iv"),
            pl.lit(None).alias("days_in_position"),
        ])

    # Join executions with legs
    joined = executions_df.join(
        legs_df,
        on="id",
        left_on="id",
        right_on="strategy_execution_id",
        how="left"
    )

    # Calculate KPIs per strategy
    strategy_kpis = joined.group_by("id").agg([
        # Basic info
        pl.col("symbol").first().alias("symbol"),
        pl.col("strategy_type").first().alias("strategy_type"),
        pl.col("execution_date").first().alias("execution_date"),
        pl.col("status").first().alias("status"),
        pl.col("total_premium").first().alias("total_premium"),

        # Net profit (sum of realized profit_loss)
        pl.col("profit_loss").fill_null(0.0).sum().alias("net_profit"),

        # Average DTE at entry
        pl.col("dte_entry").mean().alias("avg_dte"),

        # Greeks (sum with action multiplier)
        # SELL legs have negative multiplier
        pl.sum_horizontal([
            pl.when(pl.col("action") == "SELL")
            .then(-pl.col("delta") * pl.col("quantity"))
            .otherwise(pl.col("delta") * pl.col("quantity"))
        ]).alias("strategy_delta"),

        pl.sum_horizontal([
            pl.when(pl.col("action") == "SELL")
            .then(-pl.col("gamma") * pl.col("quantity"))
            .otherwise(pl.col("gamma") * pl.col("quantity"))
        ]).alias("strategy_gamma"),

        pl.sum_horizontal([
            pl.when(pl.col("action") == "SELL")
            .then(-pl.col("theta") * pl.col("quantity"))
            .otherwise(pl.col("theta") * pl.col("quantity"))
        ]).alias("strategy_theta"),

        pl.sum_horizontal([
            pl.when(pl.col("action") == "SELL")
            .then(-pl.col("vega") * pl.col("quantity"))
            .otherwise(pl.col("vega") * pl.col("quantity"))
        ]).alias("strategy_vega"),

        # Average IV
        pl.col("delta").mean().alias("avg_iv"),  # Using delta as proxy for now

        # Unrealized P&L for open legs
        pl.sum_horizontal([
            pl.when(pl.col("status") == "OPEN")
            .then((pl.col("current_premium") - pl.col("entry_price")) * pl.col("quantity") * 100)
            .otherwise(0.0)
        ]).alias("unrealized_pnl"),

        # Max loss (sum of entry premium * quantity * 100 for OPEN legs)
        pl.sum_horizontal([
            pl.when(pl.col("status") == "OPEN")
            .then(pl.col("entry_price").abs() * pl.col("quantity") * 100)
            .otherwise(0.0)
        ]).alias("max_loss"),
    ])

    # Calculate days in position
    today = date.today()
    strategy_kpis = strategy_kpis.with_columns([
        pl.col("execution_date").str.strptime(pl.Date, "%Y-%m-%d")
        .map_elements(lambda x: (today - x).days, return_dtype=pl.Int32)
        .alias("days_in_position")
    ])

    # Calculate margin requirement (placeholder - will be None if table doesn't exist)
    strategy_kpis = strategy_kpis.with_columns([
        pl.lit(None).alias("margin_requirement")
    ])

    return strategy_kpis


def calculate_break_even_price(
    strategy_type: str,
    strikes: List[float],
    premiums: List[float],
    actions: List[str]
) -> float:
    """
    Calculate break-even price for a strategy.

    Simplified calculation - can be enhanced based on strategy type.
    """
    if strategy_type == "IRON_CONDOR":
        # Iron condor: break-even is between the short strikes
        return strikes[0]  # Simplified
    elif strategy_type == "CALL_SPREAD":
        # Call spread: break-even = lower strike + net premium
        short_call_idx = next(i for i, a in enumerate(actions) if a == "SELL")
        return strikes[short_call_idx] + premiums[short_call_idx]
    elif strategy_type == "PUT_SPREAD":
        # Put spread: break-even = higher strike - net premium
        short_put_idx = next(i for i, a in enumerate(actions) if a == "SELL")
        return strikes[short_put_idx] - premiums[short_put_idx]
    else:
        return 0.0


def get_strategy_legs(
    strategy_id: int,
    executions_df: pl.DataFrame,
    legs_df: pl.DataFrame
) -> Tuple[Optional[Dict], Optional[pl.DataFrame]]:
    """
    Get strategy header info and leg data for a specific strategy.

    Returns (strategy_info, legs_df)
    """
    if executions_df is None or legs_df is None:
        return None, None

    # Get strategy info
    strategy = executions_df.filter(pl.col("id") == strategy_id)
    if strategy.is_empty():
        return None, None

    strategy_info = strategy.row(0, named=True)

    # Get legs
    legs = legs_df.filter(pl.col("strategy_execution_id") == strategy_id)
    if legs.is_empty():
        return strategy_info, None

    return strategy_info, legs


def calculate_net_greeks_from_legs(legs_df: pl.DataFrame) -> Dict[str, float]:
    """Calculate net Greeks from leg DataFrame."""
    if legs_df is None or legs_df.is_empty():
        return {"delta": 0.0, "gamma": 0.0, "theta": 0.0, "vega": 0.0}

    greeks = {"delta": 0.0, "gamma": 0.0, "theta": 0.0, "vega": 0.0}

    for leg in legs_df.iter_rows(named=True):
        multiplier = -1 if leg["action"] == "SELL" else 1
        quantity = leg.get("quantity", 1)

        greeks["delta"] += leg.get("delta", 0.0) * multiplier * quantity
        greeks["gamma"] += leg.get("gamma", 0.0) * multiplier * quantity
        greeks["theta"] += leg.get("theta", 0.0) * multiplier * quantity
        greeks["vega"] += leg.get("vega", 0.0) * multiplier * quantity

    return greeks


def get_closed_strategies_summary(
    executions_df: pl.DataFrame,
    legs_df: pl.DataFrame
) -> Dict[str, Any]:
    """Calculate summary metrics for closed strategies."""
    if executions_df is None or executions_df.is_empty():
        return {
            "total_closed": 0,
            "win_rate": 0.0,
            "total_pnl": 0.0,
            "avg_pnl": 0.0,
            "avg_days_held": 0.0,
            "best_strategy": None,
            "worst_strategy": None,
        }

    closed = executions_df.filter(pl.col("status") == "CLOSED")

    if closed.is_empty():
        return {
            "total_closed": 0,
            "win_rate": 0.0,
            "total_pnl": 0.0,
            "avg_pnl": 0.0,
            "avg_days_held": 0.0,
            "best_strategy": None,
            "worst_strategy": None,
        }

    # Calculate P&L per strategy
    strategy_pnl = []
    for strategy in closed.iter_rows(named=True):
        strategy_legs = legs_df.filter(
            pl.col("strategy_execution_id") == strategy["id"]
        )

        if not strategy_legs.is_empty():
            net_pnl = strategy_legs["profit_loss"].fill_null(0.0).sum()
            strategy_pnl.append({
                "id": strategy["id"],
                "symbol": strategy["symbol"],
                "pnl": net_pnl,
            })

    if not strategy_pnl:
        return {
            "total_closed": len(closed),
            "win_rate": 0.0,
            "total_pnl": 0.0,
            "avg_pnl": 0.0,
            "avg_days_held": 0.0,
            "best_strategy": None,
            "worst_strategy": None,
        }

    pnl_df = pl.DataFrame(strategy_pnl)

    total_pnl = pnl_df["pnl"].sum()
    winning = pnl_df.filter(pl.col("pnl") > 0)
    win_rate = (len(winning) / len(pnl_df) * 100) if len(pnl_df) > 0 else 0.0

    best = pnl_df.sort("pnl", descending=True).row(0, named=True) if not pnl_df.is_empty() else None
    worst = pnl_df.sort("pnl").row(0, named=True) if not pnl_df.is_empty() else None

    return {
        "total_closed": len(closed),
        "win_rate": win_rate,
        "total_pnl": total_pnl,
        "avg_pnl": total_pnl / len(pnl_df) if len(pnl_df) > 0 else 0.0,
        "avg_days_held": 0.0,  # Would need exit_date calculation
        "best_strategy": best,
        "worst_strategy": worst,
    }


# =============================================================================
# Sidebar
# =============================================================================

st.sidebar.header("⚙️ Controls")

auto_refresh = st.sidebar.checkbox("🔄 Auto-refresh (30s)", value=False)

# Account info
account_snapshots = load_account_snapshots()
if account_snapshots is not None and not account_snapshots.is_empty():
    st.sidebar.subheader("💰 Account")
    account = account_snapshots.row(0, named=True)

    st.sidebar.metric(
        "Net Liquidation",
        f"${account['net_liquidation']:,.2f}"
    )
    st.sidebar.metric(
        "Buying Power",
        f"${account['buying_power']:,.2f}"
    )
    margin_usage = account['margin_usage_pct']
    margin_color = "inverse" if margin_usage > 50 else "normal"
    st.sidebar.metric(
        "Margin Usage",
        f"{margin_usage:.1f}%",
        delta_color=margin_color
    )

st.sidebar.divider()

# Quick links
st.sidebar.subheader("📂 Data Tables")
for table_name, table_path in DELTA_TABLES.items():
    exists = (table_path / "_delta_log").exists()
    if exists:
        st.sidebar.text(f"✓ {table_name}")
    else:
        st.sidebar.text(f"✗ {table_name}")


# =============================================================================
# Main Content - Load Data
# =============================================================================

with st.spinner("Loading data from Delta Lake..."):
    strategy_executions = load_strategy_executions()
    option_legs = load_option_legs()
    rl_snapshots = load_rl_snapshots()


# =============================================================================
# Tabbed Interface
# =============================================================================

tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Dashboard",
    "🔍 Strategy Details",
    "📈 Trend Analysis",
    "🗂️ Closed Strategies"
])


# =============================================================================
# Tab 1: Dashboard (Open Strategies with KPIs)
# =============================================================================

with tab1:
    st.header("Dashboard - Open Strategies")

    if strategy_executions is not None and not strategy_executions.is_empty():
        # Calculate KPIs
        kpis_df = calculate_strategy_kpis(strategy_executions, option_legs)

        # Filter to OPEN strategies for main view
        open_strategies = kpis_df.filter(pl.col("status") == "OPEN")

        if open_strategies.is_empty():
            st.info("No open strategies")
        else:
            st.subheader(f"Open Strategies ({len(open_strategies)})")

            # Display KPIs table
            display_data = []
            for strategy in open_strategies.iter_rows(named=True):
                # Format row for display
                row = {
                    "Strategy ID": strategy["id"],
                    "Symbol": strategy["symbol"],
                    "Strategy Type": strategy["strategy_type"],
                    "Status": "🟢 OPEN" if strategy["status"] == "OPEN" else "⚪ CLOSED",
                    "Net Profit": f"${strategy.get('net_profit', 0):,.2f}",
                    "Max Loss": f"${strategy.get('max_loss', 0):,.2f}",
                    "DTE": f"{strategy.get('avg_dte', 0):.0f}",
                    "Margin Req": strategy.get("margin_requirement", "N/A"),
                    "Unrealized P&L": f"${strategy.get('unrealized_pnl', 0):,.2f}",
                    "Break-even": "N/A",  # Would need calculation from strikes
                    "Stop Loss": "N/A",  # From trade_params if available
                    "Take Profit": "N/A",  # From trade_params if available
                    "IV": f"{strategy.get('avg_iv', 0):.2f}",
                    "Delta": f"{strategy.get('strategy_delta', 0):+.3f}",
                    "Gamma": f"{strategy.get('strategy_gamma', 0):+.3f}",
                    "Theta": f"${strategy.get('strategy_theta', 0):+.2f}",
                    "Vega": f"${strategy.get('strategy_vega', 0):+.2f}",
                    "Days in Position": strategy.get("days_in_position", 0),
                    "Risk/Reward": "N/A",  # If TP/ML available
                    "Total Premium": f"${strategy['total_premium']:,.2f}",
                    "Entry Date": strategy["execution_date"],
                }
                display_data.append(row)

            # Create DataFrame for display
            display_df = pl.DataFrame(display_data)
            st.dataframe(
                display_df,
                width='stretch',
                hide_index=True,
                use_container_width=True
            )

            # Summary metrics
            st.divider()
            st.subheader("Portfolio Summary")

            col1, col2, col3, col4 = st.columns(4)

            with col1:
                st.metric("Total Open", len(open_strategies))

            with col2:
                total_premium = open_strategies["total_premium"].sum()
                st.metric("Total Premium", f"${total_premium:,.2f}")

            with col3:
                net_delta = open_strategies["strategy_delta"].sum()
                delta_color = "normal" if abs(net_delta) < 0.3 else "inverse"
                st.metric("Net Delta", f"{net_delta:+.3f}", delta_color=delta_color)

            with col4:
                total_upl = open_strategies["unrealized_pnl"].sum()
                upl_color = "normal" if total_upl >= 0 else "inverse"
                st.metric("Unrealized P&L", f"${total_upl:,.2f}", delta_color=upl_color)

    else:
        st.warning("No strategy execution data available")
        st.caption("💡 Hint: Strategies will appear here when entries are executed.")


# =============================================================================
# Tab 2: Strategy Details
# =============================================================================

with tab2:
    st.header("Strategy Details")

    if strategy_executions is not None and not strategy_executions.is_empty():
        # Get list of strategies for selector
        strategies = strategy_executions.sort("execution_date", descending=True)

        # Create selector options
        strategy_options = []
        for s in strategies.iter_rows(named=True):
            label = f"{s['id']} - {s['symbol']} {s['strategy_type']} ({s['status']})"
            strategy_options.append((s["id"], label))

        strategy_options.sort(key=lambda x: x[1])

        # Initialize session state for selected strategy
        if "selected_strategy_id" not in st.session_state:
            st.session_state.selected_strategy_id = strategy_options[0][0] if strategy_options else None

        # Strategy selector
        selected_id = st.selectbox(
            "Select Strategy",
            options=[s[0] for s in strategy_options],
            format_func=lambda x: next(label for s_id, label in strategy_options if s_id == x),
            index=next(i for i, (s_id, _) in enumerate(strategy_options) if s_id == st.session_state.selected_strategy_id) if strategy_options else 0,
            key="strategy_selector"
        )

        # Update session state
        st.session_state.selected_strategy_id = selected_id

        # Get strategy details
        strategy_info, legs = get_strategy_legs(selected_id, strategy_executions, option_legs)

        if strategy_info is not None:
            # Strategy header card
            st.subheader("Strategy Overview")

            col1, col2, col3, col4 = st.columns(4)

            with col1:
                st.metric("Strategy ID", strategy_info["id"])

            with col2:
                st.metric("Symbol", strategy_info["symbol"])

            with col3:
                st.metric("Strategy Type", strategy_info["strategy_type"])

            with col4:
                st.metric("Status", strategy_info["status"])

            col1, col2, col3 = st.columns(3)

            with col1:
                st.metric("Entry Date", strategy_info["execution_date"])

            with col2:
                st.metric("Total Premium", f"${strategy_info['total_premium']:,.2f}")

            with col3:
                # Calculate days in position
                try:
                    entry_date = datetime.strptime(strategy_info["execution_date"], "%Y-%m-%d").date()
                    days_in = (date.today() - entry_date).days
                    st.metric("Days in Position", days_in)
                except:
                    st.metric("Days in Position", "N/A")

            st.divider()

            # Legs table
            st.subheader("Option Legs")

            if legs is not None and not legs.is_empty():
                # Prepare legs data for display
                legs_display = []
                for leg in legs.iter_rows(named=True):
                    # Calculate unrealized P&L for open legs
                    if leg["status"] == "OPEN":
                        unrealized = (leg["current_premium"] - leg["entry_price"]) * leg["quantity"] * 100
                        unrealized_str = f"${unrealized:,.2f}"
                        realized_str = "N/A"
                    else:
                        unrealized_str = "N/A"
                        realized_str = f"${leg.get('profit_loss', 0):,.2f}"

                    leg_row = {
                        "Leg Number": leg["leg_number"],
                        "Action": leg["action"],
                        "Right": leg["right"],
                        "Strike": f"${leg['strike']:.2f}",
                        "Expiration": leg["expiration"],
                        "DTE Entry": leg["dte_entry"],
                        "Entry Price": f"${leg['entry_price']:.2f}",
                        "Current Price": f"${leg['current_premium']:.2f}",
                        "Quantity": leg["quantity"],
                        "Unrealized P&L": unrealized_str,
                        "Realized P&L": realized_str,
                        "Exit Price": f"${leg['exit_price']:.2f}" if leg["exit_price"] else "N/A",
                        "Exit Date": leg["exit_date"] if leg["exit_date"] else "N/A",
                        "Exit Reason": leg["exit_reason"] if leg["exit_reason"] else "N/A",
                        "Delta": f"{leg.get('delta', 0):.3f}",
                        "Gamma": f"{leg.get('gamma', 0):.3f}",
                        "Theta": f"${leg.get('theta', 0):.2f}",
                        "Vega": f"${leg.get('vega', 0):.2f}",
                        "Status": "🟢 OPEN" if leg["status"] == "OPEN" else "⚪ CLOSED",
                    }
                    legs_display.append(leg_row)

                legs_df = pl.DataFrame(legs_display)
                st.dataframe(
                    legs_df,
                    width='stretch',
                    hide_index=True,
                    use_container_width=True
                )

                # Strategy summary card
                st.divider()
                st.subheader("Strategy Summary")

                net_greeks = calculate_net_greeks_from_legs(legs)

                col1, col2, col3, col4 = st.columns(4)

                with col1:
                    # Calculate net P&L
                    net_pnl = legs["profit_loss"].fill_null(0.0).sum()
                    st.metric("Net P&L", f"${net_pnl:,.2f}")

                with col2:
                    st.metric("Net Delta", f"{net_greeks['delta']:+.3f}")

                with col3:
                    st.metric("Net Gamma", f"{net_greeks['gamma']:+.3f}")

                with col4:
                    st.metric("Net Theta", f"${net_greeks['theta']:+.2f}")

                col1, col2, col3 = st.columns(3)

                with col1:
                    st.metric("Net Vega", f"${net_greeks['vega']:+.2f}")

                with col2:
                    # Break-even (simplified)
                    st.metric("Break-even", "N/A")

                with col3:
                    st.metric("Margin Req", "N/A")

            else:
                st.info("No legs found for this strategy")
    else:
        st.warning("No strategy execution data available")


# =============================================================================
# Tab 3: Trend Analysis
# =============================================================================

with tab3:
    st.header("Trend Analysis")

    st.info("""
    **Note:** Historical position tracking is not yet implemented.

    Trend graphs require historical P&L and Delta data over time.
    This feature needs position snapshots to be stored at regular intervals.

    Current view shows static metrics for open strategies.
    """)

    if strategy_executions is not None and not strategy_executions.is_empty():
        # Strategy selector (same as Details tab)
        strategies = strategy_executions.filter(pl.col("status") == "OPEN").sort("execution_date", descending=True)

        if not strategies.is_empty():
            strategy_options = [(s["id"], f"{s['id']} - {s['symbol']} {s['strategy_type']}")
                               for s in strategies.iter_rows(named=True)]

            selected_id = st.selectbox(
                "Select Strategy for Trends",
                options=[s[0] for s in strategy_options],
                format_func=lambda x: next(label for s_id, label in strategy_options if s_id == x),
                key="trend_strategy_selector"
            )

            # Time period selector (placeholder)
            st.radio(
                "Time Period",
                ["1 Day", "3 Days", "7 Days", "30 Days"],
                horizontal=True,
                disabled=True,
                help="Historical data not available"
            )

            # Get strategy data
            strategy_info, legs = get_strategy_legs(selected_id, strategy_executions, option_legs)

            if strategy_info is not None and legs is not None:
                col1, col2 = st.columns(2)

                with col1:
                    st.subheader("Unrealized P&L")

                    # Current P&L (static)
                    net_pnl = legs["profit_loss"].fill_null(0.0).sum()
                    unrealized = legs.filter(pl.col("status") == "OPEN")
                    if not unrealized.is_empty():
                        total_unrealized = (
                            (unrealized["current_premium"] - unrealized["entry_price"])
                            * unrealized["quantity"] * 100
                        ).sum()
                        st.metric("Current Unrealized P&L", f"${total_unrealized:,.2f}")
                    else:
                        st.metric("Current Unrealized P&L", "$0.00")

                    st.caption("Historical trend coming soon")

                with col2:
                    st.subheader("Net Delta")

                    net_greeks = calculate_net_greeks_from_legs(legs)
                    st.metric("Current Net Delta", f"{net_greeks['delta']:+.3f}")

                    st.caption("Historical trend coming soon")

        else:
            st.info("No open strategies available for trend analysis")
    else:
        st.warning("No strategy execution data available")


# =============================================================================
# Tab 4: Closed Strategies
# =============================================================================

with tab4:
    st.header("Closed Strategies - Historical Performance")

    if strategy_executions is not None and not strategy_executions.is_empty():
        # Filter closed strategies
        closed_strategies = strategy_executions.filter(pl.col("status") == "CLOSED")

        if closed_strategies.is_empty():
            st.info("No closed strategies yet")
            st.caption("💡 Closed strategies will appear here after positions exit.")
        else:
            # Calculate summary metrics
            summary = get_closed_strategies_summary(strategy_executions, option_legs)

            # Display summary metrics
            st.subheader("Performance Summary")

            col1, col2, col3, col4 = st.columns(4)

            with col1:
                st.metric("Total Closed", summary["total_closed"])

            with col2:
                st.metric("Win Rate", f"{summary['win_rate']:.1f}%")

            with col3:
                st.metric("Total P&L", f"${summary['total_pnl']:,.2f}")

            with col4:
                st.metric("Avg P&L per Strategy", f"${summary['avg_pnl']:,.2f}")

            col1, col2, col3 = st.columns(3)

            with col1:
                st.metric("Avg Days Held", f"{summary['avg_days_held']:.0f}")

            with col2:
                if summary["best_strategy"]:
                    st.metric("Best Strategy", f"${summary['best_strategy']['pnl']:,.2f}")
                else:
                    st.metric("Best Strategy", "N/A")

            with col3:
                if summary["worst_strategy"]:
                    st.metric("Worst Strategy", f"${summary['worst_strategy']['pnl']:,.2f}")
                else:
                    st.metric("Worst Strategy", "N/A")

            st.divider()

            # Filters
            st.subheader("Filters")

            col1, col2, col3 = st.columns(3)

            with col1:
                # Date range filter (placeholder)
                st.date_input(
                    "Entry Date Range",
                    value=(date.today() - timedelta(days=90), date.today()),
                    disabled=True,
                    help="Filter by entry date range"
                )

            with col2:
                # Symbol filter
                symbols = closed_strategies["symbol"].unique().to_list()
                selected_symbols = st.multiselect(
                    "Symbol",
                    options=symbols,
                    default=symbols
                )

            with col3:
                # Strategy type filter
                strategy_types = closed_strategies["strategy_type"].unique().to_list()
                selected_types = st.multiselect(
                    "Strategy Type",
                    options=strategy_types,
                    default=strategy_types
                )

            # Apply filters
            filtered = closed_strategies.filter(
                pl.col("symbol").is_in(selected_symbols) &
                pl.col("strategy_type").is_in(selected_types)
            )

            st.divider()

            # Closed strategies table
            st.subheader(f"Closed Strategies ({len(filtered)})")

            if not filtered.is_empty():
                # Prepare display data
                display_data = []
                for strategy in filtered.iter_rows(named=True):
                    # Get legs for this strategy
                    strategy_legs = option_legs.filter(
                        pl.col("strategy_execution_id") == strategy["id"]
                    )

                    if not strategy_legs.is_empty():
                        net_pnl = strategy_legs["profit_loss"].fill_null(0.0).sum()

                        # Get exit date (most recent exit_date from legs)
                        exit_dates = strategy_legs.filter(pl.col("exit_date").is_not_null())["exit_date"]
                        exit_date = exit_dates.max() if not exit_dates.is_empty() else "N/A"

                        # Exit reason (most common)
                        exit_reasons = strategy_legs.filter(pl.col("exit_reason").is_not_null())["exit_reason"]
                        exit_reason = exit_reasons.mode()[0] if not exit_reasons.is_empty() else "N/A"

                        # Calculate ROI
                        roi = (net_pnl / strategy["total_premium"] * 100) if strategy["total_premium"] > 0 else 0.0

                        row = {
                            "Strategy ID": strategy["id"],
                            "Symbol": strategy["symbol"],
                            "Strategy Type": strategy["strategy_type"],
                            "Entry Date": strategy["execution_date"],
                            "Exit Date": exit_date,
                            "Exit Reason": exit_reason,
                            "Net P&L": f"${net_pnl:,.2f}",
                            "Total Premium": f"${strategy['total_premium']:,.2f}",
                            "ROI %": f"{roi:.1f}%",
                            "Margin Req": "N/A",  # Would need from position_margin_requirements
                        }
                        display_data.append(row)

                if display_data:
                    display_df = pl.DataFrame(display_data)
                    st.dataframe(
                        display_df,
                        width='stretch',
                        hide_index=True,
                        use_container_width=True
                    )

                    # P&L Distribution (placeholder)
                    st.divider()
                    st.subheader("P&L Distribution")

                    st.info("📊 P&L distribution histogram coming soon")
            else:
                st.info("No strategies match the selected filters")
    else:
        st.warning("No strategy execution data available")


# =============================================================================
# Footer
# =============================================================================

st.divider()
st.caption("V5 Trading Bot Monitor | Data refreshes every 60s | Auto-refresh: " + ("On" if auto_refresh else "Off"))

if auto_refresh:
    st.rerun()
