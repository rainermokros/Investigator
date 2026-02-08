"""
V6 Trading Dashboard V3 - Real-Time Compact Design

Priority Order:
0. REAL-TIME DATA (No caching - direct Delta Lake reads)
1. Portfolio (Account status, margin, P&L)
2. Strategies (Execution history, performance)
3. Open Positions (Current positions, live updates)
4. Trading (Manual execution interface)

Features:
- Compact, graphic design with colors
- True real-time data (Delta Lake reads on every refresh)
- Auto-refresh every 5 seconds
- Color-coded metrics (green/red for P&L)
"""

import time
from datetime import datetime

import polars as pl
import streamlit as st
from deltalake import DeltaTable


# ═════════════════════════════════════════════════════════════════════════════
# PRIORITY 0: REAL-TIME DATA LOADING (NO CACHING)
# ═════════════════════════════════════════════════════════════════════════════


def load_realtime_positions():
    """Load positions from Delta Lake - NO CACHE, REAL-TIME"""
    try:
        dt = DeltaTable("data/lake/strategy_executions")
        df = pl.from_pandas(dt.to_pandas())

        # Get open positions
        open_positions = df.filter(
            pl.col("status").is_in(["filled", "partial", "open"])
        ).sort("entry_time", descending=True)

        return open_positions
    except Exception as e:
        st.error(f"Error loading positions: {e}")
        return pl.DataFrame()


def load_realtime_option_data():
    """Load latest option snapshots - NO CACHE, REAL-TIME"""
    try:
        dt = DeltaTable("data/lake/option_snapshots")
        df = pl.from_pandas(dt.to_pandas())

        # Get latest timestamp per symbol
        latest = df.group_by("symbol").agg(
            pl.col("timestamp").max().alias("latest_time")
        )

        return latest
    except Exception as e:
        st.error(f"Error loading option data: {e}")
        return pl.DataFrame()


def load_realtime_portfolio_metrics():
    """Load portfolio metrics - NO CACHE, REAL-TIME"""
    try:
        # Load positions
        positions = load_realtime_positions()

        if len(positions) == 0:
            return {
                "total_positions": 0,
                "total_unrealized_pnl": 0.0,
                "symbols": [],
                "total_margin": 0.0,
            }

        # Calculate metrics
        symbols = positions.select("symbol").unique().to_series().to_list()
        total_pos = len(positions)

        # Try to get unrealized P&L from positions table
        if "unrealized_pnl" in positions.columns:
            total_pnl = positions.select(pl.col("unrealized_pnl").sum()).item()
        else:
            total_pnl = 0.0

        # Get margin used (if available)
        if "margin_used" in positions.columns:
            total_margin = positions.select(pl.col("margin_used").sum()).item()
        else:
            total_margin = 0.0

        return {
            "total_positions": total_pos,
            "total_unrealized_pnl": total_pnl,
            "symbols": symbols,
            "total_margin": total_margin,
        }
    except Exception as e:
        st.error(f"Error loading portfolio: {e}")
        return {
            "total_positions": 0,
            "total_unrealized_pnl": 0.0,
            "symbols": [],
            "total_margin": 0.0,
        }


def load_strategy_history():
    """Load strategy execution history - REAL-TIME"""
    try:
        dt = DeltaTable("data/lake/strategy_executions")
        df = pl.from_pandas(dt.to_pandas())

        # Get recent executions (last 10)
        recent = df.sort("entry_time", descending=True).head(10)

        return recent
    except Exception as e:
        st.error(f"Error loading strategy history: {e}")
        return pl.DataFrame()


# ═════════════════════════════════════════════════════════════════════════════
# COLOR & FORMATTING FUNCTIONS
# ═════════════════════════════════════════════════════════════════════════════


def format_pnl(value):
    """Format P&L with color and sign"""
    if value > 0:
        return f"🟢 +${value:,.2f}"
    elif value < 0:
        return f"🔴 -${abs(value):,.2f}"
    else:
        return f"⚪ ${value:,.2f}"


def format_number(value):
    """Format large numbers"""
    if value >= 1_000_000:
        return f"${value/1_000_000:.2f}M"
    elif value >= 1_000:
        return f"${value/1_000:.2f}K"
    else:
        return f"${value:.2f}"


def get_pnl_color(value):
    """Get color for P&L value"""
    if value > 0:
        return "#00CC00"  # Green
    elif value < 0:
        return "#FF4444"  # Red
    else:
        return "#888888"  # Gray


