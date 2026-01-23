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
        left_on="id",
        right_on="strategy_execution_id",
        how="left"
    )

    # Compute per-leg Greeks with action multipliers (SELL = negative)
    joined = joined.with_columns([
        pl.when(pl.col("action") == "SELL")
        .then(-pl.col("delta") * pl.col("quantity"))
        .otherwise(pl.col("delta") * pl.col("quantity"))
        .alias("leg_delta"),

        pl.when(pl.col("action") == "SELL")
        .then(-pl.col("gamma") * pl.col("quantity"))
        .otherwise(pl.col("gamma") * pl.col("quantity"))
        .alias("leg_gamma"),

        pl.when(pl.col("action") == "SELL")
        .then(-pl.col("theta") * pl.col("quantity"))
        .otherwise(pl.col("theta") * pl.col("quantity"))
        .alias("leg_theta"),

        pl.when(pl.col("action") == "SELL")
        .then(-pl.col("vega") * pl.col("quantity"))
        .otherwise(pl.col("vega") * pl.col("quantity"))
        .alias("leg_vega"),
    ])

    # Compute per-leg unrealized P&L and max loss
    joined = joined.with_columns([
        pl.when(pl.col("status") == "OPEN")
        .then((pl.col("current_premium") - pl.col("entry_price")) * pl.col("quantity") * 100)
        .otherwise(0.0)
        .alias("leg_unrealized_pnl"),

        pl.when(pl.col("status") == "OPEN")
        .then(pl.col("entry_price").abs() * pl.col("quantity") * 100)
        .otherwise(0.0)
        .alias("leg_max_loss"),
    ])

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

        # Greeks (sum of per-leg values)
        pl.col("leg_delta").sum().alias("strategy_delta"),
        pl.col("leg_gamma").sum().alias("strategy_gamma"),
        pl.col("leg_theta").sum().alias("strategy_theta"),
        pl.col("leg_vega").sum().alias("strategy_vega"),

        # Average IV (using delta as proxy)
        pl.col("delta").mean().alias("avg_iv"),

        # Unrealized P&L and max loss
        pl.col("leg_unrealized_pnl").sum().alias("unrealized_pnl"),
        pl.col("leg_max_loss").sum().alias("max_loss"),
    ])

    # Calculate days in position and convert execution_date to string
    today = date.today()

    # Helper function to calculate days from execution date
    def calc_days(exec_date):
        if isinstance(exec_date, str):
            exec_date = datetime.strptime(exec_date, "%Y-%m-%d").date()
        elif isinstance(exec_date, datetime):
            exec_date = exec_date.date()
        return (today - exec_date).days

    strategy_kpis = strategy_kpis.with_columns([
        # Calculate days in position
        pl.col("execution_date").map_elements(calc_days, return_dtype=pl.Int32)
        .alias("days_in_position"),

        # Ensure execution_date is a string for display
        pl.col("execution_date").cast(pl.Utf8).alias("execution_date")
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

        # FIX: Use option_legs status as source of truth (legs.status="OPEN" means position is still open)
        # Get strategies that have at least one OPEN leg
        if option_legs is not None and not option_legs.is_empty():
            strategies_with_open_legs = option_legs.filter(
                pl.col("status") == "OPEN"
            )["strategy_execution_id"].unique().to_list()

            if strategies_with_open_legs:
                open_strategies = kpis_df.filter(
                    pl.col("id").is_in(strategies_with_open_legs)
                )
            else:
                open_strategies = pl.DataFrame()
        else:
            # Fallback to execution status if legs data not available
            open_strategies = kpis_df.filter(pl.col("status") == "OPEN")

        if open_strategies.is_empty():
            st.info("No open strategies")
        else:
            st.subheader(f"Open Strategies ({len(open_strategies)})")

            # Display KPIs table
            display_data = []
            for strategy in open_strategies.iter_rows(named=True):
                # Helper to safely format numeric values
                def fmt_currency(val):
                    if val is None:
                        return "N/A"
                    return f"${val:,.2f}"

                def fmt_number(val, decimals=2):
                    if val is None:
                        return "N/A"
                    return f"{val:.{decimals}f}"

                def fmt_signed_number(val, decimals=3):
                    if val is None:
                        return "N/A"
                    return f"{val:+.{decimals}f}"

                # Format row for display
                row = {
                    "Strategy ID": strategy["id"],
                    "Symbol": strategy["symbol"],
                    "Strategy Type": strategy["strategy_type"],
                    "Status": "🟢 OPEN" if strategy["status"] == "OPEN" else "⚪ CLOSED",
                    "Net Profit": fmt_currency(strategy.get('net_profit')),
                    "Max Loss": fmt_currency(strategy.get('max_loss')),
                    "DTE": fmt_number(strategy.get('avg_dte'), 0) if strategy.get('avg_dte') is not None else "N/A",
                    "Margin Req": strategy.get("margin_requirement") or "N/A",
                    "Unrealized P&L": fmt_currency(strategy.get('unrealized_pnl')),
                    "Break-even": "N/A",  # Would need calculation from strikes
                    "Stop Loss": "N/A",  # From trade_params if available
                    "Take Profit": "N/A",  # From trade_params if available
                    "IV": fmt_number(strategy.get('avg_iv'), 2),
                    "Delta": fmt_signed_number(strategy.get('strategy_delta'), 3),
                    "Gamma": fmt_signed_number(strategy.get('strategy_gamma'), 3),
                    "Theta": fmt_signed_number(strategy.get('strategy_theta'), 2),
                    "Vega": fmt_signed_number(strategy.get('strategy_vega'), 2),
                    "Days in Position": strategy.get("days_in_position") or 0,
                    "Risk/Reward": "N/A",  # If TP/ML available
                    "Total Premium": fmt_currency(strategy.get('total_premium')),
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

            # Raw Delta Lake Data Section
            st.divider()
            st.subheader("📂 Raw Delta Lake Data")

            with st.expander("View Raw Data (option_legs vs strategy_executions)"):
                st.info("""
                **Data Source**: option_legs.status is used as the source of truth for open positions.
                This shows discrepancies between strategy_executions.status and option_legs.status.
                """)

                col1, col2 = st.columns(2)

                with col1:
                    st.markdown("### Strategies with OPEN legs")
                    if option_legs is not None and not option_legs.is_empty():
                        open_legs = option_legs.filter(pl.col("status") == "OPEN")
                        strategies_with_open = open_legs["strategy_execution_id"].unique().to_list()

                        if strategies_with_open:
                            # Get execution status for these strategies
                            for strat_id in sorted(strategies_with_open):
                                exec_record = strategy_executions.filter(pl.col("id") == strat_id).row(0, named=True)
                                legs_for_strat = open_legs.filter(pl.col("strategy_execution_id") == strat_id)

                                # Highlight status mismatch
                                status_display = exec_record["status"]
                                if exec_record["status"] == "CLOSED":
                                    status_display = f"❌ {status_display} (MISMATCH!)"
                                    st.warning(f"**ID {strat_id}** ({exec_record['symbol']} {exec_record['strategy_type']}): "
                                             f"execution.status={status_display}, legs.status=🟢 OPEN")
                                else:
                                    st.success(f"**ID {strat_id}** ({exec_record['symbol']} {exec_record['strategy_type']}): "
                                            f"{status_display} ✅")

                                # Show legs
                                with st.expander(f"Legs for strategy {strat_id}"):
                                    legs_data = []
                                    for leg in legs_for_strat.iter_rows(named=True):
                                        legs_data.append({
                                            "Leg": leg["leg_number"],
                                            "Action": leg["action"],
                                            "Right": leg["right"],
                                            "Strike": f"${leg['strike']:.2f}",
                                            "Expiration": leg["expiration"],
                                            "Quantity": leg["quantity"],
                                            "Entry Price": f"${leg['entry_price']:.2f}",
                                            "Current Price": f"${leg['current_premium']:.2f}",
                                            "Status": leg["status"]
                                        })
                                    if legs_data:
                                        st.dataframe(pl.DataFrame(legs_data), hide_index=True, use_container_width=True)
                        else:
                            st.info("No OPEN legs found")
                    else:
                        st.warning("option_legs table not available")

                with col2:
                    st.markdown("### Data Summary")
                    if option_legs is not None and not option_legs.is_empty():
                        open_legs_count = len(option_legs.filter(pl.col("status") == "OPEN"))
                        closed_legs_count = len(option_legs.filter(pl.col("status") == "CLOSED"))
                        st.metric("OPEN Legs", open_legs_count)
                        st.metric("CLOSED Legs", closed_legs_count)

                    if strategy_executions is not None and not strategy_executions.is_empty():
                        open_exec_count = len(strategy_executions.filter(pl.col("status") == "OPEN"))
                        closed_exec_count = len(strategy_executions.filter(pl.col("status") == "CLOSED"))
                        st.metric("OPEN Executions", open_exec_count)
                        st.metric("CLOSED Executions", closed_exec_count)

                        # Show mismatches
                        if option_legs is not None and not option_legs.is_empty():
                            strategies_with_open_legs = option_legs.filter(
                                pl.col("status") == "OPEN"
                            )["strategy_execution_id"].unique().to_list()

                            if strategies_with_open_legs:
                                closed_but_have_open_legs = strategy_executions.filter(
                                    (pl.col("id").is_in(strategies_with_open_legs)) &
                                    (pl.col("status") == "CLOSED")
                                )

                                if not closed_but_have_open_legs.is_empty():
                                    st.error(f"⚠️ **Data Mismatch**: {len(closed_but_have_open_legs)} strategies "
                                           f"marked CLOSED but have OPEN legs!")
                                    with st.expander("View mismatched strategies"):
                                        for strat in closed_but_have_open_legs.iter_rows(named=True):
                                            st.text(f"ID {strat['id']}: {strat['symbol']} {strat['strategy_type']} - "
                                                   f"Status: {strat['status']}")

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

def get_position_trend_data(position_id: int) -> Optional[pl.DataFrame]:
    """
    Extract trend data from RL snapshots for a specific position.

    Returns DataFrame with timestamp, pnl, and delta columns.
    """
    rl_data = load_rl_snapshots()
    if rl_data is None or rl_data.is_empty():
        return None

    # Filter snapshots for this position
    position_snapshots = rl_data.filter(pl.col("position_id") == position_id).sort("timestamp")

    if position_snapshots.is_empty():
        return None

    # Parse state_json to extract metrics
    records = []
    for row in position_snapshots.iter_rows(named=True):
        try:
            state = json.loads(row["state_json"]) if row["state_json"] else {}

            # Extract different data formats
            pnl = None
            delta = None

            # Format 1: upl and net_delta at top level
            if "upl" in state:
                pnl = state["upl"]
            elif "pnl" in state and isinstance(state["pnl"], dict):
                pnl = state["pnl"].get("upl")

            if "net_delta" in state:
                delta = state["net_delta"]
            elif "greeks" in state and isinstance(state["greeks"], dict):
                delta = state["greeks"].get("delta")

            # Format 2: greeks.pnl nested
            if pnl is None and "greeks" in state and isinstance(state["greeks"], dict):
                pnl = state["greeks"].get("upl")

            records.append({
                "timestamp": row["timestamp"],
                "pnl": pnl,
                "delta": delta,
                "dte": state.get("dte") if isinstance(state.get("dte"), (int, float)) else None,
            })
        except (json.JSONDecodeError, TypeError, KeyError):
            continue

    if not records:
        return None

    df = pl.DataFrame(records)
    # Drop rows where both pnl and delta are None
    df = df.filter((pl.col("pnl").is_not_null()) | (pl.col("delta").is_not_null()))
    return df


with tab3:
    st.header("Trend Analysis")

    # Load RL snapshots
    rl_snapshots = load_rl_snapshots()

    if rl_snapshots is not None and not rl_snapshots.is_empty():
        st.success(f"✓ Historical data available: {len(rl_snapshots)} snapshots loaded")

        if strategy_executions is not None and not strategy_executions.is_empty():
            # FIX: Use option_legs status as source of truth for open strategies
            if option_legs is not None and not option_legs.is_empty():
                strategies_with_open_legs = option_legs.filter(
                    pl.col("status") == "OPEN"
                )["strategy_execution_id"].unique().to_list()

                if strategies_with_open_legs:
                    strategies = strategy_executions.filter(
                        pl.col("id").is_in(strategies_with_open_legs)
                    ).sort("execution_date", descending=True)
                else:
                    strategies = pl.DataFrame()
            else:
                # Fallback to execution status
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

                # Get strategy data
                strategy_info, legs = get_strategy_legs(selected_id, strategy_executions, option_legs)

                if strategy_info is not None:
                    # Get trend data
                    trend_df = get_position_trend_data(selected_id)

                    if trend_df is not None and not trend_df.is_empty():
                        st.subheader(f"Strategy {selected_id} - {strategy_info['symbol']} {strategy_info['strategy_type']}")

                        # Display metrics summary
                        col1, col2, col3 = st.columns(3)
                        with col1:
                            st.metric("Total Snapshots", len(trend_df))
                        with col2:
                            if "pnl" in trend_df.columns and not trend_df["pnl"].is_null().all():
                                latest_pnl = trend_df["pnl"].drop_nulls()[-1]
                                st.metric("Latest P&L", f"${latest_pnl:,.2f}")
                        with col3:
                            if "delta" in trend_df.columns and not trend_df["delta"].is_null().all():
                                latest_delta = trend_df["delta"].drop_nulls()[-1]
                                st.metric("Latest Delta", f"{latest_delta:+.3f}")

                        st.divider()

                        # P&L Trend Chart
                        col1, col2 = st.columns(2)

                        with col1:
                            st.subheader("Unrealized P&L Over Time")
                            if "pnl" in trend_df.columns and not trend_df["pnl"].drop_nulls().is_empty():
                                pnl_data = trend_df[["timestamp", "pnl"]].drop_nulls()
                                st.line_chart(
                                    pnl_data.to_pandas().set_index("timestamp"),
                                    use_container_width=True,
                                    color="#00ff00"
                                )
                            else:
                                st.info("No P&L data available in snapshots")

                        with col2:
                            st.subheader("Net Delta Over Time")
                            if "delta" in trend_df.columns and not trend_df["delta"].drop_nulls().is_empty():
                                delta_data = trend_df[["timestamp", "delta"]].drop_nulls()
                                st.line_chart(
                                    delta_data.to_pandas().set_index("timestamp"),
                                    use_container_width=True,
                                    color="#ff6b6b"
                                )
                            else:
                                st.info("No Delta data available in snapshots")

                        # Optional: DTE chart
                        if "dte" in trend_df.columns and not trend_df["dte"].drop_nulls().is_empty():
                            st.subheader("Days to Expiration (DTE)")
                            dte_data = trend_df[["timestamp", "dte"]].drop_nulls()
                            st.line_chart(
                                dte_data.to_pandas().set_index("timestamp"),
                                use_container_width=True,
                                color="#4dabf7"
                            )

                        # Raw data toggle
                        with st.expander("View Raw Snapshot Data"):
                            st.dataframe(
                                trend_df.to_pandas(),
                                use_container_width=True,
                                hide_index=True
                            )

                    else:
                        st.warning(f"No historical snapshots found for strategy {selected_id}")
                        st.info("💡 Snapshots are logged every 5 minutes when the position is open.")
                        st.caption("The snapshot logger may need more time to collect data.")
            else:
                st.info("No open strategies available for trend analysis")
        else:
            st.warning("No strategy execution data available")
    else:
        st.warning("""
        **No historical snapshot data available.**

        The snapshot logger needs to be running to collect trend data.

        To start logging:
        ```bash
        python v5/scripts/log_position_snapshots.py --continuous --interval 300
        ```
        """)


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
                        exit_date_raw = exit_dates.max() if not exit_dates.is_empty() else None
                        # Format exit date to string
                        if isinstance(exit_date_raw, date):
                            exit_date = exit_date_raw.strftime("%Y-%m-%d")
                        else:
                            exit_date = "N/A"

                        # Exit reason (most common)
                        exit_reasons = strategy_legs.filter(pl.col("exit_reason").is_not_null())["exit_reason"]
                        exit_reason = exit_reasons.mode()[0] if not exit_reasons.is_empty() else "N/A"

                        # Calculate ROI
                        roi = (net_pnl / strategy["total_premium"] * 100) if strategy["total_premium"] > 0 else 0.0

                        # Format entry date (could be date object or string)
                        entry_date = strategy["execution_date"]
                        if isinstance(entry_date, date):
                            entry_date = entry_date.strftime("%Y-%m-%d")
                        elif entry_date is None:
                            entry_date = "N/A"

                        row = {
                            "Strategy ID": strategy["id"],
                            "Symbol": strategy["symbol"],
                            "Strategy Type": strategy["strategy_type"],
                            "Entry Date": entry_date,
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
