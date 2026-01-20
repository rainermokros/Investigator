#!/usr/bin/env python3
"""
V2 Probability-Based Strike Price Selector

Maps probability outputs directly to OTM (out-of-the-money) percentages,
creating a cohesive system where probability drives both zone detection
AND strike selection.

Key Concept:
- Higher probability (more confident) = Closer to ATM (more premium, more risk)
- Lower probability (less confident) = Further OTM (less premium, safer)
"""

import json
from typing import Dict, Tuple, Optional
import os


# Load configuration
CONFIG_PATH = os.path.join(os.path.dirname(__file__), 'STRIKE_SELECTION_CONFIG.json')


def load_config() -> dict:
    """Load strike selection configuration from JSON file."""
    try:
        with open(CONFIG_PATH, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        # Return default config if file doesn't exist
        return {
            "probability_mappings": {
                "STRONG_UP": {
                    "min_prob": 0.70,
                    "otm_percentages": {
                        "0.70-0.80": 0.04,
                        "0.80-0.90": 0.025,
                        "0.90-1.00": 0.018
                    }
                },
                "STRONG_DOWN": {
                    "max_prob": 0.30,
                    "otm_percentages": {
                        "0.00-0.10": 0.018,
                        "0.10-0.20": 0.025,
                        "0.20-0.30": 0.04
                    }
                },
                "SIDEWAYS": {
                    "prob_range": [0.40, 0.60],
                    "iron_condor": {
                        "base_otm": 0.035,
                        "wing_width": 0.015
                    }
                }
            },
            "volatility_adjustments": {
                "high_vix_rank": 70,
                "low_vix_rank": 30,
                "high_vix_multiplier": 0.80,
                "low_vix_multiplier": 1.20
            }
        }


def get_otm_percentage(prob_up: float, zone: str, option_type: str) -> float:
    """
    Map probability to OTM percentage based on zone and option type.

    Logic:
    - Higher probability (more confident) = closer to ATM (lower OTM %)
    - Lower probability (less confident) = further OTM (higher OTM %)

    Args:
        prob_up: Probability of UP movement (0.0 to 1.0)
        zone: Trading zone (STRONG_UP, STRONG_DOWN, SIDEWAYS)
        option_type: 'PUT', 'CALL', or 'SHORT' (for iron condor)

    Returns:
        OTM percentage (e.g., 0.04 = 4% OTM)

    Examples:
        >>> get_otm_percentage(0.90, 'STRONG_UP', 'PUT')
        0.018  # Very confident bull, 1.8% OTM

        >>> get_otm_percentage(0.70, 'STRONG_UP', 'PUT')
        0.04  # Moderate bull, 4% OTM

        >>> get_otm_percentage(0.50, 'SIDEWAYS', 'SHORT')
        0.035  # Sideways, 3.5% OTM for iron condor
    """
    config = load_config()
    mappings = config.get('probability_mappings', {})

    if zone == 'STRONG_UP':
        # SELL PUTS - higher prob = closer to ATM
        if prob_up >= 0.90:
            return 0.018  # 1.8% OTM - very confident
        elif prob_up >= 0.80:
            return 0.025  # 2.5% OTM - confident
        else:  # 0.70-0.80
            return 0.04  # 4% OTM - base case

    elif zone == 'STRONG_DOWN':
        # SELL CALLS - lower prob = closer to ATM
        if prob_up <= 0.10:
            return 0.018  # 1.8% OTM - very confident bear
        elif prob_up <= 0.20:
            return 0.025  # 2.5% OTM - confident bear
        else:  # 0.20-0.30
            return 0.04  # 4% OTM - base case

    elif zone == 'SIDEWAYS':
        # IRON CONDOR - symmetric around ATM
        # Slight adjustments based on probability within 0.4-0.6 range
        if prob_up <= 0.45:
            return 0.04  # Slightly bearish bias, wider OTM
        elif prob_up >= 0.55:
            return 0.04  # Slightly bullish bias, wider OTM
        else:  # 0.45-0.55
            return 0.035  # Perfectly balanced

    else:
        # Default fallback
        return 0.035


def estimate_delta_from_otm(otm_pct: float, days_to_expiration: int = 5) -> float:
    """
    Estimate option delta from OTM percentage and DTE.

    This is a simplified approximation. Real delta depends on IV, but this
    gives a reasonable estimate for strike selection purposes.

    Args:
        otm_pct: OTM percentage (e.g., 0.04 = 4% OTM)
        days_to_expiration: Days until expiration (default: 5 for weekly options)

    Returns:
        Estimated absolute delta value

    Examples:
        >>> estimate_delta_from_otm(0.018, 5)
        0.30  # Close to ATM, higher delta

        >>> estimate_delta_from_otm(0.04, 30)
        0.23  # Further OTM but more time, moderate delta
    """
    # Simplified delta approximation
    # Delta decreases as OTM increases and DTE decreases
    base_delta = 0.35  # Starting point

    # Adjust for OTM distance
    otm_adjustment = otm_pct * 5  # Each 1% OTM reduces delta by ~0.05

    # Adjust for DTE (less time = lower delta for OTM options)
    # Longer DTE = higher delta (more time for option to move ITM)
    dte_factor = max(0, (days_to_expiration - 5) / 55)  # Normalize 5-60 days to 0-1
    dte_adjustment = dte_factor * 0.08  # Up to 0.08 delta increase for longer DTE

    estimated_delta = base_delta - otm_adjustment + dte_adjustment

    # Clamp to reasonable range
    return max(0.10, min(0.40, estimated_delta))


def adjust_otm_for_volatility(
    base_otm: float,
    vix_rank: Optional[float] = None,
    iv_percentile: Optional[float] = None
) -> float:
    """
    Adjust OTM percentage based on volatility regime.

    Logic:
    - High VIX → IV is expensive → move closer to ATM (collect more premium)
    - Low VIX → IV is cheap → move further OTM (safer trade)

    Args:
        base_otm: Base OTM percentage from probability mapping
        vix_rank: VIX rank (0-100), optional
        iv_percentile: IV percentile (0-100), optional

    Returns:
        Adjusted OTM percentage

    Examples:
        >>> adjust_otm_for_volatility(0.04, vix_rank=80)
        0.032  # High VIX, 20% closer to ATM

        >>> adjust_otm_for_volatility(0.04, vix_rank=20)
        0.048  # Low VIX, 20% further OTM
    """
    if vix_rank is None and iv_percentile is None:
        return base_otm  # No adjustment if no volatility data

    # Use whichever is available
    vol_metric = vix_rank if vix_rank is not None else iv_percentile

    config = load_config()
    vol_config = config.get('volatility_adjustments', {})

    high_vix_threshold = vol_config.get('high_vix_rank', 70)
    low_vix_threshold = vol_config.get('low_vix_rank', 30)
    high_vix_mult = vol_config.get('high_vix_multiplier', 0.80)
    low_vix_mult = vol_config.get('low_vix_multiplier', 1.20)

    if vol_metric > high_vix_threshold:
        # High volatility - move closer to ATM
        return base_otm * high_vix_mult
    elif vol_metric < low_vix_threshold:
        # Low volatility - move further OTM
        return base_otm * low_vix_mult
    else:
        # Medium volatility - no adjustment
        return base_otm


def calculate_single_leg_strike(
    current_price: float,
    prob_up: float,
    zone: str,
    option_type: str,  # 'PUT' or 'CALL'
    days_to_expiration: int = 5,
    vix_rank: Optional[float] = None,
    iv_percentile: Optional[float] = None
) -> Dict:
    """
    Calculate strike price for single leg strategies (SELL_PUT or SELL_CALL).

    Args:
        current_price: Current QQQ price
        prob_up: Probability of UP movement (0.0 to 1.0)
        zone: Trading zone (STRONG_UP, STRONG_DOWN, SIDEWAYS)
        option_type: 'PUT' or 'CALL'
        days_to_expiration: Days until expiration (default: 5)
        vix_rank: Optional VIX rank for volatility adjustment
        iv_percentile: Optional IV percentile for volatility adjustment

    Returns:
        Dictionary with strike details:
        {
            'strike_price': float,
            'otm_percentage': float,
            'expected_delta': float,
            'direction': 'OTM',
            'breakeven': float,
            'dte': int
        }

    Examples:
        >>> calculate_single_leg_strike(500.0, 0.85, 'STRONG_UP', 'PUT', days_to_expiration=30)
        {
            'strike_price': 487.50,
            'otm_percentage': 0.025,
            'expected_delta': 0.25,
            'direction': 'OTM',
            'breakeven': 486.38,
            'dte': 30
        }
    """
    # Get base OTM from probability
    base_otm = get_otm_percentage(prob_up, zone, option_type)

    # Adjust for volatility
    adjusted_otm = adjust_otm_for_volatility(base_otm, vix_rank, iv_percentile)

    # Calculate strike price
    if option_type == 'PUT':
        strike = current_price * (1 - adjusted_otm)
        direction = 'OTM (below current)'
        breakeven = strike - (strike * 0.01)  # Rough breakeven estimation
    else:  # CALL
        strike = current_price * (1 + adjusted_otm)
        direction = 'OTM (above current)'
        breakeven = strike + (strike * 0.01)

    # Estimate delta with actual DTE
    expected_delta = estimate_delta_from_otm(adjusted_otm, days_to_expiration)

    return {
        'strike_price': round(strike, 2),
        'otm_percentage': round(adjusted_otm, 4),
        'expected_delta': round(expected_delta, 2),
        'direction': direction,
        'breakeven': round(breakeven, 2),
        'distance_from_price': round(abs(strike - current_price), 2),
        'dte': days_to_expiration
    }


def calculate_iron_condor_strikes(
    current_price: float,
    prob_up: float,
    zone: str,
    days_to_expiration: int = 5,
    vix_rank: Optional[float] = None,
    iv_percentile: Optional[float] = None
) -> Dict:
    """
    Calculate all 4 strikes for iron condor strategy.

    Args:
        current_price: Current QQQ price
        prob_up: Probability of UP movement (0.0 to 1.0)
        zone: Trading zone (should be SIDEWAYS)
        days_to_expiration: Days until expiration (default: 5)
        vix_rank: Optional VIX rank for volatility adjustment
        iv_percentile: Optional IV percentile for volatility adjustment

    Returns:
        Dictionary with all strike details:
        {
            'short_call': float,
            'short_put': float,
            'long_call_wing': float,
            'long_put_wing': float,
            'otm_percentage': float,
            'wing_width': float,
            'expected_range': (lower, upper),
            'range_width': float,
            'total_width_pct': float,
            'dte': int
        }

    Examples:
        >>> calculate_iron_condor_strikes(500.0, 0.50, 'SIDEWAYS', days_to_expiration=30)
        {
            'short_call': 517.50,
            'short_put': 482.50,
            'long_call_wing': 525.26,
            'long_put_wing': 475.26,
            'otm_percentage': 0.035,
            'wing_width': 0.015,
            'expected_range': (475.26, 525.26),
            'range_width': 50.0,
            'total_width_pct': 0.10,
            'dte': 30
        }
    """
    # Get base OTM for short strikes
    base_otm = get_otm_percentage(prob_up, zone, 'SHORT')

    # Adjust for volatility
    adjusted_otm = adjust_otm_for_volatility(base_otm, vix_rank, iv_percentile)

    # Wing width (additional OTM for protection)
    wing_width = 0.015  # 1.5% wings

    # Calculate short strikes
    short_call = current_price * (1 + adjusted_otm)
    short_put = current_price * (1 - adjusted_otm)

    # Calculate long wing strikes
    long_call = short_call * (1 + wing_width)
    long_put = short_put * (1 - wing_width)

    # Calculate range metrics
    lower_bound = long_put
    upper_bound = long_call
    range_width = upper_bound - lower_bound
    total_width_pct = range_width / current_price

    # Estimate expected delta for short strikes
    short_call_delta = estimate_delta_from_otm(adjusted_otm, days_to_expiration)
    short_put_delta = estimate_delta_from_otm(adjusted_otm, days_to_expiration)

    return {
        'short_call': round(short_call, 2),
        'short_put': round(short_put, 2),
        'long_call_wing': round(long_call, 2),
        'long_put_wing': round(long_put, 2),
        'otm_percentage': round(adjusted_otm, 4),
        'wing_width': round(wing_width, 4),
        'expected_range': (round(lower_bound, 2), round(upper_bound, 2)),
        'range_width': round(range_width, 2),
        'total_width_pct': round(total_width_pct, 4),
        'dte': days_to_expiration,
        'short_call_delta': round(short_call_delta, 2),
        'short_put_delta': round(short_put_delta, 2)
    }


def generate_strike_recommendation(
    current_price: float,
    prob_up: float,
    zone: str,
    action: str,
    days_to_expiration: int = 5,
    vix_rank: Optional[float] = None,
    iv_percentile: Optional[float] = None
) -> Dict:
    """
    Main entry point: Generate strike price recommendations based on probability zone.

    This function integrates all strike selection logic and provides
    a clean interface for the prediction script.

    Args:
        current_price: Current QQQ price
        prob_up: Probability of UP movement (0.0 to 1.0)
        zone: Trading zone (STRONG_UP, STRONG_DOWN, SIDEWAYS)
        action: Trading action (SELL_PUT, SELL_CALL, IRON_CONDOR, NO_TRADE)
        days_to_expiration: Days until expiration (default: 5)
        vix_rank: Optional VIX rank for volatility adjustment
        iv_percentile: Optional IV percentile for volatility adjustment

    Returns:
        Dictionary with strike recommendation details

    Examples:
        >>> generate_strike_recommendation(500.0, 0.85, 'STRONG_UP', 'SELL_PUT', days_to_expiration=30)
        {...strike details...}

        >>> generate_strike_recommendation(500.0, 0.50, 'SIDEWAYS', 'IRON_CONDOR', days_to_expiration=21)
        {...iron condor strikes...}
    """
    if action == "NO_TRADE":
        return {
            'action': 'NO_TRADE',
            'reason': 'Low confidence zone - stay in cash'
        }

    if action == "SELL_PUT":
        strikes = calculate_single_leg_strike(
            current_price, prob_up, zone, 'PUT', days_to_expiration, vix_rank, iv_percentile
        )
        strikes['strategy'] = 'SELL_PUT'
        return strikes

    elif action == "SELL_CALL":
        strikes = calculate_single_leg_strike(
            current_price, prob_up, zone, 'CALL', days_to_expiration, vix_rank, iv_percentile
        )
        strikes['strategy'] = 'SELL_CALL'
        return strikes

    elif action == "IRON_CONDOR":
        strikes = calculate_iron_condor_strikes(
            current_price, prob_up, zone, days_to_expiration, vix_rank, iv_percentile
        )
        strikes['strategy'] = 'IRON_CONDOR'
        return strikes

    else:
        return {
            'action': 'UNKNOWN',
            'reason': f'Unknown action: {action}'
        }


# CLI testing function
if __name__ == '__main__':
    print("="*70)
    print("V2 STRIKE SELECTOR - TESTING")
    print("="*70)

    # Test different scenarios
    test_cases = [
        (500.0, 0.95, 'STRONG_UP', 'SELL_PUT'),
        (500.0, 0.75, 'STRONG_UP', 'SELL_PUT'),
        (500.0, 0.50, 'SIDEWAYS', 'IRON_CONDOR'),
        (500.0, 0.05, 'STRONG_DOWN', 'SELL_CALL'),
        (500.0, 0.25, 'STRONG_DOWN', 'SELL_CALL'),
    ]

    for price, prob, zone, action in test_cases:
        print(f"\n{'='*70}")
        print(f"Test: {action} | QQQ=${price} | P(UP)={prob*100:.0f}% | Zone={zone}")
        print('='*70)

        result = generate_strike_recommendation(price, prob, zone, action)

        if result['strategy'] == 'SELL_PUT':
            print(f"Strike: ${result['strike_price']}")
            print(f"OTM: {result['otm_percentage']*100:.1f}%")
            print(f"Delta: {result['expected_delta']}")
            print(f"Distance: ${result['distance_from_price']}")

        elif result['strategy'] == 'SELL_CALL':
            print(f"Strike: ${result['strike_price']}")
            print(f"OTM: {result['otm_percentage']*100:.1f}%")
            print(f"Delta: {result['expected_delta']}")
            print(f"Distance: ${result['distance_from_price']}")

        elif result['strategy'] == 'IRON_CONDOR':
            print(f"Short Call: ${result['short_call']}")
            print(f"Short Put:  ${result['short_put']}")
            print(f"Long Call Wing: ${result['long_call_wing']}")
            print(f"Long Put Wing:  ${result['long_put_wing']}")
            print(f"Range: ${result['expected_range'][0]} - ${result['expected_range'][1]}")
            print(f"Width: {result['total_width_pct']*100:.1f}%")

    print(f"\n{'='*70}")
    print("Testing complete!")
    print('='*70)
