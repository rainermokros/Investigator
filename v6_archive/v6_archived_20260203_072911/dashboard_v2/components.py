import streamlit as st
from utils import format_currency, format_greek
from datetime import date

def portfolio_banner(metrics: dict, greeks: dict):
    """Display a high-impact portfolio summary banner."""
    st.markdown(f"""
        <div class="portfolio-banner">
            <h1 style='margin:0; font-size: 2.5rem; color: #ffffff;'>Portfolio Performance</h1>
            <p style='margin:0; opacity: 0.8;'>Unified view of Greeks and Unrealized P&L</p>
        </div>
    """, unsafe_allow_html=True)
    
    col1, col2, col3, col4, col5 = st.columns(5)
    
    with col1:
        st.metric("Total UPNL", format_currency(metrics.get('unrealized_pnl', 0.0)))
    with col2:
        st.metric("Portfolio Delta", f"{greeks.get('delta', 0.0):.2f}")
    with col3:
        st.metric("Portfolio Gamma", f"{greeks.get('gamma', 0.0):.4f}")
    with col4:
        st.metric("Portfolio Theta", format_currency(greeks.get('theta', 0.0)))
    with col5:
        st.metric("Portfolio Vega", format_currency(greeks.get('vega', 0.0)))

def strategy_card(strategy: dict):
    """Display a redesigned strategy card with Greeks and Metrics."""
    symbol = strategy.get('symbol', 'N/A')
    strategy_type = strategy.get('strategy_type', 'N/A').upper()
    dte = strategy.get('dte', 0)
    upnl = strategy.get('upnl', 0.0)
    
    # Header with Symbol, Type, and DTE
    st.markdown(f"""
        <div class="strategy-item">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                <div>
                    <span style="font-size: 1.2rem; font-weight: bold; color: #3b82f6;">{symbol}</span>
                    <span style="margin-left: 10px; opacity: 0.6; font-size: 0.9rem;">{strategy_type}</span>
                </div>
                <div>
                    <span class="badge {'badge-positive' if dte > 10 else 'badge-negative'}">{dte} DTE</span>
                    <span class="badge {'badge-positive' if upnl >= 0 else 'badge-negative'}" style="margin-left:8px;">{format_currency(upnl)} UPNL</span>
                </div>
            </div>
    """, unsafe_allow_html=True)
    
    # Greeks Grid
    g_col1, g_col2, g_col3, g_col4 = st.columns(4)
    with g_col1:
        st.markdown(f"<small>Delta</small><br>{format_greek(strategy.get('delta', 0.0))}", unsafe_allow_html=True)
    with g_col2:
        st.markdown(f"<small>Gamma</small><br>{format_greek(strategy.get('gamma', 0.0), 4)}", unsafe_allow_html=True)
    with g_col3:
        st.markdown(f"<small>Theta</small><br>{format_greek(strategy.get('theta', 0.0))}", unsafe_allow_html=True)
    with g_col4:
        st.markdown(f"<small>Vega</small><br>{format_greek(strategy.get('vega', 0.0))}", unsafe_allow_html=True)
    
    # Expiration and Strikes
    st.markdown("<hr style='border: 0; border-top: 1px solid rgba(255,255,255,0.05); margin: 12px 0;'>", unsafe_allow_html=True)
    
    m_col1, m_col2 = st.columns(2)
    with m_col1:
        st.markdown(f"<small style='opacity:0.6;'>Expiration</small><br><b>{strategy.get('expiration', 'N/A')}</b>", unsafe_allow_html=True)
    with m_col2:
        st.markdown(f"<small style='opacity:0.6;'>Strikes</small><br><b>{strategy.get('strikes', 'N/A')}</b>", unsafe_allow_html=True)
    
    # Expandable Legs (Only for information)
    with st.expander("View Legs Details"):
        legs = strategy.get('legs', [])
        if not legs:
            st.caption("No legs details available")
        else:
            st.markdown("""
                <table class="table-premium">
                    <thead>
                        <tr>
                            <th>Action</th>
                            <th>Right</th>
                            <th>Quantity</th>
                            <th>Strike</th>
                            <th>Price</th>
                        </tr>
                    </thead>
                    <tbody>
            """, unsafe_allow_html=True)
            for leg in legs:
                st.markdown(f"""
                    <tr>
                        <td>{leg.get('action', 'N/A')}</td>
                        <td>{leg.get('right', 'N/A')}</td>
                        <td>{leg.get('quantity', 0)}</td>
                        <td>${leg.get('strike', 0.0):.2f}</td>
                        <td>${leg.get('fill_price', 0.0):.2f}</td>
                    </tr>
                """, unsafe_allow_html=True)
            st.markdown("</tbody></table>", unsafe_allow_html=True)
            
    st.markdown("</div>", unsafe_allow_html=True)
