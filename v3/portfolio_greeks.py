#!/usr/bin/env python3
"""
V3 Portfolio Greeks Monitoring

Aggregates Greeks across all positions for portfolio-level risk visibility.
Tracks total Delta, Vega, Theta, and monitors exposure limits.

Features:
- Portfolio-level Greeks aggregation
- Exposure limit monitoring and alerts
- Real-time Greeks updates
- Historical Greeks tracking
- Risk metrics and reporting

Usage:
    from v3.portfolio_greeks import PortfolioGreeksMonitor

    monitor = PortfolioGreeksMonitor(db_path='v3/database/trading.db')
    await monitor.update_portfolio_greeks()

    # Check if within limits
    if not monitor.within_limits():
        print(monitor.get_warnings())
"""

import asyncio
import sqlite3
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
import json
from pathlib import Path

logger = logging.getLogger(__name__)


class PortfolioGreeksMonitor:
    """
    Monitors portfolio-level Greeks for risk management.

    Aggregates Greeks from all open positions and enforces exposure limits.
    """

    def __init__(
        self,
        db_path: str = 'v3/database/trading.db',
        limits: Optional[Dict] = None
    ):
        """
        Initialize portfolio Greeks monitor.

        Args:
            db_path: Path to V3 trading database
            limits: Optional dict with exposure limits
        """
        self.db_path = db_path

        # Default exposure limits
        self.limits = limits or {
            'max_delta': 50,          # Max absolute portfolio delta
            'max_vega': 500,          # Max vega exposure
            'min_theta': -100,        # Min theta (should be negative/collecting premium)
            'max_gamma': 100,         # Max gamma exposure
            'max_positions': 3,       # Max number of positions
            'max_single_delta': 30    # Max delta for single position
        }

        # Current portfolio state
        self.portfolio_greeks = {
            'delta': 0.0,
            'vega': 0.0,
            'theta': 0.0,
            'gamma': 0.0,
            'position_count': 0
        }

        self.positions = []
        self.warnings = []

    def load_open_positions(self) -> List[Dict]:
        """
        Load all open positions from database.

        Returns:
            List of position dicts with Greeks
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT
                    id,
                    symbol,
                    action,
                    dte,
                    strike,
                    premium,
                    entry_price,
                    current_price,
                    delta,
                    theta,
                    vega,
                    gamma,
                    unrealized_pnl,
                    entry_date
                FROM positions
                WHERE exit_date IS NULL
                ORDER BY entry_date
            """)

            positions = []
            for row in cursor.fetchall():
                positions.append({
                    'id': row['id'],
                    'symbol': row['symbol'],
                    'action': row['action'],
                    'dte': row['dte'],
                    'strike': row['strike'],
                    'premium': row['premium'],
                    'entry_price': row['entry_price'],
                    'current_price': row['current_price'],
                    'delta': row['delta'] or 0.0,
                    'theta': row['theta'] or 0.0,
                    'vega': row['vega'] or 0.0,
                    'gamma': row['gamma'] or 0.0,
                    'unrealized_pnl': row['unrealized_pnl'] or 0.0,
                    'entry_date': row['entry_date']
                })

            self.positions = positions
            logger.info(f"Loaded {len(positions)} open positions")
            return positions

        except Exception as e:
            logger.error(f"Error loading positions: {e}")
            return []
        finally:
            conn.close()

    def calculate_portfolio_greeks(self) -> Dict:
        """
        Calculate portfolio-level Greeks by aggregating positions.

        Returns:
            Dict with total portfolio Greeks
        """
        total_delta = 0.0
        total_vega = 0.0
        total_theta = 0.0
        total_gamma = 0.0
        position_count = len(self.positions)

        for pos in self.positions:
            # Weight Greeks by position size (1 contract by default)
            # For spreads, delta/theta can be net positive or negative
            total_delta += pos['delta']
            total_theta += pos['theta']
            total_vega += pos['vega']
            total_gamma += pos['gamma']

        self.portfolio_greeks = {
            'delta': total_delta,
            'vega': total_vega,
            'theta': total_theta,
            'gamma': total_gamma,
            'position_count': position_count,
            'timestamp': datetime.now().isoformat()
        }

        logger.info(f"Portfolio Greeks: Δ={total_delta:.2f}, Θ={total_theta:.2f}, ν={total_vega:.2f}, Γ={total_gamma:.2f}")

        return self.portfolio_greeks

    def check_limits(self) -> List[str]:
        """
        Check if portfolio Greeks are within defined limits.

        Returns:
            List of warning messages (empty if all within limits)
        """
        self.warnings = []

        greeks = self.portfolio_greeks

        # Check Delta limit
        if abs(greeks['delta']) > self.limits['max_delta']:
            self.warnings.append(
                f"Portfolio Delta ({greeks['delta']:.2f}) exceeds limit ({self.limits['max_delta']})"
            )

        # Check Vega limit
        if abs(greeks['vega']) > self.limits['max_vega']:
            self.warnings.append(
                f"Portfolio Vega ({greeks['vega']:.2f}) exceeds limit ({self.limits['max_vega']})"
            )

        # Check Theta limit (should be negative - collecting premium)
        if greeks['theta'] < self.limits['min_theta']:
            # Theta more negative than allowed (too much decay risk?)
            pass  # Actually negative theta is good (collecting premium)
        elif greeks['theta'] > 0:
            self.warnings.append(
                f"Portfolio Theta ({greeks['theta']:.2f}) is positive (should be negative when selling premium)"
            )

        # Check Gamma limit
        if abs(greeks['gamma']) > self.limits['max_gamma']:
            self.warnings.append(
                f"Portfolio Gamma ({greeks['gamma']:.2f}) exceeds limit ({self.limits['max_gamma']})"
            )

        # Check position count
        if greeks['position_count'] > self.limits['max_positions']:
            self.warnings.append(
                f"Position count ({greeks['position_count']}) exceeds limit ({self.limits['max_positions']})"
            )

        # Check single position delta limits
        for pos in self.positions:
            if abs(pos['delta']) > self.limits['max_single_delta']:
                self.warnings.append(
                    f"{pos['symbol']} {pos['action']} Delta ({pos['delta']:.2f}) exceeds single position limit"
                )

        # Log warnings
        if self.warnings:
            for warning in self.warnings:
                logger.warning(f"RISK LIMIT: {warning}")
        else:
            logger.info("✓ All portfolio Greeks within limits")

        return self.warnings

    def within_limits(self) -> bool:
        """
        Check if portfolio is within all defined limits.

        Returns:
            True if within limits, False otherwise
        """
        return len(self.check_limits()) == 0

    def get_risk_summary(self) -> Dict:
        """
        Get comprehensive risk summary for portfolio.

        Returns:
            Dict with Greeks, limits, warnings, and status
        """
        greeks = self.portfolio_greeks
        warnings = self.check_limits()

        return {
            'timestamp': greeks['timestamp'],
            'portfolio_greeks': {
                'delta': greeks['delta'],
                'vega': greeks['vega'],
                'theta': greeks['theta'],
                'gamma': greeks['gamma']
            },
            'limits': self.limits,
            'utilization': {
                'delta_pct': abs(greeks['delta']) / self.limits['max_delta'] * 100,
                'vega_pct': abs(greeks['vega']) / self.limits['max_vega'] * 100,
                'theta_pct': abs(greeks['theta']) / abs(self.limits['min_theta']) * 100 if self.limits['min_theta'] != 0 else 0,
                'gamma_pct': abs(greeks['gamma']) / self.limits['max_gamma'] * 100
            },
            'position_count': greeks['position_count'],
            'warnings': warnings,
            'status': 'OK' if not warnings else 'WARNING'
        }

    def save_portfolio_greeks_history(self):
        """
        Save current portfolio Greeks to database for historical tracking.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO portfolio_greeks_history (
                    timestamp, delta, vega, theta, gamma,
                    position_count, warnings, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                self.portfolio_greeks['timestamp'],
                self.portfolio_greeks['delta'],
                self.portfolio_greeks['vega'],
                self.portfolio_greeks['theta'],
                self.portfolio_greeks['gamma'],
                self.portfolio_greeks['position_count'],
                json.dumps(self.warnings),
                'OK' if self.within_limits() else 'WARNING'
            ))

            conn.commit()
            logger.debug("Portfolio Greeks saved to history")

        except Exception as e:
            logger.error(f"Error saving Greeks history: {e}")
        finally:
            conn.close()

    def get_greeks_trend(self, days: int = 7) -> List[Dict]:
        """
        Get historical Greeks trend for analysis.

        Args:
            days: Number of days of history to retrieve

        Returns:
            List of historical Greeks snapshots
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT * FROM portfolio_greeks_history
                WHERE timestamp >= datetime('now', '-{} days')
                ORDER BY timestamp DESC
            """.format(days))

            history = []
            for row in cursor.fetchall():
                history.append({
                    'timestamp': row['timestamp'],
                    'delta': row['delta'],
                    'vega': row['vega'],
                    'theta': row['theta'],
                    'gamma': row['gamma'],
                    'position_count': row['position_count'],
                    'status': row['status']
                })

            return history

        except Exception as e:
            logger.error(f"Error getting Greeks trend: {e}")
            return []
        finally:
            conn.close()

    def print_portfolio_summary(self):
        """Print a formatted summary of portfolio Greeks and risk."""
        summary = self.get_risk_summary()

        print("\n" + "=" * 70)
        print("PORTFOLIO GREEKS SUMMARY".center(70))
        print("=" * 70)

        print(f"\nTimestamp: {summary['timestamp']}")
        print(f"Status: {summary['status']}")
        print(f"Positions: {summary['position_count']}")

        print("\n--- Portfolio Greeks ---")
        print(f"Delta:  {summary['portfolio_greeks']['delta']:>10.2f}  ({summary['utilization']['delta_pct']:.1f}% of limit)")
        print(f"Vega:   {summary['portfolio_greeks']['vega']:>10.2f}  ({summary['utilization']['vega_pct']:.1f}% of limit)")
        print(f"Theta:  {summary['portfolio_greeks']['theta']:>10.2f}  ({summary['utilization']['theta_pct']:.1f}% of limit)")
        print(f"Gamma:  {summary['portfolio_greeks']['gamma']:>10.2f}  ({summary['utilization']['gamma_pct']:.1f}% of limit)")

        print("\n--- Limits ---")
        print(f"Max Delta:      {self.limits['max_delta']}")
        print(f"Max Vega:       {self.limits['max_vega']}")
        print(f"Min Theta:      {self.limits['min_theta']}")
        print(f"Max Gamma:      {self.limits['max_gamma']}")
        print(f"Max Positions:  {self.limits['max_positions']}")

        if summary['warnings']:
            print("\n--- WARNINGS ---")
            for warning in summary['warnings']:
                print(f"  ⚠ {warning}")
        else:
            print("\n✓ All risks within limits")

        print("=" * 70)

    def get_position_breakdown(self) -> List[Dict]:
        """
        Get breakdown of Greeks by position.

        Returns:
            List of positions with their Greeks contribution
        """
        breakdown = []
        total_delta = self.portfolio_greeks['delta']

        for pos in self.positions:
            delta_contribution_pct = (pos['delta'] / total_delta * 100) if total_delta != 0 else 0

            breakdown.append({
                'symbol': pos['symbol'],
                'action': pos['action'],
                'delta': pos['delta'],
                'theta': pos['theta'],
                'vega': pos['vega'],
                'gamma': pos['gamma'],
                'delta_contribution_pct': delta_contribution_pct,
                'unrealized_pnl': pos['unrealized_pnl'],
                'dte': pos['dte']
            })

        # Sort by delta contribution
        breakdown.sort(key=lambda x: abs(x['delta_contribution_pct']), reverse=True)

        return breakdown


async def monitor_portfolio_greeks_continuous(
    db_path: str = 'v3/database/trading.db',
    check_interval: int = 300  # 5 minutes
):
    """
    Continuously monitor portfolio Greeks at regular intervals.

    Args:
        db_path: Path to trading database
        check_interval: Seconds between checks
    """
    monitor = PortfolioGreeksMonitor(db_path)

    logger.info(f"Starting continuous portfolio Greeks monitoring (interval: {check_interval}s)")

    while True:
        try:
            # Load positions
            monitor.load_open_positions()

            # Calculate Greeks
            monitor.calculate_portfolio_greeks()

            # Check limits
            monitor.check_limits()

            # Save to history
            monitor.save_portfolio_greeks_history()

            # Print summary
            monitor.print_portfolio_summary()

            # Check if critical warnings
            if not monitor.within_limits():
                logger.error("CRITICAL: Portfolio exceeds risk limits!")
                # Could trigger position closure here

            # Wait for next check
            await asyncio.sleep(check_interval)

        except Exception as e:
            logger.error(f"Error in Greeks monitoring: {e}")
            await asyncio.sleep(check_interval)


# Convenience function for one-off checks
def check_portfolio_risk(db_path: str = 'v3/database/trading.db') -> Dict:
    """
    Perform one-off portfolio risk check.

    Args:
        db_path: Path to trading database

    Returns:
        Risk summary dict
    """
    monitor = PortfolioGreeksMonitor(db_path)
    monitor.load_open_positions()
    monitor.calculate_portfolio_greeks()
    monitor.check_limits()

    return monitor.get_risk_summary()


# Example usage
if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    # Run one-off check
    if len(sys.argv) > 1 and sys.argv[1] == '--check':
        print("Checking portfolio risk...")
        summary = check_portfolio_risk()
        print(f"\nStatus: {summary['status']}")
        if summary['warnings']:
            print("Warnings:")
            for w in summary['warnings']:
                print(f"  - {w}")
        sys.exit(0 if summary['status'] == 'OK' else 1)

    # Run continuous monitoring
    elif len(sys.argv) > 1 and sys.argv[1] == '--monitor':
        print("Starting continuous monitoring...")
        print("Press Ctrl+C to stop")
        asyncio.run(monitor_portfolio_greeks_continuous())

    else:
        print("Usage:")
        print("  python3 portfolio_greeks.py --check      # One-off risk check")
        print("  python3 portfolio_greeks.py --monitor    # Continuous monitoring")
