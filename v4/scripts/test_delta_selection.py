#!/usr/bin/env python3
"""
Test Delta-Based Strike Selection

This script verifies that delta-based strike selection is working correctly
for all strategies (Iron Condor, Call Spread, Put Spread).

Usage:
    # Test Iron Condor
    python v4/scripts/test_delta_selection.py --strategy iron_condor --symbol IWM

    # Test all strategies
    python v4/scripts/test_delta_selection.py --all --symbol SPY

    # Verbose output (show all Greeks)
    python v4/scripts/test_delta_selection.py --all --symbol QQQ --verbose

Requirements:
    - IB Gateway must be running on port 4002
    - Paper trading account connected
"""

import asyncio
import sys
import argparse
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from v4.strategies.strategy_builder import StrategyBuilder
from v4.config import Config
from v4.execution.ib_connection import IBConnection


def print_header(title: str):
    """Print formatted header."""
    print("\n" + "="*70)
    print(f"  {title}")
    print("="*70)


def print_subheader(title: str):
    """Print formatted subheader."""
    print(f"\n{'─'*70}")
    print(f"  {title}")
    print(f"{'─'*70}")


def verify_delta_range(delta: float, expected_min: float, expected_max: float, strike: float, right: str) -> bool:
    """
    Verify delta is within expected range.

    Args:
        delta: Actual delta value
        expected_min: Minimum expected delta (absolute value)
        expected_max: Maximum expected delta (absolute value)
        strike: Strike price
        right: PUT or CALL

    Returns:
        True if delta in range, False otherwise
    """
    delta_abs = abs(delta) * 100  # Convert to percentage

    if expected_min <= delta_abs <= expected_max:
        return True
    else:
        print(f"  ✗ {right} ${strike}: delta={delta_abs:.1f}% (expected {expected_min}-{expected_max}%)")
        return False


async def test_iron_condor(symbol: str, builder, ib_conn, verbose: bool = False):
    """Test Iron Condor delta-based strike selection."""
    print_header(f"TESTING IRON CONDOR: {symbol}")

    try:
        legs = await builder.build_iron_condor(symbol, ib_conn)

        print(f"\n✓ Iron Condor built successfully")
        print_subheader("Legs Details")

        all_passed = True

        for leg in legs:
            action = leg['action']
            right = leg['right']
            strike = leg['strike']
            delta = leg.get('delta')
            premium = leg.get('premium')

            if delta is not None:
                delta_abs = abs(delta) * 100

                # Verify delta range for short legs
                if action == 'SELL':
                    if not verify_delta_range(delta, 15, 20, strike, right):
                        all_passed = False

                status = "✓" if all_passed else "✗"
                print(f"  {status} {action:4} {right:4} ${strike:7.1f} | "
                      f"Δ={delta_abs:5.1f}% | Premium=${premium:5.2f}")

                if verbose:
                    print(f"      Gamma: {leg.get('gamma', 0):.4f} | "
                          f"Theta: {leg.get('theta', 0):.4f} | "
                          f"Vega: {leg.get('vega', 0):.4f}")
            else:
                print(f"  ⚠ {action:4} {right:4} ${strike:7.1f} | No delta data")
                all_passed = False

        # Calculate total premium
        total_premium = sum(leg.get('premium', 0) for leg in legs)
        print(f"\n  Net Credit: ${total_premium:.2f}")

        if all_passed:
            print(f"\n✓ PASS: All short strikes within 15-20 delta range")
        else:
            print(f"\n✗ FAIL: Some strikes outside expected delta range")

        return all_passed

    except Exception as e:
        print(f"\n✗ FAIL: {e}")
        return False


async def test_call_spread(symbol: str, builder, ib_conn, verbose: bool = False):
    """Test Call Spread delta-based strike selection."""
    print_header(f"TESTING CALL SPREAD: {symbol}")

    try:
        legs = await builder.build_call_spread(symbol, ib_conn)

        print(f"\n✓ Call Spread built successfully")
        print_subheader("Legs Details")

        all_passed = True

        for leg in legs:
            action = leg['action']
            right = leg['right']
            strike = leg['strike']
            delta = leg.get('delta')
            premium = leg.get('premium')

            if delta is not None:
                delta_abs = abs(delta) * 100

                # Verify delta range for short call
                if action == 'SELL':
                    if not verify_delta_range(delta, 20, 25, strike, right):
                        all_passed = False

                status = "✓" if all_passed else "✗"
                print(f"  {status} {action:4} {right:4} ${strike:7.1f} | "
                      f"Δ={delta_abs:5.1f}% | Premium=${premium:5.2f}")

                if verbose:
                    print(f"      Gamma: {leg.get('gamma', 0):.4f} | "
                          f"Theta: {leg.get('theta', 0):.4f} | "
                          f"Vega: {leg.get('vega', 0):.4f}")
            else:
                print(f"  ⚠ {action:4} {right:4} ${strike:7.1f} | No delta data")
                all_passed = False

        # Calculate net credit
        short_premium = legs[0].get('premium', 0)
        long_premium = legs[1].get('premium', 0)
        net_credit = short_premium - long_premium
        print(f"\n  Net Credit: ${net_credit:.2f}")

        if all_passed:
            print(f"\n✓ PASS: Short call within 20-25 delta range")
        else:
            print(f"\n✗ FAIL: Strike outside expected delta range")

        return all_passed

    except Exception as e:
        print(f"\n✗ FAIL: {e}")
        return False


