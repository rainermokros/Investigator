#!/usr/bin/env python3
"""
Test script to verify expiration date and premium fixes.

This script verifies:
1. Real IB expiration is being used (not calculated)
2. Option chain has real data
3. Premiums are from IB data (not fallback values)

Usage:
    python v4/scripts/test_expiration_fix.py --symbol IWM
"""

import argparse
import asyncio
import sys
from datetime import datetime, timedelta

sys.path.insert(0, '.')


async def test_expiration_fix(symbol: str):
    """Test that real IB expiration is being used."""
    from v4.config import Config
    from v4.execution.ib_connection import IBConnection
    from v4.dashboard.pages.planned_orders import load_market_data
    from v4.strategies.iron_condor_strategy import IronCondorStrategy

    print(f"\n{'='*80}")
    print(f"EXPIRATION FIX TEST - {symbol}")
    print(f"{'='*80}\n")

    # Initialize
    config = Config()
    ib_conn = IBConnection(config)

    print("1. Connecting to IB...")
    connected = await ib_conn.connect()

    if not connected:
        print("   ❌ Failed to connect to IB")
        print("   Please ensure TWS Gateway is running")
        return

    print("   ✓ Connected to IB\n")

    # Load market data
    print(f"2. Loading market data for {symbol}...")
    market_data = await load_market_data(symbol, ib_conn)

    print(f"   ✓ Current price: ${market_data['price']:.2f}")

    # Check option chain
    option_chain = market_data.get('option_chain', {})
    print(f"   ✓ CALL strikes: {len(option_chain.get('CALL', {}))}")
    print(f"   ✓ PUT strikes: {len(option_chain.get('PUT', {}))}")

    # Check expiration
    if 'expiration_yyyymmdd' in option_chain:
        real_exp = option_chain['expiration_yyyymmdd']
        print(f"   ✓ Real IB expiration: {real_exp}")
    else:
        print(f"   ❌ No expiration in option_chain!")
        return

    print()

    # Build strategy
    print(f"3. Building Iron Condor strategy...")
    strategy = IronCondorStrategy(config, target_dte=45)  # 45 DTE - lucky number
    market_data['ml_probability'] = 0.55  # Neutral zone

    signals = strategy.analyze(market_data)

    if not signals:
        print("   ❌ No signal generated")
        return

    signal = signals[0]

    if not signal.trade_signal:
        print("   ❌ No trade signal")
        return

    legs = signal.trade_signal.metadata.get('legs', [])

    print(f"   ✓ Signal generated\n")

    # Display legs with expiration
    print(f"4. Verifying expiration in legs...")
    print(f"   {'='*60}\n")

    for i, leg in enumerate(legs, 1):
        action = leg['action']
        right = leg['right']
        strike = leg['strike']
        premium = leg.get('premium', 0.0)
        expiration = leg.get('expiration', 'N/A')

        # Check if expiration matches real IB expiration
        exp_match = "✓" if expiration == real_exp else "❌"

        print(f"   Leg {i}: {action:4} {right} ${strike:7.2f}")
        print(f"      Premium: ${premium:6.2f}")
        print(f"      Expiration: {expiration} {exp_match}")
        print()

    # Check if using fallback values
    print(f"5. Checking for fallback values...")
    print(f"   {'='*60}\n")

    min_premium = 0.50
    has_fallback = False

    for i, leg in enumerate(legs, 1):
        premium = leg.get('premium', 0.0)
        if abs(premium - min_premium) < 0.01:  # Almost exactly min_premium
            print(f"   ⚠️  Leg {i} has premium=${premium:.2f} (matches min_premium)")
            print(f"      This might be a fallback value!")
            has_fallback = True

    if not has_fallback:
        print(f"   ✓ No legs using fallback min_premium (${min_premium:.2f})")

    print()

    # Summary
    print(f"{'='*80}")
    print(f"SUMMARY")
    print(f"{'='*80}\n")

    total_premium = sum(leg.get('premium', 0) for leg in legs)
    print(f"Symbol:              {symbol}")
    print(f"Real IB expiration:  {real_exp}")
    print(f"Total premium:       ${total_premium:.2f}")
    print()

    if has_fallback:
        print("⚠️  WARNING: Some legs may be using fallback values")
        print("   This could mean:")
        print("   - Option chain is incomplete")
        print("   - Strikes don't match option chain")
        print("   - IB connection issues")
    else:
        print("✓ All legs appear to use real IB data")

    print()

    # Disconnect
    await ib_conn.disconnect()
    print("✓ Disconnected from IB")


def main():
    parser = argparse.ArgumentParser(
        description='Test expiration and premium fixes'
    )
    parser.add_argument(
        '--symbol',
        type=str,
        default='IWM',
        choices=['SPY', 'QQQ', 'IWM'],
        help='Symbol to test (default: IWM)'
    )

    args = parser.parse_args()

    asyncio.run(test_expiration_fix(args.symbol))


if __name__ == '__main__':
    main()
