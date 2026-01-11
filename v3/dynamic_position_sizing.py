#!/usr/bin/env python3
"""
V3 Dynamic Position Sizing

Optimizes position sizes based on:
- Account equity and risk tolerance
- Volatility (VIX rank)
- Kelly Criterion
- Confidence level
- Correlation with existing positions

Features:
- Percentage-based allocation (vs fixed dollar amount)
- Volatility adjustments (reduce size in high VIX)
- Kelly Criterion for optimal sizing
- Confidence-based scaling
- Portfolio-level risk management

Usage:
    from v3.dynamic_position_sizing import PositionSizer

    sizer = PositionSizer(total_capital=100000)
    position_size = sizer.calculate_position_size(
        symbol='SPY',
        prediction=prediction,
        existing_positions=positions
    )
"""

import sqlite3
import logging
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
import json

logger = logging.getLogger(__name__)


class PositionSizer:
    """
    Calculates optimal position sizes based on multiple factors.
    """

    def __init__(
        self,
        db_path: str = 'v3/database/trading.db',
        total_capital: float = 100000.0,
        base_risk_per_trade: float = 0.02,      # 2% risk per trade
        max_portfolio_risk: float = 0.06,        # 6% max portfolio risk
        min_position_size: float = 500.0,        # $500 minimum
        max_position_size: float = 5000.0,       # $5000 maximum
        use_kelly_criterion: bool = True,        # Use Kelly for sizing
        kelly_fraction: float = 0.5,             # Half-Kelly (conservative)
        volatility_adjustment: bool = True,       # Adjust for VIX
        confidence_scaling: bool = True,          # Scale by prediction confidence
        correlation_adjustment: bool = True       # Adjust for correlation
    ):
        """
        Initialize position sizer.

        Args:
            db_path: Path to trading database
            total_capital: Total account capital
            base_risk_per_trade: Base risk percentage per trade
            max_portfolio_risk: Max portfolio risk percentage
            min_position_size: Minimum position size in dollars
            max_position_size: Maximum position size in dollars
            use_kelly_criterion: Whether to use Kelly Criterion
            kelly_fraction: Kelly fraction (0.5 = half-Kelly)
            volatility_adjustment: Adjust for VIX
            confidence_scaling: Scale by prediction confidence
            correlation_adjustment: Adjust for portfolio correlation
        """
        self.db_path = db_path
        self.total_capital = total_capital
        self.base_risk_per_trade = base_risk_per_trade
        self.max_portfolio_risk = max_portfolio_risk
        self.min_position_size = min_position_size
        self.max_position_size = max_position_size
        self.use_kelly_criterion = use_kelly_criterion
        self.kelly_fraction = kelly_fraction
        self.volatility_adjustment = volatility_adjustment
        self.confidence_scaling = confidence_scaling
        self.correlation_adjustment = correlation_adjustment

        # Historical performance for Kelly calculation
        self.historical_performance = {}

    def get_vix_rank(self) -> float:
        """
        Get current VIX rank (percentile).

        Returns:
            VIX rank (0.0 to 1.0)
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            # Get current VIX
            cursor.execute("""
                SELECT current_vix
                FROM positions
                WHERE current_vix IS NOT NULL
                ORDER BY last_updated DESC
                LIMIT 1
            """)

            row = cursor.fetchone()

            if not row or not row['current_vix']:
                # Default to middle VIX
                return 0.50

            current_vix = row['current_vix']

            # Get VIX percentile over last 252 days
            cursor.execute("""
                SELECT
                    MIN(current_vix) as min_vix,
                    MAX(current_vix) as max_vix
                FROM (
                    SELECT current_vix
                    FROM positions
                    WHERE current_vix IS NOT NULL
                    ORDER BY last_updated DESC
                    LIMIT 252
                )
            """)

            vix_row = cursor.fetchone()

            if not vix_row or vix_row['max_vix'] == vix_row['min_vix']:
                return 0.50

            # Calculate percentile
            vix_rank = (current_vix - vix_row['min_vix']) / (vix_row['max_vix'] - vix_row['min_vix'])

            return max(0.0, min(1.0, vix_rank))

        except Exception as e:
            logger.error(f"Error calculating VIX rank: {e}")
            return 0.50
        finally:
            conn.close()

    def calculate_kelly_fraction(
        self,
        symbol: str,
        win_rate: float = None,
        avg_win: float = None,
        avg_loss: float = None
    ) -> float:
        """
        Calculate Kelly Criterion fraction.

        Kelly = (win_rate * avg_win - loss_rate * avg_loss) / avg_win

        Args:
            symbol: Asset symbol
            win_rate: Historical win rate (optional, will fetch if not provided)
            avg_win: Average win amount (optional)
            avg_loss: Average loss amount (optional)

        Returns:
            Kelly fraction (0.0 to 1.0)
        """
        # Fetch historical performance if not provided
        if win_rate is None or avg_win is None or avg_loss is None:
            perf = self._get_historical_performance(symbol)
            win_rate = perf.get('win_rate', 0.65)
            avg_win = perf.get('avg_win', 150.0)
            avg_loss = perf.get('avg_loss', -200.0)

        # Calculate Kelly
        loss_rate = 1 - win_rate
        kelly = (win_rate * avg_win - loss_rate * abs(avg_loss)) / avg_win if avg_win != 0 else 0

        # Kelly can be negative, clamp to 0
        kelly = max(0, kelly)

        # Use fraction of Kelly (conservative)
        kelly = kelly * self.kelly_fraction

        # Cap at reasonable max (20% of capital)
        kelly = min(kelly, 0.20)

        return kelly

    def _get_historical_performance(self, symbol: str, lookback_days: int = 60) -> Dict:
        """
        Get historical performance for a symbol.

        Args:
            symbol: Asset symbol
            lookback_days: Days to look back

        Returns:
            Performance metrics dict
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT
                    COUNT(*) as total_trades,
                    SUM(CASE WHEN win_loss = 'WIN' THEN 1 ELSE 0 END) as wins,
                    AVG(CASE WHEN win_loss = 'WIN' THEN profit_loss ELSE NULL END) as avg_win,
                    AVG(CASE WHEN win_loss = 'LOSS' THEN profit_loss ELSE NULL END) as avg_loss
                FROM trades
                WHERE symbol = ?
                  AND status = 'CLOSED'
                  AND exit_date >= datetime('now', '-' || ? || ' days')
            """, (symbol, lookback_days))

            row = cursor.fetchone()

            if not row or row['total_trades'] == 0:
                # Return default values
                return {
                    'win_rate': 0.65,
                    'avg_win': 150.0,
                    'avg_loss': -200.0
                }

            win_rate = row['wins'] / row['total_trades']
            avg_win = row['avg_win'] if row['avg_win'] else 150.0
            avg_loss = row['avg_loss'] if row['avg_loss'] else -200.0

            return {
                'win_rate': win_rate,
                'avg_win': avg_win,
                'avg_loss': avg_loss
            }

        except Exception as e:
            logger.error(f"Error getting historical performance: {e}")
            return {
                'win_rate': 0.65,
                'avg_win': 150.0,
                'avg_loss': -200.0
            }
        finally:
            conn.close()

    def calculate_volatility_multiplier(self, vix_rank: float = None) -> float:
        """
        Calculate position size multiplier based on volatility.

        High VIX = reduce position size
        Low VIX = increase position size

        Args:
            vix_rank: VIX rank (0.0 to 1.0)

        Returns:
            Size multiplier (0.5 to 1.5)
        """
        if vix_rank is None:
            vix_rank = self.get_vix_rank()

        if not self.volatility_adjustment:
            return 1.0

        # VIX rank < 0.3: Low vol, increase size
        # VIX rank 0.3-0.7: Normal vol, normal size
        # VIX rank > 0.7: High vol, reduce size

        if vix_rank < 0.3:
            # Low volatility - can take larger positions
            multiplier = 1.0 + (0.3 - vix_rank)  # 1.0 to 1.3
        elif vix_rank > 0.7:
            # High volatility - reduce position size
            multiplier = 1.0 - (vix_rank - 0.7) * 1.67  # 0.5 to 1.0
        else:
            # Normal volatility
            multiplier = 1.0

        return max(0.5, min(1.5, multiplier))

    def calculate_confidence_multiplier(self, probability: float, zone: str) -> float:
        """
        Calculate position size multiplier based on prediction confidence.

        Higher confidence = larger position

        Args:
            probability: Model probability (0.0 to 1.0)
            zone: Trading zone

        Returns:
            Size multiplier (0.5 to 1.5)
        """
        if not self.confidence_scaling:
            return 1.0

        # STRONG zones get full size
        if zone in ['STRONG_UP', 'STRONG_DOWN']:
            if probability >= 0.80:
                return 1.3  # Very confident
            elif probability >= 0.70:
                return 1.1  # Confident
            else:
                return 1.0  # Normal

        # WEAK zones get reduced size
        elif zone in ['WEAK_UP', 'WEAK_DOWN']:
            if probability >= 0.65:
                return 0.9  # Slightly reduced
            else:
                return 0.7  # Significantly reduced

        # SIDEWAYS zone
        else:
            return 0.8  # Conservative for sideways

    def calculate_correlation_multiplier(
        self,
        symbol: str,
        prediction_zone: str,
        existing_positions: List[Dict]
    ) -> float:
        """
        Calculate position size multiplier based on correlation.

        If adding this position increases correlation risk, reduce size.

        Args:
            symbol: Asset symbol
            prediction_zone: Prediction zone
            existing_positions: List of existing position dicts

        Returns:
            Size multiplier (0.5 to 1.0)
        """
        if not self.correlation_adjustment or not existing_positions:
            return 1.0

        # Count positions in same direction
        bullish_positions = [
            p for p in existing_positions
            if 'PUT' in p.get('action', '') and prediction_zone in ['STRONG_UP', 'WEAK_UP']
        ]

        bearish_positions = [
            p for p in existing_positions
            if 'CALL' in p.get('action', '') and prediction_zone in ['STRONG_DOWN', 'WEAK_DOWN']
        ]

        same_direction_count = len(bullish_positions) + len(bearish_positions)

        # Reduce size based on correlation
        if same_direction_count == 0:
            return 1.0  # No correlation risk
        elif same_direction_count == 1:
            return 0.75  # Some correlation risk
        else:
            return 0.5  # High correlation risk

    def calculate_position_size(
        self,
        symbol: str,
        prediction: Dict,
        existing_positions: List[Dict] = None,
        base_size: float = None
    ) -> float:
        """
        Calculate optimal position size.

        Args:
            symbol: Asset symbol
            prediction: Prediction dict with zone, probability
            existing_positions: List of existing positions
            base_size: Base position size (optional, uses capital% if not provided)

        Returns:
            Position size in dollars
        """
        existing_positions = existing_positions or []

        # Start with base position size
        if base_size is None:
            # Use percentage of capital
            base_size = self.total_capital * self.base_risk_per_trade

        position_size = base_size

        # 1. Kelly Criterion adjustment
        if self.use_kelly_criterion:
            kelly = self.calculate_kelly_fraction(symbol)
            kelly_size = self.total_capital * kelly
            position_size = min(position_size, kelly_size)

        # 2. Volatility adjustment
        vix_rank = self.get_vix_rank()
        vol_multiplier = self.calculate_volatility_multiplier(vix_rank)
        position_size *= vol_multiplier

        # 3. Confidence scaling
        probability = prediction.get('probability', 0.50)
        zone = prediction.get('zone', 'SIDEWAYS')
        conf_multiplier = self.calculate_confidence_multiplier(probability, zone)
        position_size *= conf_multiplier

        # 4. Correlation adjustment
        if existing_positions:
            corr_multiplier = self.calculate_correlation_multiplier(
                symbol, zone, existing_positions
            )
            position_size *= corr_multiplier

        # 5. Apply min/max limits
        position_size = max(self.min_position_size, min(self.max_position_size, position_size))

        # 6. Check portfolio-level risk
        current_risk = sum(p.get('position_size', base_size) for p in existing_positions)
        max_total_risk = self.total_capital * self.max_portfolio_risk

        if current_risk + position_size > max_total_risk:
            # Reduce position to stay within portfolio risk limit
            position_size = max_total_risk - current_risk
            logger.warning(
                f"Position size reduced to ${position_size:.0f} due to portfolio risk limit"
            )

        # Log the calculation
        logger.info(
            f"Position sizing for {symbol}: ${position_size:.0f} "
            f"(base: ${base_size:.0f}, "
            f"Kelly: {self.calculate_kelly_fraction(symbol):.2%}, "
            f"VIX rank: {vix_rank:.2%}, "
            f"vol_mult: {vol_multiplier:.2f}, "
            f"conf_mult: {conf_multiplier:.2f})"
        )

        return position_size

    def print_sizing_summary(
        self,
        symbol: str,
        prediction: Dict,
        existing_positions: List[Dict] = None
    ):
        """Print detailed position sizing breakdown."""
        existing_positions = existing_positions or []

        print("\n" + "=" * 70)
        print(f"POSITION SIZING ANALYSIS: {symbol}".center(70))
        print("=" * 70)

        # Base size
        base_size = self.total_capital * self.base_risk_per_trade
        print(f"\nBase Position Size: ${base_size:.0f} ({self.base_risk_per_trade:.1%} of ${self.total_capital:,.0f})")

        # Kelly
        if self.use_kelly_criterion:
            kelly = self.calculate_kelly_fraction(symbol)
            kelly_size = self.total_capital * kelly
            print(f"Kelly Criterion: {kelly:.2%} → ${kelly_size:.0f}")
            base_size = min(base_size, kelly_size)

        # Volatility
        vix_rank = self.get_vix_rank()
        vol_mult = self.calculate_volatility_multiplier(vix_rank)
        print(f"\nVIX Rank: {vix_rank:.2%}")
        print(f"Volatility Multiplier: {vol_mult:.2f}x")
        base_size *= vol_mult

        # Confidence
        prob = prediction.get('probability', 0.50)
        zone = prediction.get('zone', 'SIDEWAYS')
        conf_mult = self.calculate_confidence_multiplier(prob, zone)
        print(f"\nPrediction: {zone} ({prob:.2%})")
        print(f"Confidence Multiplier: {conf_mult:.2f}x")
        base_size *= conf_mult

        # Correlation
        if existing_positions:
            corr_mult = self.calculate_correlation_multiplier(symbol, zone, existing_positions)
            print(f"\nExisting Positions: {len(existing_positions)}")
            print(f"Correlation Multiplier: {corr_mult:.2f}x")
            base_size *= corr_mult

        # Final size
        final_size = max(self.min_position_size, min(self.max_position_size, base_size))

        # Portfolio risk check
        current_risk = sum(p.get('position_size', 1000.0) for p in existing_positions)
        max_total_risk = self.total_capital * self.max_portfolio_risk

        print(f"\n{'-' * 70}")
        print(f"Calculated Size: ${final_size:.0f}")
        print(f"Min/Max Limits: ${self.min_position_size:.0f} / ${self.max_position_size:.0f}")
        print(f"Current Portfolio Risk: ${current_risk:.0f} / ${max_total_risk:.0f}")

        if current_risk + final_size > max_total_risk:
            print(f"⚠ WARNING: Exceeds portfolio risk limit!")
            final_size = max_total_risk - current_risk
            print(f"Adjusted Size: ${final_size:.0f}")

        print(f"\n{'=' * 70}")
        print(f"FINAL POSITION SIZE: ${final_size:.0f}".center(70))
        print("=" * 70 + "\n")

        return final_size


# Convenience functions

def calculate_optimal_size(
    symbol: str,
    prediction: Dict,
    total_capital: float = 100000.0,
    existing_positions: List[Dict] = None
) -> float:
    """
    Calculate optimal position size.

    Args:
        symbol: Asset symbol
        prediction: Prediction dict
        total_capital: Total account capital
        existing_positions: List of existing positions

    Returns:
        Position size in dollars
    """
    sizer = PositionSizer(total_capital=total_capital)
    return sizer.calculate_position_size(symbol, prediction, existing_positions)


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    sizer = PositionSizer(total_capital=100000.0)

    # Test position sizing
    if len(sys.argv) > 1 and sys.argv[1] == '--test':
        symbol = sys.argv[2] if len(sys.argv) > 2 else 'SPY'

        # Sample prediction
        prediction = {
            'symbol': symbol,
            'zone': 'STRONG_UP',
            'probability': 0.75,
            'prediction': 'UP'
        }

        # Sample existing positions
        existing = [
            {'symbol': 'QQQ', 'action': 'SELL_PUT', 'position_size': 2000.0}
        ]

        # Calculate and print
        size = sizer.print_sizing_summary(symbol, prediction, existing)

        print(f"\nOptimal position size: ${size:.0f}")

    else:
        print("Usage:")
        print("  python3 dynamic_position_sizing.py --test [symbol]    # Test position sizing")
