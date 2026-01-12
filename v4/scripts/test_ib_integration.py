#!/usr/bin/env python3
"""
V4 IB Integration Test

Tests the V4 system with active IB Gateway paper account.
This verifies that all components work correctly.

Usage:
    cd /home/bigballs/project/bot
    python3 v4/scripts/test_ib_integration.py
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

# Add project root to path so we can import v4
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from v4.config.loader import load_config
from v4.execution.ib_connection import IBConnection, ConnectionState
from v4.execution.order_manager import OrderManager
from v4.execution.risk_manager import RiskManager
from v4.execution.executor import TradeExecutor, TradeParams
from v4.strategies import StrategyFactory, WheelStrategy, BinaryPredictionStrategy
from v4.utils.logging_setup import setup_logging, get_logger

# Setup logging
setup_logging(log_level="INFO")
logger = get_logger(__name__)


async def test_config_loading():
    """Test 1: Configuration Loading"""
    print("\n" + "="*70)
    print("TEST 1: Configuration Loading")
    print("="*70)

    try:
        config = load_config()
        print("✓ Configuration loaded successfully")
        print(f"  IB Port: {config.ib.port}")
        print(f"  Max Positions: {config.trading.max_positions}")
        print(f"  Capital per Trade: ${config.trading.capital_per_trade}")
        print(f"  DTE Target: {config.strategy.dte_target}")
        print(f"  Min Probability: {config.strategy.min_probability_threshold}")
        return config, True
    except Exception as e:
        print(f"✗ Configuration loading failed: {e}")
        return None, False


async def test_ib_connection(config):
    """Test 2: IB Connection"""
    print("\n" + "="*70)
    print("TEST 2: IB Connection to Paper Trading")
    print("="*70)

    ib_conn = IBConnection(config)

    try:
        print(f"Connecting to IB at {config.ib.host}:{config.ib.port}...")
        success = await ib_conn.connect()

        if success:
            print(f"✓ Connected to IB successfully")
            print(f"  Connection State: {ib_conn.state.value}")
            print(f"  Account: {ib_conn.account}")
            print(f"  Connected: {ib_conn.is_connected}")

            # Test health check
            is_healthy = await ib_conn.check_connection()
            print(f"  Health Check: {'✓ Healthy' if is_healthy else '✗ Unhealthy'}")

            # Get connection info
            info = ib_conn.get_connection_info()
            print(f"\n  Connection Info:")
            for key, value in info.items():
                if value is not None:
                    print(f"    {key}: {value}")

            return ib_conn, True
        else:
            print(f"✗ Failed to connect to IB")
            return None, False

    except Exception as e:
        print(f"✗ IB connection failed: {e}")
        import traceback
        traceback.print_exc()
        return None, False


async def test_market_data(ib_conn):
    """Test 3: Market Data Fetching"""
    print("\n" + "="*70)
    print("TEST 3: Market Data Fetching")
    print("="*70)

    try:
        # Try to get current positions and portfolio data
        if ib_conn.ib and ib_conn.is_connected:
            print("Fetching market data...")

            # Get account positions (already populated during connection)
            positions = ib_conn.ib.positions()
            print(f"  Current Positions: {len(positions)}")
            for pos in positions[:5]:  # Show first 5
                symbol = pos.contract.symbol if hasattr(pos.contract, 'symbol') else 'Unknown'
                print(f"    {symbol}: {pos.position} shares @ ${pos.avgCost:.2f}")

            # Get portfolio items (already populated)
            portfolio_items = ib_conn.ib.portfolio()
            print(f"\n  Portfolio Items: {len(portfolio_items)}")
            for item in portfolio_items[:5]:  # Show first 5
                symbol = item.contract.symbol if hasattr(item.contract, 'symbol') else 'Unknown'
                mkt_val = item.marketValue if hasattr(item, 'marketValue') else 0
                unreal_pnl = item.unrealizedPNL if hasattr(item, 'unrealizedPNL') else 0
                print(f"    {symbol}: ${mkt_val:,.2f} (P&L: ${unreal_pnl:,.2f})")

            print("✓ Market data fetching works")
            return True
        else:
            print("✗ IB not connected")
            return False

    except Exception as e:
        print(f"✗ Market data fetching failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_order_manager(ib_conn, config):
    """Test 4: Order Manager"""
    print("\n" + "="*70)
    print("TEST 4: Order Manager")
    print("="*70)

    try:
        order_mgr = OrderManager(ib_conn, config)
        print(f"✓ OrderManager created")
        print(f"  Active Orders: {len(order_mgr.get_active_orders())}")

        # Test order status check
        if ib_conn.is_connected:
            print("  Order manager is ready to place orders")

        return True
    except Exception as e:
        print(f"✗ Order manager test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_risk_manager(ib_conn, config):
    """Test 5: Risk Manager"""
    print("\n" + "="*70)
    print("TEST 5: Risk Manager")
    print("="*70)

    try:
        risk_mgr = RiskManager(ib_conn, config)
        print(f"✓ RiskManager created")

        # Test risk validation
        print("\n  Testing trade validation...")
        is_valid, errors = await risk_mgr.validate_trade(
            symbol='QQQ',
            action='SELL_PUT',
            strike=440,
            dte=45,
            premium=1.50,
            quantity=1,
            probability=0.75
        )

        if is_valid:
            print(f"  ✓ Trade validation passed")
        else:
            print(f"  ⚠ Trade validation warnings: {errors}")

        # Get risk summary
        summary = risk_mgr.get_risk_summary()
        print(f"\n  Risk Limits:")
        for key, value in summary.items():
            print(f"    {key}: {value}")

        return True
    except Exception as e:
        print(f"✗ Risk manager test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_trade_executor(ib_conn, config):
    """Test 6: Trade Executor"""
    print("\n" + "="*70)
    print("TEST 6: Trade Executor")
    print("="*70)

    try:
        executor = TradeExecutor(ib_conn, config)
        print(f"✓ TradeExecutor created")

        # Test health check
        health = await executor.health_check()
        print(f"\n  System Health:")
        print(f"    Healthy: {health['healthy']}")
        print(f"    IB Connected: {health['ib_connected']}")
        print(f"    Active Orders: {health['active_orders']}")

        # Test execution summary
        summary = await executor.get_execution_summary()
        print(f"\n  Execution Summary:")
        for key, value in summary.items():
            if value is not None:
                print(f"    {key}: {value}")

        return True
    except Exception as e:
        print(f"✗ Trade executor test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_strategies(config):
    """Test 7: Strategy Factory"""
    print("\n" + "="*70)
    print("TEST 7: Strategy Factory")
    print("="*70)

    try:
        factory = StrategyFactory(config)

        # List available strategies
        strategies = factory.list_strategies()
        print(f"✓ StrategyFactory created")
        print(f"  Available Strategies: {strategies}")

        # Create Wheel Strategy
        print("\n  Creating Wheel Strategy...")
        wheel_strategy = factory.create('wheel_strategy')
        print(f"    ✓ Created: {wheel_strategy.name}")
        print(f"    Description: {wheel_strategy.description}")
        print(f"    Parameters: {list(wheel_strategy.parameters.keys())}")

        # Test strategy analyze with mock data
        print("\n  Testing signal generation with mock data...")
        market_data = {
            'symbol': 'QQQ',
            'price': 450.0,
            'quality_score': 85,
            'option_chain': {
                'puts': [
                    {'strike': 440, 'dte': 45, 'bid': 1.50, 'delta': -0.30}
                ]
            }
        }

        signals = wheel_strategy.analyze(market_data)
        print(f"    Generated {len(signals)} signals")

        if signals:
            for signal in signals:
                print(f"      - {signal.signal_type.value}: {signal.reason}")
                if signal.trade_signal:
                    ts = signal.trade_signal
                    print(f"        Action: {ts.action.value}, Strike: ${ts.strike}, Premium: ${ts.premium:.2f}")

        # Get strategy info
        info = factory.get_strategy_info('wheel_strategy')
        print(f"\n  Strategy Info:")
        print(f"    Name: {info['name']}")
        print(f"    Version: {info['version']}")
        print(f"    Description: {info['description']}")

        return True
    except Exception as e:
        print(f"✗ Strategy factory test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def run_all_tests():
    """Run all integration tests"""
    print("\n" + "="*70)
    print("V4 IB INTEGRATION TEST SUITE")
    print("="*70)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Testing: IB Gateway Paper Trading Connection")

    results = {}

    # Test 1: Config
    config, success = await test_config_loading()
    results['config'] = success
    if not success:
        print("\n✗ CRITICAL: Configuration failed - cannot continue")
        return

    # Test 2: IB Connection
    ib_conn, success = await test_ib_connection(config)
    results['ib_connection'] = success
    if not success:
        print("\n✗ CRITICAL: IB connection failed - skipping IB-dependent tests")
        # Continue with non-IB tests

    # Test 7: Strategies (don't need IB)
    success = await test_strategies(config)
    results['strategies'] = success

    # IB-dependent tests
    if ib_conn and ib_conn.is_connected:
        # Test 3: Market Data
        results['market_data'] = await test_market_data(ib_conn)

        # Test 4: Order Manager
        results['order_manager'] = await test_order_manager(ib_conn, config)

        # Test 5: Risk Manager
        results['risk_manager'] = await test_risk_manager(ib_conn, config)

        # Test 6: Trade Executor
        results['trade_executor'] = await test_trade_executor(ib_conn, config)

        # Disconnect
        print("\n" + "="*70)
        print("Disconnecting from IB...")
        await ib_conn.disconnect()
        print("✓ Disconnected")
    else:
        print("\n⚠ Skipping IB-dependent tests (no connection)")

    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)

    total = len(results)
    passed = sum(1 for v in results.values() if v)
    failed = total - passed

    print(f"\nTotal Tests: {total}")
    print(f"Passed: {passed} ✓")
    print(f"Failed: {failed} ✗")
    print(f"Success Rate: {(passed/total*100):.1f}%")

    print("\nResults:")
    for test_name, success in results.items():
        status = "✓ PASS" if success else "✗ FAIL"
        print(f"  {test_name}: {status}")

    # Overall verdict
    if passed == total:
        print("\n" + "="*70)
        print("✓ ALL TESTS PASSED")
        print("="*70)
        print("\nV4 system is ready for paper trading!")
        print("Note: Options testing skipped (NYSE closed)")
    elif failed <= 2:
        print("\n" + "="*70)
        print("⚠ SOME TESTS FAILED")
        print("="*70)
        print("\nReview failed tests above. Minor issues may be acceptable.")
    else:
        print("\n" + "="*70)
        print("✗ MULTIPLE TEST FAILURES")
        print("="*70)
        print("\nCritical issues found. Review and fix before trading.")

    print(f"\nCompleted: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("\n" + "="*70 + "\n")


if __name__ == '__main__':
    asyncio.run(run_all_tests())
