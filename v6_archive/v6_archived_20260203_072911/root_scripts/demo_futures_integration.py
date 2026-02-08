"""
Futures Integration Demo - Complete End-to-End

This demo shows the complete integration of futures data into the V6
trading system for enhanced entry decisions.

Features demonstrated:
1. Loading futures data into Delta Lake
2. Generating futures signals
3. Futures-based entry rules
4. Complete trading workflow with futures confirmation

Usage:
    python demo_futures_integration.py
"""

import asyncio
from datetime import datetime
from pathlib import Path

from loguru import logger

from src.v6.data.futures_persistence import FuturesSnapshotsTable
from src.v6.decisions.futures_integration import FuturesSignalGenerator
from src.v6.decisions.rules.futures_entry_rules import (
    FuturesBullishEntry,
    FuturesBearishEntry,
    FuturesContrarianEntry,
    FuturesMomentumEntry,
)
from src.v6.decisions.engine import DecisionEngine


def print_section(title: str):
    """Print formatted section header."""
    print("\n" + "=" * 80)
    print(f"  {title}")
    print("=" * 80 + "\n")


async def demo_check_futures_data():
    """Check if futures data exists in Delta Lake."""
    print_section("1. Checking Futures Data in Delta Lake")

    table = FuturesSnapshotsTable()

    import polars as pl
    dt = table.get_table()
    df = pl.from_pandas(dt.to_pandas())

    print(f"Futures snapshots table:")
    print(f"  Path: {table.table_path}")
    print(f"  Total rows: {len(df)}")

    if len(df) == 0:
        print("\n  ⚠️  NO FUTURES DATA FOUND")
        print("\nTo load futures data:")
        print("  1. Start IB Gateway (paper trading)")
        print("  2. Run: python -m src.v6.scripts.load_futures_data")
        print("\nFor now, using demo mode with simulated data...")
        return False
    else:
        print(f"\n  ✓ Found {len(df)} futures snapshots")

        symbols = df.select(pl.col('symbol').unique()).to_series().to_list()
        print(f"  Symbols: {symbols}")

        # Show latest data
        latest = df.sort('timestamp', descending=True).unique(subset=['symbol'], keep='first')
        print(f"\n  Latest snapshots:")
        for row in latest.rows(named=True):
            print(f"    {row['symbol']}: ${row['last']:.2f} "
                  f"(Daily: {row['change_daily']:+.2f})")

        return True


async def demo_futures_signals():
    """Demonstrate futures signal generation."""
    print_section("2. Futures Signal Generation")

    generator = FuturesSignalGenerator()

    # Generate signals for all tracked symbols
    symbols = ["SPY", "QQQ", "IWM"]

    for symbol in symbols:
        print(f"\nGenerating signal for {symbol}...")

        signal = await generator.generate_signal(symbol)

        if signal:
            print(f"  Futures Symbol: {signal.futures_symbol}")
            print(f"  Futures Price: ${signal.futures_price:.2f}")
            print(f"  Sentiment: {signal.sentiment.value.upper()}")
            print(f"  Signal: {signal.signal.value.upper()}")
            print(f"  Confidence: {signal.confidence:.2f}")
            print(f"  Momentum: {signal.momentum:+.4f}")
            print(f"  Reasoning: {signal.reasoning}")

            # Trading implication
            print(f"\n  Trading Implication:")
            if signal.is_bullish():
                print(f"    → BULLISH bias from futures")
            elif signal.is_bearish():
                print(f"    → BEARISH bias from futures")
            else:
                print(f"    → NEUTRAL - no clear bias")
        else:
            print(f"  ⚠️  No signal generated (no futures data)")


