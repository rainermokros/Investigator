#!/usr/bin/env python3
"""
V3 Backtesting Framework

Tests both baseline (regime rules without ML) and ML-enhanced strategies
to validate if the complexity of XGBoost models is justified.

Usage:
    # Backtest baseline (regime rules only)
    python3 v3/backtester.py --mode baseline --start-date 2023-01-01 --end-date 2024-12-31

    # Backtest ML-enhanced (current system)
    python3 v3/backtester.py --mode ml --start-date 2023-01-01 --end-date 2024-12-31

    # Compare both
    python3 v3/backtester.py --mode compare --start-date 2023-01-01 --end-date 2024-12-31
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json
import logging
from pathlib import Path
import joblib
from typing import Dict, List, Tuple, Optional
import sqlite3

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class Backtester:
    """
    Comprehensive backtesting framework for V3 Tasty Strategy.

    Supports:
    - Baseline: Simple regime rules (Z-Score + Slope) without ML
    - ML-Enhanced: Full V3 system with XGBoost models
    - Realistic fill simulation (bid/mid/worse scenarios)
    - Complete performance metrics
    """

    def __init__(self, start_date: str, end_date: str, config: Optional[Dict] = None):
        """
        Initialize backtester.

        Args:
            start_date: Backtest start date (YYYY-MM-DD)
            end_date: Backtest end date (YYYY-MM-DD)
            config: Optional trading configuration (uses default if not provided)
        """
        self.start_date = pd.to_datetime(start_date)
        self.end_date = pd.to_datetime(end_date)

        # Default trading configuration (Tasty Strategy)
        self.config = config or {
            'capital_per_trade': 1000,
            'max_positions': 3,
            'dte_target': 45,
            'dte_min': 40,
            'dte_max': 50,
            'dte_exit': 21,
            'tp_percent': 85,
            'sl_multiplier': 1.8,
            'sl_delta': 0.25,
            'min_premium': 0.10,
            # Fill simulation
            'fill_scenarios': {
                'bid': 0.30,    # 30% fill at bid
                'mid': 0.50,    # 50% fill at mid
                'worse': 0.20   # 20% fill worse than mid
            }
        }

        self.trades = []
        self.data = None

    def load_data(self) -> pd.DataFrame:
        """
        Load historical data from V2 database.

        Returns:
            DataFrame with price data for SPY, QQQ, IWM
        """
        logger.info("Loading historical data...")

        # Connect to V2 database (handle running from v3 directory)
        db_path = '../db/sentiment_data.db'
        if not os.path.exists(db_path):
            # Try alternative path
            db_path = 'db/sentiment_data.db'
            if not os.path.exists(db_path):
                raise FileNotFoundError(f"V2 database not found (tried ../db/sentiment_data.db and db/sentiment_data.db)")

        conn = sqlite3.connect(db_path)

        # Load market data from market_data table
        # Use date range with time to match timezone-aware dates
        query = """
        SELECT
            date,
            symbol,
            open, high, low, close, volume
        FROM market_data
        WHERE symbol IN ('SPY', 'QQQ', 'IWM')
        AND what_to_show = 'TRADES'
        AND date >= ?
        AND date <= ?
        ORDER BY date, symbol
        """

        df = pd.read_sql_query(
            query,
            conn,
            params=(
                self.start_date.strftime('%Y-%m-%d'),
                self.end_date.strftime('%Y-%m-%d') + ' 23:59:59'
            )
        )

        conn.close()

        # Convert date strings to datetime (handle all formats uniformly)
        # Use format='mixed' with utc=True to handle both timezone-aware and naive dates
        df['date'] = pd.to_datetime(df['date'], format='mixed', utc=True, errors='coerce')
        df = df.dropna(subset=['date'])  # Drop any rows with invalid dates

        # Convert UTC timestamps to naive datetime (remove timezone)
        df['date'] = df['date'].dt.tz_convert(None)

        # Normalize to midnight (for grouping)
        df['date_only'] = df['date'].dt.normalize()

        # Sort by date and take the last data point for each day (typically close)
        df = df.sort_values(['date_only', 'symbol', 'date'])
        df = df.drop_duplicates(subset=['date_only', 'symbol'], keep='last')

        # Use date_only as the index
        df['date'] = df['date_only']
        df = df.drop(columns=['date_only'])

        # Pivot to wide format
        df = df.pivot(index='date', columns='symbol', values=['open', 'high', 'low', 'close', 'volume'])
        df.columns = [f'{col}_{sym}' for col, sym in df.columns]

        self.data = df
        logger.info(f"Loaded {len(df)} days of data for SPY, QQQ, IWM")

        return df

    def calculate_indicators(self, df: pd.DataFrame, symbol: str) -> pd.DataFrame:
        """
        Calculate Z-Score and Slope indicators for baseline strategy.

        Args:
            df: Price data
            symbol: Symbol to calculate for (SPY, QQQ, IWM)

        Returns:
            DataFrame with indicators added
        """
        close_col = f'close_{symbol}'

        # 126-day rolling statistics (6 months)
        rolling_mean = df[close_col].rolling(window=126).mean()
        rolling_std = df[close_col].rolling(window=126).std()

        # Z-Score
        df[f'{symbol}_z_score'] = (df[close_col] - rolling_mean) / rolling_std

        # 24-day slope (linear regression)
        def calculate_slope(price_series, window=24):
            slopes = []
            for i in range(len(price_series)):
                if i < window - 1:
                    slopes.append(np.nan)
                else:
                    y = price_series.iloc[i-window+1:i+1].values
                    x = np.arange(window)
                    slope = np.polyfit(x, y, 1)[0]
                    # Normalize by price
                    slopes.append(slope / y.mean())
            return pd.Series(slopes, index=price_series.index)

        df[f'{symbol}_slope'] = calculate_slope(df[close_col], window=24)

        return df

    def baseline_prediction(self, row: pd.Series, symbol: str) -> Dict:
        """
        Generate prediction using baseline regime rules (no ML).

        Rules:
        - Z > 1.0 AND slope > 0: BULLISH (SELL_PUT)
        - Z < -1.0 AND slope < 0: BEARISH (SELL_CALL)
        - Otherwise: SIDEWAYS (IRON_CONDOR)

        Args:
            row: Single row of price data
            symbol: Symbol to predict

        Returns:
            Dict with zone, action, probability (0.5 for baseline)
        """
        z_score = row.get(f'{symbol}_z_score', 0)
        slope = row.get(f'{symbol}_slope', 0)

        # Regime rules
        if z_score > 1.0 and slope > 0:
            zone = 'STRONG_UP'
            action = 'SELL_PUT'
            probability = 0.70  # Conservative estimate
        elif z_score < -1.0 and slope < 0:
            zone = 'STRONG_DOWN'
            action = 'SELL_CALL'
            probability = 0.30  # Conservative estimate
        else:
            zone = 'SIDEWAYS'
            action = 'IRON_CONDOR'
            probability = 0.50  # Neutral

        return {
            'zone': zone,
            'action': action,
            'probability': probability,
            'z_score': z_score,
            'slope': slope
        }

    def ml_prediction(self, row: pd.Series, symbol: str, model_data: Dict) -> Dict:
        """
        Generate prediction using ML model (V3 system).

        Args:
            row: Single row of feature data
            symbol: Symbol to predict
            model_data: Dict with model and metadata

        Returns:
            Dict with zone, action, probability
        """
        model = model_data['model']
        feature_names = model_data['feature_names']

        # Extract features for this symbol
        X = row[feature_names].values.reshape(1, -1)

        # Get probability
        prob_up = model.predict_proba(X)[0, 1]

        # Map to zone
        if prob_up >= 0.70:
            zone = 'STRONG_UP'
            action = 'SELL_PUT'
        elif prob_up <= 0.30:
            zone = 'STRONG_DOWN'
            action = 'SELL_CALL'
        else:
            zone = 'SIDEWAYS'
            action = 'IRON_CONDOR'

        return {
            'zone': zone,
            'action': action,
            'probability': prob_up
        }

    def simulate_fill_price(self, spread_type: str, underlying_price: float,
                           premium_estimate: float) -> float:
        """
        Simulate realistic fill price for options spread.

        Args:
            spread_type: Type of spread (PUT, CALL, IRON_CONDOR)
            underlying_price: Current underlying price
            premium_estimate: Estimated premium

        Returns:
            Simulated fill price
        """
        # Sample fill scenario
        scenarios = self.config['fill_scenarios']
        scenario = np.random.choice(
            list(scenarios.keys()),
            p=list(scenarios.values())
        )

        # Calculate fill based on scenario
        if scenario == 'bid':
            # Conservative: bid price (lower credit received)
            fill_price = premium_estimate * 0.95
        elif scenario == 'mid':
            # Mid price
            fill_price = premium_estimate
        else:  # worse
            # Worse than mid (higher credit received, less likely to fill)
            fill_price = premium_estimate * 1.05

        return fill_price

    def execute_trade(self, date: pd.Timestamp, symbol: str, prediction: Dict,
                     mode: str) -> Optional[Dict]:
        """
        Execute a paper trade based on prediction.

        Args:
            date: Trade date
            symbol: Symbol to trade
            prediction: Prediction dict with zone, action, probability
            mode: 'baseline' or 'ml'

        Returns:
            Trade dict if executed, None if skipped
        """
        # Skip WEAK zones (low confidence)
        if prediction['zone'] in ['WEAK_UP', 'WEAK_DOWN']:
            return None

        # Check max positions
        open_positions = [t for t in self.trades
                         if t['exit_date'] is None and t['symbol'] == symbol]
        if len(open_positions) >= self.config['max_positions']:
            return None

        # Get underlying price
        underlying_price = self.data.loc[date, f'close_{symbol}']

        # Estimate premium (simplified)
        if prediction['action'] == 'SELL_PUT':
            # Bullish: sell OTM put
            premium_estimate = underlying_price * 0.02  # 2% of price
        elif prediction['action'] == 'SELL_CALL':
            # Bearish: sell OTM call
            premium_estimate = underlying_price * 0.02
        else:  # IRON_CONDOR
            # Neutral: sell iron condor
            premium_estimate = underlying_price * 0.015  # 1.5% of price

        # Simulate fill
        entry_price = self.simulate_fill_price(
            prediction['action'],
            underlying_price,
            premium_estimate
        )

        # Check minimum premium
        if entry_price < self.config['min_premium']:
            return None

        # Calculate DTE (simplified - assume 45 DTE)
        dte_entry = 45

        # Calculate stop loss and take profit levels
        sl_price = entry_price * self.config['sl_multiplier']
        tp_price = entry_price * (1 - self.config['tp_percent'] / 100)

        # Create trade record
        trade = {
            'entry_date': date,
            'symbol': symbol,
            'mode': mode,  # 'baseline' or 'ml'
            'zone': prediction['zone'],
            'action': prediction['action'],
            'probability': prediction['probability'],
            'underlying_entry': underlying_price,
            'dte_entry': dte_entry,
            'strike': underlying_price * 0.95,  # Simplified
            'premium': entry_price,
            'entry_price': entry_price,
            'tp_price': tp_price,
            'sl_price': sl_price,
            'exit_date': None,
            'exit_price': None,
            'exit_reason': None,
            'pnl': 0
        }

        self.trades.append(trade)
        logger.info(f"Trade executed: {symbol} {prediction['action']} @ {entry_price:.2f}")

        return trade

    def monitor_positions(self, date: pd.Timestamp):
        """
        Monitor open positions and close if exit conditions met.

        Exit conditions:
        1. Take Profit: 85% of premium captured
        2. Stop Loss: 1.8x credit loss
        3. DTE Exit: 21 days to expiration
        4. Delta Stop: |delta| >= 0.25 (simplified)

        Args:
            date: Current date
        """
        for trade in self.trades:
            if trade['exit_date'] is not None:
                continue  # Already closed

            # Calculate days held
            days_held = (date - trade['entry_date']).days

            # Get current underlying price
            current_price = self.data.loc[date, f'close_{trade["symbol"]}']

            # Estimate current option price (simplified Black-Scholes approximation)
            # This is a rough approximation - real backtesting would use actual option data
            days_to_expiry = max(0, 45 - days_held)
            time_decay = days_to_expiry / 45

            # Simplified price estimation based on underlying movement
            price_change_pct = (current_price - trade['underlying_entry']) / trade['underlying_entry']

            if trade['action'] == 'SELL_PUT':
                # Short put benefits from price going up
                if price_change_pct > 0:
                    current_option_price = trade['entry_price'] * time_decay * 0.7
                else:
                    current_option_price = trade['entry_price'] * time_decay * (1 + abs(price_change_pct))
            elif trade['action'] == 'SELL_CALL':
                # Short call benefits from price going down
                if price_change_pct < 0:
                    current_option_price = trade['entry_price'] * time_decay * 0.7
                else:
                    current_option_price = trade['entry_price'] * time_decay * (1 + abs(price_change_pct))
            else:  # IRON_CONDOR
                # Iron condor benefits from price staying range-bound
                current_option_price = trade['entry_price'] * time_decay * 0.8

            current_option_price = max(0, current_option_price)

            # Check exit conditions
            exit_reason = None

            # 1. Take Profit
            unrealized_pnl_pct = (trade['entry_price'] - current_option_price) / trade['entry_price']
            if unrealized_pnl_pct >= self.config['tp_percent'] / 100:
                exit_reason = f'TP ({unrealized_pnl_pct:.1%} profit)'

            # 2. Stop Loss
            elif current_option_price >= trade['sl_price']:
                exit_reason = f'SL (loss > {self.config["sl_multiplier"]}x)'

            # 3. DTE Exit
            elif days_to_expiry <= self.config['dte_exit']:
                exit_reason = f'{self.config["dte_exit"]} DTE exit'

            # 4. Max holding period (safety)
            elif days_held >= 30:
                exit_reason = 'Max holding period'

            # Close position if exit condition met
            if exit_reason:
                # Simulate exit fill
                exit_price = self.simulate_fill_price(
                    trade['action'],
                    current_price,
                    current_option_price
                )

                trade['exit_date'] = date
                trade['exit_price'] = exit_price
                trade['exit_reason'] = exit_reason
                trade['pnl'] = (trade['entry_price'] - exit_price) * 100  # Per contract

                logger.info(f"Position closed: {trade['symbol']} {exit_reason}, P&L: ${trade['pnl']:.2f}")

    def run_baseline_backtest(self) -> Dict:
        """
        Run baseline backtest using regime rules without ML.

        Returns:
            Results dict with performance metrics
        """
        logger.info("Running BASELINE backtest (regime rules, no ML)...")

        # Load and prepare data
        if self.data is None:
            self.load_data()

        # Calculate indicators for each symbol
        for symbol in ['SPY', 'QQQ', 'IWM']:
            self.data = self.calculate_indicators(self.data, symbol)

        # Drop NaN rows (from rolling windows)
        self.data = self.data.dropna()

        logger.info(f"Backtesting on {len(self.data)} days...")

        # Run backtest day by day
        for date, row in self.data.iterrows():
            # Check if market day (skip weekends)
            if date.weekday() >= 5:
                continue

            # Monitor existing positions
            self.monitor_positions(date)

            # Execute new trades (max 1 per day)
            if len([t for t in self.trades if t['exit_date'] is None]) >= self.config['max_positions']:
                continue

            # Get predictions for each symbol
            for symbol in ['SPY', 'QQQ', 'IWM']:
                prediction = self.baseline_prediction(row, symbol)
                self.execute_trade(date, symbol, prediction, mode='baseline')

        # Close any remaining positions at end of backtest
        final_date = self.data.index[-1]
        for trade in self.trades:
            if trade['exit_date'] is None:
                trade['exit_date'] = final_date
                trade['exit_price'] = trade['entry_price'] * 0.5  # Assume 50% loss
                trade['exit_reason'] = 'Backtest end'
                trade['pnl'] = (trade['entry_price'] - trade['exit_price']) * 100

        # Calculate metrics
        results = self.calculate_metrics(mode='baseline')

        return results

    def run_ml_backtest(self) -> Dict:
        """
        Run ML-enhanced backtest using V3 models.

        Returns:
            Results dict with performance metrics
        """
        logger.info("Running ML-ENHANCED backtest (V3 models)...")

        # Load and prepare data
        if self.data is None:
            self.load_data()

        # Load feature file with V3 targets
        feature_file = '../final_features_all_targets.parquet'
        if not os.path.exists(feature_file):
            # Try alternative path
            feature_file = 'final_features_all_targets.parquet'
            if not os.path.exists(feature_file):
                raise FileNotFoundError(f"Feature file not found (tried ../final_features_all_targets.parquet and final_features_all_targets.parquet)")

        features_df = pd.read_parquet(feature_file)
        features_df.index = pd.to_datetime(features_df.index)

        # Merge with price data
        self.data = self.data.join(features_df, how='inner')

        logger.info(f"Backtesting on {len(self.data)} days...")

        # Load ML models
        models = {}
        for symbol in ['SPY', 'QQQ', 'IWM']:
            model_path = f'models/{symbol}_regime_model.pkl'
            if not os.path.exists(model_path):
                # Try alternative path
                model_path = f'v3/models/{symbol}_regime_model.pkl'
                if not os.path.exists(model_path):
                    logger.warning(f"Model not found for {symbol}, skipping")
                    continue

            model_data = joblib.load(model_path)
            models[symbol] = model_data
            logger.info(f"Loaded model for {symbol}")

        if not models:
            raise ValueError("No ML models found in models/ or v3/models/")

        # Run backtest day by day
        for date, row in self.data.iterrows():
            # Check if market day (skip weekends)
            if date.weekday() >= 5:
                continue

            # Monitor existing positions
            self.monitor_positions(date)

            # Execute new trades (max 1 per day)
            if len([t for t in self.trades if t['exit_date'] is None]) >= self.config['max_positions']:
                continue

            # Get predictions for each symbol
            for symbol in models.keys():
                try:
                    prediction = self.ml_prediction(row, symbol, models[symbol])
                    self.execute_trade(date, symbol, prediction, mode='ml')
                except Exception as e:
                    logger.error(f"Error predicting {symbol}: {e}")
                    continue

        # Close any remaining positions at end of backtest
        final_date = self.data.index[-1]
        for trade in self.trades:
            if trade['exit_date'] is None:
                trade['exit_date'] = final_date
                trade['exit_price'] = trade['entry_price'] * 0.5  # Assume 50% loss
                trade['exit_reason'] = 'Backtest end'
                trade['pnl'] = (trade['entry_price'] - trade['exit_price']) * 100

        # Calculate metrics
        results = self.calculate_metrics(mode='ml')

        return results

    def calculate_metrics(self, mode: str) -> Dict:
        """
        Calculate performance metrics for completed backtest.

        Args:
            mode: 'baseline' or 'ml'

        Returns:
            Dict with performance metrics
        """
        # Filter trades by mode
        mode_trades = [t for t in self.trades if t['mode'] == mode]

        if not mode_trades:
            logger.warning(f"No trades found for mode: {mode}")
            return {}

        # Basic stats
        total_trades = len(mode_trades)
        closed_trades = [t for t in mode_trades if t['exit_date'] is not None]
        winning_trades = [t for t in closed_trades if t['pnl'] > 0]
        losing_trades = [t for t in closed_trades if t['pnl'] < 0]

        # Win rate
        win_rate = len(winning_trades) / len(closed_trades) if closed_trades else 0

        # P&L metrics
        total_pnl = sum(t['pnl'] for t in closed_trades)
        avg_win = np.mean([t['pnl'] for t in winning_trades]) if winning_trades else 0
        avg_loss = np.mean([t['pnl'] for t in losing_trades]) if losing_trades else 0

        # Return series for Sharpe ratio
        returns = [t['pnl'] / self.config['capital_per_trade'] for t in closed_trades]
        sharpe_ratio = np.mean(returns) / np.std(returns) * np.sqrt(252) if len(returns) > 1 else 0

        # Max drawdown
        cumulative_pnl = np.cumsum([t['pnl'] for t in closed_trades])
        running_max = np.maximum.accumulate(cumulative_pnl)
        drawdowns = cumulative_pnl - running_max
        max_drawdown = drawdowns.min()

        # Profit factor
        total_wins = sum(t['pnl'] for t in winning_trades)
        total_losses = abs(sum(t['pnl'] for t in losing_trades))
        profit_factor = total_wins / total_losses if total_losses > 0 else 0

        # Monthly return (average)
        months = (self.end_date - self.start_date).days / 30
        monthly_return = (1 + total_pnl / self.config['capital_per_trade']) ** (1/months) - 1 if months > 0 else 0

        # Zone performance
        zone_performance = {}
        for zone in ['STRONG_UP', 'STRONG_DOWN', 'SIDEWAYS']:
            zone_trades = [t for t in closed_trades if t['zone'] == zone]
            if zone_trades:
                zone_wins = [t for t in zone_trades if t['pnl'] > 0]
                zone_performance[zone] = {
                    'trades': len(zone_trades),
                    'win_rate': len(zone_wins) / len(zone_trades),
                    'total_pnl': sum(t['pnl'] for t in zone_trades)
                }

        results = {
            'mode': mode,
            'total_trades': total_trades,
            'closed_trades': len(closed_trades),
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'sharpe_ratio': sharpe_ratio,
            'max_drawdown': max_drawdown,
            'profit_factor': profit_factor,
            'monthly_return': monthly_return,
            'zone_performance': zone_performance,
            'trades': mode_trades
        }

        return results

    def save_results(self, results: Dict, output_file: str):
        """
        Save backtest results to JSON file.

        Args:
            results: Results dict from calculate_metrics
            output_file: Output file path
        """
        # Create output directory if needed
        output_dir = os.path.dirname(output_file)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        # Prepare data for JSON serialization
        results_copy = results.copy()
        results_copy['trades'] = [
            {k: (v.isoformat() if isinstance(v, pd.Timestamp) else v)
             for k, v in trade.items()}
            for trade in results['trades']
        ]

        with open(output_file, 'w') as f:
            json.dump(results_copy, f, indent=2)

        logger.info(f"Results saved to {output_file}")

    def print_results(self, results: Dict):
        """
        Print backtest results in readable format.

        Args:
            results: Results dict from calculate_metrics
        """
        mode = results['mode'].upper()

        print(f"\n{'='*60}")
        print(f"BACKTEST RESULTS: {mode}")
        print(f"{'='*60}")
        print(f"Period: {self.start_date.strftime('%Y-%m-%d')} to {self.end_date.strftime('%Y-%m-%d')}")
        print(f"Total Trades: {results['total_trades']}")
        print(f"Closed Trades: {results['closed_trades']}")
        print(f"\n--- Performance Metrics ---")
        print(f"Win Rate: {results['win_rate']:.2%}")
        print(f"Total P&L: ${results['total_pnl']:.2f}")
        print(f"Avg Win: ${results['avg_win']:.2f}")
        print(f"Avg Loss: ${results['avg_loss']:.2f}")
        print(f"Sharpe Ratio: {results['sharpe_ratio']:.2f}")
        print(f"Max Drawdown: ${results['max_drawdown']:.2f}")
        print(f"Profit Factor: {results['profit_factor']:.2f}")
        print(f"Monthly Return: {results['monthly_return']:.2%}")
        print(f"\n--- Zone Performance ---")
        for zone, stats in results['zone_performance'].items():
            print(f"{zone}: {stats['trades']} trades, {stats['win_rate']:.2%} win rate, ${stats['total_pnl']:.2f}")
        print(f"{'='*60}\n")


def compare_results(baseline_results: Dict, ml_results: Dict) -> Dict:
    """
    Compare baseline and ML-enhanced results.

    Args:
        baseline_results: Results from baseline backtest
        ml_results: Results from ML backtest

    Returns:
        Comparison dict with lift metrics
    """
    comparison = {
        'win_rate_lift': ml_results['win_rate'] - baseline_results['win_rate'],
        'sharpe_lift': ml_results['sharpe_ratio'] - baseline_results['sharpe_ratio'],
        'drawdown_reduction': baseline_results['max_drawdown'] - ml_results['max_drawdown'],
        'pnl_improvement': ml_results['total_pnl'] - baseline_results['total_pnl'],
        'profit_factor_lift': ml_results['profit_factor'] - baseline_results['profit_factor'],
        'monthly_return_lift': ml_results['monthly_return'] - baseline_results['monthly_return']
    }

    print(f"\n{'='*60}")
    print("BASELINE vs ML COMPARISON")
    print(f"{'='*60}")
    print(f"Win Rate Lift: {comparison['win_rate_lift']:+.2%}")
    print(f"Sharpe Ratio Lift: {comparison['sharpe_lift']:+.2f}")
    print(f"Max Drawdown Reduction: ${comparison['drawdown_reduction']:+.2f}")
    print(f"Total P&L Improvement: ${comparison['pnl_improvement']:+.2f}")
    print(f"Profit Factor Lift: {comparison['profit_factor_lift']:+.2f}")
    print(f"Monthly Return Lift: {comparison['monthly_return_lift']:+.2%}")

    # Decision: Is ML worth it?
    if comparison['win_rate_lift'] < 0.10:
        print("\n⚠️  WARNING: ML improvement < 10% win rate lift")
        print("   Consider using simpler baseline rules")
    elif comparison['win_rate_lift'] >= 0.10:
        print("\n✅ ML improvement >= 10% win rate lift")
        print("   ML complexity is justified")

    print(f"{'='*60}\n")

    return comparison


def main():
    import argparse

    parser = argparse.ArgumentParser(description='V3 Backtesting Framework')
    parser.add_argument('--mode', choices=['baseline', 'ml', 'compare'],
                       default='baseline', help='Backtest mode')
    parser.add_argument('--start-date', default='2023-01-01',
                       help='Start date (YYYY-MM-DD)')
    parser.add_argument('--end-date', default='2024-12-31',
                       help='End date (YYYY-MM-DD)')
    parser.add_argument('--output', default='v3/results/backtest_results.json',
                       help='Output file for results')

    args = parser.parse_args()

    # Create backtester
    backtester = Backtester(args.start_date, args.end_date)

    try:
        if args.mode == 'baseline':
            # Run baseline backtest
            results = backtester.run_baseline_backtest()
            backtester.print_results(results)
            backtester.save_results(results, args.output.replace('.json', '_baseline.json'))

        elif args.mode == 'ml':
            # Run ML backtest
            results = backtester.run_ml_backtest()
            backtester.print_results(results)
            backtester.save_results(results, args.output.replace('.json', '_ml.json'))

        elif args.mode == 'compare':
            # Run both and compare
            print("Running baseline backtest...")
            baseline_results = backtester.run_baseline_backtest()

            # Reset trades for ML backtest
            backtester.trades = []
            print("\nRunning ML backtest...")
            ml_results = backtester.run_ml_backtest()

            # Print results
            backtester.print_results(baseline_results)
            backtester.print_results(ml_results)

            # Compare
            comparison = compare_results(baseline_results, ml_results)

            # Save all results
            backtester.trades = baseline_results['trades'] + ml_results['trades']
            backtester.save_results({
                'baseline': baseline_results,
                'ml': ml_results,
                'comparison': comparison
            }, args.output)

    except Exception as e:
        logger.error(f"Backtest failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
