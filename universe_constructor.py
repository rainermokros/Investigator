"""
Universe Constructor - Agent 0: Asset Selection for Wheel Strategy

This module builds the initial tradeable universe of stocks suitable for the Wheel Strategy
by using Interactive Brokers Scanner API for server-side filtering.

Key advantages:
- Fast: Server-side filtering by IB
- Stable: Leverages IB's optimized infrastructure
- Less code: ~50 lines vs 200+ lines of manual filtering
"""

import sqlite3
from typing import Dict, List, Optional
from ib_async import IB, ScannerSubscription
import pandas as pd
from datetime import datetime


class UniverseConstructor:
    """
    Builds tradeable universe for Wheel Strategy using IB Scanner API.

    The scanner filters server-side for:
    - Liquid options (volume > 1000, OI > 1000)
    - Adequate IV (15% - 60%)
    - Quality stocks (price >= $50, market cap >= $2B)
    """

    # Known indices and sector ETFs for categorization
    INDICES = ['SPY', 'QQQ', 'IWM', 'VTI', 'GLD', 'TLT']
    SECTOR_ETFS = ['XLE', 'XLF', 'XLK', 'XLB', 'XLY', 'XLP', 'XLV', 'XLU', 'XLRE']

    def __init__(self, ib_connection: IB, db_path: str = '/home/bigballs/project/bot/db/ib_ulty.db'):
        """
        Initialize UniverseConstructor.

        Args:
            ib_connection: Connected IB instance
            db_path: Path to SQLite database
        """
        self.ib = ib_connection
        self.db_path = db_path

    def build_universe(self, max_results: int = 200) -> Dict[str, List[str]]:
        """
        Build tradeable universe using IB Scanner API.

        All heavy filtering happens on IB servers (fast, stable).

        Args:
            max_results: Maximum number of symbols to return

        Returns:
            Dictionary with categorized symbols:
            {
                'indices': ['SPY', 'QQQ', ...],
                'sector_etfs': ['XLF', 'XLK', ...],
                'individual_stocks': ['AAPL', 'MSFT', ...]
            }
        """
        print("🔍 Step 0: Universe Constructor - Building tradeable universe...")

        # Use IB Scanner API - all filtering done server-side
        symbols = self.scan_wheel_universe_via_ib(max_results)
        print(f"   ✅ IB Scanner returned {len(symbols)} pre-filtered symbols")

        # Lightweight: Just categorize by type
        categorized = self.categorize_universe(symbols)

        total_symbols = sum(len(v) for v in categorized.values())
        print(f"   ✅ Universe built: {total_symbols} symbols")
        print(f"      - Indices: {len(categorized['indices'])}")
        print(f"      - Sector ETFs: {len(categorized['sector_etfs'])}")
        print(f"      - Individual stocks: {len(categorized['individual_stocks'])}")

        # Save to database for monitoring
        self.save_universe_to_db(categorized)

        return categorized

    def scan_wheel_universe_via_ib(self, max_results: int = 200) -> List[str]:
        """
        Use Interactive Brokers Scanner API to find suitable Wheel assets.

        All filtering happens on IB's servers (fast, reliable).

        Scanner filters applied server-side:
        - Option volume > 1000
        - Open interest > 1000
        - Underlying price >= $50
        - IV between 15% - 60%
        - Market cap >= $2B

        Args:
            max_results: Maximum number of results to return

        Returns:
            List of symbols that meet all criteria
        """
        # Create scanner subscription for top options by volume
        scanner = ScannerSubscription(
            scannerType='top_options_volume',  # High volume options
            instrument='stk',  # Stocks
            location='SMART',  # Smart routing
            scanCode='TOP_OPTS_VOL',  # Top options by volume
            numberOfRows=max_results,
            # ALL FILTERS APPLIED SERVER-SIDE
            belowPrice=0,  # No max price
            abovePrice=50,  # Min $50 per share
            marketCapBelow=0,  # No max market cap
            marketCapAbove=2000000000,  # Min $2B market cap
            impliedVolatilityAbove=15,  # Min 15% IV
            impliedVolatilityBelow=60,  # Max 60% IV
            optVolumeAbove=1000,  # Min options volume
            openInterestAbove=1000  # Min open interest
        )

        # Request scanner data
        try:
            # IB returns pre-filtered results (fast!)
            scanner_data = self.ib.reqScannerData(scanner, timeout=30)

            results = []
            for data in scanner_data:
                if data.contractDetails:
                    symbol = data.contractDetails.contract.symbol
                    results.append(symbol)

            # Cancel scanner when done
            self.ib.cancelScannerSubscription(scanner)

            return results

        except Exception as e:
            print(f"❌ Error scanning universe: {e}")
            return []

    def categorize_universe(self, symbols: List[str]) -> Dict[str, List[str]]:
        """
        Lightweight categorization (all heavy lifting done by IB).

        Args:
            symbols: List of symbol strings

        Returns:
            Dictionary with categorized symbols
        """
        categories = {
            'indices': [],
            'sector_etfs': [],
            'individual_stocks': []
        }

        for symbol in symbols:
            if symbol in self.INDICES:
                categories['indices'].append(symbol)
            elif symbol in self.SECTOR_ETFS:
                categories['sector_etfs'].append(symbol)
            else:
                categories['individual_stocks'].append(symbol)

        return categories

    def save_universe_to_db(self, categorized_universe: Dict[str, List[str]]):
        """
        Save universe to database for monitoring and persistence.

        Args:
            categorized_universe: Dictionary with categorized symbols
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Create table if not exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS wheel_universe (
                    symbol TEXT PRIMARY KEY,
                    category TEXT,
                    is_active BOOLEAN DEFAULT 1,
                    last_updated DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Clear old entries
            cursor.execute("DELETE FROM wheel_universe")

            # Insert new universe
            timestamp = datetime.now().isoformat()
            for category, symbols in categorized_universe.items():
                for symbol in symbols:
                    cursor.execute(
                        "INSERT OR REPLACE INTO wheel_universe (symbol, category, last_updated) VALUES (?, ?, ?)",
                        (symbol, category, timestamp)
                    )

            conn.commit()
            conn.close()
            print(f"   💾 Saved universe to database")

        except Exception as e:
            print(f"   ⚠️  Warning: Could not save universe to database: {e}")

    def get_universe_from_db(self) -> Optional[Dict[str, List[str]]]:
        """
        Load universe from database (cached version).

        Returns:
            Dictionary with categorized symbols, or None if not available
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                SELECT symbol, category FROM wheel_universe
                WHERE is_active = 1
                ORDER BY category, symbol
            """)

            rows = cursor.fetchall()
            conn.close()

            if not rows:
                return None

            categorized = {
                'indices': [],
                'sector_etfs': [],
                'individual_stocks': []
            }

            for symbol, category in rows:
                if category in categorized:
                    categorized[category].append(symbol)

            return categorized

        except Exception as e:
            print(f"   ⚠️  Warning: Could not load universe from database: {e}")
            return None


def example_usage():
    """
    Example usage of UniverseConstructor.
    """
    # Connect to IB
    ib = IB()
    ib.connect('127.0.0.1', 7496, clientId=1)

    try:
        # Create universe constructor
        constructor = UniverseConstructor(ib)

        # Build universe
        universe = constructor.build_universe()

        print("\n📊 Universe Summary:")
        print(f"   Total symbols: {sum(len(v) for v in universe.values())}")
        print(f"   Indices: {', '.join(universe['indices'][:5])}...")
        print(f"   Sector ETFs: {', '.join(universe['sector_etfs'][:5])}...")
        print(f"   Individual stocks: {', '.join(universe['individual_stocks'][:5])}...")

    finally:
        ib.disconnect()


if __name__ == '__main__':
    example_usage()
