#!/usr/bin/env python3
"""
V3 Correlation Risk Manager

Prevents excessive correlation exposure in the portfolio.
Monitors correlations between SPY, QQQ, IWM and adjusts position sizing.

Features:
- Calculate portfolio correlation matrix
- Detect high correlation scenarios (all 3 bullish/bearish)
- Choose best signal when correlated
- Scale position sizes based on correlation
- Track correlation-based decisions

Usage:
    from v3.correlation_manager import CorrelationManager

    manager = CorrelationManager()
    adjusted_positions = manager.adjust_positions_for_correlation(predictions)
"""

import sqlite3
import logging
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
import json

logger = logging.getLogger(__name__)


class CorrelationManager:
    """
    Manages correlation risk in the portfolio.

    Prevents concentrated exposure when SPY, QQQ, IWM all move in same direction.
    """

    def __init__(
        self,
        db_path: str = 'v3/database/trading.db',
        max_correlated_positions: int = 2,  # Max positions in same direction
        correlation_threshold: float = 0.70,  # Correlation threshold
        position_size_reduction: float = 0.50,  # Reduce size by 50% when all correlated
        lookback_days: int = 60  # Days for correlation calculation
    ):
        """
        Initialize correlation manager.

        Args:
            db_path: Path to V3 trading database
            max_correlated_positions: Max positions in same direction
            correlation_threshold: Correlation threshold for warning
            position_size_reduction: Size reduction when all 3 aligned
            lookback_days: Days to look back for correlation calc
        """
        self.db_path = db_path
        self.max_correlated_positions = max_correlated_positions
        self.correlation_threshold = correlation_threshold
        self.position_size_reduction = position_size_reduction
        self.lookback_days = lookback_days

        # Historical correlations cache
        self.correlation_cache = {}

    def calculate_correlation_matrix(self, start_date: str = None, end_date: str = None) -> np.ndarray:
        """
        Calculate correlation matrix for SPY, QQQ, IWM.

        Args:
            start_date: Start date (default: lookback_days ago)
            end_date: End date (default: today)

        Returns:
            3x3 correlation matrix
        """
        if not start_date:
            start_date = (datetime.now() - timedelta(days=self.lookback_days)).strftime('%Y-%m-%d')
        if not end_date:
            end_date = datetime.now().strftime('%Y-%m-%d')

        # Check cache
        cache_key = f"{start_date}_{end_date}"
        if cache_key in self.correlation_cache:
            return self.correlation_cache[cache_key]

        # Load price data from V2 database
        conn = sqlite3.connect('../db/sentiment_data.db')
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            # Get daily returns for each asset
            cursor.execute("""
                SELECT date, symbol, close
                FROM market_data
                WHERE date >= ?
                  AND date <= ?
                  AND symbol IN ('SPY', 'QQQ', 'IWM')
                ORDER BY date, symbol
            """, (start_date, end_date))

            data = cursor.fetchall()

            if not data:
                logger.warning(f"No price data found for correlation calculation")
                return np.eye(3)  # Return identity matrix

            # Pivot to get prices by symbol
            prices = {}
            for row in data:
                symbol = row['symbol']
                if symbol not in prices:
                    prices[symbol] = []
                prices[symbol].append(row['close'])

            # Ensure all symbols have data
            if len(prices) < 3:
                logger.warning(f"Missing data for some symbols")
                return np.eye(3)

            # Calculate daily returns
            returns = {}
            for symbol, price_series in prices.items():
                price_array = np.array(price_series)
                # Calculate percent change
                ret = np.diff(price_array) / price_array[:-1]
                returns[symbol] = ret

            # Create return matrix
            return_matrix = np.column_stack([
                returns['SPY'],
                returns['QQQ'],
                returns['IWM']
            ])

            # Calculate correlation matrix
            correlation_matrix = np.corrcoef(return_matrix.T)

            # Handle any NaN values
            correlation_matrix = np.nan_to_num(correlation_matrix, nan=0.0)

            # Cache result
            self.correlation_cache[cache_key] = correlation_matrix

            logger.debug(f"Correlation matrix:\n{correlation_matrix}")

            return correlation_matrix

        except Exception as e:
            logger.error(f"Error calculating correlation matrix: {e}")
            return np.eye(3)
        finally:
            conn.close()

    def get_average_correlation(self, correlation_matrix: np.ndarray = None) -> float:
        """
        Get average pairwise correlation between assets.

        Args:
            correlation_matrix: Correlation matrix (optional)

        Returns:
            Average correlation (0.0 to 1.0)
        """
        if correlation_matrix is None:
            correlation_matrix = self.calculate_correlation_matrix()

        # Extract upper triangle (excluding diagonal)
        upper_triangle = np.triu(correlation_matrix, k=1)

        # Calculate average
        avg_corr = np.mean(upper_triangle)

        return avg_corr

    def check_prediction_alignment(self, predictions: List[Dict]) -> Dict:
        """
        Check if predictions are aligned (all bullish or all bearish).

        Args:
            predictions: List of prediction dicts with 'symbol', 'zone', 'probability'

        Returns:
            Dict with alignment analysis
        """
        # Classify predictions by direction
        bullish = [p for p in predictions if p.get('zone') in ['STRONG_UP', 'WEAK_UP']]
        bearish = [p for p in predictions if p.get('zone') in ['STRONG_DOWN', 'WEAK_DOWN']]
        neutral = [p for p in predictions if p.get('zone') == 'SIDEWAYS']

        analysis = {
            'total_predictions': len(predictions),
            'bullish_count': len(bullish),
            'bearish_count': len(bearish),
            'neutral_count': len(neutral),
            'all_aligned': False,
            'alignment_type': None,
            'high_correlation_risk': False
        }

        # Check alignment
        if len(bullish) == 3:
            analysis['all_aligned'] = True
            analysis['alignment_type'] = 'ALL_BULLISH'
            analysis['high_correlation_risk'] = True
        elif len(bearish) == 3:
            analysis['all_aligned'] = True
            analysis['alignment_type'] = 'ALL_BEARISH'
            analysis['high_correlation_risk'] = True
        elif len(bullish) == 2:
            analysis['alignment_type'] = 'MAJORITY_BULLISH'
        elif len(bearish) == 2:
            analysis['alignment_type'] = 'MAJORITY_BEARISH'
        else:
            analysis['alignment_type'] = 'MIXED'

        return analysis

    def select_best_signals(
        self,
        predictions: List[Dict],
        correlation_matrix: np.ndarray = None
    ) -> List[Dict]:
        """
        Select best signals when predictions are highly correlated.

        If all 3 predictions are aligned (all bullish or all bearish),
        select only the top 1-2 based on probability and correlation.

        Args:
            predictions: List of prediction dicts
            correlation_matrix: Correlation matrix (optional)

        Returns:
            Filtered list of predictions to trade
        """
        if not predictions:
            return []

        # Check alignment
        alignment = self.check_prediction_alignment(predictions)

        # If not highly correlated, return all
        if not alignment['high_correlation_risk']:
            return predictions

        # If all aligned, select only best signals
        if alignment['all_aligned']:
            logger.warning(f"High correlation risk: {alignment['alignment_type']}")

            # Sort by probability
            sorted_predictions = sorted(
                predictions,
                key=lambda x: x.get('probability', 0),
                reverse=True
            )

            # Select top 2 (or 1 if very high correlation)
            avg_corr = self.get_average_correlation(correlation_matrix)

            if avg_corr > 0.85:
                # Very high correlation - only take 1 position
                selected = sorted_predictions[:1]
                logger.warning(f"Very high correlation ({avg_corr:.2f}): taking only 1 position")
            else:
                # High correlation - take 2 positions
                selected = sorted_predictions[:2]
                logger.warning(f"High correlation ({avg_corr:.2f}): taking only 2 positions")

            # Log the decision
            self._log_correlation_decision(predictions, selected, alignment, avg_corr)

            return selected

        return predictions

    def adjust_position_size(
        self,
        prediction: Dict,
        all_predictions: List[Dict],
        base_size: float = 1000.0
    ) -> float:
        """
        Adjust position size based on correlation.

        If all 3 predictions are aligned, reduce position size
        to manage concentration risk.

        Args:
            prediction: Prediction dict for this position
            all_predictions: All predictions for today
            base_size: Base position size in dollars

        Returns:
            Adjusted position size
        """
        alignment = self.check_prediction_alignment(all_predictions)

        # If all aligned, reduce position size
        if alignment['high_correlation_risk']:
            adjusted_size = base_size * (1 - self.position_size_reduction)
            logger.info(
                f"Reducing position size for {prediction['symbol']}: "
                f"${base_size:.0f} → ${adjusted_size:.0f} (correlation adjustment)"
            )
            return adjusted_size

        return base_size

    def adjust_positions_for_correlation(
        self,
        predictions: List[Dict],
        base_position_size: float = 1000.0
    ) -> List[Dict]:
        """
        Adjust positions for correlation risk.

        This is the main function to call before executing trades.

        Args:
            predictions: List of prediction dicts
            base_position_size: Base position size

        Returns:
            Adjusted list of predictions with position sizes
        """
        if not predictions:
            return []

        # Calculate correlation matrix
        correlation_matrix = self.calculate_correlation_matrix()
        avg_corr = self.get_average_correlation(correlation_matrix)

        logger.info(f"Average correlation: {avg_corr:.2f}")

        # Select best signals
        selected_predictions = self.select_best_signals(predictions, correlation_matrix)

        # Adjust position sizes
        adjusted_predictions = []
        for pred in selected_predictions:
            adjusted_size = self.adjust_position_size(pred, predictions, base_position_size)
            pred['position_size'] = adjusted_size
            pred['correlation_adjusted'] = True
            adjusted_predictions.append(pred)

        return adjusted_predictions

    def _log_correlation_decision(
        self,
        original_predictions: List[Dict],
        selected_predictions: List[Dict],
        alignment: Dict,
        avg_correlation: float
    ):
        """Log correlation-based trading decision to database."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS correlation_decisions_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TIMESTAMP NOT NULL,
                    alignment_type TEXT NOT NULL,
                    avg_correlation REAL NOT NULL,
                    original_count INTEGER NOT NULL,
                    selected_count INTEGER NOT NULL,
                    removed_symbols TEXT,
                    decision_reason TEXT
                )
            """)

            # Determine which symbols were removed
            original_symbols = set(p['symbol'] for p in original_predictions)
            selected_symbols = set(p['symbol'] for p in selected_predictions)
            removed_symbols = original_symbols - selected_symbols

            cursor.execute("""
                INSERT INTO correlation_decisions_log (
                    timestamp, alignment_type, avg_correlation,
                    original_count, selected_count, removed_symbols, decision_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                alignment['alignment_type'],
                avg_correlation,
                len(original_predictions),
                len(selected_predictions),
                json.dumps(list(removed_symbols)),
                f"High correlation risk: removed {', '.join(removed_symbols)} to manage concentration"
            ))

            conn.commit()
            logger.info("Logged correlation decision to database")

        except Exception as e:
            logger.error(f"Error logging correlation decision: {e}")
        finally:
            conn.close()

    def check_open_positions_correlation(self) -> Dict:
        """
        Check correlation of currently open positions.

        Returns:
            Dict with correlation analysis of open positions
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            # Get open positions
            cursor.execute("""
                SELECT symbol, action, delta, unrealized_pnl, entry_date
                FROM positions
                WHERE exit_date IS NULL
                ORDER BY entry_date
            """)

            positions = cursor.fetchall()

            if len(positions) <= 1:
                return {
                    'status': 'LOW_RISK',
                    'message': 'Less than 2 positions, correlation risk minimal'
                }

            # Determine directions
            long_positions = [p for p in positions if 'PUT' in p['action']]
            short_positions = [p for p in positions if 'CALL' in p['action']]

            analysis = {
                'total_positions': len(positions),
                'long_exposure': len(long_positions),
                'short_exposure': len(short_positions),
                'symbols': [p['symbol'] for p in positions],
                'correlation_risk': 'MEDIUM'
            }

            # Check if all in same direction
            if len(long_positions) >= 2:
                analysis['correlation_risk'] = 'HIGH'
                analysis['warning'] = f"Multiple bullish positions: {[p['symbol'] for p in long_positions]}"

            if len(short_positions) >= 2:
                analysis['correlation_risk'] = 'HIGH'
                analysis['warning'] = f"Multiple bearish positions: {[p['symbol'] for p in short_positions]}"

            return analysis

        except Exception as e:
            logger.error(f"Error checking open positions correlation: {e}")
            return {'status': 'ERROR', 'error': str(e)}
        finally:
            conn.close()

    def print_correlation_summary(self):
        """Print formatted correlation summary."""
        print("\n" + "=" * 70)
        print("CORRELATION RISK SUMMARY".center(70))
        print("=" * 70)

        # Calculate correlation matrix
        corr_matrix = self.calculate_correlation_matrix()
        avg_corr = self.get_average_correlation(corr_matrix)

        print(f"\nAverage Correlation: {avg_corr:.2f}")
        print("\nCorrelation Matrix:")
        print("          SPY      QQQ      IWM")
        symbols = ['SPY', 'QQQ', 'IWM']
        for i, symbol in enumerate(symbols):
            row = " ".join([f"{corr_matrix[i][j]:8.2f}" for j in range(3)])
            print(f"{symbol}: {row}")

        # Check open positions
        open_positions = self.check_open_positions_correlation()
        print(f"\nOpen Positions: {open_positions.get('total_positions', 0)}")
        print(f"Correlation Risk: {open_positions.get('correlation_risk', 'UNKNOWN')}")

        if 'warning' in open_positions:
            print(f"⚠ WARNING: {open_positions['warning']}")

        # Correlation-based recommendations
        if avg_corr > 0.85:
            print("\n⚠ HIGH CORRELATION: Consider trading only 1 position")
        elif avg_corr > 0.75:
            print("\n⚠ MODERATE CORRELATION: Consider trading only 2 positions")
        else:
            print("\n✓ Correlation within acceptable range")

        print("\n" + "=" * 70)


# Convenience functions

def adjust_predictions_for_correlation(
    predictions: List[Dict],
    db_path: str = 'v3/database/trading.db',
    base_position_size: float = 1000.0
) -> List[Dict]:
    """
    Adjust predictions for correlation risk.

    Args:
        predictions: List of prediction dicts
        db_path: Path to trading database
        base_position_size: Base position size

    Returns:
        Adjusted predictions
    """
    manager = CorrelationManager(db_path)
    return manager.adjust_positions_for_correlation(predictions, base_position_size)


def check_portfolio_correlation(db_path: str = 'v3/database/trading.db') -> Dict:
    """
    Check current portfolio correlation.

    Args:
        db_path: Path to trading database

    Returns:
        Correlation analysis
    """
    manager = CorrelationManager(db_path)
    return manager.check_open_positions_correlation()


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    manager = CorrelationManager()

    # Check correlation
    if len(sys.argv) > 1 and sys.argv[1] == '--check':
        print("Checking correlation risk...")
        manager.print_correlation_summary()
        sys.exit(0)

    # Test with sample predictions
    elif len(sys.argv) > 1 and sys.argv[1] == '--test':
        print("Testing correlation adjustment...")

        # Test 1: All aligned (high risk)
        predictions_aligned = [
            {'symbol': 'SPY', 'zone': 'STRONG_UP', 'probability': 0.75},
            {'symbol': 'QQQ', 'zone': 'STRONG_UP', 'probability': 0.70},
            {'symbol': 'IWM', 'zone': 'WEAK_UP', 'probability': 0.65}
        ]

        adjusted = manager.adjust_positions_for_correlation(predictions_aligned, 1000.0)

        print(f"\nOriginal: {len(predictions_aligned)} predictions")
        print(f"Adjusted: {len(adjusted)} predictions")
        for pred in adjusted:
            print(f"  {pred['symbol']}: ${pred['position_size']:.0f} (prob: {pred['probability']:.2f})")

    else:
        print("Usage:")
        print("  python3 correlation_manager.py --check    # Check correlation risk")
        print("  python3 correlation_manager.py --test     # Test with sample data")
