#!/usr/bin/env python3
"""
Strategy Selector Test

Builds all available strategies, analyzes risk/reward, and recommends the best.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from loguru import logger
from v6.strategies.strategy_selector import StrategySelector


def main():
    logger.remove()
    logger.add(sys.stdout, format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>")

    logger.info("\n" + "=" * 80)
    logger.info("STRATEGY SELECTOR - Risk/Reward Analysis")
    logger.info("Building all strategies and selecting the best opportunity")
    logger.info("=" * 80)

    # Test with SPY
    selector = StrategySelector()

    try:
        # Analyze all strategies
        ranked_strategies = selector.analyze_all_strategies(
            symbol='SPY',
            quantity=1,
            target_dte=49,  # Close to 45, using available data
            use_smart_lookup=True
        )

        # Get best strategy
        if ranked_strategies:
            best = ranked_strategies[0]

            logger.info("\n" + "=" * 80)
            logger.info("SUMMARY")
            logger.info("=" * 80)
            logger.info(f"\nTotal Strategies Analyzed: {len(ranked_strategies)}")
            logger.info(f"Best Strategy: {best.strategy_name}")
            logger.info(f"Score: {best.score:.1f}/100")
            logger.info(f"Expected Return: ${best.expected_return:.2f} ({best.expected_return_pct:.1f}%)")
            logger.info(f"Probability of Success: {best.probability_of_success:.1f}%")
            logger.info(f"Risk/Reward: ${best.max_risk:.2f} risk for ${best.credit:.2f} credit")

            logger.info("\n" + "=" * 80)
            logger.info("KEY INSIGHTS")
            logger.info("=" * 80)

            logger.info("\n📊 Scoring Factors:")
            logger.info("  1. Risk/Reward Ratio (30%)")
            logger.info("     - Lower R/R ratio = better score")
            logger.info("     - Ideal: < 3:1")

            logger.info("\n  2. Probability of Success (30%)")
            logger.info("     - Higher POS = better score")
            logger.info("     - Calculated from short delta")
            logger.info("     - Ideal: > 80%")

            logger.info("\n  3. Expected Return % (25%)")
            logger.info("     - Higher expected return = better score")
            logger.info("     - Accounts for probability-weighted outcome")
            logger.info("     - Ideal: > 20%")

            logger.info("\n  4. IV Rank Context (15%)")
            logger.info("     - Moderate IV (25-75): Best for sellers")
            logger.info("     - Very high IV (75-100): Premiums expensive")
            logger.info("     - Low IV (0-25): Bad for credit strategies")

            logger.info("\n" + "=" * 80)

        else:
            logger.warning("\n⚠️  No strategies could be built!")
            logger.warning("This could mean:")
            logger.warning("  - No option data available")
            logger.warning("  - All strategies failed validation")
            logger.warning("  - Data quality issues")

    except Exception as e:
        logger.error(f"\n❌ Strategy selector failed: {e}")
        import traceback
        traceback.print_exc()
        return


if __name__ == "__main__":
    main()
