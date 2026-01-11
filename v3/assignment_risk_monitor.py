#!/usr/bin/env python3
"""
V3 Early Assignment Risk Monitoring

Protects against early assignment on ITM options positions.
Monitors ex-dividend dates, ITM status, and assignment probability.

Features:
- Track ex-dividend dates for underlying assets
- Calculate assignment probability for ITM positions
- Auto-close positions with high assignment risk
- Early warning alerts for assignments
- Assignment history tracking

Usage:
    from v3.assignment_risk_monitor import AssignmentRiskMonitor

    monitor = AssignmentRiskMonitor()
    await monitor.check_positions()
    if monitor.high_risk_positions:
        monitor.close_high_risk_positions()
"""

import asyncio
import sqlite3
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import json
from pathlib import Path

logger = logging.getLogger(__name__)


class AssignmentRiskMonitor:
    """
    Monitors and manages early assignment risk for options positions.
    """

    def __init__(
        self,
        db_path: str = 'v3/database/trading.db',
        close_threshold: float = 0.20,  # Close if assignment prob > 20%
        itm_days_threshold: int = 3,      # Close if ITM and <3 days to ex-div
        delta_threshold: float = -0.80,   # Close if delta < -0.80 (deep ITM)
        max itm_amount: float = 0.10      # Close if ITM >10% of premium
    ):
        """
        Initialize assignment risk monitor.

        Args:
            db_path: Path to V3 trading database
            close_threshold: Assignment probability threshold for auto-close
            itm_days_threshold: Days before ex-div to close ITM positions
            delta_threshold: Delta threshold for deep ITM positions
            max_itm_amount: Maximum ITM amount before closing
        """
        self.db_path = db_path
        self.close_threshold = close_threshold
        self.itm_days_threshold = itm_days_threshold
        self.delta_threshold = delta_threshold
        self.max_itm_amount = max_itm_amount

        # Ex-dividend dates cache (symbol -> next ex-div date)
        self.ex_div_dates = {}

        # High risk positions
        self.high_risk_positions = []

    def load_open_positions(self) -> List[Dict]:
        """
        Load all open positions with assignment risk factors.

        Returns:
            List of positions with risk metrics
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
                    unrealized_pnl,
                    entry_date,
                    (current_price - strike) / strike as itm_amount_pct,
                    CASE
                        WHEN action LIKE '%PUT' THEN
                            CASE WHEN current_price < strike THEN 'ITM' ELSE 'OTM' END
                        WHEN action LIKE '%CALL' THEN
                            CASE WHEN current_price > strike THEN 'ITM' ELSE 'OTM' END
                        ELSE 'OTM'
                    END as itm_status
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
                    'unrealized_pnl': row['unrealized_pnl'] or 0.0,
                    'entry_date': row['entry_date'],
                    'itm_amount_pct': row['itm_amount_pct'] or 0.0,
                    'itm_status': row['itm_status']
                })

            self.high_risk_positions = []
            logger.info(f"Loaded {len(positions)} open positions for assignment risk check")
            return positions

        except Exception as e:
            logger.error(f"Error loading positions: {e}")
            return []
        finally:
            conn.close()

    def get_ex_dividend_date(self, symbol: str) -> Optional[datetime]:
        """
        Get next ex-dividend date for symbol.

        For now, returns a placeholder. In production, this would:
        - Query IB fundamentals API
        - Use a dividend calendar service
        - Check financial data providers

        Args:
            symbol: Underlying symbol

        Returns:
            Next ex-dividend date or None
        """
        # Placeholder: In production, fetch from IB or dividend calendar
        # Example: await self.ib.reqFundamentalsData(stock, 'ReportSnapshot')

        if symbol not in self.ex_div_dates:
            # For now, assume no ex-div in next 30 days
            # In production, implement actual data fetch
            self.ex_div_dates[symbol] = None

        return self.ex_div_dates[symbol]

    def calculate_assignment_probability(self, position: Dict) -> float:
        """
        Calculate early assignment probability for a position.

        Factors:
        - How ITM the position is (delta)
        - Time to ex-dividend date
        - Days to expiration
        - Interest rates vs dividend yield

        Args:
            position: Position dict with risk metrics

        Returns:
            Assignment probability (0.0 to 1.0)
        """
        probability = 0.0

        # Factor 1: Delta (deep ITM = higher probability)
        delta = position['delta']
        if position['action'] in ['SELL_PUT', 'IRON_CONDOR']:
            # Short puts get assigned when price drops below strike
            if delta < self.delta_threshold:
                probability += abs(delta - self.delta_threshold) * 0.5
        elif position['action'] in ['SELL_CALL']:
            # Short calls get assigned when price rises above strike
            if delta > abs(self.delta_threshold):
                probability += abs(delta - abs(self.delta_threshold)) * 0.5

        # Factor 2: ITM amount (how deep ITM)
        itm_amount = abs(position['itm_amount_pct'])
        if itm_amount > self.max_itm_amount:
            probability += (itm_amount - self.max_itm_amount) * 2.0

        # Factor 3: Days to ex-dividend (higher risk closer to ex-div)
        ex_div_date = self.get_ex_dividend_date(position['symbol'])
        if ex_div_date:
            days_to_exdiv = (ex_div_date - datetime.now()).days
            if 0 <= days_to_exdiv <= self.itm_days_threshold:
                probability += (self.itm_days_threshold - days_to_exdiv) * 0.1

        # Factor 4: Days to expiration (higher risk near expiration)
        dte = position['dte']
        if dte <= 7:  # Within 1 week
            probability += (7 - dte) * 0.05

        # Clamp probability to 0-1 range
        probability = max(0.0, min(1.0, probability))

        return probability

    def check_positions(self) -> List[Dict]:
        """
        Check all open positions for assignment risk.

        Returns:
            List of high-risk positions with recommendations
        """
        positions = self.load_open_positions()
        risk_report = []

        for pos in positions:
            # Skip if OTM (no assignment risk)
            if pos['itm_status'] != 'ITM':
                continue

            # Calculate assignment probability
            assignment_prob = self.calculate_assignment_probability(pos)

            # Determine risk level and recommendation
            if assignment_prob > self.close_threshold:
                risk_level = 'CRITICAL'
                recommendation = 'CLOSE IMMEDIATELY'
            elif assignment_prob > self.close_threshold * 0.5:
                risk_level = 'HIGH'
                recommendation = 'MONITOR CLOSELY'
            else:
                risk_level = 'MEDIUM'
                recommendation = 'NORMAL MONITORING'

            risk_report.append({
                'position_id': pos['id'],
                'symbol': pos['symbol'],
                'action': pos['action'],
                'delta': pos['delta'],
                'itm_amount_pct': pos['itm_amount_pct'],
                'assignment_probability': assignment_prob,
                'risk_level': risk_level,
                'recommendation': recommendation,
                'reason': self._get_risk_reason(pos)
            })

            # Track high-risk positions
            if risk_level in ['HIGH', 'CRITICAL']:
                self.high_risk_positions.append(pos)

        return risk_report

    def _get_risk_reason(self, position: Dict) -> str:
        """Get human-readable reason for risk level."""
        reasons = []

        # Check delta
        if position['delta'] < self.delta_threshold:
            reasons.append(f"Deep ITM (delta: {position['delta']:.2f})")

        # Check ITM amount
        if abs(position['itm_amount_pct']) > self.max_itm_amount:
            reasons.append(f"Far ITM ({abs(position['itm_amount_pct'])*100:.1f}% in-the-money)")

        # Check ex-dividend
        ex_div = self.get_ex_dividend_date(position['symbol'])
        if ex_div:
            days_to_exdiv = (ex_div - datetime.now()).days
            if days_to_exdiv >= 0 and days_to_exdiv <= self.itm_days_threshold:
                reasons.append(f"Near ex-div ({days_to_exdiv} days)")

        # Check DTE
        if position['dte'] <= 7:
            reasons.append(f"Near expiration ({position['dte']} DTE)")

        return '; '.join(reasons) if reasons else 'Elevated assignment risk'

    def close_high_risk_positions(self, reason: str = "Early assignment risk") -> List[int]:
        """
        Close all high-risk positions.

        Args:
            reason: Reason for closing (logged to database)

        Returns:
            List of closed position IDs
        """
        closed_ids = []

        for pos in self.high_risk_positions:
            try:
                # Update position as closed
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()

                cursor.execute("""
                    UPDATE trades
                    SET exit_date = ?,
                        exit_price = current_price,
                        exit_reason = ?,
                        status = 'CLOSED'
                    WHERE id = ?
                """, (
                    datetime.now().isoformat(),
                    f"AUTO-CLOSE: {reason}",
                    pos['id']
                ))

                conn.commit()
                conn.close()

                closed_ids.append(pos['id'])
                logger.warning(f"Closed position {pos['id']} due to {reason}")

            except Exception as e:
                logger.error(f"Error closing position {pos['id']}: {e}")

        return closed_ids

    def save_risk_report(self, risk_report: List[Dict]):
        """
        Save assignment risk report to database.

        Args:
            risk_report: List of risk assessment dicts
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            for report in risk_report:
                cursor.execute("""
                    INSERT INTO assignment_risk_log (
                        timestamp, position_id, symbol, action,
                        delta, itm_amount_pct, assignment_probability,
                        risk_level, recommendation, reason
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    datetime.now().isoformat(),
                    report['position_id'],
                    report['symbol'],
                    report['action'],
                    report['delta'],
                    report['itm_amount_pct'],
                    report['assignment_probability'],
                    report['risk_level'],
                    report['recommendation'],
                    report['reason']
                ))

            conn.commit()
            logger.info(f"Saved {len(risk_report)} risk reports to database")

        except Exception as e:
            logger.error(f"Error saving risk report: {e}")
        finally:
            conn.close()

    def print_risk_summary(self, risk_report: List[Dict]):
        """Print formatted risk summary."""
        if not risk_report:
            print("\n✓ No assignment risk detected")
            return

        print("\n" + "=" * 70)
        print("ASSIGNMENT RISK SUMMARY".center(70))
        print("=" * 70)

        for report in risk_report:
            print(f"\nPosition: {report['symbol']} {report['action']} (ID: {report['position_id']})")
            print(f"  Risk Level: {report['risk_level']}")
            print(f"  Assignment Probability: {report['assignment_probability']:.1%}")
            print(f"  Delta: {report['delta']:.2f}")
            print(f"  ITM Amount: {abs(report['itm_amount_pct'])*100:.1f}%")
            print(f"  Recommendation: {report['recommendation']}")
            print(f"  Reason: {report['reason']}")

        print("\n" + "=" * 70)


async def monitor_assignment_risk_continuous(
    db_path: str = 'v3/database/trading.db',
    check_interval: int = 3600  # 1 hour
):
    """
    Continuously monitor assignment risk at regular intervals.

    Args:
        db_path: Path to trading database
        check_interval: Seconds between checks
    """
    monitor = AssignmentRiskMonitor(db_path)

    logger.info(f"Starting assignment risk monitoring (interval: {check_interval}s)")

    while True:
        try:
            # Check all positions
            risk_report = monitor.check_positions()

            # Print summary
            monitor.print_risk_summary(risk_report)

            # Save report
            monitor.save_risk_report(risk_report)

            # Close high-risk positions
            if monitor.high_risk_positions:
                logger.error(f"Closing {len(monitor.high_risk_positions)} high-risk positions")
                monitor.close_high_risk_positions()

            # Wait for next check
            await asyncio.sleep(check_interval)

        except Exception as e:
            logger.error(f"Error in assignment risk monitoring: {e}")
            await asyncio.sleep(check_interval)


# Convenience function for one-off checks
def check_assignment_risk(db_path: str = 'v3/database/trading.db') -> Dict:
    """
    Perform one-off assignment risk check.

    Args:
        db_path: Path to trading database

    Returns:
        Risk assessment summary
    """
    monitor = AssignmentRiskMonitor(db_path)
    risk_report = monitor.check_positions()

    return {
        'timestamp': datetime.now().isoformat(),
        'total_positions_checked': len(monitor.high_risk_positions),
        'high_risk_count': len(monitor.high_risk_positions),
        'risk_report': risk_report
    }


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    # Update database schema with assignment_risk_log table
    def update_schema():
        """Add assignment_risk_log table if it doesn't exist."""
        conn = sqlite3.connect('v3/database/trading.db')
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS assignment_risk_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TIMESTAMP NOT NULL,
                position_id INTEGER NOT NULL,
                symbol TEXT NOT NULL,
                action TEXT NOT NULL,
                delta REAL,
                itm_amount_pct REAL,
                assignment_probability REAL,
                risk_level TEXT NOT NULL,
                recommendation TEXT NOT NULL,
                reason TEXT
            )
        """)

        conn.commit()
        conn.close()
        print("✓ Database schema updated")

    # Run one-off check
    if len(sys.argv) > 1 and sys.argv[1] == '--check':
        print("Checking assignment risk...")
        update_schema()
        summary = check_assignment_risk()
        print(f"\nPositions checked: {summary['total_positions_checked']}")
        print(f"High-risk positions: {summary['high_risk_count']}")
        sys.exit(0 if summary['high_risk_count'] == 0 else 1)

    # Run continuous monitoring
    elif len(sys.argv) > 1 and sys.argv[1] == '--monitor':
        print("Starting continuous monitoring...")
        print("Press Ctrl+C to stop")
        update_schema()
        asyncio.run(monitor_assignment_risk_continuous())

    else:
        print("Usage:")
        print("  python3 assignment_risk_monitor.py --check    # One-off risk check")
        print("  python3 assignment_risk_monitor.py --monitor  # Continuous monitoring")
