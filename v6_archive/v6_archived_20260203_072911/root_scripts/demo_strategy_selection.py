"""
Demonstration: Strategy Selection for SPY, QQQ, IWM

Shows how the new strategy selection matrix analyzes each asset
and selects appropriate strategies based on market regime.

Run: python demo_strategy_selection.py
"""

import asyncio
from datetime import datetime

from src.v6.decisions.market_regime import (
    IVLevel,
    MarketOutlook,
    MarketRegimeDetector,
    VolTrend,
)
from src.v6.decisions.rules.entry_rules import (
    BearishHighIVEntry,
    BearishLowIVEntry,
    BullishHighIVEntry,
    BullishLowIVEntry,
    NeutralHighIVEntry,
    NeutralLowIVEntry,
)
from src.v6.strategies.models import StrategyType


async def analyze_asset(
    symbol: str,
    iv_rank: float,
    vix: float,
    underlying_price: float,
    outlook: MarketOutlook,
    vol_trend: VolTrend,
):
    """Analyze single asset and select strategy."""
    print(f"\n{'=' * 70}")
    print(f"ANALYZING: {symbol}")
    print(f"{'=' * 70}")
    print(f"Market Data:")
    print(f"  - Underlying Price: ${underlying_price:.2f}")
    print(f"  - IV Rank: {iv_rank:.1f}")
    print(f"  - VIX: {vix:.2f}")
    print(f"  - Market Outlook: {outlook.value}")
    print(f"  - Volatility Trend: {vol_trend.value}")

    # Classify IV level
    if iv_rank >= 50:
        iv_level = IVLevel.HIGH
    elif iv_rank >= 75:
        iv_level = IVLevel.EXTREME
    else:
        iv_level = IVLevel.LOW

    print(f"  - IV Level: {iv_level.value}")

    # Test each entry rule
    rules = [
        ("BullishHighIV", BullishHighIVEntry()),
        ("BullishLowIV", BullishLowIVEntry()),
        ("BearishHighIV", BearishHighIVEntry()),
        ("BearishLowIV", BearishLowIVEntry()),
        ("NeutralHighIV", NeutralHighIVEntry()),
        ("NeutralLowIV", NeutralLowIVEntry()),
    ]

    market_data = {
        "symbol": symbol,
        "outlook": outlook.value,
        "iv_level": iv_level.value,
        "vol_trend": vol_trend.value,
        "iv_rank": iv_rank,
        "vix": vix,
        "underlying_price": underlying_price,
        "timestamp": datetime.now().isoformat(),
    }

    print(f"\nEntry Rule Evaluation:")
    print(f"{'Rule Name':<20} {'Triggered':<10} {'Strategy':<30}")
    print(f"{'-' * 70}")

    triggered_rule = None
    for rule_name, rule in rules:
        decision = await rule.evaluate(None, market_data)
        triggered = "✓ YES" if decision else "✗ NO"
        strategy = decision.metadata.get("strategy_type", "N/A") if decision else "-"
        print(f"{rule_name:<20} {triggered:<10} {strategy:<30}")

        if decision and triggered_rule is None:
            triggered_rule = (rule_name, decision)

    print(f"\n{'-' * 70}")

    if triggered_rule:
        rule_name, decision = triggered_rule
        print(f"\n✓ SELECTED STRATEGY: {rule_name}")
        print(f"  Reason: {decision.reason}")
        print(f"  Urgency: {decision.urgency.value}")
        print(f"  Strategy Type: {decision.metadata.get('strategy_type', 'N/A')}")
        print(f"  Action: {decision.action.value}")
    else:
        print(f"\n✗ NO STRATEGY SELECTED")
        print(f"  Current market conditions don't match any entry rules")

    return triggered_rule


async def main():
    """Demonstrate strategy selection for all 3 assets."""

    print("\n" + "=" * 70)
    print("V6 TRADING BOT - STRATEGY SELECTION DEMONSTRATION")
    print("Testing SPY, QQQ, IWM under various market conditions")
    print("=" * 70)

    # Scenario 1: Neutral market with low IV (Iron Condor conditions)
    print("\n\n" + "🔷 SCENARIO 1: NEUTRAL MARKET + LOW IV 🔷")
    print("Ideal for: Iron Condor, Long Butterfly")

    await analyze_asset(
        symbol="SPY",
        iv_rank=35.0,  # Low IV
        vix=15.0,
        underlying_price=455.0,
        outlook=MarketOutlook.NEUTRAL,
        vol_trend=VolTrend.STABLE,
    )

    await analyze_asset(
        symbol="QQQ",
        iv_rank=32.0,  # Low IV
        vix=14.5,
        underlying_price=480.0,
        outlook=MarketOutlook.NEUTRAL,
        vol_trend=VolTrend.STABLE,
    )

    await analyze_asset(
        symbol="IWM",
        iv_rank=38.0,  # Low IV
        vix=16.0,
        underlying_price=195.0,
        outlook=MarketOutlook.NEUTRAL,
        vol_trend=VolTrend.STABLE,
    )

    # Scenario 2: Bullish market with high IV (Long call conditions)
    print("\n\n" + "🔷 SCENARIO 2: BULLISH MARKET + HIGH IV 🔷")
    print("Ideal for: Long Call, Bull Call Spread")

    await analyze_asset(
        symbol="SPY",
        iv_rank=65.0,  # High IV
        vix=28.0,
        underlying_price=455.0,
        outlook=MarketOutlook.BULLISH,
        vol_trend=VolTrend.RISING,
    )

    # Scenario 3: Bearish market with high IV (Long put conditions)
    print("\n\n" + "🔷 SCENARIO 3: BEARISH MARKET + HIGH IV 🔷")
    print("Ideal for: Long Put, Bear Put Spread")

    await analyze_asset(
        symbol="QQQ",
        iv_rank=68.0,  # High IV
        vix=30.0,
        underlying_price=480.0,
        outlook=MarketOutlook.BEARISH,
        vol_trend=VolTrend.RISING,
    )

    # Scenario 4: Neutral market with high IV (Short straddle conditions)
    print("\n\n" + "🔷 SCENARIO 4: NEUTRAL MARKET + HIGH IV 🔷")
    print("Ideal for: Short Straddle, Short Strangle")

    await analyze_asset(
        symbol="IWM",
        iv_rank=72.0,  # High IV
        vix=32.0,
        underlying_price=195.0,
        outlook=MarketOutlook.NEUTRAL,
        vol_trend=VolTrend.FALLING,  # Vol declining - good for credit strategies
    )

    print("\n\n" + "=" * 70)
    print("DEMONSTRATION COMPLETE")
    print("=" * 70)
    print("\nKEY TAKEAWAYS:")
    print("1. Each asset analyzed independently based on its market regime")
    print("2. Strategy selection matches market outlook + IV level")
    print("3. Priority system ensures only one strategy selected per asset")
    print("4. No strategies trigger when conditions don't match entry rules")
    print("5. This fixes the 'no positions' problem by actively generating entry signals")
    print("\n")


if __name__ == "__main__":
    asyncio.run(main())
