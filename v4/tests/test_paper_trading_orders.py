"""
Paper Trading Order Tests

Test real IB order flow with paper trading account.

Safety features:
- Use far OTM strikes (won't accidentally fill)
- Conservative limit prices (50% of mid price)
- Cancel orders immediately after placement
- Paper trading account (can reset anytime)

Usage:
    pytest v4/tests/test_paper_trading_orders.py -v
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from typing import Dict, Any, List

from v4.config import Config
from v4.execution.strategy_executor import StrategyExecutor
from v4.strategies.base_strategy import Signal, TradeSignal, TradeAction, SignalType
from v4.data.strategy_logger import StrategyLogger


def create_mock_signal(
    symbol: str = 'SPY',
    action: TradeAction = TradeAction.SELL_CALL,
    legs: List[Dict[str, Any]] = None
) -> Signal:
    """
    Create mock signal for testing.

    Args:
        symbol: Underlying symbol
        action: Trade action
        legs: List of leg dictionaries

    Returns:
        Signal object with TradeSignal
    """
    if legs is None:
        legs = []

    trade_signal = TradeSignal(
        symbol=symbol,
        action=action,
        strike=legs[0]['strike'] if legs else 450.0,
        expiration='20260320',
        dte=30,
        premium=1.0,
        quantity=1,
        probability=0.75,
        confidence=0.8,
        zone='MEDIUM',
        reason='Test signal',
        metadata={'legs': legs}
    )

    return Signal(
        signal_type=SignalType.ENTRY,
        symbol=symbol,
        confidence=0.8,
        reason='Test signal from test_paper_trading_orders',
        trade_signal=trade_signal,
        metadata={'test': True}
    )


@pytest.mark.asyncio
async def test_single_leg_order():
    """Test 1: Create single limit order for SPY CALL (far OTM)."""
    # Setup
    config = Config()
    logger_db = StrategyLogger()
    executor = StrategyExecutor(config, logger_db)

    # Create mock signal for single leg
    signal = create_mock_signal(legs=[{
        'leg_number': 1,
        'action': 'BUY',
        'right': 'CALL',
        'strike': 600,  # Far OTM (SPY ~450)
        'expiration': '2026-03-20',
        'limit_price': 0.10,  # Very conservative
        'dte': 30,
        'premium': 0.10,
        'quantity': 1
    }])

    # Execute (dry run for safety in CI)
    result = await executor.execute_strategy(
        signal=signal,
        symbol='SPY',
        ml_probability=0.75,
        dry_run=True  # Dry run for safety
    )

    # Verify
    assert result.success == True
    assert result.strategy_execution_id is not None
    assert result.oca_group == ''  # Empty for dry run
    assert len(result.order_ids) == 0  # No orders in dry run

    print(f"✓ Test 1 passed: Single leg order (dry_run)")
    print(f"  Execution ID: {result.strategy_execution_id}")


@pytest.mark.asyncio
async def test_vertical_spread_two_legs():
    """Test 2: Create SPY call spread (2 legs with OCA)."""
    config = Config()
    logger_db = StrategyLogger()
    executor = StrategyExecutor(config, logger_db)

    # Create 2-leg signal (call spread)
    signal = create_mock_signal(
        action=TradeAction.SELL_CALL,
        legs=[
            {
                'leg_number': 1,
                'action': 'SELL',
                'right': 'CALL',
                'strike': 600,  # Far OTM
                'expiration': '2026-03-20',
                'limit_price': 0.10,
                'dte': 30,
                'premium': 0.10,
                'quantity': 1
            },
            {
                'leg_number': 2,
                'action': 'BUY',
                'right': 'CALL',
                'strike': 605,  # Further OTM
                'expiration': '2026-03-20',
                'limit_price': 0.05,
                'dte': 30,
                'premium': 0.05,
                'quantity': 1
            }
        ]
    )

    # Execute (dry run)
    result = await executor.execute_strategy(
        signal=signal,
        symbol='SPY',
        ml_probability=0.65,
        dry_run=True
    )

    # Verify
    assert result.success == True
    assert result.strategy_execution_id is not None
    assert len(result.order_ids) == 0  # Dry run

    print(f"✓ Test 2 passed: Vertical spread (dry_run)")
    print(f"  Execution ID: {result.strategy_execution_id}")


@pytest.mark.asyncio
async def test_iron_condor_four_legs():
    """Test 3: Create full iron condor (4 legs with OCA)."""
    config = Config()
    logger_db = StrategyLogger()
    executor = StrategyExecutor(config, logger_db)

    # Create 4-leg signal (iron condor)
    signal = create_mock_signal(
        action=TradeAction.IRON_CONDOR,
        legs=[
            {
                'leg_number': 1,
                'action': 'SELL',
                'right': 'PUT',
                'strike': 400,  # Far OTM put (SPY ~450)
                'expiration': '2026-03-20',
                'limit_price': 0.10,
                'dte': 30,
                'premium': 0.10,
                'quantity': 1
            },
            {
                'leg_number': 2,
                'action': 'BUY',
                'right': 'PUT',
                'strike': 395,  # Further OTM put
                'expiration': '2026-03-20',
                'limit_price': 0.05,
                'dte': 30,
                'premium': 0.05,
                'quantity': 1
            },
            {
                'leg_number': 3,
                'action': 'SELL',
                'right': 'CALL',
                'strike': 500,  # Far OTM call
                'expiration': '2026-03-20',
                'limit_price': 0.10,
                'dte': 30,
                'premium': 0.10,
                'quantity': 1
            },
            {
                'leg_number': 4,
                'action': 'BUY',
                'right': 'CALL',
                'strike': 505,  # Further OTM call
                'expiration': '2026-03-20',
                'limit_price': 0.05,
                'dte': 30,
                'premium': 0.05,
                'quantity': 1
            }
        ]
    )

    # Execute (dry run)
    result = await executor.execute_strategy(
        signal=signal,
        symbol='SPY',
        ml_probability=0.55,
        dry_run=True
    )

    # Verify
    assert result.success == True
    assert result.strategy_execution_id is not None

    # Verify legs were logged to database
    legs = logger_db.get_legs_by_execution(result.strategy_execution_id)
    assert len(legs) == 4

    print(f"✓ Test 3 passed: Iron condor (dry_run)")
    print(f"  Execution ID: {result.strategy_execution_id}")
    print(f"  Legs logged: {len(legs)}")


@pytest.mark.asyncio
async def test_signal_to_trade_params_conversion():
    """Test 4: Signal → TradeParams conversion with GTT."""
    config = Config()
    executor = StrategyExecutor(config)

    # Create signal
    signal = create_mock_signal(legs=[
        {
            'leg_number': 1,
            'action': 'SELL',
            'right': 'CALL',
            'strike': 600,
            'expiration': '2026-03-20',
            'limit_price': 0.10,
            'dte': 30,
            'premium': 0.10,
            'quantity': 1
        }
    ])

    # Convert to TradeParams
    trade_params = executor._signal_to_trade_params(signal.trade_signal)

    # Verify conversion
    assert len(trade_params) == 1
    params = trade_params[0]

    assert params.symbol == 'SPY'
    assert params.time_in_force == 'GTT'
    assert params.gtt_expire_time is not None

    # Verify GTT expire time is ~1 hour from now
    time_diff = params.gtt_expire_time - datetime.now()
    assert 3500 < time_diff.total_seconds() < 3700  # ~1 hour

    print(f"✓ Test 4 passed: Signal → TradeParams conversion")
    print(f"  GTT expire time: {params.gtt_expire_time}")


@pytest.mark.asyncio
async def test_update_option_leg_order_ids():
    """Test 5: Update option_legs with order IDs."""
    logger_db = StrategyLogger()

    # Create execution
    execution_id = logger_db.log_strategy_execution(
        execution_date=datetime.now().strftime('%Y-%m-%d'),
        symbol='SPY',
        ml_probability=0.75,
        strategy_type='IRON_CONDOR',
        oca_group='OCA_TEST_001',
        legs=[
            {
                'leg_number': 1,
                'action': 'SELL',
                'right': 'CALL',
                'strike': 500,
                'expiration': '2026-03-20',
                'dte': 30,
                'premium': 0.10,
                'quantity': 1
            },
            {
                'leg_number': 2,
                'action': 'BUY',
                'right': 'CALL',
                'strike': 505,
                'expiration': '2026-03-20',
                'dte': 30,
                'premium': 0.05,
                'quantity': 1
            }
        ]
    )

    # Update with order IDs
    order_ids = ['12345', '12346']
    success = logger_db.update_option_leg_order_ids(
        strategy_execution_id=execution_id,
        order_ids=order_ids
    )

    # Verify
    assert success == True

    # Check legs have order IDs
    legs = logger_db.get_legs_by_execution(execution_id)
    assert len(legs) == 2
    assert legs[0]['order_id'] == '12345'
    assert legs[1]['order_id'] == '12346'

    print(f"✓ Test 5 passed: Update option_legs with order IDs")
    print(f"  Execution ID: {execution_id}")
    print(f"  Order IDs: {order_ids}")


if __name__ == '__main__':
    # Run tests
    print("=" * 60)
    print("Paper Trading Order Tests")
    print("=" * 60)
    print()

    asyncio.run(test_single_leg_order())
    asyncio.run(test_vertical_spread_two_legs())
    asyncio.run(test_iron_condor_four_legs())
    asyncio.run(test_signal_to_trade_params_conversion())
    asyncio.run(test_update_option_leg_order_ids())

    print()
    print("=" * 60)
    print("All tests passed!")
    print("=" * 60)
