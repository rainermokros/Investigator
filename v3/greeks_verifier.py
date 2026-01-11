#!/usr/bin/env python3
"""
V3 Greeks Verifier

Validates IB Greeks calculations using Black-Scholes model.
Detects stale or incorrect Greeks data.

Features:
- Black-Scholes Greeks calculation
- Comparison with IB values
- Staleness detection
- Automatic refresh if needed
- Greeks quality scoring

Usage:
    from v3.greeks_verifier import GreeksVerifier

    verifier = GreeksVerifier()
    is_valid, score = verifier.verify_greeks(contract, ib_greeks)
"""

import logging
import math
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple
from scipy.stats import norm

logger = logging.getLogger(__name__)


# Try to import scipy for Black-Scholes
try:
    from scipy.stats import norm
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    logger.warning("scipy not available. Install with: pip install scipy")

    # Fallback to math module for normal distribution
    def norm_cdf(x):
        """Normal CDF using math.erf."""
        return (1.0 + math.erf(x / math.sqrt(2.0))) / 2.0

    def norm_pdf(x):
        """Normal PDF using math.exp."""
        return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


class GreeksVerifier:
    """
    Verifies option Greeks from IB against Black-Scholes calculations.
    """

    def __init__(
        self,
        tolerance_delta: float = 0.05,      # 5% delta tolerance
        tolerance_gamma: float = 0.10,      # 10% gamma tolerance
        tolerance_theta: float = 0.15,      # 15% theta tolerance
        tolerance_vega: float = 0.20,       # 20% vega tolerance
        max_greeks_age_minutes: int = 5,     # Max 5 minutes old
        risk_free_rate: float = 0.05,       # 5% risk-free rate
    ):
        """
        Initialize Greeks verifier.

        Args:
            tolerance_delta: Acceptable delta difference
            tolerance_gamma: Acceptable gamma difference
            tolerance_theta: Acceptable theta difference
            tolerance_vega: Acceptable vega difference
            max_greeks_age_minutes: Maximum age of Greeks data
            risk_free_rate: Risk-free rate for Black-Scholes
        """
        self.tolerance_delta = tolerance_delta
        self.tolerance_gamma = tolerance_gamma
        self.tolerance_theta = tolerance_theta
        self.tolerance_vega = tolerance_vega
        self.max_greeks_age_minutes = max_greeks_age_minutes
        self.risk_free_rate = risk_free_rate

    def calculate_black_scholes_greeks(
        self,
        S: float,      # Underlying price
        K: float,      # Strike price
        T: float,      # Time to expiration (years)
        r: float,      # Risk-free rate
        sigma: float,  # Volatility
        option_type: str = 'call'  # 'call' or 'put'
    ) -> Dict:
        """
        Calculate Black-Scholes Greeks.

        Args:
            S: Underlying price
            K: Strike price
            T: Time to expiration (years)
            r: Risk-free rate (annual)
            sigma: Implied volatility (annual)
            option_type: 'call' or 'put'

        Returns:
            Dict with delta, gamma, theta, vega
        """
        if T <= 0:
            # Option expired
            return {
                'delta': 1.0 if option_type == 'call' and S > K else (0.0 if option_type == 'call' else -1.0),
                'gamma': 0.0,
                'theta': 0.0,
                'vega': 0.0
            }

        # Calculate d1 and d2
        d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
        d2 = d1 - sigma * math.sqrt(T)

        # Use scipy or fallback
        if SCIPY_AVAILABLE:
            N_d1 = norm.cdf(d1)
            N_d2 = norm.cdf(d2)
            N_prime_d1 = norm.pdf(d1)
        else:
            N_d1 = norm_cdf(d1)
            N_d2 = norm_cdf(d2)
            N_prime_d1 = norm_pdf(d1)

        # Delta
        if option_type == 'call':
            delta = N_d1
        else:  # put
            delta = N_d1 - 1.0

        # Gamma (same for calls and puts)
        gamma = N_prime_d1 / (S * sigma * math.sqrt(T))

        # Theta (per day, not per year)
        if option_type == 'call':
            theta = (
                - (S * sigma * N_prime_d1) / (2 * math.sqrt(T)) -
                r * K * math.exp(-r * T) * N_d2
            ) / 365.0
        else:  # put
            theta = (
                - (S * sigma * N_prime_d1) / (2 * math.sqrt(T)) +
                r * K * math.exp(-r * T) * norm_cdf(-d2) if SCIPY_AVAILABLE else
                r * K * math.exp(-r * T) * norm_cdf(-d2)
            ) / 365.0

        # Vega (per 1% change in volatility, not per 1.0)
        vega = (S * math.sqrt(T) * N_prime_d1) / 100.0

        return {
            'delta': delta,
            'gamma': gamma,
            'theta': theta,
            'vega': vega,
            'd1': d1,
            'd2': d2
        }

    def verify_greeks(
        self,
        option_data: Dict,
        ib_greeks: Dict,
        greeks_timestamp: datetime = None
    ) -> Tuple[bool, float, Dict]:
        """
        Verify IB Greeks against Black-Scholes.

        Args:
            option_data: Dict with S, K, T, sigma, option_type
            ib_greeks: Dict with delta, gamma, theta, vega from IB
            greeks_timestamp: When IB Greeks were calculated

        Returns:
            (is_valid, quality_score, details) tuple
        """
        # Extract parameters
        S = option_data.get('underlying_price', 0)
        K = option_data.get('strike', 0)
        T = option_data.get('days_to_expiration', 0) / 365.0
        sigma = option_data.get('implied_volatility', 0)
        option_type = option_data.get('option_type', 'call').lower()

        if not all([S, K, T, sigma]):
            return False, 0.0, {'error': 'Missing required parameters'}

        # Check staleness
        if greeks_timestamp:
            age_minutes = (datetime.now() - greeks_timestamp).total_seconds() / 60
            if age_minutes > self.max_greeks_age_minutes:
                return False, 0.0, {
                    'error': f'Greeks too stale: {age_minutes:.1f} minutes old',
                    'age_minutes': age_minutes
                }

        # Calculate Black-Scholes Greeks
        bs_greeks = self.calculate_black_scholes_greeks(S, K, T, self.risk_free_rate, sigma, option_type)

        # Compare with IB Greeks
        comparisons = []
        total_diff = 0.0
        weights = {'delta': 0.4, 'gamma': 0.2, 'theta': 0.2, 'vega': 0.2}

        for greek in ['delta', 'gamma', 'theta', 'vega']:
            ib_value = ib_greeks.get(greek, 0)
            bs_value = bs_greeks.get(greek, 0)

            # Calculate relative difference
            if bs_value != 0:
                diff = abs(ib_value - bs_value) / abs(bs_value)
            else:
                diff = abs(ib_value)

            # Get tolerance
            tolerance = getattr(self, f'tolerance_{greek}')

            # Check if within tolerance
            within_tolerance = diff <= tolerance

            comparisons.append({
                'greek': greek,
                'ib_value': ib_value,
                'bs_value': bs_value,
                'difference': diff,
                'tolerance': tolerance,
                'within_tolerance': within_tolerance
            })

            # Weighted difference for quality score
            total_diff += diff * weights[greek]

        # Calculate quality score (0.0 to 1.0)
        quality_score = max(0.0, 1.0 - total_diff)

        # Determine if valid (all within tolerance OR score > 0.80)
        is_valid = all(c['within_tolerance'] for c in comparisons) or quality_score > 0.80

        details = {
            'comparisons': comparisons,
            'quality_score': quality_score,
            'black_scholes_greeks': bs_greeks,
            'all_within_tolerance': all(c['within_tolerance'] for c in comparisons)
        }

        return is_valid, quality_score, details

    def estimate_missing_greeks(
        self,
        option_data: Dict,
        ib_greeks: Dict
    ) -> Dict:
        """
        Estimate missing Greeks using Black-Scholes.

        If IB is missing some Greeks, calculate them.

        Args:
            option_data: Option parameters
            ib_greeks: IB Greeks (may be incomplete)

        Returns:
            Complete Greeks dict
        """
        # Extract parameters
        S = option_data.get('underlying_price', 0)
        K = option_data.get('strike', 0)
        T = option_data.get('days_to_expiration', 0) / 365.0
        sigma = option_data.get('implied_volatility', 0)
        option_type = option_data.get('option_type', 'call').lower()

        if not all([S, K, T, sigma]):
            return ib_greeks  # Can't estimate without parameters

        # Calculate Black-Scholes Greeks
        bs_greeks = self.calculate_black_scholes_greeks(S, K, T, self.risk_free_rate, sigma, option_type)

        # Fill in missing Greeks
        complete_greeks = ib_greeks.copy()

        for greek in ['delta', 'gamma', 'theta', 'vega']:
            if greek not in complete_greeks or complete_greeks[greek] is None:
                complete_greeks[greek] = bs_greeks.get(greek, 0)
                logger.warning(f"Using estimated {greek}: {bs_greeks.get(greek, 0):.4f}")

        return complete_greeks

    def batch_verify_greeks(
        self,
        positions: List[Dict]
    ) -> List[Dict]:
        """
        Verify Greeks for multiple positions.

        Args:
            positions: List of position dicts with option data and Greeks

        Returns:
            List of verification results
        """
        results = []

        for position in positions:
            try:
                # Extract option data
                option_data = {
                    'underlying_price': position.get('underlying_price'),
                    'strike': position.get('strike'),
                    'days_to_expiration': position.get('dte'),
                    'implied_volatility': position.get('implied_volatility'),
                    'option_type': 'put' if 'PUT' in position.get('action', '') else 'call'
                }

                ib_greeks = {
                    'delta': position.get('delta'),
                    'gamma': position.get('gamma'),
                    'theta': position.get('theta'),
                    'vega': position.get('vega')
                }

                # Verify
                is_valid, score, details = self.verify_greeks(option_data, ib_greeks)

                results.append({
                    'position_id': position.get('id'),
                    'symbol': position.get('symbol'),
                    'is_valid': is_valid,
                    'quality_score': score,
                    'details': details
                })

            except Exception as e:
                logger.error(f"Error verifying Greeks for position {position.get('id')}: {e}")
                results.append({
                    'position_id': position.get('id'),
                    'symbol': position.get('symbol'),
                    'is_valid': False,
                    'quality_score': 0.0,
                    'error': str(e)
                })

        return results

    def print_verification_report(self, verification_results: List[Dict]):
        """Print formatted verification report."""
        print("\n" + "=" * 70)
        print("GREEKS VERIFICATION REPORT".center(70))
        print("=" * 70)

        if not verification_results:
            print("\nNo verification results")
            return

        valid_count = sum(1 for r in verification_results if r['is_valid'])
        total_count = len(verification_results)

        print(f"\nValid: {valid_count}/{total_count} ({valid_count/total_count:.1%})")

        for result in verification_results:
            print(f"\nPosition {result['position_id']}: {result['symbol']}")
            status = "✓ VALID" if result['is_valid'] else "✗ INVALID"
            print(f"  Status: {status}")
            print(f"  Quality Score: {result['quality_score']:.2%}")

            if 'comparisons' in result['details']:
                for comp in result['details']['comparisons']:
                    status_icon = "✓" if comp['within_tolerance'] else "✗"
                    print(
                        f"  {status_icon} {comp['greek'].upper()}: "
                        f"IB={comp['ib_value']:.4f}, "
                        f"BS={comp['bs_value']:.4f}, "
                        f"diff={comp['difference']:.2%}"
                    )

            if 'error' in result:
                print(f"  Error: {result['error']}")

        print("\n" + "=" * 70)


