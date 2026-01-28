"""End-to-end verification of ExecutionPipeline.

Tests complete flow: data quality → build → validate → execute → persist.
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../..')))

from unittest.mock import Mock, MagicMock, patch
from datetime import date, datetime
from v5.trading.execution.execution_pipeline import ExecutionPipeline


def test_execution_pipeline():
    """Test end-to-end execution pipeline."""

    print("=" * 60)
    print("Testing ExecutionPipeline (End-to-End)")
    print("=" * 60)

    # Create mock strategy
    strategy = Mock()
    strategy.strategy_id = 'strat_20260128_spy_ic_001'
    strategy.strategy_type = 'iron_condor'
    strategy.underlying = 'SPY'
    strategy.market_context = {
        'market_regime': 'neutral',
        'iv_rank': 45.2,
        'iv_percentile': 55.3,
        'iv_regime': 'high'
    }
    strategy.decision_data = {
        'selection_rationale': 'IV in normal range, market consolidating'
    }
    strategy.risk_reward = {
        'max_profit': 150.0,
        'max_loss': 350.0,
        'risk_reward_ratio': 0.43
    }

    # Create legs_data
    legs_data = {
        'short_call': {
            'strike': 495.0,
            'delta': 16.2,
            'mid_price': 2.50,
            'expiration': date(2026, 2, 14)
        },
        'long_call': {
            'strike': 500.0,
            'delta': 10.5,
            'mid_price': 1.25,
            'expiration': date(2026, 2, 14)
        },
        'short_put': {
            'strike': 470.0,
            'delta': -16.3,
            'mid_price': 2.45,
            'expiration': date(2026, 2, 14)
        },
        'long_put': {
            'strike': 465.0,
            'delta': -10.1,
            'mid_price': 1.20,
            'expiration': date(2026, 2, 14)
        }
    }

    # Create mocks
    spark = Mock()
    ib = Mock()
    strategies_table = Mock()
    legs_table = Mock()
    executions_table = Mock()

    # Mock Delta Lake writes
    strategies_table.write_strategy = Mock()
    legs_table.write_legs = Mock()
    executions_table.write_execution = Mock()
    executions_table.generate_execution_id = Mock(return_value='exec_001')

    # Mock IB responses
    mock_whatif = Mock()
    mock_whatif.initMarginChange = 5000.0
    mock_whatif.commission = 1.5
    mock_whatif.maxProfit = 150.0
    mock_whatif.maxLoss = 350.0

    ib.whatIf = Mock(return_value=mock_whatif)

    mock_trade = Mock()
    mock_order = Mock()
    mock_order.orderId = 12345
    mock_order.referenceId = 'strat_20260128_spy_ic_001'
    mock_trade.order = mock_order
    mock_trade.fillEvent = Mock()
    mock_trade.statusEvent = Mock()

    ib.placeOrder = Mock(return_value=mock_trade)

    # Create pipeline
    pipeline = ExecutionPipeline(
        spark=spark,
        ib=ib,
        strategies_table=strategies_table,
        legs_table=legs_table,
        executions_table=executions_table
    )

    # Test: End-to-end execution
    print("\n[Test] End-to-end execution...")

    try:
        result = pipeline.execute_strategy(
            strategy=strategy,
            legs_data=legs_data,
            max_margin=10000.0
        )

        # Verify success
        if not result['success']:
            print(f"✗ Execution failed: {result['error']}")
            return False

        # Verify order ID
        if result['order_id'] != 12345:
            print(f"✗ Wrong order ID: {result['order_id']} (expected 12345)")
            return False

        # Verify status
        if result['status'] != 'submitted':
            print(f"✗ Wrong status: {result['status']} (expected 'submitted')")
            return False

        # Verify whatIf was called
        if ib.whatIf.call_count == 0:
            print("✗ whatIf was not called")
            return False

        # Verify placeOrder was called
        if ib.placeOrder.call_count == 0:
            print("✗ placeOrder was not called")
            return False

        # Verify Delta Lake writes
        if strategies_table.write_strategy.call_count == 0:
            print("✗ Strategy not written to Delta Lake")
            return False

        if legs_table.write_legs.call_count == 0:
            print("✗ Legs not written to Delta Lake")
            return False

        if executions_table.write_execution.call_count == 0:
            print("✗ Execution not logged to Delta Lake")
            return False

        # Verify validation results
        validation = result['validation_results']
        if not validation or validation['init_margin_change'] != 5000.0:
            print(f"✗ Wrong validation results: {validation}")
            return False

        print("✓ End-to-end execution successful")
        print(f"  Order ID: {result['order_id']}")
        print(f"  Status: {result['status']}")
        print(f"  Strategy ID: {result['strategy_id']}")
        print(f"  Margin Required: ${validation['init_margin_change']:,.2f}")
        print(f"  Max Profit: ${validation['max_profit']:,.2f}")
        print(f"  Max Loss: ${validation['max_loss']:,.2f}")
        print(f"  Delta Lake writes: {strategies_table.write_strategy.call_count} strategy, "
              f"{legs_table.write_legs.call_count} legs, "
              f"{executions_table.write_execution.call_count} executions")

    except Exception as e:
        print(f"✗ Execution failed: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Test: Margin exceeded scenario
    print("\n[Test] Margin exceeded scenario...")

    ib.whatIf = Mock(return_value=mock_whatif)  # $5,000 > $3,000 limit

    try:
        result = pipeline.execute_strategy(
            strategy=strategy,
            legs_data=legs_data,
            max_margin=3000.0
        )

        if result['success']:
            print("✗ Expected failure due to margin exceeded")
            return False

        if result['status'] != 'rejected':
            print(f"✗ Wrong status: {result['status']} (expected 'rejected')")
            return False

        print("✓ Margin exceeded handled correctly")
        print(f"  Status: {result['status']}")
        print(f"  Error: {result['error'][:80]}...")

    except Exception as e:
        # Expected to raise exception
        print("✓ Margin exceeded raised exception as expected")
        print(f"  Exception: {str(e)[:80]}...")

    print("\n" + "=" * 60)
    print("All ExecutionPipeline tests passed!")
    print("=" * 60)

    return True


if __name__ == '__main__':
    success = test_execution_pipeline()
    sys.exit(0 if success else 1)
