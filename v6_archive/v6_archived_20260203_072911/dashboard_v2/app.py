import streamlit as st
import json
import polars as pl
from styles import apply_custom_styles
from components import portfolio_banner, strategy_card
from utils import sort_strategies, get_dte
from v6.dashboard.data.positions import load_positions
from v6.dashboard.data.portfolio import get_portfolio_greeks
from v6.dashboard.data.greeks import get_position_greeks
from dashboard_v2.futures_pre_market import display_futures_pre_market

# Set page config FIRST
st.set_page_config(
    page_title="V6 Premium Monitor",
    page_icon="💎",
    layout="wide",
    initial_sidebar_state="collapsed"
)

def main():
    apply_custom_styles()

    # st.sidebar.title("💎 V6 Premium")
    # if st.sidebar.button("Refresh Data"):
    #     st.cache_data.clear()
    #     st.rerun()

    # 1. Display Pre-Market Futures (top of page)
    st.markdown("<br>", unsafe_allow_html=True)
    display_futures_pre_market()

    st.markdown("<br><br>", unsafe_allow_html=True)

    # 2. Fetch Data
    with st.spinner("Fetching market intelligence..."):
        # Load positions
        positions_df = load_positions(status="OPEN")
        
        # Portfolio Greeks
        portfolio_greeks = get_portfolio_greeks()
        
        # Process individual strategies
        strategies = []
        for row in positions_df.iter_rows(named=True):
            # Parse legs
            legs_raw = row.get('legs_json', '[]')
            legs = json.loads(legs_raw) if isinstance(legs_raw, str) else legs_raw
            
            # Get Greeks for this position
            pos_greeks = get_position_greeks(legs, row['symbol'])
            
            # Get Strikes string
            strikes = sorted([l.get('strike', 0) for l in legs])
            strike_str = " / ".join([f"${s:.0f}" for s in strikes])
            
            # Get Expiration
            expiration = legs[0].get('expiration', 'N/A') if legs else 'N/A'
            dte = get_dte(expiration)
            
            # Mock UPNL (as real implementation might be pending in original data source)
            # In production, this would come from calculated fields
            upnl = 0.0 # Placeholder
            
            strategies.append({
                "symbol": row['symbol'],
                "strategy_type": row['strategy_type'],
                "dte": dte,
                "expiration": expiration,
                "strikes": strike_str,
                "upnl": upnl,
                "delta": pos_greeks['delta'],
                "gamma": pos_greeks['gamma'],
                "theta": pos_greeks['theta'],
                "vega": pos_greeks['vega'],
                "legs": legs
            })
            
    # 2. Portfolio Banner
    portfolio_banner({"unrealized_pnl": 0.0}, portfolio_greeks)
    
    st.markdown("<br>", unsafe_allow_html=True)
    
    # 3. Strategy Section
    st.markdown("### 🎯 Active Strategies")
    
    # Sort strategies by Symbol and DTE
    sorted_strategies = sorted(strategies, key=lambda x: (x['symbol'], x['dte']))
    
    if not sorted_strategies:
        st.info("No active strategies found.")
    else:
        for strat in sorted_strategies:
            strategy_card(strat)

if __name__ == "__main__":
    main()
