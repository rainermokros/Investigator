#!/usr/bin/env python3
"""
Weekly Parameter Tuning Job

Runs weekly to analyze historical execution data and calculate optimal
execution parameters for each symbol.

This job:
1. Analyzes last 30 days of executions
2. Calculates new tolerances for each symbol
3. Stores recommendations in Delta Lake
4. Logs recommendations for review
5. Alerts if significant changes detected

Usage:
    python schedule_parameter_tuning.py

Scheduler integration:
    Add to scheduler config to run weekly (Sundays at 6 AM ET)
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

# Add src to path
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

from v6.strategy_builder.decision_engine.parameter_tuner import (
    ParameterTuner,
    ExecutionStats,
)
from v6.system_monitor.data.executions import ExecutionsTable

# Configure logger
logger.remove()
logger.add(
    sys.stderr,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
    level="INFO",
)

# Symbols to analyze
DEFAULT_SYMBOLS = ["SPY", "QQQ", "IWM"]

# Configuration
LOOKBACK_DAYS = 30
MIN_SAMPLES = 10

# Threshold for alerting on parameter changes (percentage)
SIGNIFICANT_CHANGE_THRESHOLD = 0.20  # 20% change triggers alert


async def run_parameter_tuning(
    symbols: list[str] | None = None,
    lookback_days: int = LOOKBACK_DAYS,
    min_samples: int = MIN_SAMPLES,
) -> dict[str, ExecutionStats]:
    """
    Run parameter tuning for all symbols.

    Args:
        symbols: List of symbols to analyze (default: SPY, QQQ, IWM)
        lookback_days: Number of days to look back
        min_samples: Minimum samples required for statistical significance

    Returns:
        Dict mapping symbol to ExecutionStats
    """
    if symbols is None:
        symbols = DEFAULT_SYMBOLS

    logger.info(f"Starting parameter tuning job")
    logger.info(f"Symbols: {', '.join(symbols)}")
    logger.info(f"Lookback: {lookback_days} days, Min samples: {min_samples}")

    # Create tuner
    tuner = ParameterTuner(
        lookback_days=lookback_days,
        min_samples=min_samples,
    )

    # Analyze all symbols
    results = await tuner.analyze_all_symbols(symbols)

    # Print results
    logger.info("=" * 60)
    logger.info("PARAMETER TUNING RESULTS")
    logger.info("=" * 60)

    for symbol, stats in results.items():
        logger.info(f"\n{symbol}:")
        logger.info(f"  Samples: {stats.sample_count}")
        logger.info(f"  Fill Rate: {stats.fill_rate:.1%}")
        logger.info(f"  Avg Slippage: {stats.avg_slippage_pct:.2f}%")
        logger.info(f"  P90 Slippage: {stats.p90_slippage_pct:.2f}%")
        logger.info(f"  Avg Fill Time: {stats.avg_fill_time_sec:.1f}s")
        logger.info(f"  ---")
        logger.info(f"  Recommended Tolerance: {stats.recommended_limit_tolerance:.2%}")
        logger.info(f"  Min Fill Rate: {stats.recommended_min_fill_rate:.1%}")

    # Check for significant changes (would compare to previous run in production)
    await check_for_significant_changes(results)

    return results


async def check_for_significant_changes(
    results: dict[str, ExecutionStats],
) -> None:
    """
    Check for significant parameter changes vs previous run.

    In production, this would:
    1. Load previous tuning results from Delta Lake
    2. Compare current vs previous tolerances
    3. Alert if changes exceed threshold

    Args:
        results: Current tuning results
    """
    logger.info("\n" + "=" * 60)
    logger.info("CHANGE DETECTION")
    logger.info("=" * 60)

    # TODO: Load previous results from Delta Lake
    # For now, just log that this feature is pending
    logger.info("Change detection: Not implemented (no historical baseline)")

    # Example alert logic (when historical data available):
    # for symbol, stats in results.items():
    #     prev_tolerance = get_previous_tolerance(symbol)
    #     change_pct = abs(stats.recommended_limit_tolerance - prev_tolerance) / prev_tolerance
    #     if change_pct > SIGNIFICANT_CHANGE_THRESHOLD:
    #         await send_alert(
    #             f"Significant parameter change for {symbol}: "
    #             f"{prev_tolerance:.2%} -> {stats.recommended_limit_tolerance:.2%}"
    #         )


async def store_recommendations(
    results: dict[str, ExecutionStats],
) -> None:
    """
    Store parameter recommendations to Delta Lake.

    Args:
        results: Tuning results to store
    """
    # TODO: Create parameter_recommendations table
    # For now, just log
    logger.info("\n" + "=" * 60)
    logger.info("STORING RECOMMENDATIONS")
    logger.info("=" * 60)
    logger.info("Recommendations storage: Not implemented")


async def send_alert(message: str) -> None:
    """
    Send alert for significant parameter changes.

    Args:
        message: Alert message
    """
    # TODO: Integrate with alerting system
    logger.warning(f"ALERT: {message}")


async def main() -> int:
    """
    Main entry point for parameter tuning job.

    Returns:
        Exit code (0 = success, 1 = failure)
    """
    start_time = datetime.now()
    logger.info(f"Parameter tuning job started at {start_time}")

    try:
        # Run parameter tuning
        results = await run_parameter_tuning()

        # Store recommendations
        await store_recommendations(results)

        # Report success
        elapsed = (datetime.now() - start_time).total_seconds()
        logger.info(f"\nJob completed successfully in {elapsed:.1f}s")

        return 0

    except Exception as e:
        logger.exception(f"Parameter tuning job failed: {e}")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
