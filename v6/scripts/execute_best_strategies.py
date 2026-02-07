#!/usr/bin/env python3
"""
Execute Best Strategies - Using v6 EntryWorkflow Infrastructure

Analyzes ALL strategy types (Iron Condor, Call Spreads, Put Spreads) and
executes the BEST one for each symbol based on score (return/risk).

Uses StrategySelector to find best opportunities, then executes via
EntryWorkflow with proper risk checks and DecisionEngine.

Strategy Types Analyzed:
- Iron Condor (neutral market)
- Bull Put Spread (bullish market)
- Bear Call Spread (bearish market)

The best strategy (highest score) for each symbol is executed automatically.

Proper v6 Infrastructure:
- StrategySelector: Analyzes and scores ALL strategy types
- StrategyBuilderFactory: Returns appropriate builder for strategy type
- EntryWorkflow: Proper execution with risk checks
- DecisionEngine: 12-priority decision rules
- OrderExecutionEngine: Order placement
- StrategyRepository: Persistence

Schedule: 10:00 AM (after strategy analysis at 9:45)
Usage:
    PYTHONPATH=/home/bigballs/project/bot/v6/src python scripts/execute_best_strategies.py
    PYTHONPATH=/home/bigballs/project/bot/v6/src python scripts/execute_best_strategies.py --dry-run
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from v6.strategy_builder.strategy_selector import StrategySelector
from v6.strategy_builder.decision_engine.engine import DecisionEngine
from v6.strategy_builder.repository import StrategyRepository
from v6.risk_manager.trading_workflows.entry import EntryWorkflow
from v6.risk_manager.trading_workflows.regime_sizing import RegimeAwarePositionSizer
from v6.system_monitor.execution_engine.engine import OrderExecutionEngine
from v6.utils.ib_connection import IBConnectionManager
from v6.system_monitor.alert_system.manager import AlertManager
from v6.data.underlying_price import UnderlyingPriceService
from v6.config.client_id_registry import ClientIDRegistry
from v6.system_monitor.data.scheduler_config import SchedulerConfigTable


async def initialize_entry_workflow(
    dry_run: bool = False,
) -> tuple[EntryWorkflow, UnderlyingPriceService]:
    """
    Initialize EntryWorkflow with all required dependencies.

    Args:
        dry_run: If True, simulate orders without placing them

    Returns:
        Tuple of (EntryWorkflow, UnderlyingPriceService)
    """
    logger.info("Initializing EntryWorkflow...")

    # 1. Get client ID from registry
    registry = ClientIDRegistry()
    client_id = registry.get_client_id("execute_best_strategies")

    # 2. IB Connection
    ib_conn = IBConnectionManager(
        host="127.0.0.1",
        port=4002,
        client_id=client_id,
    )
    await ib_conn.connect()
    logger.success(f"✓ IB Connected (client_id={client_id})")

    # 2. Decision Engine
    decision_engine = DecisionEngine()
    logger.success("✓ DecisionEngine initialized")

    # 3. Alert Manager (optional but recommended)
    try:
        alert_manager = AlertManager()
        await alert_manager.initialize()
        decision_engine.alert_manager = alert_manager
        logger.success("✓ AlertManager initialized")
    except Exception as e:
        logger.warning(f"Could not initialize AlertManager: {e}")
        logger.info("Continuing without alerts...")
        alert_manager = None

    # 4. Order Execution Engine
    execution_engine = OrderExecutionEngine(
        ib_conn=ib_conn,
        dry_run=dry_run,
    )
    logger.success(f"✓ OrderExecutionEngine initialized (dry_run={dry_run})")

    # 5. Strategy Repository
    strategy_repo = StrategyRepository()
    logger.success("✓ StrategyRepository initialized")

    # 6. Entry Workflow (uses StrategyBuilderFactory internally)
    # 6a. Regime-Aware Position Sizer (for dynamic position sizing based on market regime)
    regime_sizer = RegimeAwarePositionSizer()
    logger.success("✓ RegimeAwarePositionSizer initialized (high_vol=0.5x, crash=0.25x)")

    entry_workflow = EntryWorkflow(
        decision_engine=decision_engine,
        execution_engine=execution_engine,
        strategy_repo=strategy_repo,
        max_portfolio_delta=0.3,  # 30 delta limit
        max_positions_per_symbol=5,
        regime_sizer=regime_sizer,  # Enable regime-based position sizing
    )
    logger.success("✓ EntryWorkflow initialized (uses StrategyBuilderFactory + regime sizing)")

    # 7. Price Service (for consistent underlying pricing)
    price_service = UnderlyingPriceService(ib_conn=ib_conn)
    logger.success("✓ UnderlyingPriceService initialized")

    return entry_workflow, price_service


async def execute_symbol_strategy(
    entry_workflow: EntryWorkflow,
    price_service: UnderlyingPriceService,
    selector: StrategySelector,
    symbol: str,
    dry_run: bool = False,
    min_score: float = 70.0
) -> dict:
    """
    Analyze and execute best strategy for symbol.

    Args:
        entry_workflow: Initialized EntryWorkflow
        price_service: UnderlyingPriceService for consistent pricing
        selector: StrategySelector instance
        symbol: Underlying symbol
        dry_run: Simulate without real orders
        min_score: Minimum score to execute

    Returns:
        dict: Execution results
    """
    logger.info(f"\n{'='*80}")
    logger.info(f"EXECUTING STRATEGY FOR {symbol}")
    logger.info(f"{'='*80}")

    try:
        # Get best strategy
        analyses = await selector.analyze_all_strategies(
            symbol=symbol,
            quantity=1,
            target_dte=45,
            use_smart_lookup=True
        )

        if not analyses:
            logger.warning(f"No strategies available for {symbol}")
            return {
                'symbol': symbol,
                'success': False,
                'reason': 'No strategies built'
            }

        # Find best strategy
        best = max(analyses, key=lambda a: a.score)

        logger.info(f"Best strategy: {best.strategy_name}")
        logger.info(f"Score: {best.score:.1f}/100")
        logger.info(f"Credit: ${best.credit:.2f}")
        logger.info(f"Max risk: ${best.max_risk:.2f}")
        logger.info(f"Probability of success: {best.probability_of_success:.1f}%")

        # Check if meets threshold
        if best.score < min_score:
            logger.warning(f"Score {best.score:.1f} below threshold {min_score}")
            logger.info(f"Skipping execution for {symbol}")
            return {
                'symbol': symbol,
                'success': False,
                'reason': f'Score {best.score:.1f} < {min_score}',
                'best_strategy': best.strategy_name,
                'score': best.score
            }

        # Get underlying price from centralized service
        try:
            underlying_price = await price_service.get_price(symbol)
            logger.info(f"Current {symbol} price: ${underlying_price:.2f}")
        except ValueError as e:
            logger.error(f"Could not fetch valid price for {symbol}: {e}")
            return {
                'symbol': symbol,
                'success': False,
                'reason': f'Could not fetch underlying price: {e}',
                'best_strategy': best.strategy_name,
                'score': best.score
            }

        # Evaluate entry signal with portfolio constraints
        # Note: IV Rank and VIX are logged but NOT filtered (removed per user decision)
        market_data = {
            "iv_rank": best.iv_rank,
            "vix": 0,  # Not currently tracked in StrategySelector
            "underlying_price": underlying_price,
            "portfolio_delta": 0.0,  # Would need to fetch from portfolio tracker
            "position_count": 0,  # Would need to fetch from position tracker
        }

        should_enter = await entry_workflow.evaluate_entry_signal(
            symbol=symbol,
            market_data=market_data,
        )

        if not should_enter:
            logger.info(f"Entry signal blocked for {symbol}: portfolio constraints")
            return {
                'symbol': symbol,
                'success': False,
                'reason': 'Entry signal blocked by portfolio constraints',
                'best_strategy': best.strategy_name,
                'score': best.score
            }

        # Verify strike freshness against live IBKR data
        try:
            is_fresh = await entry_workflow.verify_strike_freshness(
                symbol=symbol,
                stored_price=underlying_price,
                ib_conn=entry_workflow.execution_engine.ib_conn
            )

            if not is_fresh:
                logger.warning(f"Stale data detected for {symbol}, skipping execution")
                return {
                    'symbol': symbol,
                    'success': False,
                    'reason': 'Stale data: live price differs by >0.5%',
                    'best_strategy': best.strategy_name,
                    'score': best.score
                }
        except ValueError as e:
            logger.error(f"Price verification failed for {symbol}: {e}")
            return {
                'symbol': symbol,
                'success': False,
                'reason': f'Price verification failed: {e}',
                'best_strategy': best.strategy_name,
                'score': best.score
            }

        # Execute entry
        logger.info(f"\nExecuting {best.strategy_name} for {symbol}...")
        execution = await entry_workflow.execute_entry(
            symbol=symbol,
            strategy_type=best.strategy.strategy_type,
            params={
                'underlying_price': underlying_price,
                'dte': 45,
                'quantity': 1,
            }
        )

        if execution and execution.status != 'failed':
            logger.success(f"✓ Successfully executed {best.strategy_name} for {symbol}")
            logger.info(f"Execution ID: {execution.execution_id}")

            # Show legs
            for leg in execution.legs:
                logger.info(f"  {leg.action.value} {leg.right} ${leg.strike} x{leg.quantity}")

            return {
                'symbol': symbol,
                'success': True,
                'strategy': best.strategy_name,
                'score': best.score,
                'credit': best.credit,
                'execution_id': execution.execution_id,
                'status': execution.status,
            }
        else:
            logger.error(f"✗ Execution failed for {symbol}")
            return {
                'symbol': symbol,
                'success': False,
                'reason': execution.status if execution else 'Unknown error',
                'best_strategy': best.strategy_name,
                'score': best.score
            }

    except Exception as e:
        logger.error(f"Failed to execute strategy for {symbol}: {e}")
        import traceback
        traceback.print_exc()

        return {
            'symbol': symbol,
            'success': False,
            'reason': str(e)
        }


async def main(dry_run: bool = False):
    """Execute best strategies for all symbols."""

    logger.info("=" * 80)
    logger.info("EXECUTE BEST STRATEGIES - v6 EntryWorkflow Infrastructure")
    logger.info("=" * 80)
    logger.info(f"Time: {datetime.now()}")
    logger.info(f"Mode: {'DRY RUN (simulation)' if dry_run else 'LIVE TRADING'}")
    logger.info("")

    # Initialize
    entry_workflow = None
    price_service = None

    try:
        entry_workflow, price_service = await initialize_entry_workflow(dry_run=dry_run)
        selector = StrategySelector()
    except Exception as e:
        logger.error(f"Failed to initialize: {e}")
        import traceback
        traceback.print_exc()
        return 1

    symbols = ["SPY", "QQQ", "IWM"]
    results = []

    for symbol in symbols:
        result = await execute_symbol_strategy(
            entry_workflow=entry_workflow,
            price_service=price_service,
            selector=selector,
            symbol=symbol,
            dry_run=dry_run,
            min_score=70.0
        )
        results.append(result)

    # Cleanup
    try:
        if price_service:
            await price_service.close()
        if entry_workflow and entry_workflow.execution_engine.ib_conn:
            if entry_workflow.execution_engine.ib_conn.is_connected:
                await entry_workflow.execution_engine.ib_conn.disconnect()
        logger.info("✓ Disconnected from IB")
    except Exception as e:
        logger.warning(f"Error during cleanup: {e}")

    # Summary
    logger.info("\n" + "=" * 80)
    logger.info("EXECUTION SUMMARY")
    logger.info("=" * 80)

    successful = [r for r in results if r['success']]
    failed = [r for r in results if not r['success']]

    logger.info(f"\n✓ Successfully executed: {len(successful)}/{len(symbols)}")

    for result in successful:
        logger.info(f"  {result['symbol']}: {result['strategy']} (Score: {result['score']:.1f}, Exec ID: {result.get('execution_id', 'N/A')})")

    if failed:
        logger.warning(f"\n✗ Skipped: {len(failed)}/{len(symbols)}")
        for result in failed:
            logger.warning(f"  {result['symbol']}: {result.get('reason', 'Unknown')}")

    logger.info(f"\nTotal credits: ${sum(r.get('credit', 0) for r in successful):.2f}")
    logger.success("\n" + "=" * 80)
    logger.success("EXECUTION COMPLETE")
    logger.success("=" * 80)

    # Write completion marker for scheduler dependency tracking
    try:
        config_table = SchedulerConfigTable()
        completion_data = {
            "task_name": "execute_best_strategies",
            "status": "success" if len(successful) > 0 else "partial",
            "executed_at": datetime.now(),
            "symbols_executed": len(successful),
            "symbols_skipped": len(failed),
            "total_credits": sum(r.get('credit', 0) for r in successful),
        }

        # Write to scheduler_jobs completion marker table
        import polars as pl
        from deltalake import write_deltalake

        completion_path = Path("data/lake/scheduler_config/completions")
        completion_path.mkdir(parents=True, exist_ok=True)

        completion_df = pl.DataFrame([completion_data])
        write_deltalake(
            str(completion_path),
            completion_df,
            mode="append",
        )

        logger.info("Completion marker written")

    except Exception as e:
        logger.warning(f"Failed to write completion marker: {e}")

    return 0 if len(successful) > 0 else 1


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Execute best options strategies")
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Simulate orders without placing them (default: False)'
    )
    parser.add_argument(
        '--min-score',
        type=float,
        default=70.0,
        help='Minimum strategy score to execute (default: 70.0)'
    )

    args = parser.parse_args()

    exit_code = asyncio.run(main(dry_run=args.dry_run))
    sys.exit(exit_code)
