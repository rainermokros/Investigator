#!/usr/bin/env python3
"""
Full Workflow Demo - Strategy Selection with Risk/Reward

Demonstrates the complete 45-21 DTE framework workflow:
1. Build all available strategies
2. Analyze risk/reward metrics
3. Score and rank strategies
4. Recommend best opportunity
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from loguru import logger


def print_header():
    """Print workflow header."""
    logger.info("\n" + "=" * 80)
    logger.info("45-21 DTE FRAMEWORK - STRATEGY SELECTION WORKFLOW")
    logger.info("=" * 80)
    logger.info("\n📋 Overview:")
    logger.info("  1. Build all strategies (Iron Condor, Credit Spreads)")
    logger.info("  2. Analyze risk/reward metrics")
    logger.info("  3. Score using weighted factors (R/R, POS, Exp Return, IV Rank)")
    logger.info("  4. Rank and recommend best opportunity")
    logger.info("\n🎯 Goal: Select strategy with best risk-adjusted return")
    logger.info("=" * 80)


def print_scoring_system():
    """Print scoring system explanation."""
    logger.info("\n" + "=" * 80)
    logger.info("SCORING SYSTEM (0-100)")
    logger.info("=" * 80)

    logger.info("\n📊 Weighted Factors:")
    logger.info("  1. Risk/Reward Ratio (30%)")
    logger.info("     - Formula: Max Risk / Credit")
    logger.info("     - Lower is better (less risk per dollar)")
    logger.info("     - Ideal: < 3:1 | Good: 3-5:1 | Poor: > 5:1")

    logger.info("\n  2. Probability of Success (30%)")
    logger.info("     - Formula: 100 - (|short_delta| × 100)")
    logger.info("     - Higher is better")
    logger.info("     - Ideal: > 80% | Good: 70-80% | Fair: 60-70%")

    logger.info("\n  3. Expected Return % (25%)")
    logger.info("     - Formula: (Credit × POS%) - (Risk × (1-POS%))")
    logger.info("     - Higher is better")
    logger.info("     - Ideal: > 20% | Good: 10-20% | Fair: 5-10%")

    logger.info("\n  4. IV Rank Context (15%)")
    logger.info("     - Moderate IV (25-75): 100 points (best for sellers)")
    logger.info("     - Very High IV (75-100): 75 points (expensive premiums)")
    logger.info("     - Low IV (0-25): 25 points (bad for credit strategies)")

    logger.info("\n💡 Example Calculation:")
    logger.info("  If Bull Put Spread has:")
    logger.info("    - Credit: $350")
    logger.info("    - Max Risk: $350")
    logger.info("    - Short Delta: 0.433 → POS: 56.7%")
    logger.info("    - IV Rank: 100%")
    logger.info("  ")
    logger.info("  Score:")
    logger.info("    - R/R Score: 100 (1.00:1 is excellent!)")
    logger.info("    - POS Score: 33.5 (56.7% is fair)")
    logger.info("    - Exp Return Score: 66.5 (13.3% is good)")
    logger.info("    - IV Score: 75 (very high IV)")
    logger.info("    - ")
    logger.info("    - Total: (100 × 0.30) + (33.5 × 0.30) + (66.5 × 0.25) + (75 × 0.15)")
    logger.info("    - Total: 30 + 10.05 + 16.625 + 11.25 = 67.9/100")

    logger.info("=" * 80)


def print_workflow():
    """Print workflow steps."""
    logger.info("\n" + "=" * 80)
    logger.info("WORKFLOW STEPS")
    logger.info("=" * 80)

    logger.info("\nStep 1: Build Strategies")
    logger.info("  ├─ Calculate IV Rank")
    logger.info("  ├─ Adjust delta target based on IV rank")
    logger.info("  ├─ Use smart strike lookup (Quicksort-style binary search)")
    logger.info("  └─ Build strategy with proper strikes")

    logger.info("\nStep 2: Analyze Risk/Reward")
    logger.info("  ├─ Calculate credit received (premium collected)")
    logger.info("  ├─ Calculate max risk (spread width - credit)")
    logger.info("  ├─ Calculate R/R ratio (risk / credit)")
    logger.info("  └─ Calculate probability of success (from delta)")

    logger.info("\nStep 3: Score Strategies")
    logger.info("  ├─ Risk/Reward Score (0-100)")
    logger.info("  ├─ Probability Score (0-100)")
    logger.info("  ├─ Expected Return Score (0-100)")
    logger.info("  └─ IV Context Score (0-100)")
    logger.info("  ")
    logger.info("  └─ Composite Score = Weighted average")

    logger.info("\nStep 4: Rank and Recommend")
    logger.info("  ├─ Sort strategies by composite score (descending)")
    logger.info("  ├─ Display ranking with medals (🥇🥈🥉)")
    logger.info("  └─ Recommend #1 strategy with analysis")

    logger.info("=" * 80)


def print_recommendation_template():
    """Print recommendation template."""
    logger.info("\n" + "=" * 80)
    logger.info("RECOMMENDATION TEMPLATE")
    logger.info("=" * 80)

    logger.info("\n📊 Strategy: [Bull Put Spread / Iron Condor / Bear Call Spread]")
    logger.info("   Score: XX.X/100")

    logger.info("\n💰 Financials:")
    logger.info("   Credit: $XXX.XX")
    logger.info("   Max Risk: $XXX.XX")
    logger.info("   R/R Ratio: X.XX:1")

    logger.info("\n📈 Probabilities:")
    logger.info("   Probability of Success: XX.X%")
    logger.info("   Expected Return: $XXX.XX (XX.X%)")

    logger.info("\n📊 Market Context:")
    logger.info("   IV Rank: XX% (very high / high / moderate / low)")
    logger.info("   Delta Target: 0.XX (IV-adjusted from 0.XX)")
    logger.info("   DTE: XX days")

    logger.info("\n✅ Why This Strategy?")
    logger.info("   1. [Reason 1 - e.g., Best R/R ratio]")
    logger.info("   2. [Reason 2 - e.g., Highest expected return]")
    logger.info("   3. [Reason 3 - e.g., Good probability of success]")

    logger.info("\n⚠️  Risks:")
    logger.info("   - [Risk 1 - e.g., Low probability of success]")
    logger.info("   - [Risk 2 - e.g., High IV makes premiums expensive]")

    logger.info("=" * 80)


def main():
    """Main demo function."""
    logger.remove()
    logger.add(sys.stdout, format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>")

    print_header()
    print_scoring_system()
    print_workflow()
    print_recommendation_template()

    logger.info("\n" + "=" * 80)
    logger.info("READY TO RUN")
    logger.info("=" * 80)
    logger.info("\nTo run the strategy selector:")
    logger.info("  $ python test_strategy_selector.py")
    logger.info("\nTo run individual strategy tests:")
    logger.info("  $ python test_credit_spread_smart.py")
    logger.info("  $ python test_smart_lookup.py")
    logger.info("\n" + "=" * 80)


if __name__ == "__main__":
    main()
