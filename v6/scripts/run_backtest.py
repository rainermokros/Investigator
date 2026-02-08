#!/usr/bin/env python3
"""
Backtesting CLI Script

Command-line interface for running options strategy backtests.
Supports multiple strategies, slippage models, and output formats.

Usage:
    python v6/scripts/run_backtest.py \
        --start-date 2024-01-01 \
        --end-date 2024-12-31 \
        --symbols SPY QQQ \
        --strategy iron_condor \
        --initial-capital 100000 \
        --slippage-model realistic

Features:
- Load historical data from Delta Lake option_snapshots table
- Run backtest with specified strategy
- Execute Monte Carlo simulation
- Run walk-forward validation
- Persist results to Delta Lake
- Generate summary report
"""

import argparse
import sys
import json
from datetime import datetime, date
from pathlib import Path
from typing import List, Optional, Dict, Any

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import polars as pl
from loguru import logger

from v6.backtesting import (
    OptionsBacktestEngine,
    BacktestConfig,
    SlippageModel,
    SlippageConfig,
    WalkForwardValidator,
    WalkForwardConfig,
    MonteCarloSimulator,
    MonteCarloConfig,
    BacktestResultsTable,
)
from v6.system_monitor.data.option_snapshots import OptionSnapshotsTable


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Run backtest on options trading strategies",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    # Date range
    parser.add_argument(
        "--start-date",
        type=str,
        required=True,
        help="Start date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--end-date",
        type=str,
        required=True,
        help="End date (YYYY-MM-DD)",
    )

    # Symbols
    parser.add_argument(
        "--symbols",
        type=str,
        nargs="+",
        default=["SPY"],
        help="Symbols to backtest (e.g., SPY QQQ IWM)",
    )

    # Strategy
    parser.add_argument(
        "--strategy",
        type=str,
        default="iron_condor",
        choices=["iron_condor", "credit_spread", "debit_spread", "wheel"],
        help="Strategy to backtest",
    )

    # Capital
    parser.add_argument(
        "--initial-capital",
        type=float,
        default=100000.0,
        help="Initial capital for backtest",
    )

    # Slippage
    parser.add_argument(
        "--slippage-model",
        type=str,
        default="half_spread",
        choices=["half_spread", "realistic", "fixed_bps"],
        help="Slippage model",
    )
    parser.add_argument(
        "--spread-multiplier",
        type=float,
        default=0.5,
        help="Spread multiplier for slippage (0.0-1.0)",
    )

    # Advanced options
    parser.add_argument(
        "--max-positions",
        type=int,
        default=10,
        help="Maximum concurrent positions",
    )
    parser.add_argument(
        "--no-monte-carlo",
        action="store_true",
        help="Skip Monte Carlo simulation",
    )
    parser.add_argument(
        "--no-walk-forward",
        action="store_true",
        help="Skip walk-forward validation",
    )
    parser.add_argument(
        "--mc-simulations",
        type=int,
        default=1000,
        help="Number of Monte Carlo simulations",
    )

    # Output
    parser.add_argument(
        "--output-path",
        type=str,
        default=None,
        help="Output file path for results (JSON)",
    )
    parser.add_argument(
        "--persist",
        action="store_true",
        help="Persist results to Delta Lake",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Verbose output",
    )
    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="Quiet output (errors only)",
    )

    return parser.parse_args()


def setup_logging(verbose: bool, quiet: bool) -> None:
    """Setup logging configuration."""
    if quiet:
        logger.remove()
        logger.add(sys.stderr, level="ERROR")
    elif verbose:
        logger.remove()
        logger.add(sys.stderr, level="DEBUG")
    else:
        logger.remove()
        logger.add(sys.stderr, level="INFO")


