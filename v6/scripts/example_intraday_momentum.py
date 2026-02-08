#!/usr/bin/env python3
"""
Example: Intraday Momentum Detection with 15-Minute Candles

This script demonstrates how to use the IntradayMomentumDetector to
detect short-term momentum using z-score analysis over 3-5 candles.

**Z-Score Method:**
1. Fetch last 5 x 15-min candles (75 minutes of data)
2. Calculate returns: (close - prev_close) / prev_close
3. Compute z-score: (current_return - mean) / std
4. Classify momentum signal

**Integration with Trading:**
- Skip entries during extreme momentum (Z > ±2)
- Confirm regime direction with momentum alignment
- Detect regime shifts earlier than daily data

Usage:
    python scripts/example_intraday_momentum.py
"""

import asyncio
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

# Add parent directory to path for imports
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from v6.strategy_builder.decision_engine.intraday_momentum import (
    IntradayMomentumDetector,
    integrate_momentum_with_regime,
    MomentumSignal,
)


def create_sample_candles() -> pl.DataFrame:
    """
    Create sample 15-minute candles for demonstration.

    In production, this would come from:
    - IB API historical bars
    - Delta Lake intraday data
    - Real-time bar subscription
    """
    import numpy as np

    # Generate 10 candles (2.5 hours) with some trend and noise
    np.random.seed(42)

    base_price = 500.0
    timestamps = [datetime.now() - timedelta(minutes=15*i) for i in range(10, 0, -1)]
    closes = []

    for i, ts in enumerate(timestamps):
        # Add slight uptrend with noise
        trend = i * 0.5  # $0.50 up per candle
        noise = np.random.normal(0, 0.3)  # Random noise
        price = base_price + trend + noise
        closes.append(price)

    return pl.DataFrame({
        "timestamp": timestamps,
        "open": [c - 0.2 for c in closes],
        "high": [c + 0.3 for c in closes],
        "low": [c - 0.3 for c in closes],
        "close": closes,
        "volume": [100000] * len(closes),
    })


async def example_basic_momentum_detection():
    """Example 1: Basic momentum detection."""
    print("\n" + "="*60)
    print("Example 1: Basic Intraday Momentum Detection")
    print("="*60)

    # Create sample candles
    candles = create_sample_candles()
    print(f"\nSample candles (last 5):")
    print(candles.tail(5).select(["timestamp", "close"]))

    # Detect momentum
    detector = IntradayMomentumDetector(num_candles=5)
    momentum = await detector.detect_momentum(
        symbol="SPY",
        current_price=500.0,
        historical_candles=candles,
    )

    print(f"\n--- Momentum Results ---")
    print(f"Symbol: {momentum.symbol}")
    print(f"Current Price: ${momentum.current_price:.2f}")
    print(f"Z-Score: {momentum.z_score:.2f}")
    print(f"Signal: {momentum.momentum_signal.value.upper()}")
    print(f"Trend: {momentum.trend}")
    print(f"Returns: {[f'{r*100:.2f}%' for r in momentum.returns]}")
    print(f"Mean Return: {momentum.mean_return*100:.2f}%")
    print(f"Std Return: {momentum.std_return*100:.2f}%")

    # Interpret results
    print(f"\n--- Interpretation ---")
    if abs(momentum.z_score) > 2:
        print("⚠️  EXTREME MOMENTUM - Consider skipping entries")
    elif abs(momentum.z_score) > 1:
        print("ℹ️  Moderate momentum - Monitor closely")
    else:
        print("✅ Normal momentum - OK to trade")


async def example_regime_integration():
    """Example 2: Combine daily regime with intraday momentum."""
    print("\n" + "="*60)
    print("Example 2: Regime + Momentum Integration")
    print("="*60)

    # Create sample data
    candles_15min = create_sample_candles()
    daily_data = pl.DataFrame({
        "timestamp": [datetime.now() - timedelta(days=i) for i in range(20, 0, -1)],
        "close": [495 + i*0.3 for i in range(20)],
        "iv_rank": [45] * 20,
        "vix": [18.5] * 20,
        "iv": [0.15] * 20,
    })

    # Integrate regime with momentum
    result = await integrate_momentum_with_regime(
        symbol="SPY",
        current_iv_rank=45.0,
        current_vix=18.5,
        underlying_price=500.0,
        historical_candles=candles_15min,
        historical_daily=daily_data,
    )

    print(f"\n--- Daily Regime ---")
    regime = result["regime"]
    print(f"Outlook: {regime['outlook'].upper()}")
    print(f"IV Level: {regime['iv_level'].upper()}")
    print(f"Vol Trend: {regime['vol_trend'].upper()}")
    print(f"IV Rank: {regime['iv_rank']:.1f}")

    print(f"\n--- Intraday Momentum ---")
    momentum = result["momentum"]
    print(f"Signal: {momentum['momentum_signal'].upper()}")
    print(f"Z-Score: {momentum['z_score']:.2f}")
    print(f"Trend: {momentum['trend']}")

    print(f"\n--- Combined Recommendation ---")
    rec = result["recommendation"]
    print(f"Action: {rec['action']}")
    print(f"Reason: {rec['reason']}")
    print(f"Confidence: {rec['confidence']*100:.0f}%")


async def example_different_z_thresholds():
    """Example 3: Compare different z-score thresholds."""
    print("\n" + "="*60)
    print("Example 3: Z-Score Threshold Comparison")
    print("="*60)

    candles = create_sample_candles()

    # Test different thresholds
    thresholds = [1.5, 2.0, 2.5]

    for threshold in thresholds:
        detector = IntradayMomentumDetector(
            num_candles=5,
            z_threshold=threshold,
        )
        momentum = await detector.detect_momentum(
            symbol="SPY",
            current_price=500.0,
            historical_candles=candles,
        )

        strong_signals = ["strong_bullish", "strong_bearish"]
        is_extreme = momentum.momentum_signal.value in strong_signals

        print(f"\nThreshold: ±{threshold}")
        print(f"  Signal: {momentum.momentum_signal.value.upper()}")
        print(f"  Extreme: {'Yes ⚠️' if is_extreme else 'No ✅'}")


async def example_num_candles_comparison():
    """Example 4: Compare different number of candles."""
    print("\n" + "="*60)
    print("Example 4: Number of Candles Comparison")
    print("="*60)

    candles = create_sample_candles()

    # Test different candle counts
    candle_counts = [3, 5, 10]

    for num in candle_counts:
        if len(candles) >= num:
            detector = IntradayMomentumDetector(num_candles=num)
            momentum = await detector.detect_momentum(
                symbol="SPY",
                current_price=500.0,
                historical_candles=candles,
            )

            minutes = num * 15
            print(f"\n{num} candles ({minutes} minutes):")
            print(f"  Z-Score: {momentum.z_score:.2f}")
            print(f"  Signal: {momentum.momentum_signal.value.upper()}")
            print(f"  Trend: {momentum.trend}")


async def main():
    """Run all examples."""
    print("\n" + "="*60)
    print("Intraday Momentum Detection Examples")
    print("="*60)

    await example_basic_momentum_detection()
    await example_regime_integration()
    await example_different_z_thresholds()
    await example_num_candles_comparison()

    print("\n" + "="*60)
    print("Examples Complete")
    print("="*60)
    print("\nKey Takeaways:")
    print("1. Z-score > ±2 indicates extreme momentum - skip entries")
    print("2. Use 5 candles (75 min) for stable signals")
    print("3. Combine with daily regime for confirmation")
    print("4. Detect regime shifts earlier than daily data")
    print()


if __name__ == "__main__":
    asyncio.run(main())
