"""Verification script for ComboOrderManager.

Tests BAG contract creation with Iron Condor legs.
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../..')))

from unittest.mock import Mock, MagicMock, patch
from v5.trading.execution.combo_order_manager import ComboOrderManager, ComboOrderError


def test_combo_order_manager():
    """Test combo order manager with mocked IB and strategy."""

    print("=" * 60)
    print("Testing ComboOrderManager")
    print("=" * 60)

    # Create mock strategy
    strategy = Mock()
    strategy.underlying = 'SPY'
    strategy.strategy_type = 'iron_condor'
    strategy.strategy_id = 'strat_20260128_spy_ic_001'

    # Create legs_data (from strategy.select_strikes())
    legs_data = {
        'short_call': {
            'strike': 495.0,
            'delta': 16.2,
            'mid_price': 2.50,
            'conId': 1000001
        },
        'long_call': {
            'strike': 500.0,
            'delta': 10.5,
            'mid_price': 1.25,
            'conId': 1000002
        },
        'short_put': {
            'strike': 470.0,
            'delta': -16.3,
            'mid_price': 2.45,
            'conId': 1000003
        },
        'long_put': {
            'strike': 465.0,
            'delta': -10.1,
            'mid_price': 1.20,
            'conId': 1000004
        }
    }

    manager = ComboOrderManager()

    # Test 1: Build combo for Iron Condor
    print("\n[Test 1] Building Iron Condor combo...")

    try:
        combo, order = manager.build_combo(strategy, legs_data)

        # Verify combo contract
        if combo.secType != 'BAG':
            print(f"✗ Wrong secType: {combo.secType} (expected 'BAG')")
            return False

        if combo.symbol != 'SPY':
            print(f"✗ Wrong symbol: {combo.symbol} (expected 'SPY')")
            return False

        if not hasattr(combo, 'comboLegs') or len(combo.comboLegs) != 4:
            print(f"✗ Wrong number of legs: {len(combo.comboLegs) if hasattr(combo, 'comboLegs') else 0}")
            return False

        # Verify order
        if order.orderType != 'LMT':
            print(f"✗ Wrong order type: {order.orderType} (expected 'LMT')")
            return False

        if order.totalQuantity != 1:
            print(f"✗ Wrong quantity: {order.totalQuantity} (expected 1)")
            return False

        # Verify leg actions
        actions = [leg.action for leg in combo.comboLegs]
        expected_actions = ['SELL', 'BUY', 'SELL', 'BUY']  # short_call, long_call, short_put, long_put

        if actions != expected_actions:
            print(f"✗ Wrong actions: {actions} (expected {expected_actions})")
            return False

        print("✓ Iron Condor combo built successfully")
        print(f"  SecType: {combo.secType}")
        print(f"  Legs: {len(combo.comboLegs)}")
        print(f"  Order Type: {order.orderType}")
        print(f"  Order Action: {order.action}")
        print(f"  Limit Price: ${order.lmtPrice:.2f}")

    except Exception as e:
        print(f"✗ Failed to build combo: {e}")
        return False

    # Test 2: Net credit calculation
    print("\n[Test 2] Verifying net credit calculation...")

    # Iron Condor: Sell wings (credit), Buy wings (debit)
    # Net credit = (2.50 + 2.45) - (1.25 + 1.20) = 4.95 - 2.45 = 2.50
    expected_net_credit = 2.50

    # The order action should be SELL for net credit
    if order.action != 'SELL':
        print(f"✗ Wrong action for net credit: {order.action} (expected 'SELL')")
        return False

    # Limit price should be close to net credit
    if abs(order.lmtPrice - expected_net_credit) > 0.01:
        print(f"✗ Wrong limit price: {order.lmtPrice} (expected {expected_net_credit})")
        return False

    print(f"✓ Net credit calculation correct: ${order.lmtPrice:.2f}")

    # Test 3: Call spread (different action mapping)
    print("\n[Test 3] Building Call Spread combo...")

    strategy.strategy_type = 'call_spread'
    call_spread_legs = {
        'long_call': {
            'strike': 490.0,
            'delta': 50.0,
            'mid_price': 3.50,
            'conId': 1000005
        },
        'short_call': {
            'strike': 495.0,
            'delta': 25.0,
            'mid_price': 1.75,
            'conId': 1000006
        }
    }

    try:
        combo_cs, order_cs = manager.build_combo(strategy, call_spread_legs)

        if len(combo_cs.comboLegs) != 2:
            print(f"✗ Wrong number of legs for call spread: {len(combo_cs.comboLegs)}")
            return False

        # Call spread: Buy lower strike, Sell higher strike (debit spread)
        # Net debit = 3.50 - 1.75 = 1.75
        if order_cs.action != 'BUY':
            print(f"✗ Wrong action for debit spread: {order_cs.action} (expected 'BUY')")
            return False

        print("✓ Call Spread combo built successfully")
        print(f"  Order Action: {order_cs.action} (debit spread)")
        print(f"  Limit Price: ${order_cs.lmtPrice:.2f}")

    except Exception as e:
        print(f"✗ Failed to build call spread combo: {e}")
        return False

    # Test 4: Execute combo with mocked IB
    print("\n[Test 4] Executing combo with mocked IB...")

    # Create mock IB connection
    ib = Mock()

    # Mock whatIf response
    mock_whatif = Mock()
    mock_whatif.initMarginChange = 5000.0
    mock_whatif.commission = 1.5
    mock_whatif.maxProfit = 150.0
    mock_whatif.maxLoss = 350.0

    ib.whatIf = Mock(return_value=mock_whatif)

    # Mock placeOrder response
    mock_trade = Mock()
    mock_order = Mock()
    mock_order.orderId = 12345
    mock_trade.order = mock_order
    mock_trade.fillEvent = Mock()
    mock_trade.statusEvent = Mock()

    ib.placeOrder = Mock(return_value=mock_trade)

    # Mock callbacks
    on_fill_called = {'value': False}
    on_status_called = {'value': False}

    def mock_on_fill(trade, fill):
        on_fill_called['value'] = True

    def mock_on_status(trade):
        on_status_called['value'] = True

    try:
        # Reset strategy to iron_condor
        strategy.strategy_type = 'iron_condor'
        combo, order = manager.build_combo(strategy, legs_data)

        trade = manager.execute_combo(
            ib=ib,
            combo=combo,
            order=order,
            max_margin=10000.0,
            strategy_id=strategy.strategy_id,
            on_fill=mock_on_fill,
            on_status_update=mock_on_status
        )

        # Verify whatIf was called
        if ib.whatIf.call_count == 0:
            print("✗ whatIf was not called before order submission")
            return False

        # Verify placeOrder was called
        if ib.placeOrder.call_count == 0:
            print("✗ placeOrder was not called")
            return False

        # Verify callbacks were registered
        if not on_fill_called['value'] or not on_status_called['value']:
            print("✗ Callbacks were not registered")
            return False

        print("✓ Combo executed successfully")
        print(f"  Order ID: {trade.order.orderId}")
        print(f"  whatIf called: Yes")
        print(f"  Callbacks registered: Yes")

    except Exception as e:
        print(f"✗ Failed to execute combo: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Test 5: Margin validation failure
    print("\n[Test 5] Margin validation failure...")

    ib.whatIf = Mock(return_value=mock_whatif)  # Margin $5,000 > limit $3,000

    try:
        trade = manager.execute_combo(
            ib=ib,
            combo=combo,
            order=order,
            max_margin=3000.0,  # Too low
            strategy_id=strategy.strategy_id
        )
        print("✗ Expected ComboOrderError for margin exceeding limit")
        return False
    except ComboOrderError as e:
        if "margin" not in str(e).lower():
            print(f"✗ Wrong error message: {e}")
            return False
        print("✓ Margin validation failed as expected")
        print(f"  Error: {str(e)[:80]}...")

    print("\n" + "=" * 60)
    print("All ComboOrderManager tests passed!")
    print("=" * 60)

    return True


if __name__ == '__main__':
    success = test_combo_order_manager()
    sys.exit(0 if success else 1)
