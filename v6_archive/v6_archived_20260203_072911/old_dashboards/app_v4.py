"""
V6 Trading Dashboard V4 - REAL-TIME from IB Gateway

READS DIRECTLY FROM IB GATEWAY - NOT DELTA LAKE!
Shows ALL 6 positions (2 Iron Condors per asset).

Priority Order:
1. Portfolio
2. Strategies
3. Open Positions
4. Trading

"""

import asyncio
import time
from datetime import datetime

import polars as pl
import streamlit as st

# ═════════════════════════════════════════════════════════════════════════════
# PRIORITY 0: REAL-TIME DATA FROM IB GATEWAY (NO CACHE, NO DELTA LAKE)
# ═════════════════════════════════════════════════════════════════════════════


def get_ib_positions():
    """
    Get positions DIRECTLY from IB Gateway.

    This is the REAL source of truth - not Delta Lake!
    Returns all 6 positions (2 per asset).
    """
    try:
        from ib_async import IB

        # Connect to IB
        ib = IB()
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            ib.connect('127.0.0.1', 4002, clientId=9998, timeout=5)

            # Request positions
            positions = ib.reqPositions()

            # Filter to options only
            option_positions = [p for p in positions if p.contract.secType == 'OPT']

            ib.disconnect()

            return option_positions

        finally:
            loop.close()

    except Exception as e:
        st.error(f"❌ IB Connection Error: {e}")
        return []


def group_positions_by_strategy(positions):
    """
    Group individual option legs into strategies (Iron Condors).

    Each strategy has 4 legs.
    """
    from collections import defaultdict

    # Group by symbol + expiry
    strategies = defaultdict(lambda: {
        'symbol': None,
        'expiry': None,
        'legs': [],
        'total_cost': 0.0
    })

    for pos in positions:
        symbol = pos.contract.symbol
        expiry = pos.contract.lastTradeDateOrContractMonth
        key = f"{symbol}_{expiry}"

        strategies[key]['symbol'] = symbol
        strategies[key]['expiry'] = expiry

        strategies[key]['legs'].append({
            'right': pos.contract.right,
            'action': 'BUY' if pos.position > 0 else 'SELL',
            'strike': pos.contract.strike,
            'quantity': abs(pos.position),
            'avg_cost': pos.avgCost if hasattr(pos, 'avgCost') else 0
        })

        # Add to total cost
        if hasattr(pos, 'avgCost'):
            strategies[key]['total_cost'] += pos.avgCost

    return strategies


# ═════════════════════════════════════════════════════════════════════════════
# COLOR & STYLING
# ═════════════════════════════════════════════════════════════════════════════


def format_cost(cost):
    """Format cost with color."""
    if cost > 0:
        return f"<span style='color: #FF4444; font-weight: bold;'>${cost:,.2f}</span>"
    else:
        return f"<span style='color: #00CC00; font-weight: bold;'>${abs(cost):,.2f}</span>"


def get_symbol_color(symbol):
    """Get color for each symbol."""
    colors = {
        'SPY': '#0066CC',
        'QQQ': '#9900CC',
        'IWM': '#CC6600'
    }
    return colors.get(symbol, '#888888')


# ═════════════════════════════════════════════════════════════════════════════
# DASHBOARD SECTIONS
# ═════════════════════════════════════════════════════════════════════════════


def portfolio_section(positions, strategies):
    """PRIORITY 1: Portfolio Overview"""

    st.markdown("### 💼 Portfolio Overview")

    # Calculate metrics
    total_legs = len(positions)
    total_strategies = len(strategies)
    symbols = list(set([s['symbol'] for s in strategies.values()]))

    # Create metrics row
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Strategies", total_strategies, help="Total Iron Condors")

    with col2:
        st.metric("Legs", total_legs, help="Total option positions")

    with col3:
        st.metric("Symbols", len(symbols), help="Assets traded")

    with col4:
        # Update time
        now = datetime.now()
        st.metric("Updated", now.strftime("%H:%M:%S"))

    # Show symbols with colors
    st.markdown("**Active Positions:**")
    symbols_html = " ".join([
        f"<span style='background-color: {get_symbol_color(s)}; color: white; padding: 5px 15px; border-radius: 5px; font-weight: bold; margin-right: 10px;'>{s}</span>"
        for s in sorted(symbols)
    ])
    st.markdown(symbols_html, unsafe_allow_html=True)