def get_status_color(status):
    """Get color for status"""
    colors = {
        "filled": "#00CC00",  # Green
        "open": "#00CC00",  # Green
        "partial": "#FFAA00",  # Orange
        "closed": "#888888",  # Gray
        "cancelled": "#FF4444",  # Red
    }
    return colors.get(status.lower(), "#888888")


# ═════════════════════════════════════════════════════════════════════════════
# DASHBOARD COMPONENTS
# ═════════════════════════════════════════════════════════════════════════════


def portfolio_section():
    """PRIORITY 1: Portfolio Overview"""
    st.markdown("### 💼 Portfolio Overview")

    # Load real-time data
    metrics = load_realtime_portfolio_metrics()
    option_data = load_realtime_option_data()

    # Create compact metrics row
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            label="Positions",
            value=f"{metrics['total_positions']}",
            help="Total number of open positions"
        )

    with col2:
        pnl = metrics['total_unrealized_pnl']
        st.metric(
            label="Unrealized P&L",
            value=f"${pnl:,.2f}",
            delta=f"{pnl:,.2f}" if pnl != 0 else None,
            delta_color="normal" if pnl >= 0 else "inverse"
        )

    with col3:
        st.metric(
            label="Margin Used",
            value=format_number(metrics['total_margin']),
            help="Total margin allocated"
        )

    with col4:
        # Data freshness indicator
        if len(option_data) > 0:
            latest_time = option_data.select(pl.col("latest_time").max()).item()
            age_seconds = (datetime.now() - latest_time).total_seconds()
            age_color = "🟢" if age_seconds < 60 else "🟡" if age_seconds < 300 else "🔴"
            st.metric(
                label="Data Age",
                value=f"{age_seconds:.0f}s",
                help=f"Latest data: {latest_time.strftime('%H:%M:%S')}",
            )
            st.caption(f"{age_color} Real-time from Delta Lake")
        else:
            st.metric("Data Age", "N/A", "No data")

    # Symbols breakdown
    if metrics['symbols']:
        st.markdown("**Active Symbols:**")
        symbols_html = " ".join([f"<span style='color:#00AAFF; font-weight:bold;'>{s}</span>" for s in metrics['symbols']])
        st.markdown(symbols_html, unsafe_allow_html=True)


def strategies_section():
    """PRIORITY 2: Strategy Execution History"""
    st.markdown("### 📊 Strategy History")

    # Load real-time strategy data
    history = load_strategy_history()

    if len(history) == 0:
        st.info("No strategy executions yet")
        return

    # Create compact table
    display_data = []

    for row in history.iter_rows(named=True):
        display_data.append({
            "Time": row.get("entry_time", "").strftime("%H:%M") if row.get("entry_time") else "N/A",
            "Symbol": row.get("symbol", "N/A"),
            "Strategy": row.get("strategy_type", "N/A"),
            "Status": row.get("status", "N/A"),
            "ID": row.get("execution_id", "N/A")[:8],
        })

    # Display as compact dataframe
    df_display = pl.DataFrame(display_data)
    st.dataframe(
        df_display,
        use_container_width=True,
        hide_index=True,
        height=200
    )


def positions_section():
    """PRIORITY 3: Open Positions"""
    st.markdown("### 📈 Open Positions")

    # Load real-time positions
    positions = load_realtime_positions()

    if len(positions) == 0:
        st.warning("No open positions")
        return

    # Group by symbol
    for symbol in positions.select("symbol").unique().to_series().to_list():
        symbol_positions = positions.filter(pl.col("symbol") == symbol)

        # Symbol header with color
        st.markdown(f"#### **{symbol}** ({len(symbol_positions)} positions)")

        # Display each position
        for pos in symbol_positions.iter_rows(named=True):
            with st.expander(f"{'🟢' if pos.get('status') == 'filled' else '🟡'} {pos.get('strategy_type', 'Unknown').upper()} - {pos.get('entry_time', '')}", expanded=False):
                col1, col2, col3 = st.columns(3)

                with col1:
                    st.markdown("**Details**")
                    st.caption(f"Execution ID: `{pos.get('execution_id', 'N/A')[:12]}...`")
                    st.caption(f"Status: `{pos.get('status', 'Unknown')}`")

                with col2:
                    st.markdown("**Entry**")
                    if pos.get("entry_time"):
                        st.caption(f"Time: {pos['entry_time'].strftime('%H:%M:%S')}")
                    if pos.get("fill_time"):
                        st.caption(f"Filled: {pos['fill_time'].strftime('%H:%M:%S')}")

                with col3:
                    st.markdown("**P&L**")
                    pnl = pos.get("unrealized_pnl", 0)
                    st.markdown(f"<span style='color:{get_pnl_color(pnl)}; font-size:1.5em; font-weight:bold;'>{format_pnl(pnl)}</span>", unsafe_allow_html=True)

                # Legs
                if pos.get("legs_json"):
                    try:
                        import json
                        legs = json.loads(pos["legs_json"])
                        st.markdown("**Legs:**")
                        for leg in legs[:4]:  # Show first 4 legs
                            action = leg.get("action", "Unknown")
                            right = leg.get("right", "Unknown")
                            strike = leg.get("strike", 0)
                            qty = leg.get("quantity", 0)
                            st.caption(f"  {action} {right} ${strike} x{qty}")
                    except:
                        pass


