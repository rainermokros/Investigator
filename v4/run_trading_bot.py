#!/usr/bin/env python3
"""
V4 Trading Bot - Main Execution Script

Automated options trading using V4 architecture with clean separation of concerns.

Usage:
    # Run with wheel strategy on QQQ (default)
    python3 v4/run_trading_bot.py

    # Run with specific symbol
    python3 v4/run_trading_bot.py --symbol SPY
    python3 v4/run_trading_bot.py --symbol QQQ
    python3 v4/run_trading_bot.py --symbol IWM

    # Run with all ETFs
    python3 v4/run_trading_bot.py --symbol all

    # Run with specific strategy
    python3 v4/run_trading_bot.py --strategy wheel
    python3 v4/run_trading_bot.py --strategy binary
    python3 v4/run_trading_bot.py --strategy cluster

    # Dry run (no actual trading)
    python3 v4/run_trading_bot.py --dry-run

    # Verbose output
    python3 v4/run_trading_bot.py --verbose
"""

import asyncio
import sys
import argparse
from pathlib import Path
from datetime import datetime
from typing import Optional

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from v4.config.loader import load_config
from v4.execution.ib_connection import IBConnection
from v4.execution.executor import TradeExecutor
from v4.strategies import StrategyFactory
from v4.utils.logging_setup import setup_logging, get_logger
from v4.data.market_data import MarketDataHandler