async def test_put_spread(symbol: str, builder, ib_conn, verbose: bool = False):
    """Test Put Spread delta-based strike selection."""
    print_header(f"TESTING PUT SPREAD: {symbol}")

    try:
        legs = await builder.build_put_spread(symbol, ib_conn)

        print(f"\n✓ Put Spread built successfully")
        print_subheader("Legs Details")

        all_passed = True

        for leg in legs:
            action = leg['action']
            right = leg['right']
            strike = leg['strike']
            delta = leg.get('delta')
            premium = leg.get('premium')

            if delta is not None:
                delta_abs = abs(delta) * 100

                # Verify delta range for short put
                if action == 'SELL':
                    if not verify_delta_range(delta, 20, 25, strike, right):
                        all_passed = False

                status = "✓" if all_passed else "✗"
                print(f"  {status} {action:4} {right:4} ${strike:7.1f} | "
                      f"Δ={delta_abs:5.1f}% | Premium=${premium:5.2f}")

                if verbose:
                    print(f"      Gamma: {leg.get('gamma', 0):.4f} | "
                          f"Theta: {leg.get('theta', 0):.4f} | "
                          f"Vega: {leg.get('vega', 0):.4f}")
            else:
                print(f"  ⚠ {action:4} {right:4} ${strike:7.1f} | No delta data")
                all_passed = False

        # Calculate net credit
        short_premium = legs[0].get('premium', 0)
        long_premium = legs[1].get('premium', 0)
        net_credit = short_premium - long_premium
        print(f"\n  Net Credit: ${net_credit:.2f}")

        if all_passed:
            print(f"\n✓ PASS: Short put within 20-25 delta range")
        else:
            print(f"\n✗ FAIL: Strike outside expected delta range")

        return all_passed

    except Exception as e:
        print(f"\n✗ FAIL: {e}")
        return False


async def main():
    """Main test execution."""
    parser = argparse.ArgumentParser(
        description='Test delta-based strike selection'
    )

    parser.add_argument(
        '--symbol',
        type=str,
        default='IWM',
        help='Symbol to test (default: IWM)'
    )

    parser.add_argument(
        '--strategy',
        type=str,
        choices=['iron_condor', 'call_spread', 'put_spread'],
        help='Strategy to test'
    )

    parser.add_argument(
        '--all',
        action='store_true',
        help='Test all strategies'
    )

    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Show all Greeks (gamma, theta, vega)'
    )

    args = parser.parse_args()

    print("="*70)
    print("  DELTA-BASED STRIKE SELECTION TEST")
    print("="*70)
    print(f"Symbol: {args.symbol}")
    print(f"IB Gateway: port 4002")

    # Initialize
    config = Config()
    builder = StrategyBuilder(config)

    async with IBConnection(config) as ib:
        print("\nConnecting to IB Gateway...")
        await ib.connect()
        print("✓ Connected")

        results = {}

        # Test strategies
        if args.all or args.strategy == 'iron_condor':
            results['iron_condor'] = await test_iron_condor(
                args.symbol, builder, ib, args.verbose
            )

        if args.all or args.strategy == 'call_spread':
            results['call_spread'] = await test_call_spread(
                args.symbol, builder, ib, args.verbose
            )

        if args.all or args.strategy == 'put_spread':
            results['put_spread'] = await test_put_spread(
                args.symbol, builder, ib, args.verbose
            )

        # Summary
        print_header("SUMMARY")

        for strategy, passed in results.items():
            status = "✓ PASS" if passed else "✗ FAIL"
            print(f"  {strategy:15} {status}")

        all_passed = all(results.values())

        print("\n" + "="*70)
        if all_passed:
            print("  ✓ ALL TESTS PASSED")
        else:
            print("  ✗ SOME TESTS FAILED")
        print("="*70)

        sys.exit(0 if all_passed else 1)


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