def trading_section():
    """PRIORITY 4: Trading Interface"""
    st.markdown("### 📝 Manual Trading")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Quick Actions**")
        if st.button("🔄 Refresh All Data", use_container_width=True):
            st.rerun()

        if st.button("📊 Run Strategy Now", use_container_width=True):
            st.info("Strategy execution would be triggered here")

    with col2:
        st.markdown("**System Status**")

        # Check IB Gateway
        try:
            import socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            result = sock.connect_ex(("127.0.0.1", 4002))
            sock.close()

            if result == 0:
                st.success("🟢 IB Gateway Connected")
            else:
                st.error("🔴 IB Gateway Disconnected")
        except:
            st.error("⚠️ Cannot check IB Gateway")

        # Scheduler status
        try:
            import subprocess
            result = subprocess.run(["pgrep", "-f", "v6.scheduler.scheduler"], capture_output=True)
            if result.returncode == 0:
                st.success("🟢 Scheduler Running")
            else:
                st.warning("🟡 Scheduler Not Running")
        except:
            st.warning("⚠️ Cannot check scheduler")


def data_freshness_banner():
    """Show real-time data freshness at top"""
    try:
        dt = DeltaTable("data/lake/option_snapshots")
        df = pl.from_pandas(dt.to_pandas())

        if len(df) > 0:
            latest = df.select(pl.col("timestamp").max()).item()
            age_seconds = (datetime.now() - latest).total_seconds()

            # Color based on freshness
            if age_seconds < 30:
                color = "#00CC00"  # Green
                status = "LIVE"
            elif age_seconds < 120:
                color = "#FFAA00"  # Orange
                status = "FRESH"
            else:
                color = "#FF4444"  # Red
                status = "STALE"

            st.markdown(
                f"""
                <div style='background-color:{color}; padding:10px; border-radius:5px; margin-bottom:20px;'>
                    <strong style='color:white;'>⚡ {status} DATA</strong>
                    <span style='color:white;'> | Last update: {latest.strftime('%H:%M:%S')} ({age_seconds:.0f}s ago) | Records: {len(df):,}</span>
                </div>
                """,
                unsafe_allow_html=True
            )
    except:
        st.warning("⚠️ Cannot check data freshness")


# ═════════════════════════════════════════════════════════════════════════════
# MAIN DASHBOARD
# ═════════════════════════════════════════════════════════════════════════════


def main():
    """Main dashboard application"""
    # Page config
    st.set_page_config(
        page_title="V6 Trading - Real-Time",
        page_icon="⚡",
        layout="wide",
        initial_sidebar_state="collapsed"
    )

    # Auto-refresh setup
    st.sidebar.title("⚡ V6 Real-Time Dashboard")

    # Refresh control
    auto_refresh = st.sidebar.checkbox("Auto-Refresh (5s)", value=True)
    if auto_refresh:
        time.sleep(5)
        st.rerun()

    st.sidebar.markdown("---")
    st.sidebar.markdown("**Data Source:** Delta Lake")
    st.sidebar.markdown("**Update Mode:** Real-time (No Cache)")
    st.sidebar.caption("Last refresh: " + datetime.now().strftime("%H:%M:%S:%S"))

    # Main title
    st.title("⚡ V6 Trading Dashboard")
    st.markdown("**Real-Time Portfolio Monitoring**")

    # Data freshness banner (PRIORITY 0)
    data_freshness_banner()

    # Create main sections in priority order
    portfolio_section()
    st.markdown("---")

    strategies_section()
    st.markdown("---")

    positions_section()
    st.markdown("---")

    trading_section()


if __name__ == "__main__":
    main()