def load_options_data(
    symbols: List[str],
    start_date: date,
    end_date: date,
) -> pl.DataFrame:
    """
    Load options data from Delta Lake.

    Args:
        symbols: List of symbols to load
        start_date: Start date
        end_date: End date

    Returns:
        DataFrame with options data
    """
    table = OptionSnapshotsTable()

    all_data = []
    for symbol in symbols:
        try:
            # Read all data for symbol
            dt = table.get_table()
            df = pl.from_pandas(dt.to_pandas()).filter(
                (pl.col("symbol") == symbol) &
                (pl.col("timestamp") >= datetime.combine(start_date, datetime.min.time())) &
                (pl.col("timestamp") <= datetime.combine(end_date, datetime.max.time()))
            )

            if len(df) > 0:
                all_data.append(df)
                logger.info(f"Loaded {len(df)} rows for {symbol}")
            else:
                logger.warning(f"No data found for {symbol} in date range")

        except Exception as e:
            logger.error(f"Error loading data for {symbol}: {e}")

    if not all_data:
        raise ValueError("No data found for any symbol in date range")

    return pl.concat(all_data)


def create_strategy_function(strategy_type: str) -> callable:
    """
    Create a strategy function based on type.

    Args:
        strategy_type: Type of strategy

    Returns:
        Strategy function
    """
    def simple_strategy(market_state: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Simple placeholder strategy for demonstration.

        In production, this would be replaced with actual strategy logic.
        """
        # This is a placeholder - in production, integrate with actual strategy builders
        return []

    return simple_strategy


def run_backtest(
    args: argparse.Namespace,
    start_date: date,
    end_date: date,
) -> Dict[str, Any]:
    """
    Run backtest with specified configuration.

    Args:
        args: Parsed command-line arguments
        start_date: Start date
        end_date: End date

    Returns:
        Dict with backtest results
    """
    logger.info(f"Running backtest from {start_date} to {end_date}")
    logger.info(f"Strategy: {args.strategy}, Symbols: {args.symbols}")

    # Load data
    logger.info("Loading options data...")
    options_data = load_options_data(args.symbols, start_date, end_date)
    logger.info(f"Loaded {len(options_data)} total data points")

    # Configure backtest
    slippage_config = SlippageConfig(
        model=args.slippage_model,
        spread_multiplier=args.spread_multiplier,
    )

    backtest_config = BacktestConfig(
        initial_capital=args.initial_capital,
        slippage_config=slippage_config,
        max_positions=args.max_positions,
    )

    # Create strategy function
    strategy_fn = create_strategy_function(args.strategy)

    # Run backtest
    logger.info("Running backtest...")
    engine = OptionsBacktestEngine(config=backtest_config)
    results = engine.run_backtest(
        strategy_fn=strategy_fn,
        option_snapshots=options_data,
        start_date=start_date,
        end_date=end_date,
    )

    # Run Monte Carlo simulation
    mc_results = None
    if not args.no_monte_carlo and results.num_trades > 0:
        logger.info(f"Running Monte Carlo simulation ({args.mc_simulations} iterations)...")
        mc_config = MonteCarloConfig(
            n_simulations=args.mc_simulations,
            initial_capital=args.initial_capital,
        )
        mc_simulator = MonteCarloSimulator(config=mc_config)

        trades_df = results.to_dataframe()
        mc_results = mc_simulator.run_simulation(trades_df, args.initial_capital)

    # Run walk-forward validation
    wf_results = None
    if not args.no_walk_forward:
        logger.info("Running walk-forward validation...")
        wf_config = WalkForwardConfig(
            train_days=63,  # 3 months
            test_days=21,  # 1 month
            step_days=21,
        )
        wf_validator = WalkForwardValidator(config=wf_config)

        try:
            wf_results = wf_validator.validate_strategy(
                strategy_fn=strategy_fn,
                option_snapshots=options_data,
            )
            logger.info(f"Walk-forward: {wf_results.num_folds} folds")
        except Exception as e:
            logger.warning(f"Walk-forward validation failed: {e}")

    # Compile results
    output = {
        "backtest": results.to_dict(),
        "monte_carlo": mc_results.to_dict() if mc_results else None,
        "walk_forward": {
            "num_folds": wf_results.num_folds if wf_results else 0,
            "mean_sharpe": wf_results.mean_sharpe if wf_results else 0,
            "std_sharpe": wf_results.std_sharpe if wf_results else 0,
            "win_rate": wf_results.win_rate if wf_results else 0,
        } if wf_results else None,
        "config": {
            "strategy": args.strategy,
            "symbols": args.symbols,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "initial_capital": args.initial_capital,
            "slippage_model": args.slippage_model,
            "max_positions": args.max_positions,
        },
    }

    return output


def print_summary(results: Dict[str, Any]) -> None:
    """Print backtest summary to console."""
    bt = results["backtest"]
    mc = results.get("monte_carlo")
    wf = results.get("walk_forward")

    print("\n" + "=" * 60)
    print("BACKTEST RESULTS SUMMARY")
    print("=" * 60)

    print(f"\nStrategy Performance:")
    print(f"  Total Return:       {bt['total_return']:+.2%}")
    print(f"  Final Equity:       ${bt['final_equity']:,.2f}")
    print(f"  Sharpe Ratio:       {bt['sharpe_ratio']:.2f}")
    print(f"  Max Drawdown:       {bt['max_drawdown']:.2%}")
    print(f"  Win Rate:           {bt['win_rate']:.1%}")
    print(f"  Profit Factor:      {bt['profit_factor']:.2f}")
    print(f"  Number of Trades:   {bt['num_trades']}")

    if mc:
        print(f"\nMonte Carlo Simulation (95% CI):")
        print(f"  Total Return:       [{mc['confidence_intervals']['total_return'][0]:.2%}, "
              f"{mc['confidence_intervals']['total_return'][1]:.2%}]")
        print(f"  Final Equity:       [${mc['confidence_intervals']['final_equity'][0]:,.2f}, "
              f"${mc['confidence_intervals']['final_equity'][1]:,.2f}]")
        print(f"  Max Drawdown:       [{mc['confidence_intervals']['max_drawdown'][0]:.2%}, "
              f"{mc['confidence_intervals']['max_drawdown'][1]:.2%}]")
        print(f"  Sharpe Ratio:       [{mc['confidence_intervals']['sharpe_ratio'][0]:.2f}, "
              f"{mc['confidence_intervals']['sharpe_ratio'][1]:.2f}]")
        print(f"  Probability of Profit: {mc['probability_of_profit']:.1%}")

    if wf:
        print(f"\nWalk-Forward Validation:")
        print(f"  Number of Folds:    {wf['num_folds']}")
        print(f"  Mean Sharpe:        {wf['mean_sharpe']:.2f} +/- {wf['std_sharpe']:.2f}")
        print(f"  Win Rate:           {wf['win_rate']:.1%}")

    print("\n" + "=" * 60)


def persist_results(
    results: Dict[str, Any],
    strategy_type: str,
    symbol: str,
) -> None:
    """
    Persist results to Delta Lake.

    Args:
        results: Backtest results
        strategy_type: Strategy type
        symbol: Primary symbol
    """
    logger.info("Persisting results to Delta Lake...")

    try:
        table = BacktestResultsTable()
        table.persist_backtest(
            results=results,
            strategy_type=strategy_type,
            symbol=symbol,
        )
        logger.info("Results persisted successfully")
    except Exception as e:
        logger.error(f"Failed to persist results: {e}")


def main() -> int:
    """Main entry point."""
    args = parse_args()

    # Setup logging
    setup_logging(args.verbose, args.quiet)

    # Parse dates
    try:
        start_date = datetime.strptime(args.start_date, "%Y-%m-%d").date()
        end_date = datetime.strptime(args.end_date, "%Y-%m-%d").date()
    except ValueError as e:
        logger.error(f"Invalid date format: {e}")
        return 1

    # Run backtest
    try:
        results = run_backtest(args, start_date, end_date)

        # Print summary
        print_summary(results)

        # Persist if requested
        if args.persist:
            persist_results(results, args.strategy, args.symbols[0])

        # Write to file if requested
        if args.output_path:
            output_path = Path(args.output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            with open(output_path, "w") as f:
                json.dump(results, f, indent=2, default=str)

            logger.info(f"Results written to {output_path}")

        return 0

    except Exception as e:
        logger.exception(f"Backtest failed: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
