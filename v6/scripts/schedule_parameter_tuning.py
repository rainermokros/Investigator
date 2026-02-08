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
from v6.system_monitor.data.parameter_recommendations import ParameterRecommendationsTable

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

    # Check for significant changes vs previous run
    await check_for_significant_changes(results)

    return results


async def check_for_significant_changes(
    results: dict[str, ExecutionStats],
) -> None:
    """
    Check for significant parameter changes vs previous run.

    Loads previous tuning results from Delta Lake and compares
    current vs previous tolerances. Alerts if changes exceed threshold.

    Args:
        results: Current tuning results
    """
    logger.info("\n" + "=" * 60)
    logger.info("CHANGE DETECTION")
    logger.info("=" * 60)

    rec_table = ParameterRecommendationsTable()
    changes_found = False

    for symbol, stats in results.items():
        is_significant, previous, change_pct = rec_table.detect_significant_change(
            symbol=symbol,
            current_tolerance=stats.recommended_limit_tolerance,
            threshold=SIGNIFICANT_CHANGE_THRESHOLD,
        )

        if is_significant and previous:
            changes_found = True
            logger.warning(
                f"SIGNIFICANT CHANGE for {symbol}: "
                f"{previous['limit_tolerance']:.2%} -> "
                f"{stats.recommended_limit_tolerance:.2%} "
                f"({change_pct:+.1%})"
            )
            logger.warning(
                f"  Previous: {previous['sample_count']} samples, "
                f"fill_rate={previous['fill_rate']:.1%}, "
                f"slippage={previous['avg_slippage_pct']:.2f}%"
            )
            logger.warning(
                f"  Current:  {stats.sample_count} samples, "
                f"fill_rate={stats.fill_rate:.1%}, "
                f"slippage={stats.avg_slippage_pct:.2f}%"
            )

            # Send alert
            await send_alert(
                f"Significant parameter change for {symbol}: "
                f"tolerance {previous['limit_tolerance']:.2%} -> "
                f"{stats.recommended_limit_tolerance:.2%} "
                f"({change_pct:+.1%})\n"
                f"Previous: {previous['sample_count']} samples, "
                f"fill_rate={previous['fill_rate']:.1%}\n"
                f"Current: {stats.sample_count} samples, "
                f"fill_rate={stats.fill_rate:.1%}"
            )
        elif previous:
            logger.info(
                f"{symbol}: No significant change "
                f"({previous['limit_tolerance']:.2%} -> "
                f"{stats.recommended_limit_tolerance:.2%}, "
                f"change={change_pct:+.1%})"
            )
        else:
            logger.info(f"{symbol}: No previous recommendation found (baseline)")


async def store_recommendations(
    results: dict[str, ExecutionStats],
) -> None:
    """
    Store parameter recommendations to Delta Lake.

    Args:
        results: Tuning results to store
    """
    logger.info("\n" + "=" * 60)
    logger.info("STORING RECOMMENDATIONS")
    logger.info("=" * 60)

    rec_table = ParameterRecommendationsTable()

    for symbol, stats in results.items():
        rec_id = rec_table.store_recommendation(
            symbol=symbol,
            limit_tolerance=stats.recommended_limit_tolerance,
            min_fill_rate=stats.recommended_min_fill_rate,
            order_timeout=min(30, stats.avg_fill_time_sec * 3),
            sample_count=stats.sample_count,
            fill_rate=stats.fill_rate,
            avg_slippage_pct=stats.avg_slippage_pct,
            p90_slippage_pct=stats.p90_slippage_pct,
            strategy_type=stats.strategy_type,
            lookback_days=30,
            generated_by="ParameterTuner",
        )
        logger.info(f"  Stored: {rec_id[:8]}... for {symbol}")


async def send_alert(message: str) -> None:
    """
    Send alert for significant parameter changes.

    Args:
        message: Alert message
    """
    # TODO: Integrate with alerting system (email, Slack, etc.)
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