class TradingBot:
    """
    V4 Trading Bot - Main orchestration class.

    Coordinates:
    - IB connection
    - Market data fetching
    - Strategy signal generation
    - Trade execution with risk checks
    """

    def __init__(
        self,
        symbols: list = None,
        strategy_name: str = 'wheel_strategy',
        dry_run: bool = False,
        verbose: bool = False
    ):
        self.symbols = symbols or ['QQQ']
        self.strategy_name = strategy_name
        self.dry_run = dry_run
        self.verbose = verbose

        # Setup logging
        log_level = "DEBUG" if verbose else "INFO"
        setup_logging(log_level=log_level)
        self.logger = get_logger(__name__)

        # Load configuration
        self.config = load_config()

        # Initialize components
        self.ib_conn: Optional[IBConnection] = None
        self.executor: Optional[TradeExecutor] = None
        self.strategy = None
        self.market_data_handler: Optional[MarketDataHandler] = None

    async def initialize(self) -> bool:
        """Initialize all components."""
        try:
            self.logger.info("="*70)
            self.logger.info("V4 TRADING BOT STARTING")
            self.logger.info("="*70)
            self.logger.info(f"Strategy: {self.strategy_name}")
            self.logger.info(f"Symbols: {', '.join(self.symbols)}")
            self.logger.info(f"Mode: {'DRY RUN' if self.dry_run else 'LIVE'}")
            self.logger.info(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

            # 1. Connect to IB
            self.logger.info("\n1. Connecting to IB Gateway...")
            self.ib_conn = IBConnection(self.config)
            success = await self.ib_conn.connect()

            if not success:
                self.logger.error("Failed to connect to IB")
                return False

            self.logger.info(f"✓ Connected (Account: {self.ib_conn.account})")

            # 2. Initialize market data handler
            self.logger.info("\n2. Initializing market data handler...")
            self.market_data_handler = MarketDataHandler(self.ib_conn, self.config)
            self.logger.info("✓ Market data handler ready")

            # 3. Create executor
            self.logger.info("\n3. Initializing trade executor...")
            self.executor = TradeExecutor(self.ib_conn, self.config)
            self.logger.info("✓ Trade executor ready")

            # 4. Create strategy
            self.logger.info(f"\n4. Creating {self.strategy_name} strategy...")
            factory = StrategyFactory(self.config)
            self.strategy = factory.create(self.strategy_name)
            self.logger.info(f"✓ Strategy: {self.strategy.name}")
            self.logger.info(f"  Description: {self.strategy.description}")

            return True

        except Exception as e:
            self.logger.error(f"Initialization failed: {e}")
            import traceback
            traceback.print_exc()
            return False

    async def run(self) -> None:
        """Main trading loop."""
        try:
            if not await self.initialize():
                self.logger.error("Initialization failed - exiting")
                return

            # Get current positions (once, for all symbols)
            positions = self.ib_conn.ib.positions()
            self.logger.info(f"\nCurrent Positions: {len(positions)}")

            for pos in positions:
                if hasattr(pos.contract, 'symbol'):
                    self.logger.info(
                        f"  {pos.contract.symbol}: {pos.position} "
                        f"@ ${pos.avgCost:.2f}"
                    )

            # Collect all signals from all symbols
            all_signals = []

            for symbol in self.symbols:
                self.logger.info("\n" + "="*70)
                self.logger.info(f"MARKET ANALYSIS - {symbol}")
                self.logger.info("="*70)

                # Get current market data
                self.logger.info(f"\nFetching market data for {symbol}...")
                market_data = await self._fetch_market_data(symbol)

                if not market_data:
                    self.logger.warning(f"Failed to fetch market data for {symbol}")
                    continue

                self.logger.info(f"  {symbol} Price: ${market_data['price']:.2f}")

                # Generate trading signals
                self.logger.info("\n" + "="*70)
                self.logger.info(f"SIGNAL GENERATION - {symbol}")
                self.logger.info("="*70)

                signals = self.strategy.analyze(market_data, positions)

                self.logger.info(f"\nGenerated {len(signals)} signals:")

                if not signals:
                    self.logger.info(f"  No trading signals for {symbol}")
                    continue

                for i, signal in enumerate(signals, 1):
                    self.logger.info(f"\n  Signal {i}:")
                    self.logger.info(f"    Type: {signal.signal_type.value}")
                    self.logger.info(f"    Symbol: {signal.symbol}")
                    self.logger.info(f"    Confidence: {signal.confidence:.2f}")
                    self.logger.info(f"    Reason: {signal.reason}")

                    if signal.trade_signal:
                        ts = signal.trade_signal
                        self.logger.info(f"    Action: {ts.action.value}")
                        self.logger.info(f"    Strike: ${ts.strike}")
                        self.logger.info(f"    Expiration: {ts.expiration} ({ts.dte} DTE)")
                        self.logger.info(f"    Premium: ${ts.premium:.2f}")
                        self.logger.info(f"    Quantity: {ts.quantity}")

                all_signals.extend(signals)

            # Summary of all signals
            self.logger.info("\n" + "="*70)
            self.logger.info("SIGNAL SUMMARY")
            self.logger.info("="*70)
            self.logger.info(f"Total signals generated: {len(all_signals)}")

            if not all_signals:
                self.logger.info("  No trading signals - market conditions not met for any symbol")
                return

            # Execute trades
            if self.dry_run:
                self.logger.info("\n" + "="*70)
                self.logger.info("DRY RUN MODE - NO TRADES EXECUTED")
                self.logger.info("="*70)
                return

            self.logger.info("\n" + "="*70)
            self.logger.info("EXECUTING TRADES")
            self.logger.info("="*70)

            for signal in all_signals:
                if signal.trade_signal:
                    await self._execute_signal(signal)

            self.logger.info("\n" + "="*70)
            self.logger.info("TRADING COMPLETE")
            self.logger.info("="*70)

        except Exception as e:
            self.logger.error(f"Trading failed: {e}")
            import traceback
            traceback.print_exc()

        finally:
            # Cleanup
            if self.ib_conn:
                self.logger.info("\nDisconnecting from IB...")
                await self.ib_conn.disconnect()
                self.logger.info("✓ Disconnected")

    async def _fetch_market_data(self, symbol: str) -> Optional[dict]:
        """Fetch market data for symbol."""
        try:
            # Get current price
            from ib_async import Stock

            contract = Stock(symbol, 'SMART', 'USD')

            # Use reqContractDetails to get the conId (async friendly)
            details_list = await self.ib_conn.ib.reqContractDetailsAsync(contract)
            if details_list:
                contract = details_list[0].contract

            # Now request market data
            self.ib_conn.ib.reqMarketDataType(1)  # Live data
            ticker = self.ib_conn.ib.reqMktData(contract, '', False, False)
            await asyncio.sleep(2)  # Wait for data to arrive

            if not ticker or ticker.marketPrice() == 0:
                self.logger.warning(f"No market price data for {symbol}")
                return None

            price = ticker.marketPrice()

            # Calculate quality score (simplified)
            quality_score = 75  # Default score

            # Create market data dict
            market_data = {
                'symbol': symbol,
                'price': price,
                'quality_score': quality_score,
                'timestamp': datetime.now(),
                'option_chain': {}  # Would be populated with real option data
            }

            return market_data

        except Exception as e:
            self.logger.error(f"Error fetching market data: {e}")
            return None

    async def _execute_signal(self, signal) -> None:
        """Execute a trading signal."""
        try:
            self.logger.info(f"\nExecuting signal: {signal.signal_type.value}")

            # Use executor to trade
            from v4.execution.executor import TradeParams

            params = TradeParams(
                symbol=signal.trade_signal.symbol,
                action=signal.trade_signal.action.value,
                strike=signal.trade_signal.strike,
                expiration=signal.trade_signal.expiration,
                dte=signal.trade_signal.dte,
                premium=signal.trade_signal.premium,
                quantity=signal.trade_signal.quantity
            )

            result = await self.executor.execute_trade(params)

            if result.success:
                self.logger.info(f"✓ Trade executed successfully")
                self.logger.info(f"  Order ID: {result.order_id}")
                self.logger.info(f"  Trade ID: {result.trade_id}")
            else:
                self.logger.warning(f"✗ Trade execution failed: {result.message}")

        except Exception as e:
            self.logger.error(f"Error executing signal: {e}")


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='V4 Trading Bot - Automated Options Trading for SPY, QQQ, IWM'
    )

    parser.add_argument(
        '--symbol',
        type=str,
        default='QQQ',
        help='Symbol to trade (SPY, QQQ, IWM, or all) (default: QQQ)'
    )

    parser.add_argument(
        '--strategy',
        type=str,
        default='wheel',
        choices=['wheel', 'binary', 'cluster'],
        help='Trading strategy to use (default: wheel)'
    )

    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Dry run mode - no actual trades'
    )

    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Verbose output'
    )

    args = parser.parse_args()

    # Normalize symbols
    if args.symbol.upper() == 'ALL':
        symbols = ['SPY', 'QQQ', 'IWM']
    else:
        symbols = [args.symbol.upper()]

    # Validate symbol
    valid_symbols = ['SPY', 'QQQ', 'IWM']
    for sym in symbols:
        if sym not in valid_symbols:
            print(f"Error: Invalid symbol '{sym}'. Valid symbols: {', '.join(valid_symbols)}")
            sys.exit(1)

    # Normalize strategy name
    strategy_map = {
        'wheel': 'wheel_strategy',
        'binary': 'binary_prediction_strategy',
        'cluster': 'cluster_strategy'
    }
    strategy_name = strategy_map[args.strategy]

    # Create and run bot
    bot = TradingBot(
        symbols=symbols,
        strategy_name=strategy_name,
        dry_run=args.dry_run,
        verbose=args.verbose
    )

    await bot.run()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
