"""Market Stress monitoring page.

Displays current market stress levels, VIX data, term structure,
Put/Call ratio, and strategy availability based on stress mode.
"""

import asyncio
from datetime import datetime

import streamlit as st

from v6.strategy_builder.decision_engine.market_stress_gatekeeper import (
    MarketStressGatekeeper,
    StressLevel,
    MarketMode,
)
from v6.strategy_builder.models import StrategyType

# Page config
st.set_page_config(page_title="Market Stress", page_icon="📉", layout="wide")

st.title("📉 Market Stress Monitor")

# Auto-refresh toggle
auto_refresh = st.toggle("Auto-refresh (30s)", value=True, key="stress_auto_refresh")

st.caption(
    "The Market Stress Gatekeeper monitors market conditions and "
    "automatically disables risky strategies during stress periods."
)

st.markdown("---")

# Create gatekeeper instance
@st.cache_resource
def get_gatekeeper():
    """Create cached gatekeeper instance."""
    return MarketStressGatekeeper(delta_lake_path="data/lake")

gatekeeper = get_gatekeeper()

# Calculate stress state
async def get_stress_state():
    """Get current market stress state."""
    try:
        return await gatekeeper.calculate_stress("SPY")
    except Exception as e:
        st.error(f"Failed to calculate stress: {e}")
        return None

# Run async function
stress_state = asyncio.run(get_stress_state())

if stress_state:
    # Stress Score Display
    st.markdown("### Stress Score")

    # Determine color based on stress level
    stress_color = {
        StressLevel.NORMAL: "🟢",
        StressLevel.ELEVATED: "🟡",
        StressLevel.HIGH: "🟠",
        StressLevel.SEVERE: "🔴",
    }.get(stress_state.stress_level, "⚪")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        # Highlight the stress score
        st.metric(
            label=f"Stress Score {stress_color}",
            value=f"{stress_state.stress_score:.1f}",
            delta=stress_state.stress_level.value.upper(),
            delta_color="inverse" if stress_state.stress_score > 50 else "normal",
            help="Stress score 0-100 based on VIX, term structure, and P/C ratio"
        )

    with col2:
        st.metric(
            label="VIX",
            value=f"{stress_state.vix:.1f}",
            delta=f"{stress_state.vix_percentile:.0f}th %ile",
            help="CBOE Volatility Index with 60-day percentile"
        )

    with col3:
        term_label = "Contango" if stress_state.term_structure_slope > 0 else "Backwardation"
        st.metric(
            label=f"Term Structure ({term_label})",
            value=f"{stress_state.term_structure_slope:+.2f}",
            help="VIX3M - VIX (positive = contango, negative = backwardation)"
        )

    with col4:
        st.metric(
            label="Put/Call Ratio",
            value=f"{stress_state.put_call_ratio:.2f}",
            delta=f"{stress_state.put_call_percentile:.0f}th %ile",
            help="30-day put volume / call volume ratio percentile"
        )

    st.markdown("---")

    # Market Mode Display
    st.markdown("### Market Mode")

    mode_descriptions = {
        MarketMode.CAPITAL_PRESERVATION: (
            "**CAPITAL PRESERVATION** - Severe stress detected. "
            "Only long volatility and debit spreads allowed. "
            "All short volatility strategies blocked."
        ),
        MarketMode.DEFENSIVE: (
            "**DEFENSIVE** - High stress detected. "
            "Only defined-risk strategies allowed. "
            "Naked short strategies blocked."
        ),
        MarketMode.CAUTIOUS: (
            "**CAUTIOUS** - Elevated stress detected. "
            "Naked strategies blocked. "
            "Reduce position sizes for all strategies."
        ),
        MarketMode.NORMAL: (
            "**NORMAL** - Market conditions normal. "
            "All strategies enabled."
        ),
    }

    mode_color = {
        MarketMode.CAPITAL_PRESERVATION: "error",
        MarketMode.DEFENSIVE: "warning",
        MarketMode.CAUTIOUS: "info",
        MarketMode.NORMAL: "success",
    }.get(stress_state.market_mode, "normal")

    st.status(
        label=mode_descriptions.get(stress_state.market_mode, ""),
        state=mode_color,
        expanded=False,
    )

    st.caption(f"Last calculated: {stress_state.calculated_at.strftime('%Y-%m-%d %H:%M:%S')}")

    st.markdown("---")

    # Strategy Availability Table
    st.markdown("### Strategy Availability")

    st.caption(
        "Strategies are automatically enabled/disabled based on market stress level. "
        "The gatekeeper acts as a hard block before entry execution."
    )

    # Check each strategy type
    strategies = [
        StrategyType.IRON_CONDOR,
        StrategyType.VERTICAL_SPREAD,
        StrategyType.LONG_CALL,
        StrategyType.LONG_PUT,
        StrategyType.SHORT_CALL,
        StrategyType.SHORT_PUT,
    ]

    strategy_data = []
    for strategy in strategies:
        allowed, reason = stress_state.is_strategy_allowed(strategy)
        strategy_data.append({
            "Strategy": strategy.value.replace("_", " ").title(),
            "Status": "✅ Allowed" if allowed else "🚫 Blocked",
            "Reason": reason,
        })

    # Display as dataframe
    st.dataframe(
        strategy_data,
        column_config={
            "Strategy": st.column_config.TextColumn("Strategy", width="medium"),
            "Status": st.column_config.TextColumn("Status", width="medium"),
            "Reason": st.column_config.TextColumn("Reason", width="large"),
        },
        hide_index=True,
        use_container_width=True,
    )

    st.markdown("---")

    # Stress Level Thresholds
    with st.expander("View Stress Thresholds"):
        st.markdown("""
        ### Stress Level Thresholds

        | Level | Score Range | Mode |
        |-------|-------------|------|
        | Normal | 0 - 30 | Normal - All strategies enabled |
        | Elevated | 30 - 60 | Cautious - Naked blocked, reduce size |
        | High | 60 - 80 | Defensive - Defined risk only |
        | Severe | 80 - 100 | Capital Preservation - Long vol only |

        ### Stress Score Components

        The stress score (0-100) is calculated from three weighted components:

        1. **VIX Percentile (40%)** - 60-day historical percentile of VIX
        2. **Term Structure (30%)** - VIX3M - VIX slope
           - Positive (contango): 0-30 stress
           - Zero (flat): 40-50 stress
           - Negative (backwardation): 60-100 stress
        3. **Put/Call Ratio (30%)** - 30-day historical percentile

        ### Strategy Rules by Mode

        **Capital Preservation (Severe):**
        - ✅ Long Call, Long Put
        - ✅ Iron Condor, Vertical Spread (defined risk)
        - ❌ Short Call, Short Put (unlimited risk)

        **Defensive (High):**
        - ✅ Iron Condor, Vertical Spread
        - ✅ Long Call, Long Put
        - ❌ Short Call, Short Put

        **Cautious (Elevated):**
        - ✅ Iron Condor, Vertical Spread
        - ✅ Long Call, Long Put
        - ❌ Short Call, Short Put

        **Normal:**
        - ✅ All strategies
        """)

else:
    st.warning("⚠️ Unable to fetch market stress data. Check data connections.")

st.markdown("---")

# Refresh button
col1, col2, col3 = st.columns(3)
with col2:
    if st.button("Refresh", key="refresh_stress"):
        st.cache_data.clear()
        st.rerun()

# Auto-refresh
if auto_refresh:
    import time
    time.sleep(30)
    st.rerun()
