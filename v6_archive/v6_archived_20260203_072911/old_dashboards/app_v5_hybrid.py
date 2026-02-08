"""
V6 Trading Dashboard V5 - Hybrid Data Dashboard

Combines BEST of both worlds:
- IB Gateway: Live positions, unrealized P&L
- Delta Lake: Greeks, historical P&L, strategy analytics

Priority:
1. Portfolio (IB Gateway + Delta Lake analytics)
2. Strategies (Historical performance from Delta Lake)
3. Open Positions (IB positions + Delta Lake Greeks)
4. Trading (Manual execution)
"""

import asyncio
import time
from datetime import datetime, timedelta
from collections import defaultdict

import polars as pl
import streamlit as st
from deltalake import DeltaTable

# ═════════════════════════════════════════════════════════════════════════════
# HYBRID DATA LOADING (IB Gateway + Delta Lake)
# ═════════════════════════════════════════════════════════════════════════════


def get_ib_positions_with_pnl():
    """
    Get live positions from IB Gateway with unrealized P&L.

    Returns: list of position objects with contract, quantity, avgCost, marketPrice, unrealizedPnL
    """
    try:
        from ib_async import IB

        ib = IB()
        ib.connect('127.0.0.1', 4002, clientId=9998, timeout=5)

        # Request positions
        positions = ib.reqPositions()

        # Filter to options
        option_positions = []
        for pos in positions:
            if pos.contract.secType == 'OPT':
                option_positions.append({
                    'symbol': pos.contract.symbol,
                    'right': pos.contract.right,
                    'strike': pos.contract.strike,
                    'expiry': pos.contract.lastTradeDateOrContractMonth,
                    'quantity': pos.position,
                    'avgCost': pos.avgCost if hasattr(pos, 'avgCost') else 0,
                    'marketPrice': pos.marketPrice if hasattr(pos, 'marketPrice') else 0,
                    'unrealizedPnL': pos.unrealizedPnL if hasattr(pos, 'unrealizedPnL') else 0,
                    'realizedPnL': pos.realizedPnL if hasattr(pos, 'realizedPnL') else 0,
                })

        ib.disconnect()
        return option_positions

    except Exception as e:
        st.error(f"❌ IB Error: {e}")
        return []


def get_greeks_from_deltalake():
    """
    Get Greeks data from Delta Lake option_snapshots.

    This is the KEY data that IBKR doesn't have per strategy!
    """
    try:
        dt = DeltaTable('data/lake/option_snapshots')
        df = pl.from_pandas(dt.to_pandas())

        # Get latest snapshot
        latest = df.sort('timestamp', descending=True).head(1000)

        # Select Greeks columns
        greeks_data = latest.select([
            'symbol',
            'strike',
            'right',
            'expiry',
            'timestamp',
            'delta',
            'gamma',
            'theta',
            'vega',
            'iv',
        ])

        return greeks_data

    except Exception as e:
        st.error(f"❌ Delta Lake Error: {e}")
        return pl.DataFrame()


def get_historical_pnl_from_deltalake():
    """
    Get historical P&L from Delta Lake.

    Shows P&L over time - something IBKR doesn't have!
    """
    try:
        dt = DeltaTable('data/lake/strategy_executions')
        df = pl.from_pandas(dt.to_pandas())

        if len(df) == 0:
            return pl.DataFrame()

        # Parse legs to get entry/exit data
        import json

        pnl_history = []
        for row in df.iter_rows(named=True):
            pnl_history.append({
                'date': row['entry_time'].date(),
                'symbol': row['symbol'],
                'strategy': row['strategy_type'],
                'status': row['status'],
            })

        return pl.DataFrame(pnl_history)

    except Exception as e:
        st.error(f"❌ History Error: {e}")
        return pl.DataFrame()


def merge_ib_with_deltalake(ib_positions, greeks_data):
    """
    Merge IB positions with Delta Lake Greeks.

    This is the MAGIC - combining live IB data with Delta Lake analytics!
    """
    if not ib_positions or len(greeks_data) == 0:
        return []

    # Create lookup for Greeks
    greeks_lookup = {}
    for row in greeks_data.iter_rows(named=True):
        key = f"{row['symbol']}_${row['strike']}_{row['right']}_{row['expiry']}"
        greeks_lookup[key] = {
            'delta': row['delta'],
            'gamma': row['gamma'],
            'theta': row['theta'],
            'vega': row['vega'],
            'iv': row['iv'],
        }

    # Enrich IB positions with Greeks
    enriched = []
    for pos in ib_positions:
        key = f"{pos['symbol']}_${pos['strike']}_{pos['right']}_{pos['expiry']}"

        pos_with_greeks = pos.copy()
        if key in greeks_lookup:
            pos_with_greeks.update(greeks_lookup[key])
            pos_with_greeks['has_greeks'] = True
        else:
            pos_with_greeks['has_greeks'] = False
            pos_with_greeks['delta'] = 0
            pos_with_greeks['gamma'] = 0
            pos_with_greeks['theta'] = 0
            pos_with_greeks['vega'] = 0
            pos_with_greeks['iv'] = 0

        enriched.append(pos_with_greeks)

    return enriched


