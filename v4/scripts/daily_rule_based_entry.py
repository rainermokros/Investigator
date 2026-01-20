#!/usr/bin/env python3
"""
V4 Daily Rule-Based Strategy Entry

Runs daily at 10:00 AM ET.
Builds all 3 strategies (IC, CS, PS) for each symbol,
selects the one with best net credit, and executes in paper trading.

Architecture:
    V4 (Strategist): Entry at 10:00 AM - Rule-based strategy selection
    V5 (Caretaker): Ongoing monitoring - Decision engine

Usage:
    python v4/scripts/daily_rule_based_entry.py
    python v4/scripts/daily_rule_based_entry.py --dry-run
    python v4/scripts/daily_rule_based_entry.py --symbols SPY,QQQ
    python v4/scripts/daily_rule_based_entry.py --min-credit 1.50
"""

import sys
import os
from pathlib import Path
import time as time_module

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncio
import argparse
from datetime import datetime
from typing import Dict, Any, List, Optional, Set

from v4.config import Config
from v4.utils.nyse_calendar import should_skip_today, wait_until_market_open
from v4.strategies.strategy_builder import StrategyBuilder
from v4.execution.transactional_executor import TransactionalExecutor
from v4.execution.ib_connection import IBConnection
from v4.execution.types import TradeParams
from v4.data.strategy_logger import StrategyLogger
from v4.data.rl_logger import RLExperienceLogger
from v4.utils.logging_setup import get_logger
from v4.utils.db import get_connection, DB_PATH, is_job_complete, get_job_status


# =============================================================================
# Constants
# =============================================================================

# Allowed symbols for trading (whitelist validation)
ALLOWED_SYMBOLS: Set[str] = {'SPY', 'QQQ', 'IWM'}


