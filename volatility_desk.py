"""
Volatility Desk - Agent 2: VRP Harvesting and Delta Optimization

This agent quantifies the "edge" by measuring the Volatility Risk Premium (VRP)
and optimizes strike selection (Delta) to harvest premium while preserving upside.
"""

import sqlite3
from typing import Dict, List, Optional
import pandas as pd
from datetime import datetime
from vrp_analyzer import VRPAnalyzer
from tws_data_fetcher import TWSDataFetcher


class VolatilityDesk:
    """
    Quantifies VRP and selects optimal strikes for Wheel Strategy.

    Uses:
    - VRP calculation to identify edge
    - VIX Rank to determine market regime
    - Delta optimization to balance premium vs. upside
    """

    def __init__(self, db_path: str = '/home/bigballs/project/bot/db/ib_ulty.db', tws_port: int = 7496):
        """
        Initialize Volatility Desk.

        Args:
            db_path: Path to SQLite database
            tws_port: TWS port for IB connection
        """
        self.db_path = db_path
        self.tws_port = tws_port
        self.vrp_analyzer = VRPAnalyzer(db_path, tws_port)
        self.fetcher = TWSDataFetcher(db_path, tws_port)

        # VRP threshold (minimum edge required)
        self.vrp_threshold = 0.02  # 2% minimum VRP

        # Delta targets based on VIX Rank
        self.delta_targets = {
            'low': 0.15,     # Conservative when VIX is low
            'medium': 0.20,  # Balanced
            'high': 0.25     # Aggressive when VIX is high (VRP is rich)
        }

        # DTE targets based on VIX Rank
        self.dte_targets = {
            'low': 45,       # Longer DTE when VIX is low
            'medium': 45,    # Standard
            'high': 30       # Shorter DTE when VIX is high (capture inflated premiums)
        }

    def analyze_trade_candidates(self, qualified_symbols: List[str]) -> List[Dict]:
        """
        Analyze trade candidates and select optimal strikes.

        Args:
            qualified_symbols: List of symbols from Selection Engine

        Returns:
            List of trade candidates:
            [
                {
                    'symbol': 'AAPL',
                    'strike': 150.0,
                    'dte': 30,
                    'delta': 0.20,
                    'premium': 2.50,
                    'vrp': 0.05,
                    'iv': 0.25,
                    'rv': 0.20,
                    'vix_rank': 65.0,
                    'expected_return': 0.03,
                    'risk_score': 0.5
                },
                ...
            ]
        """
        print(f"📊 Step 2: Volatility Desk - Analyzing VRP...")

        # Get current VIX Rank and regime
        vix_rank = self.vrp_analyzer.calculate_vix_rank()
        regime = self.vrp_analyzer.detect_volatility_regime(vix_rank)

        print(f"   VIX Rank: {vix_rank:.1f}/100")
        print(f"   Regime: {regime}")

        # Get optimal delta and DTE for current regime
        target_delta = self.delta_targets[regime]
        target_dte = self.dte_targets[regime]

        print(f"   Target Delta: {target_delta}")
        print(f"   Target DTE: {target_dte} days")

        candidates = []
        for i, symbol in enumerate(qualified_symbols):
            if (i + 1) % 5 == 0:
                print(f"   Progress: {i + 1}/{len(qualified_symbols)} symbols analyzed")

            # Calculate VRP for target DTE
            vrp = self.vrp_analyzer.calculate_vrp(symbol, target_dte)

            if vrp is None or vrp < self.vrp_threshold:
                continue  # Skip if VRP too low (no edge)

            # Get IV and RV for reference
            iv = self.fetcher.get_implied_volatility(symbol, target_dte)
            rv = self.fetcher.calculate_realized_volatility(symbol, lookback_days=target_dte)

            if iv is None or rv is None:
                continue

            # Select optimal strike by delta
            strike_data = self.select_strike_by_delta(
                symbol,
                delta_target=target_delta,
                dte=target_dte
            )

            if strike_data is None:
                continue

            # Calculate expected return (simplified)
            expected_return = self.calculate_expected_return(
                strike_data['premium'],
                strike_data['strike'],
                iv,
                rv
            )

            # Calculate risk score
            risk_score = self.calculate_risk_score(symbol, iv, vix_rank)

            candidate = {
                'symbol': symbol,
                'strike': strike_data['strike'],
                'dte': target_dte,
                'delta': strike_data['delta'],
                'premium': strike_data['premium'],
                'vrp': vrp,
                'iv': iv,
                'rv': rv,
                'vix_rank': vix_rank,
                'regime': regime,
                'expected_return': expected_return,
                'risk_score': risk_score,
                'timestamp': datetime.now().isoformat()
            }

            candidates.append(candidate)

        # Sort by expected return
        candidates.sort(key=lambda x: x['expected_return'], reverse=True)

        print(f"   ✅ Found {len(candidates)} trade candidates")

        # Save to database
        self.save_trade_candidates(candidates)

        return candidates

    def select_strike_by_delta(self, symbol: str, delta_target: float, dte: int) -> Optional[Dict]:
        """
        Select optimal strike by targeting a specific delta.

        Args:
            symbol: Stock symbol
            delta_target: Target delta (e.g., 0.20)
            dte: Days to expiration

        Returns:
            Dictionary with strike data, or None if error
        """
        try:
            # Connect to IB
            self.fetcher._connect_tws()

            # Get current stock price
            from ib_async import Stock

            stock = Stock(symbol, 'SMART', 'USD')
            qualified_stocks = self.fetcher.ib.qualifyContracts(stock)

            if not qualified_stocks:
                return None

            stock_contract = qualified_stocks[0]
            ticker = self.fetcher.ib.reqTickers(stock_contract)[0]
            current_price = ticker.marketPrice()

            if not current_price:
                return None

            # Get option chain
            from datetime import datetime, timedelta

            target_date = datetime.now() + timedelta(days=dte)
            target_expiry_str = target_date.strftime('%Y%m')

            # Fetch options chain
            options_chain = self.fetcher.fetch_options_chain(symbol, target_expiry_str)

            if not options_chain:
                return None

            # Filter for puts only
            puts = [opt for opt in options_chain if opt['right'] == 'P']

            if not puts:
                return None

            # Find strike with delta closest to target
            best_strike = None
            best_delta_diff = float('inf')
            best_premium = None
            best_delta = None

            for put in puts:
                if put['delta'] is None:
                    continue

                delta_diff = abs(put['delta'] - delta_target)

                if delta_diff < best_delta_diff:
                    best_delta_diff = delta_diff
                    best_strike = put['strike']
                    best_premium = (put['bid'] + put['ask']) / 2  # Mid-price
                    best_delta = put['delta']

            if best_strike is None:
                return None

            return {
                'strike': best_strike,
                'premium': best_premium,
                'delta': best_delta,
                'current_price': current_price
            }

        except Exception as e:
            print(f"❌ Error selecting strike for {symbol}: {e}")
            return None

    def calculate_expected_return(self, premium: float, strike: float, iv: float, rv: float) -> float:
        """
        Calculate expected return for a trade (simplified).

        This is a rough estimate - full calculation would require Monte Carlo simulation.

        Args:
            premium: Premium collected
            strike: Strike price
            iv: Implied volatility
            rv: Realized volatility

        Returns:
            Expected return as a decimal
        """
        # Simplified expected return calculation
        # In reality, this would be much more complex

        # Basic edge: VRP represents theoretical edge
        vrp = iv - rv

        # Convert to dollar edge per contract
        # This is highly simplified
        expected_edge = premium * (vrp / iv) if iv > 0 else 0

        # Expected return as percentage of notional
        notional = strike * 100  # 100 shares per contract
        expected_return = expected_edge / notional

        return expected_return

    def calculate_risk_score(self, symbol: str, iv: float, vix_rank: float) -> float:
        """
        Calculate risk score for a symbol.

        Lower score = less risky

        Args:
            symbol: Stock symbol
            iv: Implied volatility
            vix_rank: VIX Rank

        Returns:
            Risk score (0-1, lower is better)
        """
        risk_score = 0.0

        # IV contribution (higher IV = higher risk)
        if iv < 0.20:
            risk_score += 0.2
        elif iv < 0.40:
            risk_score += 0.5
        else:
            risk_score += 0.8

        # VIX Rank contribution (higher VIX = higher risk, but also higher opportunity)
        if vix_rank < 30:
            risk_score += 0.2
        elif vix_rank < 70:
            risk_score += 0.5
        else:
            risk_score += 0.7

        # Normalize to 0-1
        risk_score = risk_score / 2

        return risk_score

    def save_trade_candidates(self, candidates: List[Dict]):
        """
        Save trade candidates to database.

        Args:
            candidates: List of trade candidate dictionaries
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Create table if not exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS trade_candidates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT,
                    strike REAL,
                    dte INTEGER,
                    delta REAL,
                    premium REAL,
                    vrp REAL,
                    iv REAL,
                    rv REAL,
                    vix_rank REAL,
                    regime TEXT,
                    expected_return REAL,
                    risk_score REAL,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Clear old results
            cursor.execute("DELETE FROM trade_candidates")

            # Insert new results
            for candidate in candidates:
                cursor.execute(
                    """INSERT INTO trade_candidates
                       (symbol, strike, dte, delta, premium, vrp, iv, rv,
                        vix_rank, regime, expected_return, risk_score)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (candidate['symbol'], candidate['strike'], candidate['dte'],
                     candidate['delta'], candidate['premium'], candidate['vrp'],
                     candidate['iv'], candidate['rv'], candidate['vix_rank'],
                     candidate['regime'], candidate['expected_return'],
                     candidate['risk_score'])
                )

            conn.commit()
            conn.close()

        except Exception as e:
            print(f"   ⚠️  Warning: Could not save trade candidates: {e}")

    def print_summary(self, candidates: List[Dict], top_n: int = 10):
        """
        Print summary of trade candidates.

        Args:
            candidates: List of trade candidate dictionaries
            top_n: Number of top candidates to display
        """
        if not candidates:
            print("   No trade candidates to display")
            return

        print("\n" + "="*90)
        print("VOLATILITY DESK - TOP TRADE CANDIDATES")
        print("="*90)

        top_candidates = candidates[:top_n]

        print(f"\n{'Symbol':<8} {'Strike':>8} {'DTE':>5} {'Delta':>6} {'Premium':>8} "
              f"{'VRP':>6} {'IV':>6} {'RV':>6} {'ExpRet':>7} {'Risk':>5}")
        print("-"*90)

        for c in top_candidates:
            print(f"{c['symbol']:<8} {c['strike']:>8.2f} {c['dte']:>5} {c['delta']:>6.2f} "
                  f"${c['premium']:>7.2f} {c['vrp']:>6.2%} {c['iv']:>6.2%} {c['rv']:>6.2%} "
                  f"{c['expected_return']:>6.2%} {c['risk_score']:>5.2f}")

        print("="*90 + "\n")


def example_usage():
    """
    Example usage of VolatilityDesk.
    """
    desk = VolatilityDesk()

    # Example qualified symbols (in practice, from Selection Engine)
    symbols = ['AAPL', 'MSFT', 'GOOGL', 'SPY', 'QQQ']

    # Analyze trade candidates
    candidates = desk.analyze_trade_candidates(symbols)

    # Print summary
    desk.print_summary(candidates)


if __name__ == '__main__':
    example_usage()
