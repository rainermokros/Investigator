"""
V6 Trading System Dashboard - Main Application

This is the main entry point for the Streamlit dashboard.
Provides navigation to all pages and displays home page summary.

Usage:
    streamlit run src/v6/dashboard/app.py
    streamlit run src/v6/dashboard/app.py --server.port 8501
"""

import streamlit as st

from v6.dashboard.config import DashboardConfig


def main():
    """
    Main dashboard application.

    Sets up page configuration, sidebar navigation, and home page.
    """
    # Load configuration
    config = DashboardConfig()

    # Set page config
    st.set_page_config(
        page_title="V6 Trading Monitor",
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="expanded"
    )

    # Sidebar navigation
    st.sidebar.title("📊 V6 Trading System")
    st.sidebar.markdown("---")

    # Navigation links (auto-generated from pages/ directory)
    st.sidebar.page_link("app.py", label="Home", icon="🏠")
    st.sidebar.page_link("pages/1_positions.py", label="Strategies Dashboard", icon="📈")
    st.sidebar.page_link("pages/2_portfolio.py", label="Portfolio", icon="💼")
    st.sidebar.page_link("pages/3_unrealized_pnl.py", label="Unrealized P&L", icon="📊")

    # Sidebar info
    st.sidebar.markdown("---")
    st.sidebar.caption("V6 Trading System Dashboard")
    st.sidebar.caption(f"Port: {config.streamlit_port}")

    # Main page
    st.title("📊 V6 Trading System Dashboard")
    st.markdown("Welcome to the V6 automated trading system monitor")

    st.markdown("---")
    st.markdown("### 📈 Strategies Dashboard")

    st.markdown("""
    **View all your active strategies** including:
    - Entry timestamps and symbols
    - Strategy types (Iron Condor, Call Spread, Put Spread)
    - Expiration dates with color-coded DTE
    - Current underlying prices
    - Breakeven points
    - Unrealized P&L (color-coded)
    - Strategy Delta with risk indicators
    - Strike details (short=red, long=green, calls=bold, puts=italic)

    **Click any strategy name to view:**
    - Delta history (last 2 days)
    - Strategy value over time
    - Key statistics and trends
    """)

    st.markdown("---")
    st.markdown("### 💼 Portfolio Overview")

    st.markdown("""
    **Portfolio-level metrics and performance trends:**
    - Total unrealized P&L across all strategies
    - Realized P&L from closed trades (30 days)
    - Active positions count and best/worst performers
    - Performance trend chart (30-day history)
    - Per-strategy breakdown with expandable sections
    - Top 5 best/worst positions list
    """)

    st.markdown("---")
    st.markdown("### 📊 Unrealized P&L")

    st.markdown("""
    **Detailed unrealized P&L monitoring with real-time updates:**
    - Strategy selector (All Strategies or individual)
    - P&L summary cards (unrealized, realized, total)
    - Position breakdown table with leg details
    - Historical P&L chart (30 days)
    - Position P&L mini-charts (7 days)
    - Risk alerts for positions approaching thresholds
    - Auto-refresh every 30 seconds
    """)

    st.info("👈 Use the sidebar to navigate between pages")

    # Data freshness indicator
    st.markdown("---")
    st.caption("Data source: Delta Lake + IB Gateway")
    st.caption("Greeks updated every 5s from option_snapshots")


if __name__ == "__main__":
    main()
