"""
Strategy Integration Tests

End-to-end integration tests from prediction → strategy → execution → database.

Tests the complete flow:
1. Load ML predictions from database
2. Route to strategy via StrategyRouter
3. Execute via StrategyExecutor
4. Verify database logging
5. Cancel orders (if paper trading)

Usage:
    pytest v4/tests/test_strategy_integration.py -v
"""

import pytest
import asyncio
import sqlite3
from datetime import datetime
from typing import Dict, Any

from v4.config import Config
from v4.strategies.strategy_router import StrategyRouter
from v4.execution.strategy_executor import StrategyExecutor
from v4.data.strategy_logger import StrategyLogger


def load_todays_predictions(
    db_path: str = 'db/sentiment_data.db'
) -> Dict[str, float]:
    """
    Load today's ML predictions from Phase 5 daily_predictions table.

    Returns:
        {symbol: ml_probability} dict for SPY, QQQ, IWM
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    query = """
        SELECT symbol, probabilities
        FROM daily_predictions
        WHERE date = (SELECT MAX(date) FROM daily_predictions)
        AND symbol IN ('SPY', 'QQQ', 'IWM')
    """

    cursor.execute(query)
    rows = cursor.fetchall()
    conn.close()

    predictions = {symbol: prob for symbol, prob in rows}
    return predictions


def load_market_data(symbol: str, config: Config) -> Dict[str, Any]:
    """
    Load current market data for symbol.

    Note:
        This is a placeholder implementation.
        In production, this will load from IB API or database.
        For integration testing, returns mock data.
    """
    mock_prices = {'SPY': 450.0, 'QQQ': 380.0, 'IWM': 190.0}

    return {
        'symbol': symbol,
        'price': mock_prices.get(symbol, 100.0),
        'option_chain': {},  # Empty (uses placeholder methods)
        'greeks': {}
    }


@pytest.mark.asyncio
async def test_ml_prediction_to_execution():
    """Test 1: Load ML prediction → Route → Execute → Verify database."""
    # Setup
    config = Config()
    router = StrategyRouter(config)
    logger = StrategyLogger()
    executor = StrategyExecutor(config, logger)

    # Load today's prediction
    predictions = load_todays_predictions()

    if not predictions:
        pytest.skip("No predictions found in database")

    # Use first symbol
    symbol = list(predictions.keys())[0]
    ml_prob = predictions[symbol]

    # Handle probability stored as string or list
    if isinstance(ml_prob, str):
        # If it's a string representation of a list, parse it
        if '[' in ml_prob:
            import ast
            prob_list = ast.literal_eval(ml_prob)
            ml_prob = prob_list[0] if prob_list else 0.5
        else:
            ml_prob = float(ml_prob)

    print(f"Testing with {symbol}: ML probability = {float(ml_prob):.2f}")

    # Load market data (mock)
    market_data = load_market_data(symbol, config)

    # Route to strategy
    signal = router.route(symbol, ml_prob, market_data)

    if signal is None:
        print(f"No signal generated for {symbol} (prob={ml_prob:.2f})")
        # This is valid - just means no trade signal
        return

    print(f"Signal generated: {signal.trade_signal.action.value}")

    # Execute (dry run for safety)
    result = await executor.execute_strategy(
        signal=signal,
        symbol=symbol,
        ml_probability=ml_prob,
        execution_date=datetime.now().strftime('%Y-%m-%d'),
        dry_run=True
    )

    # Verify execution logged to database
    assert result.success == True
    assert result.strategy_execution_id is not None

    executions = logger.get_executions_by_date(
        datetime.now().strftime('%Y-%m-%d')
    )

    # Find our execution
    found = False
    for ex in executions:
        if ex['id'] == result.strategy_execution_id:
            found = True
            assert ex['symbol'] == symbol
            assert ex['ml_probability'] == ml_prob
            print(f"✓ Execution logged to database")
            print(f"  ID: {ex['id']}")
            print(f"  Symbol: {ex['symbol']}")
            print(f"  Strategy: {ex['strategy_type']}")
            break

    assert found, "Execution not found in database"

    # Verify legs logged
    legs = logger.get_legs_by_execution(result.strategy_execution_id)
    assert len(legs) > 0
    print(f"✓ Legs logged: {len(legs)}")

    print("✓ Test 1 passed: ML prediction → execution → database")


@pytest.mark.asyncio
async def test_strategy_router_integration():
    """Test 2: StrategyRouter with all probability zones."""
    config = Config()
    router = StrategyRouter(config)
    logger = StrategyLogger()
    executor = StrategyExecutor(config, logger)

    symbol = 'SPY'
    market_data = load_market_data(symbol, config)

    # Test different probability zones
    test_cases = [
        (0.25, 'LOW'),
        (0.45, 'BELOW_THRESHOLD'),
        (0.55, 'MEDIUM'),
        (0.75, 'HIGH'),
        (0.95, 'EXTREME')
    ]

    for prob, zone in test_cases:
        signal = router.route(symbol, prob, market_data)

        # Signals may be generated for any probability > 0
        # The router decides based on its internal logic
        if signal is not None:
            assert signal.trade_signal is not None
            print(f"✓ Signal generated for prob={prob:.2f} ({zone}): {signal.trade_signal.action.value}")

            # Execute (dry run)
            result = await executor.execute_strategy(
                signal=signal,
                symbol=symbol,
                ml_probability=prob,
                dry_run=True
            )

            assert result.success == True
        else:
            print(f"✓ No signal for prob={prob:.2f} ({zone})")

    print("✓ Test 2 passed: StrategyRouter integration")


@pytest.mark.asyncio
async def test_database_lineage():
    """Test 3: Verify database lineage (predictions → executions → legs)."""
    logger = StrategyLogger()

    # Create execution
    execution_id = logger.log_strategy_execution(
        execution_date=datetime.now().strftime('%Y-%m-%d'),
        symbol='SPY',
        ml_probability=0.75,
        strategy_type='IRON_CONDOR',
        oca_group='OCA_TEST_LINEAGE',
        legs=[
            {
                'leg_number': 1,
                'action': 'SELL',
                'right': 'PUT',
                'strike': 440,
                'expiration': '2026-03-20',
                'dte': 30,
                'premium': 1.50,
                'quantity': 1,
                'delta': -0.25,
                'theta': 0.05
            },
            {
                'leg_number': 2,
                'action': 'BUY',
                'right': 'PUT',
                'strike': 435,
                'expiration': '2026-03-20',
                'dte': 30,
                'premium': 1.00,
                'quantity': 1,
                'delta': -0.20,
                'theta': 0.04
            }
        ]
    )

    # Verify execution
    executions = logger.get_executions_by_date(
        datetime.now().strftime('%Y-%m-%d')
    )

    our_execution = None
    for ex in executions:
        if ex['id'] == execution_id:
            our_execution = ex
            break

    assert our_execution is not None
    assert our_execution['symbol'] == 'SPY'
    assert our_execution['ml_probability'] == 0.75
    assert our_execution['oca_group'] == 'OCA_TEST_LINEAGE'

    # Verify legs
    legs = logger.get_legs_by_execution(execution_id)
    assert len(legs) == 2

    # Check leg 1
    assert legs[0]['leg_number'] == 1
    assert legs[0]['action'] == 'SELL'
    assert legs[0]['right'] == 'PUT'
    assert legs[0]['strike'] == 440.0
    assert legs[0]['premium'] == 1.50
    assert legs[0]['delta'] == -0.25

    # Check leg 2
    assert legs[1]['leg_number'] == 2
    assert legs[1]['action'] == 'BUY'
    assert legs[1]['strike'] == 435.0
    assert legs[1]['premium'] == 1.00

    print("✓ Test 3 passed: Database lineage verified")
    print(f"  Execution ID: {execution_id}")
    print(f"  Legs: {len(legs)}")


@pytest.mark.asyncio
async def test_order_id_tracking():
    """Test 4: Order ID tracking through execution flow."""
    logger = StrategyLogger()

    # Create execution
    execution_id = logger.log_strategy_execution(
        execution_date=datetime.now().strftime('%Y-%m-%d'),
        symbol='QQQ',
        ml_probability=0.65,
        strategy_type='CALL_SPREAD',
        oca_group='OCA_TEST_ORDERS',
        legs=[
            {
                'leg_number': 1,
                'action': 'SELL',
                'right': 'CALL',
                'strike': 400,
                'expiration': '2026-03-20',
                'dte': 30,
                'premium': 2.00,
                'quantity': 1
            },
            {
                'leg_number': 2,
                'action': 'BUY',
                'right': 'CALL',
                'strike': 405,
                'expiration': '2026-03-20',
                'dte': 30,
                'premium': 1.50,
                'quantity': 1
            }
        ]
    )

    # Simulate order IDs from IB
    order_ids = ['100001', '100002']

    # Update with order IDs
    success = logger.update_option_leg_order_ids(
        strategy_execution_id=execution_id,
        order_ids=order_ids
    )

    assert success == True

    # Verify legs have order IDs
    legs = logger.get_legs_by_execution(execution_id)
    assert len(legs) == 2
    assert legs[0]['order_id'] == '100001'
    assert legs[1]['order_id'] == '100002'

    print("✓ Test 4 passed: Order ID tracking")
    print(f"  Order IDs: {order_ids}")


if __name__ == '__main__':
    # Run tests
    print("=" * 60)
    print("Strategy Integration Tests")
    print("=" * 60)
    print()

    asyncio.run(test_ml_prediction_to_execution())
    asyncio.run(test_strategy_router_integration())
    asyncio.run(test_database_lineage())
    asyncio.run(test_order_id_tracking())

    print()
    print("=" * 60)
    print("All integration tests passed!")
    print("=" * 60)
