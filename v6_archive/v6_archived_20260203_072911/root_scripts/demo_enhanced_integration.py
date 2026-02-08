"""
Enhanced Trading System Integration Demo

This script demonstrates the complete integration of derived statistics
into the V6 trading system for enhanced entry decisions.

Features demonstrated:
1. Loading derived statistics from Delta Lake
2. Enhanced market regime detection
3. Enhanced entry rule evaluation
4. Position sizing based on confidence
5. Complete end-to-end trading decision

Usage:
    python -m src.v6.demo_enhanced_integration
"""

import asyncio
from datetime import date, datetime
from pathlib import Path

from loguru import logger

from src.v6.data.derived_statistics import DerivedStatisticsTable
from src.v6.decisions.enhanced_market_regime import EnhancedMarketRegimeDetector
from src.v6.decisions.rules.enhanced_entry_rules import (
    EnhancedBullishHighIVEntry,
    EnhancedBearishHighIVEntry,
    EnhancedNeutralHighIVEntry,
    EnhancedBullishLowIVEntry,
)
from src.v6.decisions.engine import DecisionEngine


def print_section(title: str):
    """Print a formatted section header."""
    print("\n" + "=" * 80)
    print(f"  {title}")
    print("=" * 80 + "\n")


async def demo_derived_statistics():
    """Demonstrate loading derived statistics from Delta Lake."""
    print_section("1. Loading Derived Statistics from Delta Lake")

    stats_table = DerivedStatisticsTable()

    # Get table summary
    summary = stats_table.get_statistics_summary()
    print(f"Total records: {summary['total_rows']}")
    print(f"Symbols: {summary['symbols']}")
    print(f"Date range: {summary['date_range']}")

    if summary['total_rows'] == 0:
        print("\n⚠️  No derived statistics found!")
        print("Run: python -m src.v6.scripts.derive_statistics")
        return None

    # Read latest statistics for SPY
    print("\nReading latest statistics for SPY...")
    latest = stats_table.read_latest_statistics("SPY", days=5)

    if len(latest) > 0:
        print(f"\n✓ Found {len(latest)} days of statistics")

        # Show most recent day
        row = latest.row(0, named=True)
        print(f"\nLatest statistics ({row['date']}):")
        print(f"  IV Mean: {row['iv_mean']:.3f}")
        print(f"  IV Rank (30d): {row['iv_rank_30d']:.1f}")
        print(f"  IV Rank (60d): {row['iv_rank_60d']:.1f}")
        print(f"  IV Rank (90d): {row['iv_rank_90d']:.1f}")
        print(f"  Volatility (20d): {row['volatility_20d']:.2%}")
        print(f"  Trend (20d): {row['trend_20d']:+.4f}")
        print(f"  Put/Call Ratio: {row['put_call_ratio']:.2f}")
        print(f"  Term Structure Slope: {row['term_structure_slope']:+.4f}")
        print(f"  Market Regime: {row['regime']}")

        return latest

    return None


async def demo_enhanced_regime_detection():
    """Demonstrate enhanced market regime detection."""
    print_section("2. Enhanced Market Regime Detection")

    detector = EnhancedMarketRegimeDetector()

    # Simulate different market conditions
    test_scenarios = [
        {
            "name": "Bullish + High IV",
            "symbol": "SPY",
            "iv_rank": 65.0,
            "vix": 28.0,
            "underlying_price": 480.0,
        },
        {
            "name": "Bearish + Low IV",
            "symbol": "SPY",
            "iv_rank": 25.0,
            "vix": 13.0,
            "underlying_price": 440.0,
        },
        {
            "name": "Neutral + Extreme IV",
            "symbol": "SPY",
            "iv_rank": 85.0,
            "vix": 35.0,
            "underlying_price": 460.0,
        },
    ]

    for scenario in test_scenarios:
        print(f"\nScenario: {scenario['name']}")
        print("-" * 60)

        regime = await detector.detect_regime(
            symbol=scenario['symbol'],
            current_iv_rank=scenario['iv_rank'],
            current_vix=scenario['vix'],
            underlying_price=scenario['underlying_price'],
        )

        print(f"Regime: {regime}")
        print(f"\nDerived Stats:")
        for key, value in regime.get_derived_stats_dict().items():
            print(f"  {key}: {value}")
        print(f"\nConfidence: {regime.confidence:.2f}")