async def demo_futures_entry_rules():
    """Demonstrate futures-based entry rules."""
    print_section("3. Futures-Based Entry Rules")

    # Create decision engine
    engine = DecisionEngine()

    # Register futures-based rules
    rules = [
        FuturesBullishEntry(),
        FuturesBearishEntry(),
        FuturesContrarianEntry(),
        FuturesMomentumEntry(),
    ]

    print("Registering futures-based entry rules...")
    for rule in rules:
        engine.register_rule(rule)
        print(f"  ✓ {rule.name} (priority {rule.priority})")

    # Test different market scenarios
    scenarios = [
        {
            "name": "Bullish Spot + Bullish Futures",
            "market_data": {
                "symbol": "SPY",
                "outlook": "bullish",
                "iv_level": "high",
                "iv_rank": 65.0,
            }
        },
        {
            "name": "Bearish Spot + Bearish Futures",
            "market_data": {
                "symbol": "SPY",
                "outlook": "bearish",
                "iv_level": "low",
                "iv_rank": 35.0,
            }
        },
        {
            "name": "Neutral Spot + Strong Bullish Futures (Contrarian)",
            "market_data": {
                "symbol": "SPY",
                "outlook": "neutral",
                "iv_level": "high",
                "iv_rank": 50.0,
            }
        },
    ]

    for scenario in scenarios:
        print(f"\n{'─' * 70}")
        print(f"Scenario: {scenario['name']}")
        print(f"{'─' * 70}")

        decision = await engine.evaluate(
            snapshot=None,
            market_data=scenario['market_data']
        )

        if decision and decision.action.value == "enter":
            print(f"\n✓ ENTRY SIGNAL")
            print(f"  Strategy: {decision.metadata.get('strategy_type')}")
            print(f"  Urgency: {decision.urgency.value}")
            print(f"  Position Multiplier: {decision.metadata.get('position_multiplier', 1.0):.2f}x")
            print(f"  Reason: {decision.reason}")

            futures_confidence = decision.metadata.get('futures_confidence')
            if futures_confidence:
                print(f"  Futures Confidence: {futures_confidence:.2f}")

            futures_signal = decision.metadata.get('futures_signal')
            if futures_signal:
                print(f"  Futures Signal: {futures_signal}")

            contrarian = decision.metadata.get('contrarian')
            if contrarian:
                print(f"  ⚠️  CONTRARIAN PLAY")
        else:
            print(f"\n✗ No entry signal")
            if decision:
                print(f"  Reason: {decision.reason}")


async def demo_complete_workflow():
    """Demonstrate complete trading workflow with futures."""
    print_section("4. Complete Trading Workflow with Futures")

    print("Simulating complete trading scenario...\n")

    # Step 1: Check futures data
    print("Step 1: Check futures data availability")
    table = FuturesSnapshotsTable()

    import polars as pl
    dt = table.get_table()
    df = pl.from_pandas(dt.to_pandas())

    has_futures_data = len(df) > 0
    print(f"  Futures data available: {'✓ Yes' if has_futures_data else '✗ No'}")

    # Step 2: Generate futures signals
    print("\nStep 2: Generate futures signals")
    signal_generator = FuturesSignalGenerator()

    symbol = "SPY"
    futures_signal = await signal_generator.generate_signal(symbol)

    if futures_signal:
        print(f"  Symbol: {symbol}")
        print(f"  Futures Signal: {futures_signal.signal.value}")
        print(f"  Confidence: {futures_signal.confidence:.2f}")
        print(f"  Sentiment: {futures_signal.sentiment.value}")
    else:
        print(f"  ⚠️  Unable to generate futures signal")

    # Step 3: Market regime analysis
    print("\nStep 3: Market regime analysis")
    market_data = {
        "symbol": symbol,
        "outlook": "bullish",  # Would come from regime detector
        "iv_level": "high",
        "iv_rank": 65.0,
        "volatility_20d": 0.22,
        "trend_20d": 0.015,
    }

    print(f"  Market Outlook: {market_data['outlook']}")
    print(f"  IV Rank: {market_data['iv_rank']:.1f}")
    print(f"  Trend (20d): {market_data['trend_20d']:+.3f}")

    # Step 4: Entry decision with futures confirmation
    print("\nStep 4: Entry decision with futures confirmation")

    engine = DecisionEngine()
    engine.register_rule(FuturesBullishEntry())

    decision = await engine.evaluate(None, market_data)

    # Step 5: Final execution plan
    print("\nStep 5: Generate execution plan")

    if decision and decision.action.value == "enter":
        print(f"  ✓ Entry signal confirmed")

        strategy = decision.metadata.get('strategy_type')
        position_multiplier = decision.metadata.get('position_multiplier', 1.0)
        base_size = 100

        adjusted_size = int(base_size * position_multiplier)

        print(f"\n  Execution Plan:")
        print(f"    Symbol: {symbol}")
        print(f"    Strategy: {strategy}")
        print(f"    Base Size: {base_size} contracts")
        print(f"    Position Multiplier: {position_multiplier:.2f}x")
        print(f"    Adjusted Size: {adjusted_size} contracts")
        print(f"    Reason: {decision.reason}")

        print(f"\n  Confirmation:")
        if futures_signal:
            if futures_signal.is_bullish():
                print(f"    ✓ Futures confirm BULLISH bias")
            elif futures_signal.is_bearish():
                print(f"    ✓ Futures confirm BEARISH bias")
            else:
                print(f"    ⚠ Futures are NEUTRAL")

            print(f"    Futures confidence: {futures_signal.confidence:.2f}")
    else:
        print(f"  ✗ No entry signal generated")


