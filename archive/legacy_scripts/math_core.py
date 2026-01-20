"""
Math Core - Agent 3: Growth-Optimal Position Sizing

This agent calculates position sizes using mathematical principles (Kelly Criterion,
Fractional Kelly) to maximize growth while preventing Gambler's Ruin.
"""

import sqlite3
import numpy as np
from typing import Dict, List, Optional, Tuple
from pandas import DataFrame
from datetime import datetime
from vrp_analyzer import VRPAnalyzer


class MathCore:
    """
    Calculates position sizes using Kelly Criterion.

    Uses:
    - Kelly Criterion for optimal bet sizing
    - Fractional Kelly for negative skewness (options)
    - VIX-based scaling for regime awareness
    - Correlation monitoring for diversification
    """

    def __init__(self, portfolio_value: float, db_path: str = '/home/bigballs/project/bot/db/ib_ulty.db'):
        """
        Initialize Math Core.

        Args:
            portfolio_value: Total portfolio value in USD
            db_path: Path to SQLite database
        """
        self.portfolio_value = portfolio_value
        self.db_path = db_path
        self.vrp_analyzer = VRPAnalyzer(db_path)

        # Kelly parameters
        self.fractional_kelly = 0.25  # Conservative fractional Kelly
        self.max_position_pct = 0.20  # Max 20% of portfolio in one position
        self.default_kelly = 0.02  # Default 2% if no history

    def calculate_position_sizes(self, trade_candidates: List[Dict],
                                 existing_positions: List[Dict] = None) -> List[Dict]:
        """
        Calculate position sizes for trade candidates.

        Args:
            trade_candidates: List of trade candidates from Volatility Desk
            existing_positions: List of existing positions (for correlation check)

        Returns:
            List of positions with sizes:
            [
                {
                    'symbol': 'AAPL',
                    'strike': 150.0,
                    'quantity': 2,
                    'position_size': 5000.00,
                    'kelly_fraction': 0.10,
                    'premium_collected': 500.00
                },
                ...
            ]
        """
        print(f"🧮 Step 3: Math Core - Calculating position sizes...")

        if existing_positions is None:
            existing_positions = []

        # Get VIX Rank for scaling
        vix_rank = self.vrp_analyzer.calculate_vix_rank()

        # Calculate base Kelly from historical performance
        kelly_base = self.calculate_kelly_from_history()

        if kelly_base is None:
            kelly_base = self.default_kelly

        # Apply fractional Kelly for negative skew
        kelly_fractional = kelly_base * self.fractional_kelly

        # Scale by VIX Rank
        kelly_scaled = self.scale_by_vix(kelly_fractional, vix_rank)

        print(f"   Base Kelly: {kelly_base:.2%}")
        print(f"   Fractional Kelly: {kelly_fractional:.2%}")
        print(f"   VIX-Adjusted Kelly: {kelly_scaled:.2%}")

        positions = []
        for candidate in trade_candidates:
            # Check correlation with existing positions
            if self.check_correlation(candidate['symbol'], existing_positions):
                print(f"   ⚠️  Skipping {candidate['symbol']}: Too correlated with existing positions")
                continue

            # Calculate position size
            position_size = self.portfolio_value * kelly_scaled

            # Enforce max position cap
            position_size = min(position_size, self.portfolio_value * self.max_position_pct)

            # Calculate number of contracts
            premium_per_contract = candidate['premium'] * 100  # $ per contract
            quantity = int(position_size / (candidate['strike'] * 100))

            if quantity < 1:
                continue  # Skip if can't afford at least 1 contract

            # Recalculate actual position size
            actual_position_size = quantity * candidate['strike'] * 100

            # Calculate premium collected
            premium_collected = quantity * premium_per_contract

            position = {
                'symbol': candidate['symbol'],
                'strike': candidate['strike'],
                'dte': candidate['dte'],
                'quantity': quantity,
                'position_size': actual_position_size,
                'kelly_fraction': kelly_scaled,
                'premium_collected': premium_collected,
                'delta': candidate['delta'],
                'expected_return': candidate['expected_return'],
                'risk_score': candidate['risk_score'],
                'timestamp': datetime.now().isoformat()
            }

            positions.append(position)

        print(f"   ✅ Sized {len(positions)} positions")

        # Check portfolio heat
        self.check_portfolio_heat(positions, existing_positions)

        return positions

    def calculate_kelly_from_history(self) -> Optional[float]:
        """
        Calculate Kelly fraction from historical trade outcomes.

        Kelly formula: f* = (bp - q) / b
        where:
            b = avg_win / avg_loss (odds)
            p = win_rate
            q = 1 - p (loss_rate)

        Returns:
            Kelly fraction, or None if no history
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Check if we have trade history
            cursor.execute(
                """SELECT COUNT(*) FROM wheel_trades
                   WHERE outcome IS NOT NULL"""
            )

            count = cursor.fetchone()[0]

            if count == 0:
                return None  # No history

            # Get win/loss statistics
            cursor.execute(
                """SELECT
                    SUM(CASE WHEN outcome > 0 THEN 1 ELSE 0 END) as wins,
                    SUM(CASE WHEN outcome <= 0 THEN 1 ELSE 0 END) as losses,
                    AVG(CASE WHEN outcome > 0 THEN premium_collected ELSE NULL END) as avg_win,
                    AVG(CASE WHEN outcome <= 0 THEN -outcome ELSE NULL END) as avg_loss
                   FROM wheel_trades
                   WHERE outcome IS NOT NULL"""
            )

            row = cursor.fetchone()
            conn.close()

            if row is None or row[1] == 0:
                return None

            wins, losses, avg_win, avg_loss = row

            if losses == 0 or avg_loss == 0:
                return None  # Can't calculate if no losses

            # Calculate Kelly
            total_trades = wins + losses
            win_rate = wins / total_trades
            odds = avg_win / avg_loss

            kelly = (odds * win_rate - (1 - win_rate)) / odds

            return max(0, kelly)  # Never negative

        except Exception as e:
            print(f"⚠️  Warning: Could not calculate Kelly from history: {e}")
            return None

    def scale_by_vix(self, kelly_fraction: float, vix_rank: Optional[float]) -> float:
        """
        Scale position size based on VIX Rank.

        Args:
            kelly_fraction: Base Kelly fraction
            vix_rank: VIX Rank (0-100)

        Returns:
            Scaled Kelly fraction
        """
        if vix_rank is None:
            return kelly_fraction

        if vix_rank > 80:
            # Double down on fear (VRP is rich)
            return kelly_fraction * 1.5
        elif vix_rank > 50:
            # Normal size
            return kelly_fraction * 1.0
        else:
            # Take chips off table when premiums are thin
            return kelly_fraction * 0.5

    def check_correlation(self, new_symbol: str, existing_positions: List[Dict]) -> bool:
        """
        Check if new symbol is too correlated with existing positions.

        Args:
            new_symbol: New symbol to check
            existing_positions: List of existing positions

        Returns:
            True if too correlated (should skip), False otherwise
        """
        if not existing_positions:
            return False

        # Simple check: same sector or highly correlated symbols
        # In practice, you'd use historical returns to calculate correlation

        # Known high correlations
        correlated_pairs = {
            'AAPL': ['MSFT', 'GOOGL', 'META'],
            'MSFT': ['AAPL', 'GOOGL'],
            'GOOGL': ['AAPL', 'MSFT', 'META'],
            'META': ['AAPL', 'GOOGL'],
            'JPM': ['BAC', 'WFC', 'C'],
            'BAC': ['JPM', 'WFC', 'C'],
        }

        # Get symbols from existing positions
        existing_symbols = [p['symbol'] for p in existing_positions if 'symbol' in p]

        # Check if new symbol is correlated with any existing
        for existing_symbol in existing_symbols:
            if existing_symbol in correlated_pairs.get(new_symbol, []):
                return True  # Too correlated
            if new_symbol in correlated_pairs.get(existing_symbol, []):
                return True  # Too correlated

        return False  # OK to add

    def check_portfolio_heat(self, new_positions: List[Dict], existing_positions: List[Dict]):
        """
        Check total portfolio exposure (heat).

        Warn if total exposure > 100%.

        Args:
            new_positions: List of new positions
            existing_positions: List of existing positions
        """
        # Calculate total delta (exposure)
        total_delta = sum(p.get('delta', 0) * p.get('quantity', 0) for p in new_positions)
        total_delta += sum(p.get('delta', 0) * p.get('quantity', 0) for p in existing_positions)

        # Calculate total position size
        total_size = sum(p['position_size'] for p in new_positions)
        total_size += sum(p.get('position_size', 0) for p in existing_positions)

        # Calculate portfolio heat
        portfolio_heat = total_size / self.portfolio_value

        print(f"\n📊 Portfolio Heat Analysis:")
        print(f"   Total exposure: {total_size:,.2f} / {self.portfolio_value:,.2f} ({portfolio_heat:.1%})")
        print(f"   Total delta: {total_delta:.2f}")

        if portfolio_heat > 1.0:
            print(f"   ⚠️  WARNING: Portfolio heat > 100% (over-leveraged)")
        elif portfolio_heat > 0.80:
            print(f"   ⚠️  CAUTION: Portfolio heat > 80%")
        else:
            print(f"   ✅ Portfolio heat within acceptable range")

    def calculate_contracts(self, position_size: float, premium: float, strike: float) -> int:
        """
        Calculate number of option contracts.

        Args:
            position_size: Dollar amount to allocate
            premium: Premium per share
            strike: Strike price

        Returns:
            Number of contracts
        """
        # Each contract controls 100 shares
        notional_per_contract = strike * 100

        # Calculate number of contracts
        contracts = int(position_size / notional_per_contract)

        return max(1, contracts)  # At least 1 contract

    def save_positions(self, positions: List[Dict]):
        """
        Save positions to database.

        Args:
            positions: List of position dictionaries
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Create table if not exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS wheel_positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT,
                    strike REAL,
                    dte INTEGER,
                    quantity INTEGER,
                    position_size REAL,
                    kelly_fraction REAL,
                    premium_collected REAL,
                    delta REAL,
                    expected_return REAL,
                    risk_score REAL,
                    status TEXT DEFAULT 'pending',
                    entry_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                    exit_date DATETIME,
                    outcome REAL
                )
            """)

            # Insert positions
            for position in positions:
                cursor.execute(
                    """INSERT INTO wheel_positions
                       (symbol, strike, dte, quantity, position_size, kelly_fraction,
                        premium_collected, delta, expected_return, risk_score, status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (position['symbol'], position['strike'], position['dte'],
                     position['quantity'], position['position_size'], position['kelly_fraction'],
                     position['premium_collected'], position['delta'],
                     position['expected_return'], position['risk_score'], 'pending')
                )

            conn.commit()
            conn.close()

            print(f"   💾 Saved {len(positions)} positions to database")

        except Exception as e:
            print(f"   ⚠️  Warning: Could not save positions: {e}")

    def print_summary(self, positions: List[Dict]):
        """
        Print summary of positions.

        Args:
            positions: List of position dictionaries
        """
        if not positions:
            print("   No positions to display")
            return

        print("\n" + "="*100)
        print("MATH CORE - POSITION SIZES")
        print("="*100)

        total_premium = sum(p['premium_collected'] for p in positions)
        total_size = sum(p['position_size'] for p in positions)

        print(f"\nTotal Positions: {len(positions)}")
        print(f"Total Capital Allocated: ${total_size:,.2f}")
        print(f"Total Premium Collected: ${total_premium:,.2f}")
        print(f"Portfolio Utilization: {total_size / self.portfolio_value:.1%}")

        print(f"\n{'Symbol':<8} {'Strike':>8} {'DTE':>5} {'Qty':>4} {'Position':>12} {'Kelly':>8} "
              f"{'Premium':>10} {'Delta':>6} {'ExpRet':>7}")
        print("-"*100)

        for p in positions:
            print(f"{p['symbol']:<8} {p['strike']:>8.2f} {p['dte']:>5} {p['quantity']:>4} "
                  f"${p['position_size']:>11,.2f} {p['kelly_fraction']:>7.2%} "
                  f"${p['premium_collected']:>9,.2f} {p['delta']:>6.2f} {p['expected_return']:>6.2%}")

        print("="*100 + "\n")


def example_usage():
    """
    Example usage of MathCore.
    """
    # Example portfolio
    portfolio_value = 100_000

    # Create Math Core
    math_core = MathCore(portfolio_value)

    # Example trade candidates (from Volatility Desk)
    trade_candidates = [
        {
            'symbol': 'AAPL',
            'strike': 150.0,
            'dte': 30,
            'premium': 2.50,
            'delta': 0.20,
            'expected_return': 0.03,
            'risk_score': 0.4
        },
        {
            'symbol': 'SPY',
            'strike': 400.0,
            'dte': 30,
            'premium': 3.00,
            'delta': 0.20,
            'expected_return': 0.025,
            'risk_score': 0.3
        }
    ]

    # Calculate position sizes
    positions = math_core.calculate_position_sizes(trade_candidates)

    # Print summary
    math_core.print_summary(positions)

    # Save to database
    math_core.save_positions(positions)


if __name__ == '__main__':
    example_usage()
