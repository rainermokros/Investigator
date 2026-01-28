"""Verification script for WhatIfValidator.

Tests margin validation with mocked IB connection.
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../..')))

from unittest.mock import Mock, MagicMock
from v5.trading.execution.what_if_validator import WhatIfValidator, MarginExceededException


def test_what_if_validator():
    """Test whatIf validator with mocked IB connection."""

    print("=" * 60)
    print("Testing WhatIfValidator")
    print("=" * 60)

    validator = WhatIfValidator()

    # Create mock IB connection
    ib = Mock()

    # Create mock combo contract
    combo = Mock()
    combo.symbol = 'SPY'
    combo.comboLegs = []
    for i in range(4):
        leg = Mock()
        leg.conId = 1000000 + i
        leg.action = 'BUY' if i % 2 == 0 else 'SELL'
        leg.ratio = 1
        combo.comboLegs.append(leg)

    # Create mock order
    order = Mock()
    order.action = 'BUY'
    order.totalQuantity = 1
    order.orderType = 'LMT'
    order.lmtPrice = 1.50

    # Test 1: Margin within limit (should pass)
    print("\n[Test 1] Margin within limit ($5,000 < $10,000)...")

    mock_whatif_result = Mock()
    mock_whatif_result.initMarginChange = 5000.0
    mock_whatif_result.commission = 1.5
    mock_whatif_result.maxProfit = 150.0
    mock_whatif_result.maxLoss = 350.0
    mock_whatif_result.equityWithLoan = 50000.0
    mock_whatif_result.maintMarginChange = 2500.0

    ib.whatIf = Mock(return_value=mock_whatif_result)

    try:
        result = validator.validate_order(ib, combo, order, max_margin_allowed=10000.0)

        if not result['passed']:
            print(f"✗ Expected passed=True, got {result['passed']}")
            return False

        if abs(result['init_margin_change'] - 5000.0) > 0.01:
            print(f"✗ Wrong margin: {result['init_margin_change']}")
            return False

        print("✓ Validation passed (margin $5,000 < limit $10,000)")
        print(f"  Commission: ${result['commission']}")
        print(f"  Max Profit: ${result['max_profit']}")
        print(f"  Max Loss: ${result['max_loss']}")
    except Exception as e:
        print(f"✗ Unexpected exception: {e}")
        return False

    # Test 2: Margin exceeds limit (should raise exception)
    print("\n[Test 2] Margin exceeds limit ($5,000 > $3,000)...")

    mock_whatif_result.initMarginChange = 5000.0
    ib.whatIf = Mock(return_value=mock_whatif_result)

    try:
        result = validator.validate_order(ib, combo, order, max_margin_allowed=3000.0)
        print("✗ Expected MarginExceededException, but validation passed")
        return False
    except MarginExceededException as e:
        print(f"✓ MarginExceededException raised as expected")
        print(f"  Message: {str(e)}")
    except Exception as e:
        print(f"✗ Wrong exception type: {type(e).__name__}")
        return False

    # Test 3: Safe validation (no exception on margin exceeded)
    print("\n[Test 3] Safe validation (no exception on margin exceeded)...")

    try:
        result = validator.validate_order_safe(ib, combo, order, max_margin_allowed=3000.0)

        if result['passed']:
            print("✗ Expected passed=False, got True")
            return False

        if 'error' not in result:
            print("✗ Expected 'error' field in result")
            return False

        print("✓ Safe validation returned passed=False without exception")
        print(f"  Error: {result['error']}")
    except Exception as e:
        print(f"✗ Unexpected exception: {e}")
        return False

    # Test 4: Cache test (same combo/order should use cache)
    print("\n[Test 4] Cache functionality...")

    ib.whatIf = Mock(return_value=mock_whatif_result)

    # First call (should call whatIf)
    result1 = validator.validate_order(ib, combo, order, max_margin_allowed=10000.0)
    call_count_1 = ib.whatIf.call_count

    # Second call (should use cache)
    result2 = validator.validate_order(ib, combo, order, max_margin_allowed=10000.0)
    call_count_2 = ib.whatIf.call_count

    if call_count_2 != call_count_1:
        print(f"✗ Cache not working: whatIf called {call_count_2} times (expected {call_count_1})")
        return False

    print("✓ Cache working (whatIf not called on second validation)")

    # Test 5: Validation summary
    print("\n[Test 5] Validation summary...")

    summary = validator.get_validation_summary(result1)
    print("Summary output:")
    print(summary)

    if "Validation Results" not in summary:
        print("✗ Summary missing expected content")
        return False

    print("✓ Validation summary generated")

    print("\n" + "=" * 60)
    print("All WhatIfValidator tests passed!")
    print("=" * 60)

    return True


if __name__ == '__main__':
    success = test_what_if_validator()
    sys.exit(0 if success else 1)
