#!/usr/bin/env python3
"""
V3 Realistic Slippage Model

Models slippage for backtesting based on:
- Option liquidity (volume, open interest)
- Volatility (VIX rank)
- Time of day
- Spread width
- Option delta (ITM/OTM)

Features:
- Dynamic slippage calculation
- Scenario-based fills (bid/mid/worse)
- Monte Carlo simulation
- Historical validation

Usage:
    from v3.slippage_model import SlippageModel

    model = SlippageModel()
    fill_price = model.calculate_fill_price(option_data, 'mid')
"""

import sqlite3
import logging
import numpy as np
from datetime import datetime, time
from typing import Dict, List, Optional, Tuple
from enum import Enum
import json

logger = logging.getLogger(__name__)


class FillScenario(Enum):
    """Fill price scenarios."""
    BID = "bid"           # Most conservative (worst fill)
    MID = "mid"           # Realistic average
    WORSE = "worse"       # Pessimistic (worse than mid)


class SlippageModel:
    """
    Realistic slippage model for options backtesting.

    Accounts for multiple factors affecting fill quality.
    """

    def __init__(
        self,
        db_path: str = 'v3/database/trading.db',
        base_slippage_per_contract: float = 0.05,
        liquidity_threshold_low: int = 100,
        liquidity_threshold_high: int = 1000,
        iv_rank_low: float = 0.30,
        iv_rank_high: float = 0.70,
        spread_width_threshold: float = 0.10
    ):
        """
        Initialize slippage model.

        Args:
            db_path: Path to trading database
            base_slippage_per_contract: Base slippage ($0.05 per contract)
            liquidity_threshold_low: Low volume threshold
            liquidity_threshold_high: High volume threshold
            iv_rank_low: Low IV rank threshold
            iv_rank_high: High IV rank threshold
            spread_width_threshold: Spread width threshold (% of premium)
        """
        self.db_path = db_path
        self.base_slippage = base_slippage_per_contract
        self.liquidity_threshold_low = liquidity_threshold_low
        self.liquidity_threshold_high = liquidity_threshold_high
        self.iv_rank_low = iv_rank_low
        self.iv_rank_high = iv_rank_high
        self.spread_width_threshold = spread_width_threshold

    def get_liquidity_multiplier(self, volume: int, open_interest: int = None) -> float:
        """
        Calculate liquidity multiplier for slippage.

        Low volume = higher slippage
        High volume = lower slippage

        Args:
            volume: Trading volume
            open_interest: Open interest (optional)

        Returns:
            Liquidity multiplier (0.5 to 3.0)
        """
        # Use volume or open interest, whichever is available
        liquidity_metric = volume if volume else (open_interest if open_interest else 500)

        if liquidity_metric < self.liquidity_threshold_low:
            # Low liquidity - high slippage
            multiplier = 2.0 + (self.liquidity_threshold_low - liquidity_metric) / 100.0
            return min(multiplier, 3.0)

        elif liquidity_metric < self.liquidity_threshold_high:
            # Normal liquidity
            return 1.0

        else:
            # High liquidity - low slippage
            multiplier = 1.0 - (liquidity_metric - self.liquidity_threshold_high) / 2000.0
            return max(multiplier, 0.5)

    def get_volatility_multiplier(self, iv_rank: float = None) -> float:
        """
        Calculate volatility multiplier for slippage.

        High volatility = wider spreads = higher slippage

        Args:
            iv_rank: IV rank (0.0 to 1.0)

        Returns:
            Volatility multiplier (0.8 to 1.5)
        """
        if iv_rank is None:
            # Default to middle
            return 1.0

        if iv_rank < self.iv_rank_low:
            # Low volatility - tight spreads
            return 0.8

        elif iv_rank > self.iv_rank_high:
            # High volatility - wide spreads
            excess = iv_rank - self.iv_rank_high
            return 1.3 + excess * 0.5

        else:
            # Normal volatility
            return 1.0

    def get_time_of_day_multiplier(self, trade_time: datetime = None) -> float:
        """
        Calculate time-of-day multiplier for slippage.

        Opening (9:30-10:00): Higher slippage (volatility)
        Closing (15:30-16:00): Higher slippage (volume)
        Mid-day: Lower slippage

        Args:
            trade_time: Trade execution time

        Returns:
            Time multiplier (0.8 to 1.3)
        """
        if trade_time is None:
            return 1.0

        hour = trade_time.hour
        minute = trade_time.minute
        time_decimal = hour + minute / 60.0

        # Opening: 9:30-10:00 ET (use market hours)
        if 9.5 <= time_decimal <= 10.0:
            return 1.3  # High volatility at open

        # Closing: 15:30-16:00 ET
        elif 15.5 <= time_decimal <= 16.0:
            return 1.2  # High volume at close

        # Lunch: 12:00-13:00 ET
        elif 12.0 <= time_decimal <= 13.0:
            return 0.9  # Lower activity

        # Normal hours
        else:
            return 1.0

    def get_delta_multiplier(self, delta: float = None) -> float:
        """
        Calculate delta-based multiplier for slippage.

        Far OTM options: Lower liquidity, higher slippage
        ATM/ITM options: Higher liquidity, lower slippage

        Args:
            delta: Option delta

        Returns:
            Delta multiplier (0.9 to 1.2)
        """
        if delta is None:
            return 1.0

        abs_delta = abs(delta)

        # Far OTM (|delta| < 0.1): Lower liquidity
        if abs_delta < 0.1:
            return 1.2

        # Near ATM (0.3 < |delta| < 0.4): Best liquidity
        elif 0.3 < abs_delta < 0.4:
            return 0.9

        # ITM (|delta| > 0.6): Good liquidity
        elif abs_delta > 0.6:
            return 0.95

        else:
            return 1.0

    def calculate_spread_width_multiplier(
        self,
        bid: float,
        ask: float,
        premium: float
    ) -> float:
        """
        Calculate multiplier based on spread width.

        Wider spreads = higher slippage

        Args:
            bid: Bid price
            ask: Ask price
            premium: Mid price (premium)

        Returns:
            Spread multiplier (1.0 to 2.0)
        """
        if not bid or not ask or not premium:
            return 1.0

        spread = ask - bid
        spread_pct = spread / premium if premium > 0 else 0

        # Wide spread
        if spread_pct > self.spread_width_threshold:
            excess = spread_pct - self.spread_width_threshold
            return 1.0 + excess * 5.0  # Rapid increase for wide spreads

        else:
            return 1.0

    def calculate_slippage(
        self,
        option_data: Dict,
        scenario: FillScenario = FillScenario.MID
    ) -> float:
        """
        Calculate slippage for an option.

        Args:
            option_data: Dict with bid, ask, volume, delta, etc.
            scenario: Fill scenario (bid/mid/worse)

        Returns:
            Slippage in dollars per contract
        """
        bid = option_data.get('bid')
        ask = option_data.get('ask')
        volume = option_data.get('volume', 500)
        open_interest = option_data.get('open_interest')
        delta = option_data.get('delta')
        iv_rank = option_data.get('iv_rank', 0.50)
        trade_time = option_data.get('trade_time', datetime.now())

        # Calculate premium
        premium = option_data.get('premium')
        if not premium and bid and ask:
            premium = (bid + ask) / 2.0

        if not premium:
            premium = 1.0  # Default

        # Calculate multipliers
        liquidity_mult = self.get_liquidity_multiplier(volume, open_interest)
        vol_mult = self.get_volatility_multiplier(iv_rank)
        time_mult = self.get_time_of_day_multiplier(trade_time)
        delta_mult = self.get_delta_multiplier(delta)

        # Spread width multiplier
        spread_mult = 1.0
        if bid and ask:
            spread_mult = self.calculate_spread_width_multiplier(bid, ask, premium)

        # Combined multiplier
        combined_mult = liquidity_mult * vol_mult * time_mult * delta_mult * spread_mult

        # Calculate base slippage
        slippage = self.base_slippage * combined_mult

        # Apply scenario adjustment
        if scenario == FillScenario.BID:
            # Most pessimistic - fill at bid (sell) or ask (buy)
            # Slippage is half the spread
            if bid and ask:
                slippage = (ask - bid) / 2.0 * combined_mult
            else:
                slippage *= 1.5

        elif scenario == FillScenario.WORSE:
            # Worse than mid
            slippage *= 1.3

        else:  # MID
            # Average case - use calculated slippage
            pass

        return slippage

    def simulate_fill_scenarios(
        self,
        option_data: Dict,
        num_simulations: int = 1000
    ) -> Dict:
        """
        Monte Carlo simulation of fill scenarios.

        Args:
            option_data: Option data dict
            num_simulations: Number of simulations

        Returns:
            Dict with fill distribution
        """
        slippages = []

        for _ in range(num_simulations):
            # Random scenario selection
            # 30% bid, 50% mid, 20% worse
            rand = np.random.random()

            if rand < 0.30:
                scenario = FillScenario.BID
            elif rand < 0.80:
                scenario = FillScenario.MID
            else:
                scenario = FillScenario.WORSE

            slippage = self.calculate_slippage(option_data, scenario)
            slippages.append(slippage)

        # Calculate statistics
        return {
            'mean': np.mean(slippages),
            'median': np.median(slippages),
            'std': np.std(slippages),
            'min': np.min(slippages),
            'max': np.max(slippages),
            'percentile_25': np.percentile(slippages, 25),
            'percentile_75': np.percentile(slippages, 75),
            'percentile_90': np.percentile(slippages, 90),
            'percentile_95': np.percentile(slippages, 95)
        }

    def calculate_fill_price(
        self,
        option_data: Dict,
        action: str,
        scenario: FillScenario = FillScenario.MID
    ) -> float:
        """
        Calculate actual fill price for an option.

        Args:
            option_data: Option data dict
            action: 'BUY' or 'SELL'
            scenario: Fill scenario

        Returns:
            Fill price
        """
        bid = option_data.get('bid')
        ask = option_data.get('ask')
        premium = option_data.get('premium')

        if not premium and bid and ask:
            premium = (bid + ask) / 2.0

        if not premium:
            return 0.0

        # Calculate slippage
        slippage = self.calculate_slippage(option_data, scenario)

        # Apply slippage based on action
        if action == 'SELL':
            # Selling options: fill at mid - slippage (worse price)
            fill_price = premium - slippage
        else:  # BUY
            # Buying options: fill at mid + slippage (worse price)
            fill_price = premium + slippage

        return fill_price

    def backtest_with_realistic_fills(
        self,
        trades: List[Dict],
        num_simulations: int = 100
    ) -> Dict:
        """
        Run backtest with realistic fill assumptions.

        Args:
            trades: List of trade dicts
            num_simulations: Monte Carlo simulations

        Returns:
            Backtest results with fill impact
        """
        results = {
            'original_total_pnl': 0.0,
            'realistic_pnl_mean': 0.0,
            'realistic_pnl_median': 0.0,
            'slippage_impact_mean': 0.0,
            'slippage_impact_pct': 0.0,
            'simulations': []
        }

        for sim in range(num_simulations):
            total_pnl = 0.0

            for trade in trades:
                # Entry slippage
                entry_slippage = self.calculate_slippage(
                    trade.get('entry_option_data', {}),
                    np.random.choice([
                        FillScenario.BID,
                        FillScenario.MID,
                        FillScenario.WORSE
                    ], p=[0.3, 0.5, 0.2])
                )

                # Exit slippage
                exit_slippage = self.calculate_slippage(
                    trade.get('exit_option_data', {}),
                    np.random.choice([
                        FillScenario.BID,
                        FillScenario.MID,
                        FillScenario.WORSE
                    ], p=[0.3, 0.5, 0.2])
                )

                # Calculate P&L with slippage
                original_pnl = trade.get('profit_loss', 0.0)
                pnl_with_slippage = original_pnl - (entry_slippage + exit_slippage)

                total_pnl += pnl_with_slippage

            results['simulations'].append(total_pnl)

        # Calculate statistics
        results['original_total_pnl'] = sum(t.get('profit_loss', 0.0) for t in trades)
        results['realistic_pnl_mean'] = np.mean(results['simulations'])
        results['realistic_pnl_median'] = np.median(results['simulations'])
        results['slippage_impact_mean'] = results['original_total_pnl'] - results['realistic_pnl_mean']
        results['slippage_impact_pct'] = (
            results['slippage_impact_mean'] / abs(results['original_total_pnl'])
            if results['original_total_pnl'] != 0 else 0
        )

        return results

    def print_slippage_analysis(self, option_data: Dict):
        """Print detailed slippage analysis for an option."""
        print("\n" + "=" * 70)
        print("SLIPPAGE ANALYSIS".center(70))
        print("=" * 70)

        # Option info
        print(f"\nOption Data:")
        print(f"  Bid/Ask: ${option_data.get('bid', 0):.2f} / ${option_data.get('ask', 0):.2f}")
        print(f"  Volume: {option_data.get('volume', 'N/A')}")
        print(f"  Delta: {option_data.get('delta', 'N/A')}")
        print(f"  IV Rank: {option_data.get('iv_rank', 'N/A')}")

        # Slippage by scenario
        print(f"\nSlippage by Scenario:")
        for scenario in [FillScenario.BID, FillScenario.MID, FillScenario.WORSE]:
            slippage = self.calculate_slippage(option_data, scenario)
            print(f"  {scenario.value.upper():<6}: ${slippage:.3f} per contract")

        # Monte Carlo simulation
        print(f"\nMonte Carlo Simulation (1000 runs):")
        sim_results = self.simulate_fill_scenarios(option_data, 1000)

        print(f"  Mean slippage:   ${sim_results['mean']:.3f}")
        print(f"  Median slippage: ${sim_results['median']:.3f}")
        print(f"  Std dev:         ${sim_results['std']:.3f}")
        print(f"  Min:             ${sim_results['min']:.3f}")
        print(f"  Max:             ${sim_results['max']:.3f}")
        print(f"  75th percentile: ${sim_results['percentile_75']:.3f}")
        print(f"  90th percentile: ${sim_results['percentile_90']:.3f}")
        print(f"  95th percentile: ${sim_results['percentile_95']:.3f}")

        print("\n" + "=" * 70)


