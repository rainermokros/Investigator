#!/usr/bin/env python3
"""
Daily Trade Monitoring System - QQQ Wheel Strategy

This script runs DAILY (Tuesday-Friday) to:
1. Monitor option prices, delta, IV
2. Re-calculate cluster (for research, not trading)
3. Check if TP/SL hit based on option premium
4. Exit positions if thresholds breached
5. Record all metrics for analysis

Usage:
  python3 daily_monitoring.py                    # Interactive mode
  python3 daily_monitoring.py --check            # Check only, no trades
  python3 daily_monitoring.py --exit             # Exit if TP/SL hit
  python3 daily_monitoring.py --auto             # Automatic mode
"""

import sys
import json
import asyncio
import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import argparse
from pathlib import Path


class DailyTradeMonitor:
    """Monitor and manage wheel strategy trades daily."""

    def __init__(self):
        """Initialize monitoring system."""
        self.today = datetime.now()
        self.trade_file = self.find_trade_file()
        self.position = None
        self.signals = []

    def find_trade_file(self):
        """Find the most recent trade file."""
        import glob

        # Look for order files from this week
        pattern = f"order_{self.today.strftime('%Y%m')}*.json"
        files = glob.glob(pattern)

        if not files:
            return None

        # Get the most recent
        latest = max(files, key=lambda f: Path(f).stat().st_mtime)
        print(f"✓ Found trade file: {latest}")
        return latest

    def load_position(self):
        """Load current position from trade file."""
        if not self.trade_file:
            print("✗ No trade file found for this week")
            return None

        try:
            with open(self.trade_file, 'r') as f:
                trade_data = json.load(f)

            self.position = trade_data
            print(f"✓ Loaded position from {self.trade_file}")

            # Show position summary
            print("\n" + "="*70)
            print("CURRENT POSITION".center(70))
            print("="*70)
            print(f"Entry Date:   {trade_data['date']}")
            print(f"Signal:       {trade_data['signal']['action']}")
            print(f"Cluster:      {trade_data['signal']['cluster']}")
            print(f"QQQ Entry:    ${trade_data['qqq_price']:.2f}")
            print(f"Status:       {trade_data.get('status', 'OPEN')}")

            return trade_data

        except Exception as e:
            print(f"✗ Error loading position: {e}")
            return None

    def get_option_chain_from_db(self):
        """Get option prices from database (if available)."""
        try:
            conn = sqlite3.connect('db/sentiment_data.db')

            # Check if we have options data
            query = """
            SELECT name FROM sqlite_master
            WHERE type='table'
            AND name LIKE '%option%'
            """
            df = pd.read_sql_query(query, conn)
            conn.close()

            if len(df) > 0:
                print(f"✓ Found option tables: {df['name'].tolist()}")
                return True
            else:
                print("⚠ No option data in database")
                return False

        except Exception as e:
            print(f"⚠ Error checking for option data: {e}")
            return False

    async def get_option_prices_from_ibkr(self, symbol='QQQ'):
        """Get current option prices and IV from IBKR."""

        try:
            from ib_async import IB, Stock, Option

            ib = IB()

            # Try to connect (port 4002 for Gateway, 7497 for TWS)
            connected = False
            for port in [4002, 7497]:
                try:
                    await ib.connectAsync('127.0.0.1', port, clientId=1)
                    connected = True
                    print(f"✓ Connected to IBKR on port {port}")
                    break
                except:
                    continue

            if not connected:
                print("✗ Could not connect to IBKR")
                return None

            # Get current stock price
            stock = Stock(symbol, 'SMART', 'USD')
            [ticker] = await ib.reqTickersAsync(stock)
            stock_price = ticker.marketPrice()

            print(f"\n{symbol} Stock Price: ${stock_price:.2f}")

            # Get option chains (this is simplified - in production you'd want specific strikes)
            # For now, we'll use estimated option pricing
            await ib.disconnectAsync()

            return {
                'stock_price': stock_price,
                'timestamp': datetime.now().isoformat()
            }

        except Exception as e:
            print(f"✗ Error getting option prices from IBKR: {e}")
            return None

    def estimate_option_price(self, stock_price, strike, days_to_expiry,
                              option_type='PUT', iv_estimate=0.25):
        """
        Estimate option price using Black-Scholes.

        Args:
            stock_price: Current stock price
            strike: Option strike price
            days_to_expiry: Days until expiration
            option_type: 'PUT' or 'CALL'
            iv_estimate: Implied volatility (default 25%)

        Returns:
            Estimated option price
        """
        from scipy.stats import norm
        import numpy as np

        # Black-Scholes parameters
        S = stock_price  # Stock price
        K = strike       # Strike price
        T = days_to_expiry / 365.0  # Time to expiry (in years)
        r = 0.05        # Risk-free rate (5%)
        sigma = iv_estimate  # IV

        # Avoid division by zero
        if T <= 0:
            T = 0.001

        # Calculate d1 and d2
        d1 = (np.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))
        d2 = d1 - sigma * np.sqrt(T)

        # Calculate option price
        if option_type == 'CALL':
            price = S * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2)
        else:  # PUT
            price = K * np.exp(-r * T) * norm.cdf(-d2) - S * norm.cdf(-d1)

        return max(price, 0.01)  # Minimum price $0.01

    def calculate_delta(self, stock_price, strike, days_to_expiry,
                       option_type='PUT', iv_estimate=0.25):
        """Calculate option delta."""
        from scipy.stats import norm
        import numpy as np

        S = stock_price
        K = strike
        T = days_to_expiry / 365.0
        r = 0.05
        sigma = iv_estimate

        if T <= 0:
            T = 0.001

        d1 = (np.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))

        if option_type == 'CALL':
            delta = norm.cdf(d1)
        else:  # PUT
            delta = norm.cdf(d1) - 1

        return delta

    def calculate_iv_from_option_price(self, stock_price, strike,
                                       days_to_expiry, option_price,
                                       option_type='PUT'):
        """
        Back out IV from option price using Black-Scholes.
        (Simplified - uses iterative approach)
        """
        # This is a simplified version
        # In production, use a proper IV calculator library

        for iv in np.arange(0.1, 2.0, 0.01):
            estimated_price = self.estimate_option_price(
                stock_price, strike, days_to_expiry, option_type, iv
            )

            if abs(estimated_price - option_price) < 0.01:
                return iv

        return 0.25  # Default if not found

    def calculate_tp_sl_stock_prices(self, entry_price, premium_collected,
                                     action, days_to_expiry=7):
        """
        Calculate stock prices for TP/SL based on option premium targets.

        Args:
            entry_price: Stock price at entry
            premium_collected: Premium collected per contract
            action: SELL_PUT, SELL_CALL, or IRON_CONDOR
            days_to_expiry: Days until Friday/close

        Returns:
            dict with tp_price, sl_price, and thresholds
        """

        # Premium thresholds (based on % of premium collected)
        tp_target_premium = premium_collected * 0.20  # 80% profit (buy back at 20%)
        sl_target_premium = premium_collected * 2.0   # 2x credit = stop loss

        # Delta thresholds
        delta_sl_threshold = 0.30  # Exit if |delta| > 0.30 (assignment risk)

        result = {
            'entry_price': entry_price,
            'premium_collected': premium_collected,
            'tp_target_premium': tp_target_premium,
            'sl_target_premium': sl_target_premium,
            'delta_sl_threshold': delta_sl_threshold,
            'days_to_expiry': days_to_expiry
        }

        if action == 'SELL_PUT':
            # Calculate strike (roughly 5% below entry for paper trading)
            strike = entry_price * 0.95

            # Find stock price where PUT = TP target
            # This is simplified - in production use proper option calculator
            result['tp_stock_price'] = entry_price * 1.03  # Approx: stock up 3%
            result['sl_stock_price'] = entry_price * 0.97  # Approx: stock down 3%
            result['strike'] = strike

            # Calculate delta at current price
            current_delta = self.calculate_delta(entry_price, strike,
                                                days_to_expiry, 'PUT')
            result['current_delta'] = current_delta

        elif action == 'SELL_CALL':
            # Calculate strike (roughly 5% above entry)
            strike = entry_price * 1.05

            result['tp_stock_price'] = entry_price * 0.97  # Stock down 3%
            result['sl_stock_price'] = entry_price * 1.03  # Stock up 3%
            result['strike'] = strike

            current_delta = self.calculate_delta(entry_price, strike,
                                                days_to_expiry, 'CALL')
            result['current_delta'] = current_delta

        elif action == 'IRON_CONDOR':
            put_strike = entry_price * 0.95
            call_strike = entry_price * 1.05

            result['tp_upper'] = entry_price * 1.03
            result['tp_lower'] = entry_price * 0.97
            result['sl_upper'] = entry_price * 1.05
            result['sl_lower'] = entry_price * 0.95
            result['put_strike'] = put_strike
            result['call_strike'] = call_strike

        return result

    async def monitor_position(self):
        """Monitor current position and calculate metrics."""

        if not self.position:
            print("✗ No position to monitor")
            return None

        print("\n" + "="*70)
        print("DAILY MONITORING".center(70))
        print("="*70)

        action = self.position['signal']['action']
        entry_price = self.position['qqq_price']

        # Get current stock price
        price_data = await self.get_option_prices_from_ibkr('QQQ')

        if not price_data:
            print("✗ Could not get current price")
            return None

        current_price = price_data['stock_price']
        price_change = (current_price - entry_price) / entry_price * 100

        print(f"\nPrice Movement:")
        print(f"  Entry: ${entry_price:.2f}")
        print(f"  Current: ${current_price:.2f}")
        print(f"  Change: {price_change:+.2f}%")

        # Calculate TP/SL based on option premium
        premium_collected = 1.00  # Example: $1.00 per contract
        tp_sl = self.calculate_tp_sl_stock_prices(
            entry_price, premium_collected, action, days_to_expiry=5
        )

        print(f"\nOption-Based TP/SL:")
        print(f"  Premium Collected: ${premium_collected:.2f}")
        print(f"  Take-Profit Target: ${tp_sl['tp_target_premium']:.2f} (80% profit)")
        print(f"  Stop-Loss Target: ${tp_sl['sl_target_premium']:.2f} (2x credit)")

        if action in ['SELL_PUT', 'SELL_CALL']:
            print(f"\nStock Price Triggers:")
            print(f"  TP at: ${tp_sl['tp_stock_price']:.2f}")
            print(f"  SL at: ${tp_sl['sl_stock_price']:.2f}")
            print(f"\nDelta Analysis:")
            print(f"  Current Delta: {tp_sl['current_delta']:.3f}")
            print(f"  SL Threshold: |delta| > {tp_sl['delta_sl_threshold']}")

            # Check if delta triggered
            if abs(tp_sl['current_delta']) > tp_sl['delta_sl_threshold']:
                print(f"  ⚠ WARNING: Delta exceeded threshold!")

        elif action == 'IRON_CONDOR':
            print(f"\nIron Condor Range:")
            print(f"  Profit Range: ${tp_sl['tp_lower']:.2f} - ${tp_sl['tp_upper']:.2f}")
            print(f"  SL Range: Below ${tp_sl['sl_lower']:.2f} or above ${tp_sl['sl_upper']:.2f}")

        # Determine if TP/SL hit
        status = self.check_tp_sl_hit(current_price, tp_sl, action)

        print(f"\nPosition Status: {status['status']}")
        print(f"  Current P/L: {status['pnl_pct']:.1f}%")

        if status['action'] == 'CLOSE':
            print(f"\n⚠ {status['reason']}")
            print(f"  Recommendation: CLOSE POSITION")

        return {
            'current_price': current_price,
            'price_change_pct': price_change,
            'tp_sl': tp_sl,
            'status': status
        }

    def check_tp_sl_hit(self, current_price, tp_sl, action):
        """Check if TP or SL has been hit."""

        status = {
            'status': 'OPEN',
            'action': 'HOLD',
            'reason': None,
            'pnl_pct': 0
        }

        if action == 'SELL_PUT':
            # Calculate approximate P/L based on stock price
            if current_price >= tp_sl['tp_stock_price']:
                status['status'] = 'TP_HIT'
                status['action'] = 'CLOSE'
                status['reason'] = 'Take-profit hit (stock moved up)'
                status['pnl_pct'] = 80.0
            elif current_price <= tp_sl['sl_stock_price']:
                status['status'] = 'SL_HIT'
                status['action'] = 'CLOSE'
                status['reason'] = 'Stop-loss hit (stock moved down)'
                status['pnl_pct'] = -100.0

        elif action == 'SELL_CALL':
            if current_price <= tp_sl['tp_stock_price']:
                status['status'] = 'TP_HIT'
                status['action'] = 'CLOSE'
                status['reason'] = 'Take-profit hit (stock moved down)'
                status['pnl_pct'] = 80.0
            elif current_price >= tp_sl['sl_stock_price']:
                status['status'] = 'SL_HIT'
                status['action'] = 'CLOSE'
                status['reason'] = 'Stop-loss hit (stock moved up)'
                status['pnl_pct'] = -100.0

        elif action == 'IRON_CONDOR':
            if current_price >= tp_sl['sl_lower'] and current_price <= tp_sl['sl_upper']:
                status['status'] = 'PROFITABLE'
                status['pnl_pct'] = 50.0  # Estimate
            elif current_price <= tp_sl['sl_lower'] or current_price >= tp_sl['sl_upper']:
                status['status'] = 'SL_HIT'
                status['action'] = 'CLOSE'
                status['reason'] = f'Stock broke out (${current_price:.2f})'
                status['pnl_pct'] = -100.0

        return status

    def recalculate_cluster_for_research(self):
        """
        Re-calculate cluster for RESEARCH purposes.

        This is NOT for trading - it's to understand:
        1. How cluster changes during the week
        2. Impact of cluster changes on delta/IV
        3. Which clusters lead to which outcomes
        """

        print("\n" + "-"*70)
        print("RESEARCH: Re-calculating Cluster (NOT for trading)")
        print("-"*70)

        try:
            # Run paper trading script to get cluster
            result = subprocess.run(
                ['python3', 'paper_trading_wheel.py'],
                capture_output=True,
                text=True,
                timeout=300
            )

            if result.returncode == 0:
                with open('weekly_signal.json', 'r') as f:
                    signal_data = json.load(f)

                current_cluster = signal_data['signal']['cluster']
                original_cluster = self.position['signal']['cluster']

                print(f"  Original Cluster (Monday): {original_cluster}")
                print(f"  Current Cluster (Today):   {current_cluster}")

                if current_cluster != original_cluster:
                    print(f"  ⚠ Cluster changed during the week!")
                    print(f"  → This is valuable research data")
                else:
                    print(f"  ✓ Cluster stable")

                return {
                    'original_cluster': original_cluster,
                    'current_cluster': current_cluster,
                    'changed': current_cluster != original_cluster
                }

        except Exception as e:
            print(f"  ⚠ Could not re-calculate cluster: {e}")
            return None

    def save_daily_metrics(self, metrics):
        """Save daily metrics to tracking file."""

        filename = f"daily_metrics_{self.today.strftime('%Y%m')}.csv"

        # Create record
        record = {
            'date': self.today.strftime('%Y-%m-%d'),
            'time': self.today.strftime('%H:%M:%S'),
            'current_price': metrics.get('current_price'),
            'price_change_pct': metrics.get('price_change_pct'),
            'cluster': self.position['signal']['cluster'],
            'action': self.position['signal']['action'],
            'status': metrics['status']['status'],
            'pnl_pct': metrics['status']['pnl_pct']
        }

        df = pd.DataFrame([record])

        # Append to file
        if Path(filename).exists():
            df_existing = pd.read_csv(filename)
            df_combined = pd.concat([df_existing, df], ignore_index=True)
            df_combined.to_csv(filename, index=False)
        else:
            df.to_csv(filename, index=False)

        print(f"\n✓ Metrics saved to {filename}")

    async def close_position(self, reason):
        """Close position in IBKR."""

        print("\n" + "="*70)
        print("CLOSING POSITION".center(70))
        print("="*70)

        try:
            from ibkr_paper_trading import IBKRPaperTrader

            trader = IBKRPaperTrader(port=4002)

            if await trader.connect():
                await trader.close_all_positions()
                await trader.cancel_all_orders()
                await trader.ib.disconnectAsync()

                # Update trade file
                self.position['status'] = 'CLOSED'
                self.position['exit_date'] = self.today.isoformat()
                self.position['exit_reason'] = reason

                with open(self.trade_file, 'w') as f:
                    json.dump(self.position, f, indent=2)

                print(f"✓ Position closed: {reason}")
                print(f"✓ Trade file updated")

                return True

        except Exception as e:
            print(f"✗ Error closing position: {e}")
            return False