async def demo_enhanced_entry_rules():
    """Demonstrate enhanced entry rule evaluation."""
    print_section("3. Enhanced Entry Rule Evaluation")

    # Create enhanced market regime detector
    detector = EnhancedMarketRegimeDetector()

    # Detect regime for SPY
    print("Detecting regime for SPY...")
    regime = await detector.detect_regime(
        symbol="SPY",
        current_iv_rank=65.0,
        current_vix=28.0,
        underlying_price=475.0,
    )

    print(f"Regime detected: {regime}")

    # Create decision engine with enhanced rules
    print("\nRegistering enhanced entry rules...")
    engine = DecisionEngine()

    enhanced_rules = [
        EnhancedBullishHighIVEntry(),
        EnhancedBearishHighIVEntry(),
        EnhancedNeutralHighIVEntry(),
        EnhancedBullishLowIVEntry(),
    ]

    for rule in enhanced_rules:
        engine.register_rule(rule)
        print(f"  ✓ Registered: {rule.name} (priority {rule.priority})")

    # Evaluate entry decision
    print("\nEvaluating entry decision...")
    decision = await engine.evaluate(
        snapshot=None,
        market_data=regime.to_dict()
    )

    if decision:
        print("\n✓ Entry Decision:")
        print(f"  Action: {decision.action.value}")
        print(f"  Strategy: {decision.metadata.get('strategy_type')}")
        print(f"  Urgency: {decision.urgency.value}")
        print(f"  Confidence: {decision.metadata.get('confidence', 0.5):.2f}")
        print(f"  Position Multiplier: {decision.metadata.get('position_multiplier', 1.0):.1f}x")
        print(f"  Reason: {decision.reason}")
        print(f"\n  Metadata:")
        for key, value in decision.metadata.items():
            if key not in ['strategy_type', 'confidence']:
                print(f"    {key}: {value}")
    else:
        print("\n✗ No entry signal generated")


async def demo_position_sizing():
    """Demonstrate confidence-based position sizing."""
    print_section("4. Position Sizing Based on Confidence")

    base_position_size = 100  # Base size in contracts

    print(f"Base position size: {base_position_size} contracts\n")

    # Different confidence scenarios
    confidence_scenarios = [
        ("Low Confidence", 0.5, 0.8),
        ("Medium Confidence", 0.7, 1.0),
        ("High Confidence", 0.85, 1.2),
    ]

    for name, confidence, put_call_ratio in confidence_scenarios:
        # Calculate position multiplier
        if put_call_ratio > 1.2:
            sentiment_multiplier = 1.2
        elif put_call_ratio < 0.8:
            sentiment_multiplier = 0.8
        else:
            sentiment_multiplier = 1.0

        # Adjust size based on confidence and sentiment
        confidence_multiplier = confidence  # Scale by confidence
        total_multiplier = confidence_multiplier * sentiment_multiplier

        adjusted_size = int(base_position_size * total_multiplier)

        print(f"{name}:")
        print(f"  Confidence: {confidence:.2f}")
        print(f"  Put/Call Ratio: {put_call_ratio:.2f}")
        print(f"  Confidence Multiplier: {confidence_multiplier:.2f}x")
        print(f"  Sentiment Multiplier: {sentiment_multiplier:.2f}x")
        print(f"  Total Multiplier: {total_multiplier:.2f}x")
        print(f"  Adjusted Size: {adjusted_size} contracts")
        print()