# Convenience functions

def calculate_realistic_slippage(option_data: Dict, scenario: str = 'mid') -> float:
    """
    Calculate realistic slippage for an option.

    Args:
        option_data: Option data dict
        scenario: 'bid', 'mid', or 'worse'

    Returns:
        Slippage per contract
    """
    model = SlippageModel()

    scenario_enum = FillScenario.BID if scenario == 'bid' else (
        FillScenario.WORSE if scenario == 'worse' else FillScenario.MID
    )

    return model.calculate_slippage(option_data, scenario_enum)


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    model = SlippageModel()

    # Test slippage calculation
    if len(sys.argv) > 1 and sys.argv[1] == '--test':
        # Sample option data
        option_data = {
            'bid': 1.50,
            'ask': 1.60,
            'premium': 1.55,
            'volume': 500,
            'open_interest': 1000,
            'delta': 0.35,
            'iv_rank': 0.50,
            'trade_time': datetime.now()
        }

        model.print_slippage_analysis(option_data)

    # Test scenarios
    elif len(sys.argv) > 1 and sys.argv[1] == '--scenarios':
        # Low liquidity option
        print("\n--- Low Liquidity Option ---")
        option_data = {
            'bid': 0.80,
            'ask': 1.00,
            'premium': 0.90,
            'volume': 50,
            'delta': 0.15,
            'iv_rank': 0.60
        }

        for scenario in ['bid', 'mid', 'worse']:
            slippage = calculate_realistic_slippage(option_data, scenario)
            print(f"  {scenario}: ${slippage:.3f}")

        # High liquidity option
        print("\n--- High Liquidity Option ---")
        option_data = {
            'bid': 2.00,
            'ask': 2.05,
            'premium': 2.025,
            'volume': 5000,
            'delta': 0.35,
            'iv_rank': 0.40
        }

        for scenario in ['bid', 'mid', 'worse']:
            slippage = calculate_realistic_slippage(option_data, scenario)
            print(f"  {scenario}: ${slippage:.3f}")

    else:
        print("Usage:")
        print("  python3 slippage_model.py --test         # Test slippage calculation")
        print("  python3 slippage_model.py --scenarios    # Test different scenarios")
