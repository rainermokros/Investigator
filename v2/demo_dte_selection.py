#!/usr/bin/env python3
"""
V2 DTE Selection Demo

Shows how to select and use different DTE values for your trading strategy.
Demonstrates the impact of DTE on strike prices and delta.
"""

import sys
import os

# Add v2 directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

from strike_selector import generate_strike_recommendation
from price_fetcher import get_current_qqq_price


def demo_dte_comparison():
    """Compare different DTE values for the same scenario."""
    print("="*70)
    print("V2 DTE SELECTION DEMONSTRATION")
    print("="*70)

    # Get current QQQ price
    current_price = get_current_qqq_price()
    if current_price is None:
        current_price = 500.00

    print(f"\nCurrent QQQ Price: ${current_price:.2f}")
    print("\n" + "="*70)

    # Test scenario: Very bullish (92% probability UP)
    prob_up = 0.92
    zone = 'STRONG_UP'
    action = 'SELL_PUT'

    print(f"\n📊 SCENARIO: Very Bullish")
    print(f"   Probability UP: {prob_up*100:.0f}%")
    print(f"   Zone: {zone}")
    print(f"   Action: {action}")

    dte_options = [5, 10, 21, 30, 45, 60]

    print(f"\n{'─'*70}")
    print("COMPARING DIFFERENT DTE VALUES")
    print(f"{'─'*70}")

    results = []

    for dte in dte_options:
        strikes = generate_strike_recommendation(
            current_price=current_price,
            prob_up=prob_up,
            zone=zone,
            action=action,
            days_to_expiration=dte
        )

        results.append({
            'dte': dte,
            'strike': strikes['strike_price'],
            'otm_pct': strikes['otm_percentage'] * 100,
            'delta': strikes['expected_delta'],
            'distance': strikes['distance_from_price']
        })

    # Display comparison table
    print(f"\n{'DTE':<6} {'Strike':<10} {'OTM %':<8} {'Delta':<8} {'Distance':<12}")
    print("────── ────────── ──────── ──────── ────────────")

    for r in results:
        print(f"{r['dte']:<6} ${r['strike']:<9.2f} {r['otm_pct']:>6.1f}%   {r['delta']:>6.2f}   ${r['distance']:>9.2f}")

    print(f"\n{'='*70}")
    print("KEY OBSERVATIONS")
    print(f"{'='*70}")

    print("\n1. Strike Price:")
    print("   → Same across all DTE values")
    print("   → Based on probability, not expiration")

    print("\n2. Delta (Expected):")
    min_delta = min(r['delta'] for r in results)
    max_delta = max(r['delta'] for r in results)
    print(f"   → Ranges from {min_delta:.2f} to {max_delta:.2f}")
    print("   → Longer DTE = Higher delta (more time to move ITM)")

    print("\n3. Trade-offs:")
    print("   • Short DTE (5-10 days):")
    print("     - Faster theta decay (good)")
    print("     - Higher gamma risk (bad)")
    print("     - Lower delta (safer)")

    print("\n   • Medium DTE (21-30 days):")
    print("     - Balanced theta/gamma")
    print("     - Moderate delta")
    print("     - **RECOMMENDED**")

    print("\n   • Long DTE (45-60 days):")
    print("     - Slower theta decay (bad)")
    print("     - Lower gamma risk (good)")
    print("     - Higher delta (more risk)")

    # Recommendation based on zone
    print(f"\n{'='*70}")
    print("RECOMMENDATIONS BY ZONE")
    print(f"{'='*70}")

    print("\n📈 STRONG_UP / STRONG_DOWN (Directional):")
    print("   → Use 21-30 day DTE")
    print("   → Balanced theta decay with manageable gamma risk")

    print("\n🎯 SIDEWAYS (Iron Condor):")
    print("   → Use 30-45 day DTE")
    print("   → More time for theta to work")
    print("   → Lower gamma risk for range-bound strategy")

    print("\n" + "="*70)
    print("IMPLEMENTATION IN YOUR STRATEGY")
    print("="*70)

    print("\nTo use different DTE values:")
    print("""
# In your trading script, specify DTE when generating strikes:

from v2.strike_selector import generate_strike_recommendation

# Example: Use 21-day options
strikes = generate_strike_recommendation(
    current_price=620.47,
    prob_up=0.92,
    zone='STRONG_UP',
    action='SELL_PUT',
    days_to_expiration=21  # ← Specify DTE here
)

print(f"Strike: ${strikes['strike_price']}")
print(f"Delta: {strikes['expected_delta']}")
print(f"DTE: {strikes['dte']}")
    """)

    print("\n" + "="*70 + "\n")


if __name__ == '__main__':
    demo_dte_comparison()