# ═════════════════════════════════════════════════════════════════════════════
# COLOR & FORMATTING
# ═════════════════════════════════════════════════════════════════════════════


def format_pnl(value):
    """Format P&L with color."""
    if value > 0:
        return f"🟢 +${value:,.2f}"
    elif value < 0:
        return f"🔴 -${abs(value):,.2f}"
    else:
        return f"⚪ $0.00"


def get_greeks_color(greek, value):
    """Get color for Greek values."""
    if greek == 'delta':
        # Delta: Green for positive, red for negative
        return '#00CC00' if value > 0 else '#FF4444' if value < 0 else '#888888'
    elif greek in ['theta', 'gamma']:
        # Theta/Gamma: Usually want negative for short options
        return '#FF4444' if value < 0 else '#00CC00'
    else:
        return '#888888'


# ═════════════════════════════════════════════════════════════════════════════
# DASHBOARD SECTIONS
# ═════════════════════════════════════════════════════════════════════════════


def portfolio_section(ib_positions):
    """PRIORITY 1: Portfolio Overview (IB + Delta Lake combined)"""

    st.markdown("### 💼 Portfolio Overview")

    if not ib_positions:
        st.error("❌ No positions from IB Gateway")
        return

    # Calculate metrics from IB
    total_pnl = sum([p.get('unrealizedPnL', 0) for p in ib_positions])
    total_realized = sum([p.get('realizedPnL', 0) for p in ib_positions])

    symbols = list(set([p['symbol'] for p in ib_positions]))

    # Metrics row
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Positions", len(ib_positions))

    with col2:
        st.metric("Unrealized P&L", f"${total_pnl:,.2f}",
                 delta=f"{total_pnl:,.2f}" if total_pnl != 0 else None,
                 delta_color="normal" if total_pnl >= 0 else "inverse")

    with col3:
        st.metric("Realized P&L", f"${total_realized:,.2f}")

    with col4:
        st.metric("Symbols", len(symbols))

    # Symbol breakdown
    st.markdown("**Active Symbols:**")
    for symbol in sorted(symbols):
        symbol_pnl = sum([p.get('unrealizedPnL', 0) for p in ib_positions if p['symbol'] == symbol])
        st.markdown(f"**{symbol}**: {format_pnl(symbol_pnl)}")


def strategies_section(historical_data):
    """PRIORITY 2: Strategies with Historical View"""

    st.markdown("### 📊 Strategy Performance (Delta Lake History)")

    if len(historical_data) == 0:
        st.info("No historical data in Delta Lake yet")
        return

    # Group by symbol and show history
    for symbol in ['SPY', 'QQQ', 'IWM']:
        symbol_data = historical_data.filter(pl.col('symbol') == symbol)

        if len(symbol_data) > 0:
            st.markdown(f"**{symbol}**: {len(symbol_data)} executions")

            # Show as table
            display = symbol_data.select(['date', 'strategy', 'status']).sort('date', descending=True)
            st.dataframe(display, use_container_width=True, hide_index=True, height=150)


def positions_section(enriched_positions):
    """PRIORITY 3: Open Positions with GREEKS!"""

    st.markdown("### 📈 Open Positions with Greeks (IB + Delta Lake)")

    if not enriched_positions:
        st.error("❌ No positions found")
        return

    st.markdown(f"**Total: {len(enriched_positions)} legs (from IB Gateway)**")
    st.caption("✅ Enriched with Greeks from Delta Lake")

    # Group by symbol
    by_symbol = defaultdict(list)
    for pos in enriched_positions:
        by_symbol[pos['symbol']].append(pos)

    # Display each symbol
    for symbol in sorted(by_symbol.keys()):
        st.markdown(f"#### **{symbol}** ({len(by_symbol[symbol])} legs)")

        # Create table with Greeks
        table_data = []
        for pos in by_symbol[symbol]:
            action = "BUY" if pos['quantity'] > 0 else "SELL"
            pnl = pos.get('unrealizedPnL', 0)

            table_data.append({
                'Action': action,
                'Type': pos['right'],
                'Strike': f"${pos['strike']}",
                'Qty': int(pos['quantity']),
                'Avg Cost': f"${pos['avgCost']:.2f}",
                'Market': f"${pos['marketPrice']:.2f}",
                'P&L': format_pnl(pnl),
                'Δ': f"{pos.get('delta', 0):.3f}",
                'Γ': f"{pos.get('gamma', 0):.4f}",
                'Θ': f"{pos.get('theta', 0):.3f}",
                'IV': f"{pos.get('iv', 0):.1%}",
            })

        df = pl.DataFrame(table_data)
        st.dataframe(df, use_container_width=True, hide_index=True)


