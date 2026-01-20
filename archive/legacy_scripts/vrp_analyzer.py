"""
VRP Analyzer - Calculate Volatility Risk Premium

This module calculates the Volatility Risk Premium (VRP) for options trading.
VRP = Implied Volatility - Realized Volatility

Positive VRP indicates "overpriced" options (edge for sellers).
"""

import sqlite3
import numpy as np
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from tws_data_fetcher import TWSDataFetcher


class VRPAnalyzer:
    """
    Analyzes Volatility Risk Premium for Wheel Strategy.

    VRP (Volatility Risk Premium) = IV - RV
    - IV: Implied Volatility (market's expectation)
    - RV: Realized Volatility (historical actual)

    Positive VRP = Options are overpriced = Edge for sellers
    """

    def __init__(self, db_path: str = '/home/bigballs/project/bot/db/ib_ulty.db', tws_port: int = 7496):
        """
        Initialize VRP Analyzer.

        Args:
            db_path: Path to SQLite database
            tws_port: TWS port for IB connection
        """
        self.db_path = db_path
        self.tws_port = tws_port
        self.fetcher = TWSDataFetcher(db_path, tws_port)

    def calculate_vrp(self, symbol: str, dte: int) -> Optional[float]:
        """
        Calculate VRP wedge for a symbol.

        VRP = Implied Volatility - Realized Volatility

        Args:
            symbol: Stock symbol
            dte: Days to expiration (for lookback period)

        Returns:
            VRP as a decimal (e.g., 0.05 for 5% edge), or None if error
        """
        try:
            # Get Implied Volatility (IV)
            iv = self.fetcher.get_implied_volatility(symbol, dte)

            if iv is None:
                print(f"⚠️  Warning: Could not get IV for {symbol}")
                return None

            # Get Realized Volatility (RV)
            rv = self.fetcher.calculate_realized_volatility(symbol, lookback_days=dte)

            if rv is None:
                print(f"⚠️  Warning: Could not get RV for {symbol}")
                return None

            # Calculate VRP
            vrp = iv - rv

            return vrp

        except Exception as e:
            print(f"❌ Error calculating VRP for {symbol}: {e}")
            return None

    def calculate_vix_rank(self, lookback_days: int = 252) -> Optional[float]:
        """
        Calculate VIX Rank (percentile of current VIX vs. historical).

        VIX Rank tells us where current volatility sits vs. the past year.
        0 = VIX is at its lowest point in the period
        100 = VIX is at its highest point

        Args:
            lookback_days: Number of days to look back (default: 252 = 1 year)

        Returns:
            VIX Rank as a percentile (0-100), or None if error
        """
        try:
            # Fetch VIX historical data
            vix_data = self.fetcher.fetch_vix_data(lookback_days)

            if not vix_data:
                print("⚠️  Warning: Could not fetch VIX data")
                return None

            # Extract close prices
            vix_closes = [close for _, close in vix_data]

            if not vix_closes:
                return None

            # Current VIX (most recent)
            current_vix = vix_closes[-1]

            # Calculate percentile rank
            # Percentile = (number of values below current) / (total number of values) * 100
            vix_rank = (sum(1 for v in vix_closes if v < current_vix) / len(vix_closes)) * 100

            return vix_rank

        except Exception as e:
            print(f"❌ Error calculating VIX Rank: {e}")
            return None

    def analyze_vrp_term_structure(self, symbol: str, dte_list: List[int]) -> Dict[int, Optional[float]]:
        """
        Calculate VRP across multiple expirations to analyze term structure.

        Args:
            symbol: Stock symbol
            dte_list: List of days-to-expiration (e.g., [30, 45, 60])

        Returns:
            Dictionary mapping DTE to VRP value
        """
        vrp_curve = {}

        for dte in dte_list:
            vrp = self.calculate_vrp(symbol, dte)
            vrp_curve[dte] = vrp

        return vrp_curve

    def detect_volatility_regime(self, vix_rank: Optional[float] = None) -> str:
        """
        Detect current volatility regime based on VIX Rank.

        Args:
            vix_rank: VIX Rank (0-100), or None to fetch automatically

        Returns:
            'low', 'medium', or 'high' volatility regime
        """
        if vix_rank is None:
            vix_rank = self.calculate_vix_rank()

        if vix_rank is None:
            return 'medium'  # Default if we can't calculate

        if vix_rank < 30:
            return 'low'
        elif vix_rank < 70:
            return 'medium'
        else:
            return 'high'

    def save_vrp_to_db(self, symbol: str, dte: int, iv: float, rv: float, vrp: float, vix_rank: float):
        """
        Save VRP calculation to database for historical tracking.

        Args:
            symbol: Stock symbol
            dte: Days to expiration
            iv: Implied volatility
            rv: Realized volatility
            vrp: VRP (iv - rv)
            vix_rank: VIX Rank at time of calculation
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Create table if not exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS vrp_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT,
                    dte INTEGER,
                    iv REAL,
                    rv REAL,
                    vrp REAL,
                    vix_rank REAL,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Insert data
            cursor.execute(
                """INSERT INTO vrp_history (symbol, dte, iv, rv, vrp, vix_rank)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (symbol, dte, iv, rv, vrp, vix_rank)
            )

            conn.commit()
            conn.close()

        except Exception as e:
            print(f"⚠️  Warning: Could not save VRP to database: {e}")

    def get_historical_vrp(self, symbol: str, limit: int = 100) -> List[Dict]:
        """
        Retrieve historical VRP calculations for a symbol.

        Args:
            symbol: Stock symbol
            limit: Maximum number of records to return

        Returns:
            List of dictionaries with VRP history
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute(
                """SELECT dte, iv, rv, vrp, vix_rank, timestamp
                   FROM vrp_history
                   WHERE symbol = ?
                   ORDER BY timestamp DESC
                   LIMIT ?""",
                (symbol, limit)
            )

            rows = cursor.fetchall()
            conn.close()

            history = []
            for row in rows:
                history.append({
                    'dte': row[0],
                    'iv': row[1],
                    'rv': row[2],
                    'vrp': row[3],
                    'vix_rank': row[4],
                    'timestamp': row[5]
                })

            return history

        except Exception as e:
            print(f"⚠️  Warning: Could not retrieve VRP history: {e}")
            return []

    def get_vrp_summary(self, symbol: str, dte_list: List[int]) -> Dict:
        """
        Get comprehensive VRP summary for a symbol.

        Args:
            symbol: Stock symbol
            dte_list: List of DTE values to analyze

        Returns:
            Dictionary with VRP summary
        """
        # Calculate VRP for multiple expirations
        vrp_curve = self.analyze_vrp_term_structure(symbol, dte_list)

        # Get current VIX Rank and regime
        vix_rank = self.calculate_vix_rank()
        regime = self.detect_volatility_regime(vix_rank)

        # Find best DTE (highest VRP)
        best_dte = None
        best_vrp = float('-inf')

        for dte, vrp in vrp_curve.items():
            if vrp is not None and vrp > best_vrp:
                best_vrp = vrp
                best_dte = dte

        summary = {
            'symbol': symbol,
            'vrp_curve': vrp_curve,
            'vix_rank': vix_rank,
            'regime': regime,
            'best_dte': best_dte,
            'best_vrp': best_vrp,
            'timestamp': datetime.now().isoformat()
        }

        return summary


def example_usage():
    """
    Example usage of VRPAnalyzer.
    """
    # Create analyzer
    analyzer = VRPAnalyzer()

    # Calculate VRP for SPY
    symbol = 'SPY'
    vrp = analyzer.calculate_vrp(symbol, dte=30)

    if vrp is not None:
        print(f"📊 VRP for {symbol}: {vrp:.4f} ({vrp*100:.2f}%)")

        if vrp > 0:
            print(f"   ✅ Positive VRP: Options are overpriced (edge for sellers)")
        else:
            print(f"   ⚠️  Negative VRP: Options are underpriced (no edge)")

    # Get VIX Rank
    vix_rank = analyzer.calculate_vix_rank()

    if vix_rank is not None:
        regime = analyzer.detect_volatility_regime(vix_rank)
        print(f"\n📈 VIX Rank: {vix_rank:.1f}/100")
        print(f"   Regime: {regime}")

    # Get full VRP summary
    summary = analyzer.get_vrp_summary(symbol, [30, 45, 60])

    print(f"\n📊 VRP Summary for {symbol}:")
    print(f"   Best DTE: {summary['best_dte']} days")
    print(f"   Best VRP: {summary['best_vrp']:.4f} ({summary['best_vrp']*100:.2f}%)")


if __name__ == '__main__':
    example_usage()
