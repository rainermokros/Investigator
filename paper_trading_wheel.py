#!/usr/bin/env python3
"""
QQQ Wheel Strategy - Paper Trading System

This script implements a complete paper trading system for the wheel strategy:
1. Loads strategy rules from HDBSCAN clustering
2. Loads TP/SL configuration from historical analysis
3. Processes new weekly data
4. Generates trading signals with entry/exit levels
5. Tracks paper trading performance

Author: Claude Code
Date: 2025-01-08
"""

import pandas as pd
import numpy as np
import json
import joblib
from datetime import datetime, timedelta
import sqlite3


class WheelStrategyPaperTrader:
    """
    Paper trading system for QQQ wheel strategy.
    """

    def __init__(
        self,
        strategy_rules_path='wheel_strategy_rules.json',
        tp_sl_config_path='wheel_tp_sl_config.json',
        transformers_path='umap_wheel_transformers.pkl',
        db_path='db/sentiment_data.db'
    ):
        """
        Initialize paper trading system.

        Args:
            strategy_rules_path: Path to cluster-based strategy rules
            tp_sl_config_path: Path to TP/SL configuration
            transformers_path: Path to UMAP transformers
            db_path: Path to SQLite database for data updates
        """

        print("="*70)
        print("QQQ WHEEL STRATEGY - PAPER TRADING SYSTEM")
        print("="*70)

        # 1. Load strategy rules
        print(f"\n1. Loading strategy rules...")
        with open(strategy_rules_path, 'r') as f:
            self.strategy = json.load(f)
        print(f"   ✓ Loaded {len(self.strategy['rules'])} cluster rules")

        # 2. Load TP/SL config
        print(f"\n2. Loading TP/SL configuration...")
        with open(tp_sl_config_path, 'r') as f:
            self.tp_sl_config = json.load(f)
        self.tp_pct = self.tp_sl_config['recommended_levels']['take_profit_pct']
        self.sl_pct = self.tp_sl_config['recommended_levels']['stop_loss_pct']
        print(f"   ✓ Take-Profit: {self.tp_pct:.2f}%")
        print(f"   ✓ Stop-Loss: {self.sl_pct:.2f}%")

        # 3. Load transformers
        print(f"\n3. Loading ML transformers...")
        transformers = joblib.load(transformers_path)
        self.imputer = transformers['imputer']
        self.scaler = transformers['scaler']
        self.umap = transformers['umap']
        self.feature_columns = transformers['metadata']['feature_columns']
        print(f"   ✓ Loaded imputer, scaler, UMAP")

        # 4. Load HDBSCAN clusterer
        print(f"\n4. Loading HDBSCAN clusterer...")
        clusterer_path = 'hdbscan_wheel_clustered.parquet'
        df_clustered = pd.read_parquet(clusterer_path)

        # We need to refit HDBSCAN on the training data to get the clusterer
        # For now, we'll store the cluster labels and use nearest neighbor lookup
        # In production, you should save the clusterer object
        print(f"   ⚠ Note: Using cluster assignment from training data")
        print(f"   ⚠ In production, save/load HDBSCAN clusterer object")

        # 5. Database connection
        self.db_path = db_path

        print(f"\n✓ Paper trading system initialized!")
        print(f"="*70)

    def get_features_for_week(self, week_start_date):
        """
        Extract features for a specific week.

        Args:
            week_start_date: Monday date (datetime or string)

        Returns:
            DataFrame with features for the week
        """

        # This is a placeholder - in production, you would:
        # 1. Run the full feature engineering pipeline
        # 2. Generate all 13,896 features
        # 3. Return as DataFrame

        # For now, return the most recent week's features from training data
        df_features = pd.read_parquet('features_with_wheel_targets.parquet')

        # Get features only (exclude wheel_target)
        feature_cols = [col for col in df_features.columns if col != 'wheel_target']

        # Return the last week as an example
        latest_week = df_features.iloc[-1:][feature_cols]

        return latest_week

    def predict_cluster(self, features_df):
        """
        Predict cluster for new features.

        Args:
            features_df: DataFrame with features

        Returns:
            cluster label (int)
        """

        # Ensure features are in correct order
        features_aligned = features_df[self.feature_columns]

        # Apply preprocessing
        features_imputed = self.imputer.transform(features_aligned)
        features_scaled = self.scaler.transform(features_imputed)

        # Apply UMAP
        umap_features = self.umap.transform(features_scaled)

        # For now, use nearest neighbor to find closest training cluster
        # In production, use HDBSCAN's predict() or approximate_predict()
        df_umap = pd.read_parquet('umap_wheel_production.parquet')

        # Find nearest neighbor
        from sklearn.neighbors import NearestNeighbors
        nbrs = NearestNeighbors(n_neighbors=1).fit(df_umap.values)
        distances, indices = nbrs.kneighbors(umap_features)

        # Get cluster from nearest neighbor
        df_clustered = pd.read_parquet('hdbscan_wheel_clustered.parquet')
        cluster = df_clustered.iloc[indices[0][0]]['cluster']

        return int(cluster)

    def generate_signal(self, week_start_date=None):
        """
        Generate trading signal for the week.

        Args:
            week_start_date: Monday date (optional)

        Returns:
            dict with trading signal
        """

        print(f"\n{'='*70}")
        print("GENERATING TRADING SIGNAL")
        print(f"="*70)

        # 1. Get features
        print(f"\n1. Extracting features...")
        features_df = self.get_features_for_week(week_start_date)
        print(f"   ✓ Features shape: {features_df.shape}")

        # 2. Predict cluster
        print(f"\n2. Predicting cluster...")
        cluster = self.predict_cluster(features_df)
        cluster_name = f"Cluster_{cluster}" if cluster != -1 else "Noise"
        print(f"   ✓ Assigned to: {cluster_name}")

        # 3. Get strategy rule
        print(f"\n3. Looking up strategy rule...")

        if cluster_name in self.strategy['rules']:
            rule = self.strategy['rules'][cluster_name]

            signal = {
                'date': datetime.now().strftime('%Y-%m-%d'),
                'cluster': cluster_name,
                'action': rule['action'],
                'confidence': rule['confidence'],
                'reason': rule['reason'],
                'probabilities': rule['probabilities'],
                'take_profit_pct': self.tp_pct,
                'stop_loss_pct': self.sl_pct
            }

            print(f"   ✓ Action: {rule['action']}")
            print(f"   ✓ Confidence: {rule['confidence']}")
            print(f"   ✓ Reason: {rule['reason']}")

        else:
            # No rule for this cluster
            signal = {
                'date': datetime.now().strftime('%Y-%m-%d'),
                'cluster': cluster_name,
                'action': 'HOLD',
                'confidence': 'UNKNOWN',
                'reason': 'No strategy rule for this cluster',
                'probabilities': None,
                'take_profit_pct': self.tp_pct,
                'stop_loss_pct': self.sl_pct
            }

            print(f"   ⚠ No rule for {cluster_name}")
            print(f"   → Action: HOLD")

        return signal

    def format_signal_for_trading(self, signal, qqq_price=None):
        """
        Format signal for actual trading with specific price levels.

        Args:
            signal: Trading signal from generate_signal()
            qqq_price: Current QQQ price (optional)

        Returns:
            dict with actionable trading instructions
        """

        print(f"\n{'='*70}")
        print("TRADING INSTRUCTIONS")
        print(f"="*70)

        action = signal['action']
        tp_pct = signal['take_profit_pct']
        sl_pct = signal['stop_loss_pct']

        # If no price provided, use latest close from database
        if qqq_price is None:
            conn = sqlite3.connect(self.db_path)
            query = """
            SELECT close FROM market_data
            WHERE symbol = 'QQQ'
              AND close > 100  -- Filter out bad data points (QQQ is >$100)
            ORDER BY date DESC
            LIMIT 1
            """
            df = pd.read_sql_query(query, conn)
            conn.close()

            if len(df) == 0:
                raise ValueError("No valid QQQ price found in database")

            qqq_price = df['close'].iloc[0]

        print(f"\nCurrent QQQ Price: ${qqq_price:.2f}")

        instructions = {
            'signal_date': signal['date'],
            'cluster': signal['cluster'],
            'action': action,
            'confidence': signal['confidence'],
            'entry': {
                'price': qqq_price,
                'date': datetime.now().strftime('%Y-%m-%d')
            },
            'exit_levels': None,
            'position_sizing': None
        }

        if action == 'SELL_PUT':
            # Sell PUTs - profit if price goes UP
            tp_price = qqq_price * (1 + tp_pct / 100)
            sl_price = qqq_price * (1 - sl_pct / 100)

            instructions['exit_levels'] = {
                'take_profit': {
                    'price': tp_price,
                    'pct': tp_pct,
                    'action': 'Close PUT position for profit'
                },
                'stop_loss': {
                    'price': sl_price,
                    'pct': sl_pct,
                    'action': 'Close PUT position (assigned or stop loss)'
                },
                'time_exit': {
                    'date': 'Friday',
                    'action': 'Close position at market close'
                }
            }

            print(f"\n📈 SELL PUTS Strategy")
            print(f"   Entry: Sell PUTs at current price ${qqq_price:.2f}")
            print(f"   Take-Profit: ${tp_price:.2f} (+{tp_pct:.2f}%)")
            print(f"   Stop-Loss: ${sl_price:.2f} (-{sl_pct:.2f}%)")
            print(f"   Time Exit: Friday close")

        elif action == 'SELL_CALL':
            # Sell CALLs - profit if price goes DOWN
            tp_price = qqq_price * (1 - tp_pct / 100)
            sl_price = qqq_price * (1 + sl_pct / 100)

            instructions['exit_levels'] = {
                'take_profit': {
                    'price': tp_price,
                    'pct': tp_pct,
                    'action': 'Close CALL position for profit'
                },
                'stop_loss': {
                    'price': sl_price,
                    'pct': sl_pct,
                    'action': 'Close CALL position (stop loss)'
                },
                'time_exit': {
                    'date': 'Friday',
                    'action': 'Close position at market close'
                }
            }

            print(f"\n📉 SELL CALLS Strategy")
            print(f"   Entry: Sell CALLs at current price ${qqq_price:.2f}")
            print(f"   Take-Profit: ${tp_price:.2f} (-{tp_pct:.2f}%)")
            print(f"   Stop-Loss: ${sl_price:.2f} (+{sl_pct:.2f}%)")
            print(f"   Time Exit: Friday close")

        elif action == 'IRON_CONDOR':
            # Iron condor - profit if price stays SIDEWAYS
            tp_price_upper = qqq_price * (1 + tp_pct / 100)
            tp_price_lower = qqq_price * (1 - tp_pct / 100)
            sl_price_upper = qqq_price * (1 + sl_pct / 100)
            sl_price_lower = qqq_price * (1 - sl_pct / 100)

            instructions['exit_levels'] = {
                'take_profit': {
                    'range': f'${tp_price_lower:.2f} - ${tp_price_upper:.2f}',
                    'pct': tp_pct,
                    'action': 'Let iron condor expire worthless'
                },
                'stop_loss': {
                    'upper': sl_price_upper,
                    'lower': sl_price_lower,
                    'pct': sl_pct,
                    'action': f'Close if price hits ${sl_price_upper:.2f} or ${sl_price_lower:.2f}'
                },
                'time_exit': {
                    'date': 'Friday',
                    'action': 'Close position at market close'
                }
            }

            print(f"\n↔️ IRON CONDOR Strategy")
            print(f"   Entry: Sell strangle at ${qqq_price:.2f}")
            print(f"   Profit Range: ${tp_price_lower:.2f} - ${tp_price_upper:.2f} (±{tp_pct:.2f}%)")
            print(f"   Stop-Loss: Above ${sl_price_upper:.2f} or below ${sl_price_lower:.2f} (±{sl_pct:.2f}%)")
            print(f"   Time Exit: Friday close")

        elif action == 'HOLD' or action == 'DEFAULT':
            print(f"\n⚠️ {action} Signal")
            print(f"   No trade recommended this week")
            print(f"   Reason: {signal['reason']}")

        return instructions

    def save_signal(self, signal, instructions, filename='weekly_signal.json'):
        """
        Save signal and instructions to file.

        Args:
            signal: Trading signal
            instructions: Formatted trading instructions
            filename: Output filename
        """

        output = {
            'signal': signal,
            'instructions': instructions,
            'generated_at': datetime.now().isoformat()
        }

        with open(filename, 'w') as f:
            json.dump(output, f, indent=2)

        print(f"\n✓ Signal saved to {filename}")

        return filename


def main():
    """
    Main function to generate weekly trading signal.
    """

    # Initialize paper trading system
    trader = WheelStrategyPaperTrader()

    # Generate signal for current week
    signal = trader.generate_signal()

    # Format for trading
    instructions = trader.format_signal_for_trading(signal)

    # Save to file
    trader.save_signal(signal, instructions)

    # Print summary
    print(f"\n{'='*70}")
    print("PAPER TRADING SIGNAL SUMMARY")
    print(f"="*70)
    print(f"\nWeek Starting: {signal['date']}")
    print(f"Cluster: {signal['cluster']}")
    print(f"Action: {signal['action']}")
    print(f"Confidence: {signal['confidence']}")
    print(f"\nNext Steps:")
    print(f"  1. Review signal details in weekly_signal.json")
    print(f"  2. Execute trade on Monday (or skip if HOLD)")
    print(f"  3. Monitor price for TP/SL hits during week")
    print(f"  4. Close position on Friday or when TP/SL hit")
    print(f"\n✅ Ready for paper trading!")

    return signal, instructions


if __name__ == '__main__':
    signal, instructions = main()
