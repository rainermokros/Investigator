#!/usr/bin/env python3
"""
V3 DTE Selector - Tasty Strategy

Finds the optimal option contract within 40-50 DTE range (target 45 DTE).
Implements fallback logic if no expiration found in target range.

Usage:
    from v3.src.dte_selector import find_optimal_dte, select_best_expiration

    option_chain = get_option_chain()  # Your option chain data
    expiration = find_optimal_dte(option_chain)
"""

import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import pandas as pd
import numpy as np

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def calculate_dte(expiration_date: str or datetime) -> int:
    """
    Calculate Days To Expiration (DTE) from expiration date.

    Args:
        expiration_date: Expiration date (string or datetime)

    Returns:
        DTE (integer)
    """
    if isinstance(expiration_date, str):
        expiration_date = pd.to_datetime(expiration_date)

    today = pd.Timestamp.now().normalize()
    expiration = pd.Timestamp(expiration_date).normalize()

    dte = (expiration - today).days
    return max(0, dte)  # DTE can't be negative


def calculate_dte_score(expiration_date: str or datetime, target_dte: int = 45) -> float:
    """
    Score an expiration date based on proximity to target DTE.
    Lower score = better (closer to target).

    Args:
        expiration_date: Expiration date
        target_dte: Target DTE (default 45)

    Returns:
        Score (lower is better)
    """
    dte = calculate_dte(expiration_date)
    distance = abs(dte - target_dte)
    return distance


def find_optimal_dte(
    option_chain: List[Dict],
    dte_target: int = 45,
    dte_min: int = 40,
    dte_max: int = 50,
    fallback_tolerance: int = 5
) -> Optional[Dict]:
    """
    Find optimal DTE within target range (40-50 days, target 45).

    Args:
        option_chain: List of expiration dictionaries with 'expiration' and 'dte' keys
        dte_target: Target DTE (default 45)
        dte_min: Minimum DTE for entry (default 40)
        dte_max: Maximum DTE for entry (default 50)
        fallback_tolerance: Tolerance for fallback (±5 days, default 5)

    Returns:
        Dictionary with selected expiration info or None if not found
    """
    logger.info("="*70)
    logger.info("DTE Selector - Tasty Strategy")
    logger.info("="*70)
    logger.info(f"\nTarget: {dte_target} DTE (±{dte_target - dte_min} days)")
    logger.info(f"Range: {dte_min}-{dte_max} DTE")

    # Ensure option_chain has DTE calculated
    for exp in option_chain:
        if 'dte' not in exp:
            exp['dte'] = calculate_dte(exp.get('expiration', exp.get('expiry')))

    # 1. Find expirations in target range (40-50 DTE)
    valid_expirations = [
        exp for exp in option_chain
        if dte_min <= exp['dte'] <= dte_max
    ]

    logger.info(f"\n1. Searching in target range [{dte_min}-{dte_max} DTE]...")
    logger.info(f"   Found {len(valid_expirations)} expirations in range")

    if valid_expirations:
        # Select closest to 45 DTE
        selected = min(valid_expirations, key=lambda x: abs(x['dte'] - dte_target))
        logger.info(f"   ✓ Selected: {selected['dte']} DTE (distance: {abs(selected['dte'] - dte_target)} days)")
        return selected

    # 2. Fallback: closest within ±5 days (35-55 DTE)
    logger.info(f"\n2. No expirations in target range, using fallback...")
    logger.info(f"   Searching in fallback range [{dte_target - fallback_tolerance}-{dte_target + fallback_tolerance} DTE]...")

    fallback_min = dte_target - fallback_tolerance
    fallback_max = dte_target + fallback_tolerance

    fallback_expirations = [
        exp for exp in option_chain
        if fallback_min <= exp['dte'] <= fallback_max
    ]

    logger.info(f"   Found {len(fallback_expirations)} expirations in fallback range")

    if fallback_expirations:
        # Select closest to 45 DTE
        selected = min(fallback_expirations, key=lambda x: abs(x['dte'] - dte_target))
        logger.info(f"   ✓ Selected (fallback): {selected['dte']} DTE (distance: {abs(selected['dte'] - dte_target)} days)")
        return selected

    # 3. Last resort: closest overall
    logger.warning(f"\n3. No expirations in fallback range, using closest overall...")

    if option_chain:
        # Select closest to 45 DTE overall
        selected = min(option_chain, key=lambda x: abs(x['dte'] - dte_target))
        distance = abs(selected['dte'] - dte_target)
        logger.warning(f"   ⚠ Selected (last resort): {selected['dte']} DTE (distance: {distance} days)")
        logger.warning(f"   ⚠ WARNING: DTE is far from target!")
        return selected

    logger.error(f"   ✗ No expirations available")
    return None