async def collect_market_state(
    symbol: str,
    ib_conn: IBConnection,
    strategies: Dict[str, Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Collect market state for RL training.

    Args:
        symbol: Underlying symbol (SPY, QQQ, IWM)
        ib_conn: Active IB connection
        strategies: Dictionary of strategies with their credits

    Returns:
        Market state dictionary with price, IV, VIX, and strategy credits
    """
    from ib_async import Stock

    state = {
        'timestamp': datetime.now().isoformat(),
        'symbol': symbol,
        'price': None,
        'iv': None,
        'vix': None
    }

    try:
        # Get underlying price
        stock = Stock(symbol, 'SMART', 'USD')
        await ib_conn.ib.qualifyContractsAsync(stock)
        [ticker] = await ib_conn.ib.reqTickersAsync(stock)

        # Handle None from marketPrice()
        market_price = ticker.marketPrice()
        if market_price is not None and market_price == market_price:  # Check not NaN
            state['price'] = market_price
        else:
            # Fallback to last price if marketPrice is None
            if hasattr(ticker, 'last') and ticker.last is not None:
                state['price'] = ticker.last
            elif hasattr(ticker, 'close') and ticker.close is not None:
                state['price'] = ticker.close

        # Get implied volatility (from option chain if available)
        # Handle None from modelGreeks
        if ticker.modelGreeks and hasattr(ticker.modelGreeks, 'impliedVol'):
            iv = ticker.modelGreeks.impliedVol
            if iv is not None and iv == iv:  # Check not None or NaN
                state['iv'] = iv

    except Exception as e:
        logger = get_logger(__name__)
        logger.warning(f"Failed to get market data for {symbol}: {e}")

    try:
        # Get VIX (CBOE Volatility Index) - NOTE: VIX is an INDEX, not a stock
        # IB provides VIX as an index ticker
        from ib_async import Index
        vix_index = Index('VIX', 'CBOE')
        await ib_conn.ib.qualifyContractsAsync(vix_index)
        [vix_ticker] = await ib_conn.ib.reqTickersAsync(vix_index)

        # Handle None from marketPrice()
        vix_price = vix_ticker.marketPrice()
        if vix_price is not None and vix_price == vix_price:  # Check not NaN
            state['vix'] = vix_price

    except Exception as e:
        logger = get_logger(__name__)
        logger.warning(f"Failed to get VIX index: {e}")

    # Add strategy credits
    state['strategy_credits'] = {
        name: data['credit']
        for name, data in strategies.items()
    }

    # Add time features
    now = datetime.now()
    state['time_features'] = {
        'hour': now.hour,
        'day_of_week': now.weekday(),
        'day_of_month': now.day,
        'month': now.month
    }

    return state


def calc_net_credit(legs: List[Dict[str, Any]]) -> float:
    """
    Calculate net credit for a strategy.

    For SELL legs: add premium (you receive money)
    For BUY legs: subtract premium (you pay money)

    Args:
        legs: List of leg dictionaries from StrategyBuilder

    Returns:
        Net credit (positive = credit received, negative = debit paid)

    Example:
        >>> legs = [
        ...     {'action': 'SELL', 'premium': 2.50},
        ...     {'action': 'BUY', 'premium': 1.00}
        ... ]
        >>> calc_net_credit(legs)
        1.50

    TODO: Consider migrating to Decimal for currency calculations to avoid
    floating-point precision issues. This would require changes throughout
    the execution pipeline (TradeParams, TransactionalExecutor, etc.).
    """
    net_credit = 0.0
    for leg in legs:
        if leg['action'] == 'SELL':
            net_credit += leg['premium']
        else:  # BUY
            net_credit -= leg['premium']
    return net_credit


def validate_symbols(symbols: List[str]) -> List[str]:
    """
    Validate symbols against whitelist.

    Args:
        symbols: List of symbol strings

    Returns:
        List of valid symbols

    Raises:
        ValueError: If any symbol is not in ALLOWED_SYMBOLS
    """
    invalid = [s for s in symbols if s not in ALLOWED_SYMBOLS]

    if invalid:
        raise ValueError(
            f"Invalid symbols: {invalid}. "
            f"Allowed symbols: {sorted(ALLOWED_SYMBOLS)}. "
            f"This restriction prevents accidental trading of unauthorized assets."
        )

    return symbols


def legs_to_trade_params(
    symbol: str,
    legs: List[Dict[str, Any]],
    ml_probability: float = 1.0
) -> List[TradeParams]:
    """
    Convert StrategyBuilder legs to TradeParams.

    Args:
        symbol: Underlying symbol
        legs: List of leg dictionaries from StrategyBuilder
        ml_probability: ML probability (1.0 for rule-based)

    Returns:
        List of TradeParams for execution

    Example:
        >>> legs = [
        ...     {'action': 'SELL', 'right': 'PUT', 'strike': 450, ...},
        ...     {'action': 'BUY', 'right': 'PUT', 'strike': 445, ...}
        ... ]
        >>> params = legs_to_trade_params('SPY', legs)
    """
    from datetime import timedelta

    # GTT expire time: 1 hour from now
    gtt_expire = datetime.now() + timedelta(hours=1)

    trade_params = []
    for leg in legs:
        # Convert action + right to combined format (e.g., 'SELL_PUT', 'BUY_CALL')
        action = f"{leg['action']}_{leg['right']}"

        params = TradeParams(
            symbol=symbol,
            action=action,
            strike=leg['strike'],
            expiration=leg['expiration'],
            dte=leg['dte'],
            premium=leg['premium'],
            quantity=leg.get('quantity', 1),
            order_type='LIMIT',
            limit_price=leg['premium'],  # Use mid-price as limit
            probability=ml_probability,
            time_in_force='GTT',
            gtt_expire_time=gtt_expire
        )
        trade_params.append(params)

    return trade_params


async def process_symbol(
    symbol: str,
    args: argparse.Namespace,
    config: Config,
    ib_conn: IBConnection,
    strategy_logger: StrategyLogger,
    rl_logger: RLExperienceLogger
) -> Dict[str, Any]:
    """
    Build all 3 strategies, select best, and execute.

    Args:
        symbol: SPY, QQQ, or IWM
        args: Command line arguments
        config: Config object
        ib_conn: Active IB connection
        strategy_logger: StrategyLogger instance

    Returns:
        Result dictionary with status, strategy, credits, etc.
    """
    logger = get_logger(__name__)
    builder = StrategyBuilder(config)

    logger.info(f"\n{'='*60}")
    logger.info(f"Processing {symbol}")
    logger.info(f"{'='*60}")

    try:
        # Build all 3 strategies
        logger.info(f"Building Iron Condor for {symbol}...")
        ic_legs = await builder.build_iron_condor(symbol, ib_conn)

        logger.info(f"Building Call Spread for {symbol}...")
        cs_legs = await builder.build_call_spread(symbol, ib_conn)

        logger.info(f"Building Put Spread for {symbol}...")
        ps_legs = await builder.build_put_spread(symbol, ib_conn)

        # Calculate net credits
        strategies = {
            'IRON_CONDOR': {
                'credit': calc_net_credit(ic_legs),
                'legs': ic_legs,
                'num_legs': len(ic_legs)
            },
            'CALL_SPREAD': {
                'credit': calc_net_credit(cs_legs),
                'legs': cs_legs,
                'num_legs': len(cs_legs)
            },
            'PUT_SPREAD': {
                'credit': calc_net_credit(ps_legs),
                'legs': ps_legs,
                'num_legs': len(ps_legs)
            }
        }

        # Log all strategy credits
        logger.info(f"\nStrategy credits for {symbol}:")
        for name, data in strategies.items():
            logger.info(f"  {name}: ${data['credit']:.2f} ({data['num_legs']} legs)")

        # Select best (highest net credit)
        best_name = max(strategies, key=lambda k: strategies[k]['credit'])
        best = strategies[best_name]

        logger.info(f"\nBest strategy: {best_name} (${best['credit']:.2f})")

        # Log entry decision for RL training
        episode_id = f"{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # Collect market state
        market_state = await collect_market_state(symbol, ib_conn, strategies)

        # Prepare available actions (all strategies with their details)
        available_actions = {}
        for name, data in strategies.items():
            available_actions[name] = {
                'credit': data['credit'],
                'num_legs': data['num_legs'],
                'legs_summary': [
                    {
                        'action': leg['action'],
                        'right': leg['right'],
                        'strike': leg['strike'],
                        'premium': leg['premium'],
                        'dte': leg['dte']
                    }
                    for leg in data['legs']
                ]
            }

        # Prepare action taken
        action_taken = {
            'strategy': best_name,
            'credit': best['credit'],
            'num_legs': best['num_legs'],
            'legs': available_actions[best_name]['legs_summary']
        }

        # Log entry decision
        rl_logger.log_entry_decision(
            timestamp=datetime.now(),
            symbol=symbol,
            state=market_state,
            available_actions=available_actions,
            action_taken=action_taken,
            decision_reason='highest_net_credit',
            episode_id=episode_id
        )

        # Apply filters
        if best['credit'] < args.min_credit:
            reason = f'Credit ${best["credit"]:.2f} < minimum ${args.min_credit:.2f}'
            logger.info(f"❌ Rejected: {reason}")
            return {
                'status': 'rejected',
                'reason': reason,
                'symbol': symbol,
                'best_strategy': best_name,
                'best_credit': best['credit']
            }

        # Get margin requirement (if available)
        try:
            margin = await ib_conn.get_margin_requirement(symbol, best['legs'])
            logger.info(f"Margin requirement: ${margin:.2f}")

            if margin > args.max_margin:
                reason = f'Margin ${margin:.2f} > maximum ${args.max_margin:.2f}'
                logger.info(f"❌ Rejected: {reason}")
                return {
                    'status': 'rejected',
                    'reason': reason,
                    'symbol': symbol,
                    'best_strategy': best_name,
                    'best_credit': best['credit'],
                    'margin': margin
                }
        except Exception as e:
            logger.warning(f"Could not get margin requirement: {e}")
            margin = None

        # Dry run - don't execute
        if args.dry_run:
            logger.info(f"🔍 DRY RUN: Would execute {best_name} for {symbol}")
            logger.info(f"   Legs: {len(best['legs'])}")
            for i, leg in enumerate(best['legs'], 1):
                logger.info(
                    f"     {i}. {leg['action']} {leg['right']} ${leg['strike']} "
                    f"@ ${leg['premium']:.2f}"
                )
            return {
                'status': 'dry_run',
                'symbol': symbol,
                'strategy': best_name,
                'credit': best['credit'],
                'margin': margin,
                'legs': best['legs']
            }

        # Execute in paper trading
        logger.info(f"🚀 Executing {best_name} for {symbol}...")

        # Convert legs to TradeParams
        trade_params = legs_to_trade_params(symbol, best['legs'], ml_probability=1.0)

        # Execute atomically
        executor = TransactionalExecutor(ib_conn, config)
        result = await executor.execute_multi_leg_trade(trade_params)

        if result.success:
            logger.info(f"✓ Execution successful!")
            logger.info(f"   OCA Group: {result.oca_group}")
            logger.info(f"   Filled legs: {result.filled_legs}")
            logger.info(f"   Atomic: {result.atomic}")

            # Log to database
            execution_id = strategy_logger.log_strategy_execution(
                execution_date=datetime.now().strftime('%Y-%m-%d'),
                symbol=symbol,
                ml_probability=1.0,  # Rule-based (not ML)
                strategy_type=best_name,
                oca_group=result.oca_group,
                legs=best['legs']
            )

            logger.info(f"   Database ID: {execution_id}")

            # Link execution to episode for RL training
            rl_logger.link_execution_to_episode(episode_id, execution_id)

            return {
                'status': 'executed',
                'symbol': symbol,
                'strategy': best_name,
                'credit': best['credit'],
                'margin': margin,
                'oca_group': result.oca_group,
                'execution_id': execution_id,
                'filled_legs': result.filled_legs,
                'atomic': result.atomic
            }
        else:
            logger.error(f"❌ Execution failed: {result.message}")
            return {
                'status': 'failed',
                'symbol': symbol,
                'strategy': best_name,
                'error': result.message,
                'errors': result.errors
            }

    except Exception as e:
        logger.error(f"❌ Error processing {symbol}: {e}")
        return {
            'status': 'error',
            'symbol': symbol,
            'error': str(e)
        }


def print_summary(results: Dict[str, Dict[str, Any]], start_time: datetime):
    """
    Print execution summary.

    Args:
        results: Dictionary of symbol -> result
        start_time: Script start time
    """
    logger = get_logger(__name__)
    elapsed = (datetime.now() - start_time).total_seconds()

    logger.info(f"\n{'='*70}")
    logger.info(f"EXECUTION SUMMARY")
    logger.info(f"{'='*70}")

    executed = rejected = dry_run = errors = 0

    for symbol, result in results.items():
        status = result.get('status', 'unknown')

        if status == 'executed':
            executed += 1
            logger.info(
                f"✓ {symbol}: {result['strategy']} "
                f"(${result['credit']:.2f}, OCA={result['oca_group']})"
            )
        elif status == 'rejected':
            rejected += 1
            logger.info(f"✗ {symbol}: Rejected - {result['reason']}")
        elif status == 'dry_run':
            dry_run += 1
            logger.info(
                f"🔍 {symbol}: {result['strategy']} "
                f"(${result['credit']:.2f}) [DRY RUN]"
            )
        elif status == 'failed':
            errors += 1
            logger.info(f"❌ {symbol}: Failed - {result.get('error', 'Unknown error')}")
        else:
            errors += 1
            logger.info(f"❓ {symbol}: {status}")

    logger.info(f"{'='*70}")
    logger.info(f"Total: {executed} executed, {rejected} rejected, {dry_run} dry run, {errors} errors")
    logger.info(f"Elapsed time: {elapsed:.1f} seconds")
    logger.info(f"{'='*70}")


async def main():
    """Main execution flow."""
    start_time = datetime.now()

    # Parse arguments
    parser = argparse.ArgumentParser(
        description='V4 Daily Rule-Based Strategy Entry (10:00 AM ET)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                              # Execute for all symbols
  %(prog)s --dry-run                    # Dry run (no execution)
  %(prog)s --symbols SPY,QQQ            # Only SPY and QQQ
  %(prog)s --min-credit 1.50            # Require $1.50 minimum credit
  %(prog)s --max-margin 800             # Max $800 margin per trade
        """
    )
    parser.add_argument(
        '--symbols',
        default='SPY,QQQ,IWM',
        help='Comma-separated symbols (default: SPY,QQQ,IWM)'
    )
    parser.add_argument(
        '--min-credit',
        type=float,
        default=1.00,
        help='Minimum net credit to execute (default: $1.00)'
    )
    parser.add_argument(
        '--max-margin',
        type=float,
        default=1000.00,
        help='Maximum margin per trade (default: $1000)'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Build strategies but don\'t execute (for testing)'
    )
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable detailed logging'
    )
    args = parser.parse_args()

    # Initialize
    config = Config()
    logger = get_logger(__name__)

    # Set logging level
    if args.verbose:
        import logging
        logging.getLogger().setLevel(logging.DEBUG)

    logger.info("="*70)
    logger.info("V4 Daily Rule-Based Strategy Entry")
    logger.info("="*70)
    logger.info(f"Start time: {start_time.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    logger.info(f"Symbols: {args.symbols}")
    logger.info(f"Minimum credit: ${args.min_credit:.2f}")
    logger.info(f"Maximum margin: ${args.max_margin:.2f}")
    logger.info(f"Target run time: 10:00 AM ET")

    if args.dry_run:
        logger.info("⚠️  DRY RUN MODE - No orders will be executed")
    else:
        logger.info("⚠️  PAPER TRADING MODE - Real orders in paper trading account")

    logger.info("="*70)

    # Check if today is a trading day
    should_skip, skip_reason = should_skip_today()
    if should_skip:
        logger.warning(f"⚠️  SKIP: {skip_reason} - Not a trading day")
        logger.info("Exiting...")
        return

    # Wait until 10:00 AM ET
    logger.info("="*70)
    logger.info("WAIT LOGIC: Waiting until 10:00 AM ET...")
    logger.info("="*70)

    wait_time = wait_until_market_open(10, 0)
    if wait_time.total_seconds() > 0:
        wait_seconds = int(wait_time.total_seconds())
        wait_minutes = wait_seconds // 60
        logger.info(f"Current time is before 10:00 AM ET")
        logger.info(f"Waiting {wait_minutes} minutes ({wait_seconds} seconds)...")
        await asyncio.sleep(wait_seconds)
        logger.info("✓ Reached 10:00 AM ET")
    else:
        logger.info("✓ Already past 10:00 AM ET, proceeding immediately")

    # HEALTH CHECK: Verify sufficient option data exists from fetch_snapshots
    logger.info("="*70)
    logger.info("HEALTH CHECK: Verifying option data availability")
    logger.info("="*70)

    # COORDINATION CHECK: Verify fetch_daily_option_snapshots has completed
    # This prevents race conditions where we read incomplete data
    today = datetime.now().date().isoformat()

    logger.info(f"Checking if fetch_daily_option_snapshots completed for {today}...")

    fetch_status = get_job_status('fetch_daily_option_snapshots', today)

    if fetch_status:
        # Job has completed - verify it's recent
        completed_at = datetime.fromisoformat(fetch_status['completed_at'])
        age_minutes = (datetime.now() - completed_at).total_seconds() / 60

        logger.info(f"✓ Fetch job completed at {completed_at.strftime('%H:%M:%S')} ({age_minutes:.1f} minutes ago)")
        logger.info(f"  Records captured: {fetch_status['record_count']}")

        if age_minutes > 30:
            logger.warning(f"⚠️  Fetch completion is old ({age_minutes:.1f} minutes)")
            logger.warning(f"   This might be stale data from yesterday")
            logger.warning(f"   Consider re-running fetch_daily_option_snapshots")
    else:
        logger.error("="*70)
        logger.error("❌ COORDINATION CHECK FAILED")
        logger.error(f"   fetch_daily_option_snapshots has NOT completed for {today}")
        logger.error("   This script requires fresh option data to build strategies")
        logger.error("")
        logger.error("   Possible causes:")
        logger.error("   - fetch_daily_option_snapshots hasn't run yet")
        logger.error("   - fetch_daily_option_snapshots failed or crashed")
        logger.error("   - fetch_daily_option_snapshots is still running")
        logger.error("")
        logger.error("   Action required:")
        logger.error("   - Check logs: v5/logs/data_refresh.log")
        logger.error("   - Manually run: python v5/scripts/fetch_daily_option_snapshots.py")
        logger.error("="*70)
        logger.error("Exiting without executing trades...")
        return

    logger.info("✓ COORDINATION CHECK PASSED: Fetch job completed recently")
    logger.info("="*70)

    # Now check actual data counts
    conn = get_connection(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT COUNT(*), COUNT(DISTINCT symbol)
        FROM option_snapshots
        WHERE snapshot_date = ?
    """, (today,))

    total_count, symbol_count = cursor.fetchone()
    conn.close()

    MIN_CONTRACTS = 200  # Minimum contracts needed for strategy building
    MIN_SYMBOLS = 2      # Minimum symbols with data

    logger.info(f"Today's option data: {total_count} contracts across {symbol_count} symbols")
    logger.info(f"Minimum required: {MIN_CONTRACTS} contracts across {MIN_SYMBOLS} symbols")

    if total_count < MIN_CONTRACTS or symbol_count < MIN_SYMBOLS:
        logger.error("="*70)
        logger.error("❌ HEALTH CHECK FAILED: Insufficient option data")
        logger.error(f"   Found: {total_count} contracts across {symbol_count} symbols")
        logger.error(f"   Required: {MIN_CONTRACTS} contracts across {MIN_SYMBOLS} symbols")
        logger.error("   This indicates fetch_snapshots failed or had major issues")
        logger.error("   Impact: CANNOT build valid strategies")
        logger.error("   Action: Skipping trade execution to prevent invalid strategies")
        logger.error("="*70)
        logger.error("Exiting without executing trades...")
        return

    logger.info("✓ HEALTH CHECK PASSED: Sufficient option data available")
    logger.info("="*70)

    # Connect to IB
    ib_conn = IBConnection(config, client_id=102)  # Fixed ID for rule-based entry
    logger.info("Connecting to IB Gateway (paper trading)...")

    if not await ib_conn.connect():
        logger.error("Failed to connect to IB Gateway")
        logger.error("Please ensure IB Gateway is running on port 4002")
        return

    logger.info(f"✓ Connected to {ib_conn.host}:{ib_conn.port}")

    # Initialize strategy logger
    strategy_logger = StrategyLogger()

    # Initialize RL experience logger
    rl_logger = RLExperienceLogger()
    logger.info("✓ RL experience logger initialized")

    # Validate symbols (whitelist check)
    try:
        symbols = [s.strip().upper() for s in args.symbols.split(',')]
        symbols = validate_symbols(symbols)
        logger.info(f"Validated symbols: {symbols}")
    except ValueError as e:
        logger.error(f"Symbol validation failed: {e}")
        return

    results = {}

    for symbol in symbols:
        result = await process_symbol(symbol, args, config, ib_conn, strategy_logger, rl_logger)
        results[symbol] = result

        # Small delay between symbols
        if symbol != symbols[-1]:
            await asyncio.sleep(1)

    # Disconnect
    await ib_conn.disconnect()
    logger.info("Disconnected from IB Gateway")

    # Print summary
    print_summary(results, start_time)

    logger.info("✓ Script complete")


if __name__ == '__main__':
    asyncio.run(main())