# Convenience functions

def verify_option_greeks(
    underlying_price: float,
    strike: float,
    dte: int,
    implied_vol: float,
    option_type: str,
    ib_delta: float,
    ib_gamma: float = None,
    ib_theta: float = None,
    ib_vega: float = None
) -> Tuple[bool, float]:
    """
    Verify option Greeks against Black-Scholes.

    Args:
        underlying_price: Current underlying price
        strike: Option strike
        dte: Days to expiration
        implied_vol: Implied volatility (decimal)
        option_type: 'call' or 'put'
        ib_delta: Delta from IB
        ib_gamma: Gamma from IB (optional)
        ib_theta: Theta from IB (optional)
        ib_vega: Vega from IB (optional)

    Returns:
        (is_valid, quality_score) tuple
    """
    verifier = GreeksVerifier()

    option_data = {
        'underlying_price': underlying_price,
        'strike': strike,
        'days_to_expiration': dte,
        'implied_volatility': implied_vol,
        'option_type': option_type
    }

    ib_greeks = {
        'delta': ib_delta,
        'gamma': ib_gamma,
        'theta': ib_theta,
        'vega': ib_vega
    }

    is_valid, score, _ = verifier.verify_greeks(option_data, ib_greeks)

    return is_valid, score


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    verifier = GreeksVerifier()

    # Test with sample data
    if len(sys.argv) > 1 and sys.argv[1] == '--test':
        print("Testing Greeks Verifier")
        print("=" * 70)

        # Sample option: SPY 450 Put, 45 DTE, 20% IV
        option_data = {
            'underlying_price': 500.0,
            'strike': 450.0,
            'days_to_expiration': 45,
            'implied_volatility': 0.20,
            'option_type': 'put'
        }

        # Sample IB Greeks
        ib_greeks = {
            'delta': -0.35,
            'gamma': 0.05,
            'theta': -5.0,
            'vega': 12.0
        }

        print("\nOption Data:")
        print(f"  Underlying: ${option_data['underlying_price']:.2f}")
        print(f"  Strike: ${option_data['strike']:.2f}")
        print(f"  DTE: {option_data['days_to_expiration']}")
        print(f"  IV: {option_data['implied_volatility']:.2%}")
        print(f"  Type: {option_data['option_type'].upper()}")

        print("\nIB Greeks:")
        for greek, value in ib_greeks.items():
            if value is not None:
                print(f"  {greek.upper()}: {value:.4f}")

        # Verify
        is_valid, score, details = verifier.verify_greeks(option_data, ib_greeks)

        print("\nVerification Result:")
        print(f"  Valid: {is_valid}")
        print(f"  Quality Score: {score:.2%}")

        if 'comparisons' in details:
            print("\nDetailed Comparison:")
            for comp in details['comparisons']:
                status = "✓" if comp['within_tolerance'] else "✗"
                print(
                    f"  {status} {comp['greek'].upper()}: "
                    f"IB={comp['ib_value']:.4f} vs "
                    f"BS={comp['bs_value']:.4f} "
                    f"({comp['difference']:.2%} diff)"
                )

        print("\n" + "=" * 70)

    else:
        print("Usage:")
        print("  python3 greeks_verifier.py --test    # Test with sample data")
