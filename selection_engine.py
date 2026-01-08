"""
Selection Engine - Agent 1: Stock Screening for Wheel Strategy

This agent filters and ranks stocks based on Quality (QMJ) and Momentum
to avoid "junk" and "falling knives" before the Wheel Strategy is applied.
"""

import sqlite3
from typing import Dict, List, Optional
import pandas as pd
from qmj_scorer import QMJScorer


class SelectionEngine:
    """
    Filters and ranks stocks for Wheel Strategy.

    Uses:
    - QMJ (Quality Minus Junk) scoring
    - Momentum filter (price > 200MA, 12-month ROC > 0)
    - Risk classification (index vs. single stock)
    """

    def __init__(self, db_path: str = '/home/bigballs/project/bot/db/ib_ulty.db', tws_port: int = 7496):
        """
        Initialize Selection Engine.

        Args:
            db_path: Path to SQLite database
            tws_port: TWS port for IB connection
        """
        self.db_path = db_path
        self.tws_port = tws_port
        self.qmj_scorer = QMJScorer(db_path, tws_port)

        # Selection thresholds
        self.qmj_threshold = {
            'index': 0.30,  # Lower threshold for indices (more stable)
            'single_stock': 0.50  # Higher threshold for individual stocks
        }

    def screen_universe(self, symbol_list: List[str], top_n: int = 50) -> pd.DataFrame:
        """
        Screen universe of symbols and return ranked DataFrame.

        Args:
            symbol_list: List of symbols to screen
            top_n: Maximum number of symbols to return

        Returns:
            DataFrame with columns:
            - symbol: Stock symbol
            - qmj_score: Quality Minus Junk score (0-1)
            - profitability: Profitability component (0-1)
            - safety: Safety component (0-1)
            - growth: Growth component (0-1)
            - momentum_pass: Boolean (True if passes momentum filter)
            - price_above_200ma: Boolean
            - roc_12m: 12-month rate of change
            - risk_type: 'index' or 'single_stock'
            - overall_rank: Overall ranking (1 = best)
        """
        print(f"🔄 Step 1: Selection Engine - Screening {len(symbol_list)} symbols...")

        results = []
        for i, symbol in enumerate(symbol_list):
            if (i + 1) % 10 == 0:
                print(f"   Progress: {i + 1}/{len(symbol_list)} symbols analyzed")

            # Get full analysis
            analysis = self.qmj_scorer.get_full_analysis(symbol)

            if analysis is None:
                continue

            # Add to results
            results.append(analysis)

        # Convert to DataFrame
        if not results:
            print("   ⚠️  No symbols passed screening")
            return pd.DataFrame()

        df = pd.DataFrame(results)

        # Apply quality filter
        df['qmj_pass'] = df.apply(
            lambda row: row['qmj_score'] >= self.qmj_threshold[row['risk_type']],
            axis=1
        )

        # Apply momentum filter
        df['momentum_pass_bool'] = df['momentum_pass']

        # Overall pass (must pass both QMJ and momentum)
        df['overall_pass'] = df['qmj_pass'] & df['momentum_pass_bool']

        # Filter to only passing symbols
        qualified_df = df[df['overall_pass']].copy()

        if len(qualified_df) == 0:
            print("   ⚠️  No symbols passed quality and momentum filters")
            return pd.DataFrame()

        # Sort by QMJ score descending
        qualified_df = qualified_df.sort_values('qmj_score', ascending=False)

        # Add ranking
        qualified_df['overall_rank'] = range(1, len(qualified_df) + 1)

        # Take top N
        final_df = qualified_df.head(top_n)

        # Save to database
        self.save_selection_results(final_df)

        print(f"   ✅ Qualified {len(final_df)} stocks from {len(symbol_list)} candidates")
        print(f"      Avg QMJ score: {final_df['qmj_score'].mean():.3f}")
        print(f"      All passed momentum filter: {final_df['momentum_pass_bool'].all()}")

        return final_df

    def get_qualified_symbols(self, symbol_list: List[str], top_n: int = 50) -> List[str]:
        """
        Get list of qualified symbols (simplified version).

        Args:
            symbol_list: List of symbols to screen
            top_n: Maximum number of symbols to return

        Returns:
            List of qualified symbols
        """
        df = self.screen_universe(symbol_list, top_n)

        if df.empty:
            return []

        return df['symbol'].tolist()

    def save_selection_results(self, df: pd.DataFrame):
        """
        Save selection results to database.

        Args:
            df: DataFrame with selection results
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Create table if not exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS selection_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT,
                    qmj_score REAL,
                    profitability REAL,
                    safety REAL,
                    growth REAL,
                    momentum_pass BOOLEAN,
                    price_above_200ma BOOLEAN,
                    roc_12m REAL,
                    risk_type TEXT,
                    overall_rank INTEGER,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Clear old results (optional - keep history by removing this)
            cursor.execute("DELETE FROM selection_results")

            # Insert new results
            for _, row in df.iterrows():
                cursor.execute(
                    """INSERT INTO selection_results
                       (symbol, qmj_score, profitability, safety, growth,
                        momentum_pass, price_above_200ma, roc_12m, risk_type, overall_rank)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (row['symbol'], row['qmj_score'], row['profitability'],
                     row['safety'], row['growth'], row['momentum_pass_bool'],
                     row['price_above_200ma'], row['roc_12m'], row['risk_type'],
                     row['overall_rank'])
                )

            conn.commit()
            conn.close()

        except Exception as e:
            print(f"   ⚠️  Warning: Could not save selection results: {e}")

    def get_selection_stats(self, df: pd.DataFrame) -> Dict:
        """
        Get statistics about selection results.

        Args:
            df: DataFrame with selection results

        Returns:
            Dictionary with statistics
        """
        if df.empty:
            return {}

        stats = {
            'total_symbols': len(df),
            'avg_qmj_score': df['qmj_score'].mean(),
            'min_qmj_score': df['qmj_score'].min(),
            'max_qmj_score': df['qmj_score'].max(),
            'avg_profitability': df['profitability'].mean(),
            'avg_safety': df['safety'].mean(),
            'avg_growth': df['growth'].mean(),
            'momentum_pass_rate': df['momentum_pass_bool'].sum() / len(df),
            'n_indices': len(df[df['risk_type'] == 'index']),
            'n_stocks': len(df[df['risk_type'] == 'single_stock'])
        }

        return stats

    def filter_by_category(self, df: pd.DataFrame, category: str = None) -> pd.DataFrame:
        """
        Filter selection results by category.

        Args:
            df: DataFrame with selection results
            category: 'index', 'single_stock', or None (all)

        Returns:
            Filtered DataFrame
        """
        if df.empty:
            return df

        if category is None:
            return df

        return df[df['risk_type'] == category].copy()

    def get_top_performers(self, df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
        """
        Get top N performers by QMJ score.

        Args:
            df: DataFrame with selection results
            n: Number of top performers to return

        Returns:
            DataFrame with top N performers
        """
        if df.empty:
            return df

        return df.head(n)

    def print_summary(self, df: pd.DataFrame):
        """
        Print summary of selection results.

        Args:
            df: DataFrame with selection results
        """
        if df.empty:
            print("   No selection results to display")
            return

        print("\n" + "="*70)
        print("SELECTION ENGINE SUMMARY")
        print("="*70)

        # Overall stats
        print(f"\n📊 Overall Statistics:")
        print(f"   Total qualified: {len(df)}")
        print(f"   Avg QMJ score: {df['qmj_score'].mean():.3f}")
        print(f"   QMJ range: {df['qmj_score'].min():.3f} - {df['qmj_score'].max():.3f}")

        # Category breakdown
        print(f"\n🏷️  Category Breakdown:")
        print(f"   Indices: {len(df[df['risk_type'] == 'index'])}")
        print(f"   Individual stocks: {len(df[df['risk_type'] == 'single_stock'])}")

        # Top 10
        print(f"\n🏆 Top 10 by QMJ Score:")
        top_10 = df.head(10)
        for i, row in top_10.iterrows():
            print(f"   {row['overall_rank']}. {row['symbol']:6s} | "
                  f"QMJ: {row['qmj_score']:.3f} | "
                  f"Prof: {row['profitability']:.2f} | "
                  f"Safe: {row['safety']:.2f} | "
                  f"Growth: {row['growth']:.2f} | "
                  f"ROC: {row['roc_12m']:.2%}")

        print("="*70 + "\n")


def example_usage():
    """
    Example usage of SelectionEngine.
    """
    from ib_async import IB

    # Connect to IB
    ib = IB()
    ib.connect('127.0.0.1', 7496, clientId=1)

    try:
        # Create selection engine
        engine = SelectionEngine()

        # Example universe (in practice, use UniverseConstructor)
        symbols = ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'TSLA', 'NVDA', 'META', 'SPY', 'QQQ']

        # Screen universe
        results_df = engine.screen_universe(symbols, top_n=10)

        # Print summary
        engine.print_summary(results_df)

        # Get stats
        stats = engine.get_selection_stats(results_df)
        print(f"📈 Selection Stats: {stats}")

    finally:
        ib.disconnect()


if __name__ == '__main__':
    example_usage()
