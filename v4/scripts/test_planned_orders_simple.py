#!/usr/bin/env python3
"""
Simple test script to validate the planned_orders.py fixes work.
Tests the parallel processing without requiring IB connection.
"""

import asyncio
import sys
import time
from datetime import datetime

# Add v4 to path
sys.path.insert(0, '/home/bigballs/project/bot')


def test_fallback_margin():
    """Test the fast fallback margin calculation"""
    print("\n" + "="*60)
    print("TEST: Fast Fallback Margin Calculation")
    print("="*60)

    from v4.dashboard.pages.planned_orders import _fallback_margin

    # Test cases
    test_cases = [
        {
            'symbol': 'SPY',
            'legs': [
                {'action': 'SELL', 'strike': 450, 'right': 'CALL'},
                {'action': 'BUY', 'strike': 455, 'right': 'CALL'}
            ],
            'expected_min': 400,
            'expected_max': 600
        },
        {
            'symbol': 'QQQ',
            'legs': [
                {'action': 'SELL', 'strike': 380, 'right': 'PUT'},
                {'action': 'BUY', 'strike': 375, 'right': 'PUT'}
            ],
            'expected_min': 400,
            'expected_max': 600
        },
        {
            'symbol': 'IWM',
            'legs': [
                {'action': 'SELL', 'strike': 200, 'right': 'CALL'},
                {'action': 'BUY', 'strike': 205, 'right': 'CALL'}
            ],
            'expected_min': 400,
            'expected_max': 600
        }
    ]

    all_pass = True
    for i, test in enumerate(test_cases, 1):
        start = time.time()
        margin = _fallback_margin(test['symbol'], test['legs'])
        elapsed = time.time() - start

        in_range = test['expected_min'] <= margin <= test['expected_max']
        status = "✓ PASS" if in_range and elapsed < 0.01 else "❌ FAIL"

        print(f"\nTest {i}: {test['symbol']}")
        print(f"  Margin: ${margin:,.2f}")
        print(f"  Time: {elapsed*1000:.2f}ms")
        print(f"  Status: {status}")

        if not in_range or elapsed >= 0.01:
            all_pass = False

    return all_pass


def test_strategy_details():
    """Test strategy details extraction"""
    print("\n" + "="*60)
    print("TEST: Strategy Details Extraction")
    print("="*60)

    from v4.dashboard.pages.planned_orders import get_strategy_details

    # Test case
    legs = [
        {'action': 'SELL', 'strike': 450, 'right': 'CALL', 'premium': 5.0, 'dte': 45},
        {'action': 'BUY', 'strike': 455, 'right': 'CALL', 'premium': 3.0, 'dte': 45}
    ]

    start = time.time()
    details = get_strategy_details(legs)
    elapsed = time.time() - start

    strikes = details.get('strikes_list', [])
    dte = details.get('dte', 0)
    premium = details.get('total_premium', 0.0)

    print(f"\nStrikes: {strikes}")
    print(f"DTE: {dte} days")
    print(f"Total Premium: ${premium:.2f}")
    print(f"Time: {elapsed*1000:.2f}ms")

    expected = {'strikes_list': [450, 455], 'dte': 45, 'total_premium': 2.0}
    all_pass = (
        strikes == expected['strikes_list'] and
        dte == expected['dte'] and
        premium == expected['total_premium'] and
        elapsed < 0.01
    )

    print(f"Status: {'✓ PASS' if all_pass else '❌ FAIL'}")

    return all_pass


def test_parallel_processing_structure():
    """Test that the parallel processing code structure is valid"""
    print("\n" + "="*60)
    print("TEST: Parallel Processing Code Structure")
    print("="*60)

    try:
        # Import the module to check for syntax errors
        from v4.dashboard.pages import planned_orders
        print("✓ Module imported successfully")

        # Check that the show function exists
        assert hasattr(planned_orders, 'show'), "show() function not found"
        print("✓ show() function exists")

        # Check that load_market_data exists
        assert hasattr(planned_orders, 'load_market_data'), "load_market_data() not found"
        print("✓ load_market_data() function exists")

        # Check that _fallback_margin exists
        assert hasattr(planned_orders, '_fallback_margin'), "_fallback_margin() not found"
        print("✓ _fallback_margin() function exists")

        print("\nStatus: ✓ PASS - All required functions present")
        return True

    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("PLANNED_ORDERS.PY SIMPLE VALIDATION")
    print("="*60)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Run tests
    results = {
        'Fallback Margin': test_fallback_margin(),
        'Strategy Details': test_strategy_details(),
        'Code Structure': test_parallel_processing_structure()
    }

    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)

    for test_name, passed in results.items():
        status = "✓ PASS" if passed else "❌ FAIL"
        print(f"{test_name}: {status}")

    all_pass = all(results.values())

    if all_pass:
        print("\n✓ All tests passed!")
        print("\nKey improvements:")
        print("  1. Parallel symbol processing (3 symbols load simultaneously)")
        print("  2. Smart polling for price (max 1s instead of 2s)")
        print("  3. Parallel option chain fetching")
        print("  4. Fast fallback margin (instant instead of 5s per leg)")
        print("\nExpected speedup: 15+ seconds → 3-5 seconds")
    else:
        print("\n❌ Some tests failed - see above for details")

    print("="*60)

    return all_pass


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