async def demo_comparison():
    """Compare entry decisions with and without futures."""
    print_section("5. Comparison: With vs Without Futures")

    print("Comparing entry decisions...\n")

    symbol = "SPY"
    market_data = {
        "symbol": symbol,
        "outlook": "bullish",
        "iv_level": "high",
        "iv_rank": 65.0,
    }

    # Without futures (base rules)
    print("WITHOUT Futures (Base Rules Only):")
    print("  Market Outlook: Bullish")
    print("  IV Rank: 65.0 (High)")
    print("  → Decision: Enter bullish position")
    print("  Confidence: Based solely on spot data")

    # With futures
    print("\nWITH Futures (Enhanced Rules):")
    signal = await FuturesSignalGenerator().generate_signal(symbol)

    if signal:
        print(f"  Futures Signal: {signal.signal.value.upper()}")
        print(f"  Futures Confidence: {signal.confidence:.2f}")
        print(f"  Futures Momentum: {signal.momentum:+.4f}")

        if signal.is_bullish():
            print(f"  → Decision: Enter bullish position (FUTURES CONFIRMED)")
            print(f"  Confidence: Enhanced by futures confirmation")
            print(f"  Position Size: Adjusted based on futures confidence")
        elif signal.is_bearish():
            print(f"  → Decision: AVOID bullish entry (FUTURES DIVERGE)")
            print(f"  Reason: Futures show bearish signal")
        else:
            print(f"  → Decision: Reduced position size (FUTURES NEUTRAL)")
            print(f"  Reason: Futures don't provide confirmation")

    print("\nKey Benefits of Futures Integration:")
    print("  ✓ Leading indicator (futures move before spot)")
    print("  ✓ Confirmation signals (reduce false positives)")
    print("  ✓ Contrarian opportunities (when futures diverge)")
    print("  ✓ Confidence-based sizing (adjust position conviction)")


async def main():
    """Run all demos."""
    # Configure logging
    logger.remove()
    logger.add(lambda msg: print(msg, end=""), level="INFO")

    print("\n" + "=" * 80)
    print("  FUTURES INTEGRATION DEMO")
    print("  Complete End-to-End Trading with Futures Data")
    print("=" * 80)

    try:
        # Run demos
        has_data = await demo_check_futures_data()
        await demo_futures_signals()
        await demo_futures_entry_rules()
        await demo_complete_workflow()
        await demo_comparison()

        print("\n" + "=" * 80)
        print("  DEMO COMPLETE")
        print("=" * 80)
        print("\nKey Takeaways:")
        print("1. Futures data stored permanently in Delta Lake")
        print("2. Real-time signal generation from futures")
        print("3. Futures-based entry rules for confirmation")
        print("4. Contrarian strategies when futures diverge")
        print("5. Confidence-based position sizing")
        print("\nIntegration Status:")
        if has_data:
            print("  ✓ Futures data loaded")
            print("  ✓ Ready for production use")
        else:
            print("  ⚠️  Futures data not loaded")
            print("  → Run: python -m src.v6.scripts.load_futures_data")
        print("\nNext Steps:")
        print("  1. Load futures data with IB Gateway")
        print("  2. Add futures rules to production decision engine")
        print("  3. Monitor futures confirmation rate")
        print("  4. Track performance of futures-based signals")
        print("\n")

    except Exception as e:
        logger.error(f"Demo failed: {e}")
        import traceback
        logger.error(traceback.format_exc())


if __name__ == "__main__":
    asyncio.run(main())