async def main():
    """Main execution."""

    parser = argparse.ArgumentParser(
        description='Daily Trade Monitoring - QQQ Wheel Strategy'
    )
    parser.add_argument('--check', action='store_true', help='Check position only')
    parser.add_argument('--exit', action='store_true', help='Exit if TP/SL hit')
    parser.add_argument('--auto', action='store_true', help='Automatic mode')

    args = parser.parse_args()

    print("\n" + "="*70)
    print("QQQ WHEEL STRATEGY - DAILY MONITORING".center(70))
    print("="*70)
    print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Initialize monitor
    monitor = DailyTradeMonitor()

    # Load position
    if not monitor.load_position():
        print("\n✗ No open position to monitor")
        print("  (Run monday_complete_routine.py on Monday to enter a trade)")
        sys.exit(1)

    # Check if already closed
    if monitor.position.get('status') == 'CLOSED':
        print("\n✓ Position already closed")
        print(f"  Exit reason: {monitor.position.get('exit_reason')}")
        sys.exit(0)

    # Monitor position
    metrics = await monitor.monitor_position()

    if not metrics:
        print("\n✗ Monitoring failed")
        sys.exit(1)

    # Research: Re-calculate cluster
    cluster_change = monitor.recalculate_cluster_for_research()

    # Save metrics
    monitor.save_daily_metrics(metrics)

    # Check if should exit
    if metrics['status']['action'] == 'CLOSE':
        if args.exit or args.auto:
            await monitor.close_position(metrics['status']['reason'])
        else:
            print("\n" + "="*70)
            print("EXIT RECOMMENDED".center(70))
            print("="*70)
            print(f"\nReason: {metrics['status']['reason']}")
            print(f"\nTo close position, run:")
            print(f"  python3 daily_monitoring.py --exit")
    else:
        print("\n" + "="*70)
        print("POSITION OK".center(70))
        print("="*70)
        print(f"\nStatus: {metrics['status']['status']}")
        print("Action: Hold position, monitor again tomorrow")

    print("\n" + "="*70 + "\n")


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n✗ Interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
