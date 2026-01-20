#!/usr/bin/env python3
"""
V3 Probability Threshold Backtester

Tests different probability threshold combinations to optimize zones.
Finds optimal thresholds for STRONG_UP, WEAK_UP, SIDEWAYS, WEAK_DOWN, STRONG_DOWN.

Features:
- Grid search over threshold combinations
- Backtests each threshold set
- Calculates performance metrics
- Identifies optimal thresholds
- Saves results to database

Usage:
    from v3.probability_threshold_backtester import ThresholdBacktester

    backtester = ThresholdBacktester()
    optimal_thresholds = backtester.find_optimal_thresholds('SPY')
"""

import sqlite3
import logging
import numpy as np
import pandas as pd
from datetime import datetime
from typing import Dict, List, Tuple, Optional
from itertools import product
import json

logger = logging.getLogger(__name__)


class ThresholdBacktester:
    """
    Backtests probability thresholds to find optimal zone definitions.
    """

    def __init__(
        self,
        db_path: str = 'v3/database/trading.db',
        start_date: str = None,
        end_date: str = None,
        # Threshold search ranges
        strong_up_min: float = 0.60,
        strong_up_max: float = 0.85,
        strong_up_step: float = 0.05,
        weak_up_min: float = 0.50,
        weak_up_max: float = 0.70,
        weak_up_step: float = 0.05,
        # Performance metrics
        optimization_metric: str = 'sharpe_ratio'  # 'sharpe_ratio', 'win_rate', 'profit_factor'
    ):
        """
        Initialize threshold backtester.

        Args:
            db_path: Path to trading database
            start_date: Backtest start date
            end_date: Backtest end date
            strong_up_min: Minimum STRONG_UP threshold to test
            strong_up_max: Maximum STRONG_UP threshold to test
            strong_up_step: Step size for STRONG_UP
            weak_up_min: Minimum WEAK_UP threshold to test
            weak_up_max: Maximum WEAK_UP threshold to test
            weak_up_step: Step size for WEAK_UP
            optimization_metric: Metric to optimize
        """
        self.db_path = db_path
        self.start_date = start_date or (datetime.now() - timedelta(days=365)).strftime('%Y-%m-%d')
        self.end_date = end_date or datetime.now().strftime('%Y-%m-%d')
        self.strong_up_min = strong_up_min
        self.strong_up_max = strong_up_max
        self.strong_up_step = strong_up_step
        self.weak_up_min = weak_up_min
        self.weak_up_max = weak_up_max
        self.weak_up_step = weak_up_step
        self.optimization_metric = optimization_metric

    def load_predictions_with_outcomes(self) -> pd.DataFrame:
        """
        Load model predictions with actual outcomes.

        Returns:
            DataFrame with predictions and results
        """
        conn = sqlite3.connect(self.db_path)

        query = """
            SELECT
                mp.date,
                mp.symbol,
                mp.probability,
                mp.zone,
                mp.action,
                t.profit_loss,
                t.win_loss,
                t.entry_date,
                t.exit_date,
                t.dte_entry,
                t.dte_exit
            FROM model_predictions_log mp
            LEFT JOIN trades t ON (
                mp.symbol = t.symbol AND
                DATE(mp.timestamp) = DATE(t.entry_date)
            )
            WHERE mp.date >= ? AND mp.date <= ?
            ORDER BY mp.date, mp.symbol
        """

        df = pd.read_sql_query(query, conn, params=(self.start_date, self.end_date))
        conn.close()

        # Filter out trades without outcomes
        df = df[df['win_loss'].notna()]

        logger.info(f"Loaded {len(df)} predictions with outcomes")

        return df

    def apply_thresholds(
        self,
        predictions_df: pd.DataFrame,
        strong_up_threshold: float,
        weak_up_threshold: float
    ) -> pd.DataFrame:
        """
        Apply probability thresholds to determine zones.

        Args:
            predictions_df: Predictions dataframe
            strong_up_threshold: Threshold for STRONG_UP
            weak_up_threshold: Threshold for WEAK_UP

        Returns:
            DataFrame with adjusted zones
        """
        df = predictions_df.copy()

        # Apply thresholds
        df['adjusted_zone'] = df['probability'].apply(
            lambda p: self._classify_prediction(p, strong_up_threshold, weak_up_threshold)
        )

        return df

    def _classify_prediction(
        self,
        probability: float,
        strong_up_threshold: float,
        weak_up_threshold: float
    ) -> str:
        """
        Classify prediction into zone based on thresholds.

        Args:
            probability: Model probability (0.0 to 1.0)
            strong_up_threshold: Threshold for STRONG_UP
            weak_up_threshold: Threshold for WEAK_UP

        Returns:
            Zone string
        """
        if probability >= strong_up_threshold:
            return 'STRONG_UP'
        elif probability >= weak_up_threshold:
            return 'WEAK_UP'
        elif probability >= (1.0 - weak_up_threshold):
            return 'WEAK_DOWN'
        elif probability >= (1.0 - strong_up_threshold):
            return 'STRONG_DOWN'
        else:
            return 'SIDEWAYS'

    def backtest_thresholds(
        self,
        predictions_df: pd.DataFrame,
        strong_up_threshold: float,
        weak_up_threshold: float
    ) -> Dict:
        """
        Backtest specific threshold combination.

        Args:
            predictions_df: Predictions with outcomes
            strong_up_threshold: STRONG_UP threshold
            weak_up_threshold: WEAK_UP threshold

        Returns:
            Performance metrics dict
        """
        # Apply thresholds
        df = self.apply_thresholds(predictions_df, strong_up_threshold, weak_up_threshold)

        # Filter to trades where adjusted zone matches original action
        # (Simulates: would we have taken this trade with these thresholds?)
        df['would_trade'] = df.apply(
            lambda row: self._should_trade(row['adjusted_zone'], row['action']),
            axis=1
        )

        trade_df = df[df['would_trade'] == True]

        if len(trade_df) == 0:
            return {
                'total_trades': 0,
                'win_rate': 0.0,
                'total_pnl': 0.0,
                'sharpe_ratio': 0.0,
                'profit_factor': 0.0,
                'avg_pnl': 0.0
            }

        # Calculate metrics
        total_trades = len(trade_df)
        wins = (trade_df['win_loss'] == 'WIN').sum()
        win_rate = wins / total_trades

        total_pnl = trade_df['profit_loss'].sum()
        avg_pnl = trade_df['profit_loss'].mean()

        # Sharpe ratio
        returns = trade_df['profit_loss'] / 1000.0  # Normalize
        sharpe = (
            np.mean(returns) / np.std(returns) * np.sqrt(252)
            if np.std(returns) > 0 else 0.0
        )

        # Profit factor
        gross_profit = trade_df[trade_df['win_loss'] == 'WIN']['profit_loss'].sum()
        gross_loss = abs(trade_df[trade_df['win_loss'] == 'LOSS']['profit_loss'].sum())
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0.0

        # Trade count by zone
        zone_counts = trade_df['adjusted_zone'].value_counts().to_dict()

        return {
            'total_trades': total_trades,
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'sharpe_ratio': sharpe,
            'profit_factor': profit_factor,
            'avg_pnl': avg_pnl,
            'zone_distribution': zone_counts,
            'strong_up_threshold': strong_up_threshold,
            'weak_up_threshold': weak_up_threshold
        }

    def _should_trade(self, zone: str, action: str) -> bool:
        """
        Determine if trade would be taken based on zone and action.

        Args:
            zone: Adjusted zone
            action: Original action

        Returns:
            True if trade would be taken
        """
        # Map zones to actions
        zone_actions = {
            'STRONG_UP': 'SELL_PUT',
            'WEAK_UP': 'SELL_PUT',
            'SIDEWAYS': 'IRON_CONDOR',
            'WEAK_DOWN': 'SELL_CALL',
            'STRONG_DOWN': 'SELL_CALL'
        }

        expected_action = zone_actions.get(zone)
        return action == expected_action

    def find_optimal_thresholds(
        self,
        symbol: str = None,
        max_iterations: int = 50
    ) -> Dict:
        """
        Find optimal thresholds via grid search.

        Args:
            symbol: Filter by symbol (optional)
            max_iterations: Maximum threshold combinations to test

        Returns:
            Optimal thresholds and results
        """
        # Load data
        predictions_df = self.load_predictions_with_outcomes()

        if symbol:
            predictions_df = predictions_df[predictions_df['symbol'] == symbol]

        logger.info(f"Searching for optimal thresholds ({len(predictions_df)} predictions)")

        # Generate threshold combinations
        strong_up_range = np.arange(
            self.strong_up_min,
            self.strong_up_max + self.strong_up_step,
            self.strong_up_step
        )

        weak_up_range = np.arange(
            self.weak_up_min,
            self.weak_up_max + self.weak_up_step,
            self.weak_up_step
        )

        # Grid search
        results = []
        iteration = 0

        for strong_up_thr in strong_up_range:
            for weak_up_thr in weak_up_range:
                # Skip invalid combinations (weak_up > strong_up)
                if weak_up_thr >= strong_up_thr:
                    continue

                # Backtest
                metrics = self.backtest_thresholds(predictions_df, strong_up_thr, weak_up_thr)

                results.append(metrics)
                iteration += 1

                if iteration >= max_iterations:
                    break

            if iteration >= max_iterations:
                break

        if not results:
            logger.error("No valid threshold combinations found")
            return {'error': 'No valid combinations'}

        # Find optimal by metric
        results_df = pd.DataFrame(results)

        optimal_idx = results_df[self.optimization_metric].idxmax()
        optimal = results_df.loc[optimal_idx].to_dict()

        logger.info(
            f"Optimal thresholds found: "
            f"STRONG_UP ≥ {optimal['strong_up_threshold']:.2f}, "
            f"WEAK_UP ≥ {optimal['weak_up_threshold']:.2f}"
        )
        logger.info(f"{self.optimization_metric}: {optimal[self.optimization_metric]:.3f}")

        return {
            'optimal_thresholds': {
                'STRONG_UP': optimal['strong_up_threshold'],
                'WEAK_UP': optimal['weak_up_threshold'],
                'SIDEWAYS': (1.0 - optimal['weak_up_threshold'], 1.0 - optimal['strong_up_threshold']),
                'WEAK_DOWN': (1.0 - optimal['strong_up_threshold'], 1.0 - optimal['weak_up_threshold']),
                'STRONG_DOWN': (0.0, 1.0 - optimal['strong_up_threshold'])
            },
            'performance_metrics': optimal,
            'all_results': results,
            'optimization_metric': self.optimization_metric
        }

    def save_threshold_results(
        self,
        results: Dict,
        symbol: str = None
    ):
        """
        Save threshold optimization results to database.

        Args:
            results: Optimization results dict
            symbol: Asset symbol
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS threshold_optimization_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TIMESTAMP NOT NULL,
                    symbol TEXT,
                    optimization_metric TEXT NOT NULL,
                    strong_up_threshold REAL NOT NULL,
                    weak_up_threshold REAL NOT NULL,
                    win_rate REAL,
                    sharpe_ratio REAL,
                    profit_factor REAL,
                    total_pnl REAL,
                    total_trades INTEGER,
                    full_results TEXT
                )
            """)

            optimal = results['optimal_thresholds']
            metrics = results['performance_metrics']

            cursor.execute("""
                INSERT INTO threshold_optimization_results (
                    timestamp, symbol, optimization_metric,
                    strong_up_threshold, weak_up_threshold,
                    win_rate, sharpe_ratio, profit_factor,
                    total_pnl, total_trades, full_results
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                symbol,
                results['optimization_metric'],
                optimal['STRONG_UP'],
                optimal['WEAK_UP'],
                metrics.get('win_rate'),
                metrics.get('sharpe_ratio'),
                metrics.get('profit_factor'),
                metrics.get('total_pnl'),
                metrics.get('total_trades'),
                json.dumps(results, default=str)
            ))

            conn.commit()
            logger.info("Saved threshold optimization results to database")

        except Exception as e:
            logger.error(f"Error saving results: {e}")
        finally:
            conn.close()

    def print_threshold_report(self, results: Dict):
        """Print formatted threshold optimization report."""
        print("\n" + "=" * 70)
        print("PROBABILITY THRESHOLD OPTIMIZATION".center(70))
        print("=" * 70)

        print(f"\nOptimization Metric: {results['optimization_metric'].upper()}")
        print(f"Date Range: {self.start_date} to {self.end_date}")

        optimal = results['optimal_thresholds']
        metrics = results['performance_metrics']

        print(f"\n{'=' * 70}")
        print("OPTIMAL THRESHOLDS".center(70))
        print("=" * 70)

        print("\nZone Definitions:")
        print(f"  STRONG_UP:    probability ≥ {optimal['STRONG_UP']:.2f}")
        print(f"  WEAK_UP:      {optimal['WEAK_UP']:.2f} ≤ probability < {optimal['STRONG_UP']:.2f}")
        print(f"  SIDEWAYS:     {1.0 - optimal['WEAK_UP']:.2f} ≤ probability < {optimal['WEAK_UP']:.2f}")
        print(f"  WEAK_DOWN:    {1.0 - optimal['STRONG_UP']:.2f} ≤ probability < {1.0 - optimal['WEAK_UP']:.2f}")
        print(f"  STRONG_DOWN:  probability < {1.0 - optimal['STRONG_UP']:.2f}")

        print(f"\n{'=' * 70}")
        print("PERFORMANCE METRICS".center(70))
        print("=" * 70)

        print(f"\nTotal Trades: {metrics.get('total_trades', 0)}")
        print(f"Win Rate: {metrics.get('win_rate', 0):.1%}")
        print(f"Sharpe Ratio: {metrics.get('sharpe_ratio', 0):.3f}")
        print(f"Profit Factor: {metrics.get('profit_factor', 0):.2f}")
        print(f"Total P&L: ${metrics.get('total_pnl', 0):.2f}")
        print(f"Avg P&L: ${metrics.get('avg_pnl', 0):.2f}")

        if 'zone_distribution' in metrics:
            print(f"\nTrade Distribution:")
            for zone, count in metrics['zone_distribution'].items():
                print(f"  {zone}: {count} trades")

        print("\n" + "=" * 70)


# Convenience functions

def find_optimal_probability_thresholds(
    symbol: str = None,
    start_date: str = None,
    end_date: str = None,
    metric: str = 'sharpe_ratio'
) -> Dict:
    """
    Find optimal probability thresholds for zone classification.

    Args:
        symbol: Asset symbol (optional)
        start_date: Start date for backtest
        end_date: End date for backtest
        metric: Metric to optimize ('sharpe_ratio', 'win_rate', 'profit_factor')

    Returns:
        Optimization results dict
    """
    backtester = ThresholdBacktester(
        start_date=start_date,
        end_date=end_date,
        optimization_metric=metric
    )

    results = backtester.find_optimal_thresholds(symbol)

    # Save results
    backtester.save_threshold_results(results, symbol)

    return results


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    backtester = ThresholdBacktester()

    # Run optimization
    if len(sys.argv) > 1 and sys.argv[1] == '--optimize':
        symbol = sys.argv[2] if len(sys.argv) > 2 else None
        metric = sys.argv[3] if len(sys.argv) > 3 else 'sharpe_ratio'

        print(f"Optimizing probability thresholds for {symbol if symbol else 'all assets'}...")
        print(f"Optimization metric: {metric}\n")

        results = backtester.find_optimal_thresholds(symbol)

        if 'error' not in results:
            backtester.print_threshold_report(results)
            backtester.save_threshold_results(results, symbol)

            print("\n✓ Optimization complete!")
        else:
            print(f"\n✗ Error: {results['error']}")

    else:
        print("Usage:")
        print("  python3 probability_threshold_backtester.py --optimize [symbol] [metric]")
        print("\nExamples:")
        print("  python3 probability_threshold_backtester.py --optimize SPY sharpe_ratio")
        print("  python3 probability_threshold_backtester.py --optimize QQQ win_rate")
        print("  python3 probability_threshold_backtester.py --optimize None profit_factor")