def strategies_section(strategies):
    """PRIORITY 2: Strategies Summary"""

    st.markdown("### 📊 Strategies Summary")

    if len(strategies) == 0:
        st.warning("No strategies found")
        return

    # Create summary table
    data = []
    for key, strategy in strategies.items():
        data.append({
            "Symbol": strategy['symbol'],
            "Expiry": strategy['expiry'],
            "Legs": len(strategy['legs']),
            "Cost": f"${strategy['total_cost']:,.2f}"
        })

    df = pl.DataFrame(data)
    st.dataframe(df, use_container_width=True, hide_index=True)


def positions_section(strategies):
    """PRIORITY 3: Open Positions - ALL 6 POSITIONS!"""

    st.markdown("### 📈 Open Positions (from IB Gateway)")

    if len(strategies) == 0:
        st.error("❌ No positions found in IB Gateway!")
        return

    st.markdown(f"**Total: {len(strategies)} Iron Condors**")
    st.markdown("---")

    # Display each strategy
    for i, (key, strategy) in enumerate(sorted(strategies.items()), 1):
        symbol = strategy['symbol']
        expiry = strategy['expiry']

        # Strategy header with color
        color = get_symbol_color(symbol)
        st.markdown(
            f"""
            <div style='background-color: {color}; padding: 15px; border-radius: 10px; margin: 10px 0;'>
                <h3 style='color: white; margin: 0;'>🎯 {symbol} Iron Condor #{i}</h3>
                <p style='color: white; margin: 5px 0 0 0;'>Expiry: {expiry}</p>
            </div>
            """,
            unsafe_allow_html=True
        )

        # Legs
        with st.expander("Show Legs", expanded=True):
            st.markdown("**Leg Details:**")

            # Create legs table
            legs_data = []
            for leg in strategy['legs']:
                action_icon = "🟢" if leg['action'] == "BUY" else "🔴"
                legs_data.append({
                    "": action_icon,
                    "Action": leg['action'],
                    "Type": leg['right'],
                    "Strike": f"${leg['strike']}",
                    "Qty": leg['quantity'],
                    "Avg Cost": f"${leg['avg_cost']:.2f}"
                })

            df_legs = pl.DataFrame(legs_data)
            st.dataframe(df_legs, use_container_width=True, hide_index=True)


def trading_section():
    """PRIORITY 4: Trading Interface"""

    st.markdown("### 📝 Trading")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Quick Actions**")

        if st.button("🔄 Refresh Now", use_container_width=True):
            st.rerun()

        if st.button("📊 Run Strategy", use_container_width=True):
            st.info("Would run run_strategist.py --live")

    with col2:
        st.markdown("**System Status**")

        # IB Gateway status
        try:
            import socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            result = sock.connect_ex(("127.0.0.1", 4002))
            sock.close()

            if result == 0:
                st.success("✅ IB Gateway: Connected")
            else:
                st.error("❌ IB Gateway: Disconnected")
        except:
            st.error("⚠️ IB Gateway: Unknown")


# ═════════════════════════════════════════════════════════════════════════════
# MAIN DASHBOARD
# ═════════════════════════════════════════════════════════════════════════════


def main():
    """Main dashboard - reads from IB Gateway in real-time."""

    # Page config
    st.set_page_config(
        page_title="V6 Trading - Real-Time IB",
        page_icon="⚡",
        layout="wide",
        initial_sidebar_state="collapsed"
    )

    # Sidebar
    st.sidebar.title("⚡ V6 Real-Time Dashboard")

    auto_refresh = st.sidebar.checkbox("Auto-Refresh (10s)", value=True)

    if auto_refresh:
        time.sleep(10)
        st.rerun()

    # Main title
    st.title("🎯 V6 Trading Dashboard")
    st.markdown("**Real-Time Positions from IB Gateway**")
    st.caption("⚡ Direct IB connection - No Delta Lake cache")

    # Load data from IB
    with st.spinner("Loading positions from IB Gateway..."):
        positions = get_ib_positions()

    if not positions:
        st.error("❌ No positions found or cannot connect to IB Gateway")
        st.info("Make sure IB Gateway is running on port 4002")
        return

    # Group into strategies
    strategies = group_positions_by_strategy(positions)

    # Data freshness banner
    now = datetime.now()
    st.markdown(
        f"""
        <div style='background-color: #00CC00; color: white; padding: 10px; border-radius: 5px; margin-bottom: 20px;'>
            <strong>✅ LIVE DATA FROM IB GATEWAY</strong> | Last update: {now.strftime('%H:%M:%S:%S')} | {len(positions)} legs | {len(strategies)} strategies
        </div>
        """,
        unsafe_allow_html=True
    )

    # Display sections in priority order
    portfolio_section(positions, strategies)
    st.markdown("---")

    strategies_section(strategies)
    st.markdown("---")

    positions_section(strategies)
    st.markdown("---")

    trading_section()


if __name__ == "__main__":
    main()