def select_best_expiration(
    option_chain: pd.DataFrame,
    dte_target: int = 45,
    dte_min: int = 40,
    dte_max: int = 50,
    fallback_tolerance: int = 5
) -> Optional[Dict]:
    """
    Select best expiration from option chain DataFrame.

    Args:
        option_chain: DataFrame with expiration data (must have 'expiration' or 'dte' column)
        dte_target: Target DTE (default 45)
        dte_min: Minimum DTE (default 40)
        dte_max: Maximum DTE (default 50)
        fallback_tolerance: Fallback tolerance (default 5)

    Returns:
        Dictionary with selected expiration info or None
    """
    # Convert DataFrame to list of dicts
    if isinstance(option_chain, pd.DataFrame):
        if 'dte' not in option_chain.columns:
            if 'expiration' in option_chain.columns or 'expiry' in option_chain.columns:
                exp_col = 'expiration' if 'expiration' in option_chain.columns else 'expiry'
                option_chain['dte'] = option_chain[exp_col].apply(calculate_dte)
            else:
                logger.error("✗ Option chain must have 'expiration' or 'dte' column")
                return None

        # Convert to list of dicts
        option_list = option_chain.to_dict('records')
    else:
        option_list = option_chain

    return find_optimal_dte(
        option_list,
        dte_target=dte_target,
        dte_min=dte_min,
        dte_max=dte_max,
        fallback_tolerance=fallback_tolerance
    )


def validate_dte(dte: int, dte_min: int = 40, dte_max: int = 50) -> Tuple[bool, str]:
    """
    Validate if DTE is within acceptable range.

    Args:
        dte: Days to expiration
        dte_min: Minimum acceptable DTE (default 40)
        dte_max: Maximum acceptable DTE (default 50)

    Returns:
        Tuple of (is_valid, message)
    """
    if dte_min <= dte <= dte_max:
        return True, f"DTE {dte} is within target range [{dte_min}-{dte_max}]"
    elif dte < dte_min:
        return False, f"DTE {dte} is below minimum ({dte_min})"
    else:
        return False, f"DTE {dte} is above maximum ({dte_max})"


def get_dte_range_description(dte_target: int = 45, tolerance: int = 5) -> str:
    """
    Get human-readable description of DTE range.

    Args:
        dte_target: Target DTE (default 45)
        tolerance: Tolerance (default 5)

    Returns:
        Description string
    """
    dte_min = dte_target - tolerance
    dte_max = dte_target + tolerance
    return f"{dte_target}±{tolerance} days ({dte_min}-{dte_max} DTE)"


def test_dte_selector():
    """
    Test DTE selector with sample data.
    """
    logger.info("Testing DTE selector...")

    # Create sample option chain
    today = pd.Timestamp.now()

    option_chain = [
        {'expiration': today + timedelta(days=30), 'strike': 500},
        {'expiration': today + timedelta(days=36), 'strike': 505},  # Below range
        {'expiration': today + timedelta(days=42), 'strike': 510},  # In range
        {'expiration': today + timedelta(days=49), 'strike': 515},  # In range (closest)
        {'expiration': today + timedelta(days=56), 'strike': 520},  # Above range
        {'expiration': today + timedelta(days=60), 'strike': 525},
    ]

    # Calculate DTE
    for exp in option_chain:
        exp['dte'] = calculate_dte(exp['expiration'])

    logger.info(f"\nSample option chain:")
    for exp in option_chain:
        logger.info(f"  {exp['dte']:3d} DTE - ${exp['strike']}")

    # Find optimal DTE
    selected = find_optimal_dte(option_chain)

    if selected:
        logger.info(f"\n✓ Test successful!")
        logger.info(f"  Selected DTE: {selected['dte']}")
        logger.info(f"  Strike: ${selected['strike']}")
    else:
        logger.error(f"\n✗ Test failed")


if __name__ == '__main__':
    test_dte_selector()
