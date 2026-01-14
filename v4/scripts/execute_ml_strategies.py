#!/usr/bin/env python3
"""
Execute options strategies based on Phase 5 ML predictions.

Workflow:
    1. Load today's ML predictions from daily_predictions table
    2. For each symbol (SPY, QQQ, IWM):
        a. Load current market data
        b. Route to strategy via StrategyRouter
        c. Log strategy execution to database
    3. Print summary of executions

Usage:
    python v4/scripts/execute_ml_strategies.py [--dry-run]

Args:
    --dry-run: Generate signals but don't execute (for testing)
"""

import sys
import os
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import sqlite3
import argparse
import logging
from datetime import datetime
from typing import Dict, Any, Optional

from v4.config import Config
from v4.strategies.strategy_router import StrategyRouter
from v4.data.strategy_logger import StrategyLogger

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def load_todays_predictions(db_path: str = 'db/sentiment_data.db') -> Dict[str, float]:
    """
    Load today's ML predictions from Phase 5 daily_predictions table.

    Returns:
        {symbol: ml_probability} dict for SPY, QQQ, IWM

    Example:
        >>> predictions = load_todays_predictions()
        >>> print(predictions)
        {'SPY': 0.25, 'QQQ': 0.55, 'IWM': 0.75}
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    query = """
        SELECT
            symbol,
            probabilities
        FROM daily_predictions
        WHERE date = (
            SELECT MAX(date) FROM daily_predictions
        )
        AND symbol IN ('SPY', 'QQQ', 'IWM')
    """

    cursor.execute(query)
    rows = cursor.fetchall()
    conn.close()

    predictions = {symbol: prob for symbol, prob in rows}

    logger.info(f"Loaded {len(predictions)} predictions: {predictions}")
    return predictions


def load_market_data(symbol: str, config: Config) -> Optional[Dict[str, Any]]:
    """
    Load current market data for symbol.

    Args:
        symbol: SPY, QQQ, IWM
        config: Config object

    Returns:
        market_data dict with keys: symbol, price, option_chain, greeks
        or None if load fails

    Note:
        This is a placeholder implementation.
        In production, this will load from IB API or database.
        For Phase 6, returns mock data.
    """
    # Placeholder: Load from IB API or database
    # For Phase 6, return mock data
    logger.warning(f"Using MOCK market data for {symbol} (not implemented yet)")

    mock_prices = {'SPY': 450.0, 'QQQ': 380.0, 'IWM': 190.0}

    return {
        'symbol': symbol,
        'price': mock_prices.get(symbol, 100.0),
        'option_chain': {},  # Empty (uses placeholder methods)
        'greeks': {}
    }


def execute_strategy(
    symbol: str,
    ml_probability: float,
    router: StrategyRouter,
    logger_db: StrategyLogger,
    config: Config,
    dry_run: bool = False
) -> Optional[str]:
    """
    Execute strategy for symbol based on ML probability.

    Args:
        symbol: SPY, QQQ, IWM
        ml_probability: 0.0-1.0
        router: StrategyRouter instance
        logger_db: StrategyLogger instance
        config: Config object
        dry_run: If True, skip execution

    Returns:
        strategy_execution_id if executed, None otherwise

    Example:
        >>> execution_id = execute_strategy(
        ...     symbol='SPY',
        ...     ml_probability=0.55,
        ...     router=router,
        ...     logger_db=logger_db,
        ...     config=config,
        ...     dry_run=False
        ... )
        >>> print(f"Execution ID: {execution_id}")
    """
    # Load market data
    market_data = load_market_data(symbol, config)
    if market_data is None:
        logger.error(f"Failed to load market data for {symbol}")
        return None

    # Route to strategy
    signal = router.route(symbol, ml_probability, market_data)
    if signal is None:
        logger.info(f"No signal generated for {symbol} (prob={ml_probability:.2f})")
        return None

    # Log to database
    if not dry_run:
        legs = signal.trade_signal.metadata.get('legs', [])

        # Determine strategy_type from signal
        action_to_type = {
            'SELL_PUT': 'PUT_SPREAD',
            'SELL_CALL': 'CALL_SPREAD',
            'IRON_CONDOR': 'IRON_CONDOR'
        }
        strategy_type = action_to_type.get(
            signal.trade_signal.action.value,
            'UNKNOWN'
        )

        # Log execution
        execution_id = logger_db.log_strategy_execution(
            execution_date=datetime.now().strftime('%Y-%m-%d'),
            symbol=symbol,
            ml_probability=ml_probability,
            strategy_type=strategy_type,
            oca_group='',  # Empty in Phase 6 (filled in Phase 7)
            legs=legs
        )

        logger.info(f"Logged execution {execution_id} for {symbol} ({strategy_type})")
        return execution_id
    else:
        logger.info(f"DRY RUN: Would log execution for {symbol}")
        return None


def main():
    """Main execution flow."""
    parser = argparse.ArgumentParser(description='Execute ML-based options strategies')
    parser.add_argument('--dry-run', action='store_true', help='Generate signals without executing')
    args = parser.parse_args()

    logger.info("=" * 60)
    logger.info("Starting ML strategy execution")
    logger.info("=" * 60)

    if args.dry_run:
        logger.info("DRY RUN MODE - No executions will be logged")

    # Load config
    config = Config()

    # Initialize router and logger
    router = StrategyRouter(config)
    logger_db = StrategyLogger()

    # Load today's predictions
    predictions = load_todays_predictions()

    if not predictions:
        logger.error("No predictions found for today. Exiting.")
        return

    # Execute strategies for each symbol
    executions = {}
    for symbol, ml_probability in predictions.items():
        execution_id = execute_strategy(
            symbol=symbol,
            ml_probability=ml_probability,
            router=router,
            logger_db=logger_db,
            config=config,
            dry_run=args.dry_run
        )
        executions[symbol] = execution_id

    # Print summary
    logger.info("=" * 60)
    logger.info("Execution Summary")
    logger.info("=" * 60)
    for symbol, execution_id in executions.items():
        status = f"Executed (ID: {execution_id})" if execution_id else "No signal"
        logger.info(f"{symbol}: {status}")
    logger.info("=" * 60)


if __name__ == '__main__':
    main()