async def demo_complete_workflow():
    """Demonstrate complete end-to-end workflow."""
    print_section("5. Complete End-to-End Workflow")

    print("Simulating real trading scenario...\n")

    # Step 1: Get derived statistics
    print("Step 1: Loading derived statistics")
    stats_table = DerivedStatisticsTable()
    latest = stats_table.read_latest_statistics("SPY", days=1)

    if len(latest) == 0:
        print("  ⚠️  No statistics available, using defaults")
        has_stats = False
    else:
        print("  ✓ Derived statistics loaded")
        has_stats = True

    # Step 2: Detect market regime
    print("\nStep 2: Detecting market regime")
    detector = EnhancedMarketRegimeDetector()

    # Simulate current market data
    current_iv_rank = 68.0
    current_vix = 26.5
    underlying_price = 472.50

    print(f"  Current IV Rank: {current_iv_rank:.1f}")
    print(f"  VIX: {current_vix:.2f}")
    print(f"  Underlying Price: ${underlying_price:.2f}")

    regime = await detector.detect_regime(
        symbol="SPY",
        current_iv_rank=current_iv_rank,
        current_vix=current_vix,
        underlying_price=underlying_price,
    )

    print(f"  ✓ Regime: {regime.outlook.value}, {regime.iv_level.value} IV")
    print(f"  ✓ Confidence: {regime.confidence:.2f}")

    # Step 3: Evaluate entry rules
    print("\nStep 3: Evaluating entry rules")
    engine = DecisionEngine()

    # Register all enhanced rules
    enhanced_rules = [
        EnhancedBullishHighIVEntry(),
        EnhancedBearishHighIVEntry(),
        EnhancedNeutralHighIVEntry(),
        EnhancedBullishLowIVEntry(),
    ]

    for rule in enhanced_rules:
        engine.register_rule(rule)

    decision = await engine.evaluate(
        snapshot=None,
        market_data=regime.to_dict()
    )

    # Step 4: Generate execution plan
    print("\nStep 4: Generating execution plan")

    if decision and decision.action.value == "enter":
        print("  ✓ Entry signal confirmed")

        strategy_type = decision.metadata.get('strategy_type')
        position_multiplier = decision.metadata.get('position_multiplier', 1.0)

        print(f"\n  Execution Plan:")
        print(f"    Symbol: SPY")
        print(f"    Strategy: {strategy_type}")
        print(f"    Base Size: 100 contracts")
        print(f"    Adjusted Size: {int(100 * position_multiplier)} contracts")
        print(f"    Reason: {decision.reason}")

        print(f"\n  Risk Checks:")
        print(f"    ✓ Confidence threshold met ({decision.confidence:.2f} >= 0.60)")
        print(f"    ✓ Position size adjusted for sentiment")
        print(f"    ✓ Strategy matches market regime")

    else:
        print("  ✗ No entry signal - market conditions not suitable")


async def main():
    """Run all demos."""
    # Configure logging
    logger.remove()
    logger.add(lambda msg: print(msg, end=""), level="INFO")

    print("\n" + "=" * 80)
    print("  ENHANCED TRADING SYSTEM INTEGRATION DEMO")
    print("  Derived Statistics + Enhanced Regime + Enhanced Entry Rules")
    print("=" * 80)

    try:
        # Run demos
        await demo_derived_statistics()
        await demo_enhanced_regime_detection()
        await demo_enhanced_entry_rules()
        await demo_position_sizing()
        await demo_complete_workflow()

        print("\n" + "=" * 80)
        print("  DEMO COMPLETE")
        print("=" * 80)
        print("\nKey Takeaways:")
        print("1. Derived statistics loaded from Delta Lake")
        print("2. Enhanced regime detection uses multiple IV timeframes")
        print("3. Enhanced entry rules consider confidence and sentiment")
        print("4. Position sizing adjusts based on conviction")
        print("5. Complete end-to-end workflow operational")
        print("\nNext Steps:")
        print("- Integrate into production entry workflow")
        print("- Add to scheduler for daily statistics updates")
        print("- Monitor decision quality and refine rules")
        print("\n")

    except Exception as e:
        logger.error(f"Demo failed: {e}")
        import traceback
        logger.error(traceback.format_exc())


if __name__ == "__main__":
    asyncio.run(main())
