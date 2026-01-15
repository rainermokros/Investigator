"""
V4 KPI Dashboard - Main Streamlit Application

Multi-page dashboard for monitoring:
- Page 1: Overview (Data collection health + ML predictions)
- Page 2: Planned Orders (Strategy execution planning + margin)
- Page 3: Open Strategies (Greeks + P&L monitoring)

Usage:
    streamlit run v4/dashboard/app.py
"""

import sys
from pathlib import Path

# Add project root to Python path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import streamlit as st

# Page configuration
st.set_page_config(
    page_title="V4 Trading Bot - KPI Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for better styling
st.markdown("""
<style>
    .main-header {
        font-size: 2rem;
        font-weight: bold;
        color: #1f77b4;
        padding: 1rem 0;
        border-bottom: 2px solid #e0e0e0;
    }
    .kpi-card {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
    }
    .metric-value {
        font-size: 2rem;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)

def main():
    """Main application with page navigation."""

    # Sidebar navigation
    st.sidebar.title("V4 Trading Bot Dashboard")
    st.sidebar.markdown("---")

    page = st.sidebar.radio(
        "Navigate",
        ["📊 Overview", "📋 Planned Orders", "💼 Open Strategies"],
        label_visibility="collapsed"
    )

    # Page routing
    if page == "📊 Overview":
        from v4.dashboard.pages import overview
        overview.show()
    elif page == "📋 Planned Orders":
        from v4.dashboard.pages import planned_orders
        planned_orders.show()
    elif page == "💼 Open Strategies":
        from v4.dashboard.pages import open_strategies
        open_strategies.show()

if __name__ == "__main__":
    main()
