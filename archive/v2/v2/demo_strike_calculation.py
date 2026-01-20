#!/usr/bin/env python3
"""
V2 Strike Calculation Demonstration

This script demonstrates the complete probability-based strike price calculation
system for different trading scenarios.
"""

import sys
import os

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

from strike_selector import generate_strike_recommendation
from price_fetcher import get_current_qqq_price


def demo_scenario(current_price, prob_up, zone, action):
    """Demonstrate a single trading scenario."""
    print(f"\n{'='*70}")
    print(f"SCENARIO: {action}")
    print(f"{'='*70}")
    print(f"Current QQQ Price: ${current_price:.2f}")
    print(f"Probability UP:    {prob_up*100:.1f}%")
    print(f"Zone:              {zone}")
    print(f"Action:            {action}")

    strikes = generate_strike_recommendation(current_price, prob_up, zone, action)

    if strikes.get('strategy') == 'SELL_PUT':
        print(f"\n📉 SELL PUT STRATEGY")
        print(f"   Strike Price: ${strikes['strike_price']:.2f}")
        print(f"   OTM: {strikes['otm_percentage']*100:.1f}%")
        print(f"   Distance: ${strikes['distance_from_price']:.2f} below current")
        print(f"   Expected Delta: {strikes['expected_delta']:.2f}")

    elif strikes.get('strategy') == 'SELL_CALL':
        print(f"\n📈 SELL CALL STRATEGY")
        print(f"   Strike Price: ${strikes['strike_price']:.2f}")
        print(f"   OTM: {strikes['otm_percentage']*100:.1f}%")
        print(f"   Distance: ${strikes['distance_from_price']:.2f} above current")
        print(f"   Expected Delta: {strikes['expected_delta']:.2f}")

    elif strikes.get('strategy') == 'IRON_CONDOR':
        print(f"\n🎯 IRON CONDOR STRATEGY")
        print(f"   Short Call: ${strikes['short_call']:.2f}")
        print(f"   Short Put:  ${strikes['short_put']:.2f}")
        print(f"   Long Call Wing: ${strikes['long_call_wing']:.2f}")
        print(f"   Long Put Wing:  ${strikes['long_put_wing']:.2f}")
        print(f"   Expected Range: ${strikes['expected_range'][0]:.2f} - ${strikes['expected_range'][1]:.2f}")
        print(f"   Range Width: {strikes['total_width_pct']*100:.1f}%")


def main():
    """Run demonstration of all trading scenarios."""
    print("="*70)
    print("V2 PROBABILITY-BASED STRIKE PRICE CALCULATION - DEMONSTRATION")
    print("="*70)

    # Get current QQQ price
    print("\nFetching current QQQ price...")
    current_price = get_current_qqq_price()

    if current_price is None:
        print("Using fallback price: $500.00")
        current_price = 500.00
    else:
        print(f"Current QQQ Price: ${current_price:.2f}")

    # Demo scenarios
    scenarios = [
        # Very bullish - tight OTM
        (current_price, 0.92, 'STRONG_UP', 'SELL_PUT'),

        # Moderate bullish - wider OTM
        (current_price, 0.75, 'STRONG_UP', 'SELL_PUT'),

        # Sideways - iron condor
        (current_price, 0.50, 'SIDEWAYS', 'IRON_CONDOR'),

        # Moderate bearish - wider OTM
        (current_price, 0.25, 'STRONG_DOWN', 'SELL_CALL'),

        # Very bearish - tight OTM
        (current_price, 0.08, 'STRONG_DOWN', 'SELL_CALL'),
    ]

    for price, prob, zone, action in scenarios:
        demo_scenario(price, prob, zone, action)

    print(f"\n{'='*70}")
    print("KEY INSIGHTS")
    print("="*70)
    print("\n1. Higher Probability = Closer to ATM")
    print("   - 92% bullish → 1.8% OTM (more premium, more risk)")
    print("   - 75% bullish → 4.0% OTM (less premium, safer)")

    print("\n2. Sideways Market = Iron Condor")
    print("   - Balanced strikes around current price")
    print("   - 72% historical accuracy in this zone")

    print("\n3. Lower Probability = Closer to ATM")
    print("   - 8% bearish → 1.8% OTM (very confident bear)")
    print("   - 25% bearish → 4.0% OTM (moderate bear)")

    print("\n4. Probability Drives Everything")
    print("   - Zone detection: Based on probability ranges")
    print("   - Strike selection: Based on probability confidence")
    print("   - cohesive system from prediction to execution")

    print(f"\n{'='*70}")
    print("DEMONSTRATION COMPLETE")
    print("="*70)
    print()


if __name__ == '__main__':
    main()