def greeks_analysis_section(enriched_positions):
    """BONUS: Greeks Analysis (Delta Lake exclusive!)"""

    st.markdown("### 📐 Greeks Analysis (from Delta Lake)")

    if not enriched_positions:
        return

    # Calculate portfolio Greeks
    portfolio_delta = sum([p.get('delta', 0) * p['quantity'] for p in enriched_positions])
    portfolio_gamma = sum([p.get('gamma', 0) * p['quantity'] for p in enriched_positions])
    portfolio_theta = sum([p.get('theta', 0) * p['quantity'] for p in enriched_positions])
    portfolio_vega = sum([p.get('vega', 0) * p['quantity'] for p in enriched_positions])

    # Display portfolio Greeks
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Portfolio Delta", f"{portfolio_delta:.3f}")

    with col2:
        st.metric("Portfolio Gamma", f"{portfolio_gamma:.4f}")

    with col3:
        st.metric("Portfolio Theta", f"${portfolio_theta:.2f}")

    with col4:
        st.metric("Portfolio Vega", f"${portfolio_vega:.2f}")

    # Greeks by symbol
    st.markdown("**Portfolio Greeks by Symbol:**")

    for symbol in ['SPY', 'QQQ', 'IWM']:
        symbol_positions = [p for p in enriched_positions if p['symbol'] == symbol]
        if symbol_positions:
            delta = sum([p.get('delta', 0) * p['quantity'] for p in symbol_positions])
            gamma = sum([p.get('gamma', 0) * p['quantity'] for p in symbol_positions])
            theta = sum([p.get('theta', 0) * p['quantity'] for p in symbol_positions])

            st.markdown(f"**{symbol}**: Δ={delta:.3f}, Γ={gamma:.4f}, Θ=${theta:.2f}")


def trading_section():
    """PRIORITY 4: Trading"""

    st.markdown("### 📝 Trading")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Quick Actions**")
        if st.button("🔄 Refresh Now", use_container_width=True):
            st.rerun()
        if st.button("📊 Run Strategy", use_container_width=True):
            st.info("Would execute: python scripts/run_strategist.py --live")

        st.caption(f"⏱️ Next auto-refresh in 5 minutes")

    with col2:
        st.markdown("**Data Sources**")

        # Check both sources
        ib_ok = False
        try:
            import socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            ib_ok = sock.connect_ex(("127.0.0.1", 4002)) == 0
            sock.close()
        except:
            pass

        dl_ok = False
        try:
            dt = DeltaTable('data/lake/option_snapshots')
            dl_ok = True
        except:
            pass

        if ib_ok:
            st.success("✅ IB Gateway: Connected")
        else:
            st.error("❌ IB Gateway: Disconnected")

        if dl_ok:
            st.success("✅ Delta Lake: Connected")
        else:
            st.error("❌ Delta Lake: Not connected")


# ═════════════════════════════════════════════════════════════════════════════
# MAIN DASHBOARD
# ═════════════════════════════════════════════════════════════════════════════


def main():
    """Main dashboard - hybrid data from IB + Delta Lake."""

    st.set_page_config(
        page_title="V6 Trading - Greeks & P&L",
        page_icon="📐",
        layout="wide",
        initial_sidebar_state="collapsed"
    )

    # Sidebar
    st.sidebar.title("📐 V6 Greeks & P&L Dashboard")
    st.sidebar.caption("Hybrid: IB Gateway + Delta Lake")

    auto_refresh = st.sidebar.checkbox("Auto-Refresh (5 min)", value=True)
    if auto_refresh:
        time.sleep(300)  # 5 minutes
        st.rerun()

    # Title
    st.title("📐 V6 Trading Dashboard")
    st.markdown("**Greeks, P&L & Historical Analysis**")
    st.caption("Live positions from IB Gateway • Greeks & history from Delta Lake")

    # Load data from BOTH sources
    with st.spinner("Loading from IB Gateway and Delta Lake..."):
        ib_positions = get_ib_positions_with_pnl()
        greeks_data = get_greeks_from_deltalake()
        historical_data = get_historical_pnl_from_deltalake()

    # Enrich IB positions with Delta Lake Greeks
    enriched_positions = merge_ib_with_deltalake(ib_positions, greeks_data)

    # Data sources banner
    ib_count = len(ib_positions) if ib_positions else 0
    dl_count = len(greeks_data) if greeks_data is not None else 0

    st.markdown(
        f"""
        <div style='background: linear-gradient(90deg, #0066CC 0%, #9900CC 100%); color: white; padding: 15px; border-radius: 10px; margin-bottom: 20px;'>
            <strong>📊 HYBRID DATA MODE</strong> |
            IB Gateway: {ib_count} positions •
            Delta Lake: {dl_count:,} Greeks records •
            Refresh: {datetime.now().strftime('%H:%M:%S')}
        </div>
        """,
        unsafe_allow_html=True
    )

    # Display sections
    portfolio_section(ib_positions)
    st.markdown("---")

    strategies_section(historical_data)
    st.markdown("---")

    positions_section(enriched_positions)
    st.markdown("---")

    greeks_analysis_section(enriched_positions)
    st.markdown("---")

    trading_section()


if __name__ == "__main__":
    main()
