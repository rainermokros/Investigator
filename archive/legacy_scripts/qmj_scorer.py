"""
QMJ Scorer - Quality Minus Junk Factor Scoring

This module calculates Quality Minus Junk (QMJ) scores for stocks.
QMJ is a factor that measures stock quality across profitability, safety, and growth dimensions.
"""

import sqlite3
import numpy as np
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from tws_data_fetcher import TWSDataFetcher


class QMJScorer:
    """
    Calculates Quality Minus Junk scores for stock selection.

    QMJ Score = Profitability + Safety + Growth

    Higher scores indicate higher quality stocks suitable for Wheel Strategy.
    """

    def __init__(self, db_path: str = '/home/bigballs/project/bot/db/ib_ulty.db', tws_port: int = 7496):
        """
        Initialize QMJ Scorer.

        Args:
            db_path: Path to SQLite database
            tws_port: TWS port for IB connection
        """
        self.db_path = db_path
        self.tws_port = tws_port
        self.fetcher = TWSDataFetcher(db_path, tws_port)

        # Weights for QMJ components (can be adjusted)
        self.weights = {
            'profitability': 0.40,
            'safety': 0.40,
            'growth': 0.20
        }

    def calculate_qmj_score(self, symbol: str) -> Optional[Dict]:
        """
        Calculate composite QMJ score for a symbol.

        Args:
            symbol: Stock symbol

        Returns:
            Dictionary with QMJ breakdown:
            {
                'symbol': 'AAPL',
                'qmj_score': 0.75,
                'profitability': 0.80,
                'safety': 0.70,
                'growth': 0.75
            }
            Or None if data unavailable
        """
        try:
            # Fetch fundamental data
            fundamentals = self.fetcher.fetch_fundamentals(symbol)

            if not fundamentals:
                print(f"⚠️  Warning: No fundamental data for {symbol}")
                return None

            # Calculate component scores
            profitability = self._calculate_profitability_score(fundamentals)
            safety = self._calculate_safety_score(fundamentals)
            growth = self._calculate_growth_score(fundamentals)

            # Calculate weighted QMJ score
            qmj_score = (
                profitability * self.weights['profitability'] +
                safety * self.weights['safety'] +
                growth * self.weights['growth']
            )

            result = {
                'symbol': symbol,
                'qmj_score': qmj_score,
                'profitability': profitability,
                'safety': safety,
                'growth': growth
            }

            return result

        except Exception as e:
            print(f"❌ Error calculating QMJ score for {symbol}: {e}")
            return None

    def _calculate_profitability_score(self, fundamentals: Dict) -> float:
        """
        Calculate profitability component score.

        Uses: ROE, Profit Margin

        Args:
            fundamentals: Dictionary with fundamental data

        Returns:
            Profitability score (0-1)
        """
        score = 0.0
        count = 0

        # ROE score (target: >15%)
        if 'roe' in fundamentals and fundamentals['roe'] is not None:
            roe = fundamentals['roe']
            # Normalize: 0% = 0, 15% = 0.5, 30%+ = 1.0
            if roe >= 0.30:
                score += 1.0
            elif roe >= 0.15:
                score += 0.5 + (roe - 0.15) / 0.15 * 0.5
            elif roe >= 0:
                score += roe / 0.15 * 0.5
            count += 1

        # Profit Margin score (target: >20%)
        if 'profit_margin' in fundamentals and fundamentals['profit_margin'] is not None:
            margin = fundamentals['profit_margin']
            # Normalize: 0% = 0, 20% = 0.5, 40%+ = 1.0
            if margin >= 0.40:
                score += 1.0
            elif margin >= 0.20:
                score += 0.5 + (margin - 0.20) / 0.20 * 0.5
            elif margin >= 0:
                score += margin / 0.20 * 0.5
            count += 1

        return score / count if count > 0 else 0.0

    def _calculate_safety_score(self, fundamentals: Dict) -> float:
        """
        Calculate safety component score.

        Uses: Debt-to-Equity (inverse), Beta (inverse)

        Args:
            fundamentals: Dictionary with fundamental data

        Returns:
            Safety score (0-1)
        """
        score = 0.0
        count = 0

        # Debt-to-Equity score (target: <0.5)
        if 'debt_to_equity' in fundamentals and fundamentals['debt_to_equity'] is not None:
            d_e = fundamentals['debt_to_equity']
            # Normalize: 0+ = 1.0, 0.5 = 0.5, 2.0+ = 0
            if d_e <= 0:
                score += 1.0
            elif d_e <= 0.5:
                score += 1.0 - d_e / 0.5 * 0.5
            elif d_e <= 2.0:
                score += 0.5 - (d_e - 0.5) / 1.5 * 0.5
            count += 1

        # Beta score (target: <1.0)
        if 'beta' in fundamentals and fundamentals['beta'] is not None:
            beta = fundamentals['beta']
            # Normalize: <0.5 = 1.0, 1.0 = 0.5, 2.0+ = 0
            if beta <= 0.5:
                score += 1.0
            elif beta <= 1.0:
                score += 1.0 - (beta - 0.5) / 0.5 * 0.5
            elif beta <= 2.0:
                score += 0.5 - (beta - 1.0) / 1.0 * 0.5
            count += 1

        return score / count if count > 0 else 0.0

    def _calculate_growth_score(self, fundamentals: Dict) -> float:
        """
        Calculate growth component score.

        Uses: Earnings Growth, Revenue Growth

        Args:
            fundamentals: Dictionary with fundamental data

        Returns:
            Growth score (0-1)
        """
        score = 0.0
        count = 0

        # Earnings Growth score (target: >15%)
        if 'earnings_growth' in fundamentals and fundamentals['earnings_growth'] is not None:
            eg = fundamentals['earnings_growth']
            # Normalize: 0% = 0, 15% = 0.5, 30%+ = 1.0
            if eg >= 0.30:
                score += 1.0
            elif eg >= 0.15:
                score += 0.5 + (eg - 0.15) / 0.15 * 0.5
            elif eg >= 0:
                score += eg / 0.15 * 0.5
            count += 1

        # Revenue Growth score (target: >10%)
        if 'revenue_growth' in fundamentals and fundamentals['revenue_growth'] is not None:
            rg = fundamentals['revenue_growth']
            # Normalize: 0% = 0, 10% = 0.5, 20%+ = 1.0
            if rg >= 0.20:
                score += 1.0
            elif rg >= 0.10:
                score += 0.5 + (rg - 0.10) / 0.10 * 0.5
            elif rg >= 0:
                score += rg / 0.10 * 0.5
            count += 1

        return score / count if count > 0 else 0.0

    def momentum_filter(self, symbol: str) -> Optional[Dict]:
        """
        Apply momentum filter to a symbol.

        A stock passes momentum filter if:
        - Price > 200-day moving average
        - 12-month Rate of Change (ROC) > 0

        Args:
            symbol: Stock symbol

        Returns:
            Dictionary with momentum status:
            {
                'symbol': 'AAPL',
                'momentum_pass': True,
                'price_above_200ma': True,
                'roc_12m': 0.25,
                'timestamp': '2025-01-04T12:00:00'
            }
        """
        try:
            # Connect to IB
            self.fetcher._connect_tws()

            # Get historical price data (252 trading days = 1 year)
            from ib_async import Stock

            stock = Stock(symbol, 'SMART', 'USD')
            qualified_stocks = self.fetcher.ib.qualifyContracts(stock)

            if not qualified_stocks:
                return None

            stock_contract = qualified_stocks[0]

            bars = self.fetcher.ib.reqHistoricalData(
                stock_contract,
                endDateTime='',
                durationStr='1 Y',
                barSizeSetting='1 day',
                whatToShow='TRADES',
                useRTH=True,
                formatDate=1
            )

            if not bars or len(bars) < 252:
                print(f"⚠️  Warning: Insufficient historical data for {symbol}")
                return None

            # Extract closing prices
            closes = [bar.close for bar in bars]

            # Current price
            current_price = closes[-1]

            # 200-day moving average
            ma_200 = np.mean(closes[-200:])

            # 12-month ROC (252 trading days)
            roc_12m = (current_price - closes[0]) / closes[0]

            # Momentum filter conditions
            price_above_200ma = current_price > ma_200
            roc_positive = roc_12m > 0
            momentum_pass = price_above_200ma and roc_positive

            result = {
                'symbol': symbol,
                'momentum_pass': momentum_pass,
                'price_above_200ma': price_above_200ma,
                'roc_12m': roc_12m,
                'timestamp': datetime.now().isoformat()
            }

            return result

        except Exception as e:
            print(f"❌ Error applying momentum filter for {symbol}: {e}")
            return None

    def classify_risk_type(self, symbol: str) -> str:
        """
        Classify symbol by risk type.

        Args:
            symbol: Stock symbol

        Returns:
            'index' or 'single_stock'
        """
        indices = ['SPY', 'QQQ', 'IWM', 'VTI', 'GLD', 'TLT']

        if symbol in indices:
            return 'index'
        else:
            return 'single_stock'

    def save_qmj_to_db(self, qmj_data: Dict):
        """
        Save QMJ score to database for tracking.

        Args:
            qmj_data: Dictionary with QMJ data
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Create table if not exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS qmj_scores (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT,
                    qmj_score REAL,
                    profitability REAL,
                    safety REAL,
                    growth REAL,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Insert data
            cursor.execute(
                """INSERT INTO qmj_scores (symbol, qmj_score, profitability, safety, growth)
                   VALUES (?, ?, ?, ?, ?)""",
                (qmj_data['symbol'], qmj_data['qmj_score'],
                 qmj_data['profitability'], qmj_data['safety'], qmj_data['growth'])
            )

            conn.commit()
            conn.close()

        except Exception as e:
            print(f"⚠️  Warning: Could not save QMJ to database: {e}")

    def get_full_analysis(self, symbol: str) -> Optional[Dict]:
        """
        Get complete analysis including QMJ score and momentum filter.

        Args:
            symbol: Stock symbol

        Returns:
            Dictionary with complete analysis
        """
        # Calculate QMJ score
        qmj = self.calculate_qmj_score(symbol)

        if qmj is None:
            return None

        # Apply momentum filter
        momentum = self.momentum_filter(symbol)

        if momentum is None:
            return None

        # Classify risk type
        risk_type = self.classify_risk_type(symbol)

        # Combine all data
        full_analysis = {
            **qmj,
            **momentum,
            'risk_type': risk_type,
            'overall_quality': qmj['qmj_score']
        }

        return full_analysis


def example_usage():
    """
    Example usage of QMJScorer.
    """
    scorer = QMJScorer()

    # Analyze a stock
    symbol = 'AAPL'

    print(f"📊 Analyzing {symbol}...")

    analysis = scorer.get_full_analysis(symbol)

    if analysis:
        print(f"\n📈 QMJ Score: {analysis['qmj_score']:.3f}")
        print(f"   Profitability: {analysis['profitability']:.3f}")
        print(f"   Safety: {analysis['safety']:.3f}")
        print(f"   Growth: {analysis['growth']:.3f}")
        print(f"\n📊 Momentum: {'✅ PASS' if analysis['momentum_pass'] else '❌ FAIL'}")
        print(f"   Price > 200MA: {analysis['price_above_200ma']}")
        print(f"   12-Month ROC: {analysis['roc_12m']:.2%}")
        print(f"\n🏷️  Risk Type: {analysis['risk_type']}")

        # Save to database
        scorer.save_qmj_to_db(analysis)


if __name__ == '__main__':
    example_usage()
