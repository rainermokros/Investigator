#!/usr/bin/env python3
"""
V4 Target Variable Exploration

Shows different target variable options so you can decide what to predict.
This helps you understand the y before building models.

Usage:
    python3 v4/scripts/explore_target_options.py
"""

import sys
import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def explore_targets(symbol='SPY', db_path='db/sentiment_data.db'):
    """Explore different target options."""

    print("="*70)
    print(f"V4 TARGET VARIABLE EXPLORATION - {symbol}")
    print("="*70)

    # Load market data
    conn = sqlite3.connect(db_path)
    query = """
    SELECT date, close
    FROM market_data
    WHERE symbol = ?
    ORDER BY date
    """
    df = pd.read_sql(query, conn, params=(symbol,))
    conn.close()

    df['date'] = pd.to_datetime(df['date'], errors='coerce')
    df = df[df['date'].notna()]
    df.set_index('date', inplace=True)
    df = df[~df.index.duplicated(keep='last')]
    df.sort_index(inplace=True)

    print(f"\nData: {len(df)} rows")
    print(f"Date range: {df.index[0]} to {df.index[-1]}")
    print(f"Current price: ${df['close'].iloc[-1]:.2f}")

    # ============================================================
    # OPTION 1: Forward Price Return (Binary)
    # ============================================================
    print(f"\n{'='*70}")
    print("OPTION 1: Forward Price Return (Binary)")
    print(f"{'='*70}")
    print("Predict if price will be higher in N days")
    print("Target = 1 if price goes UP, Target = 0 if price goes DOWN")

    for days in [5, 10, 20]:
        for threshold in [0.0, 0.005, 0.01]:
            df['Forward_Return'] = df['close'].shift(-days) / df['close'] - 1
            df['Target'] = (df['Forward_Return'] > threshold).astype(int)
            df_target = df.dropna(subset=['Target'])

            up_count = (df_target['Target'] == 1).sum()
            down_count = (df_target['Target'] == 0).sum()
            total = len(df_target)

            print(f"\n  {days}-day forward, {threshold*100:.1f}% threshold:")
            print(f"    UP (1):     {up_count:5} ({up_count/total*100:5.1f}%)")
            print(f"    DOWN (0):   {down_count:5} ({down_count/total*100:5.1f}%)")
            print(f"    Samples:    {total}")

    # ============================================================
    # OPTION 2: Price Range (Multi-class)
    # ============================================================
    print(f"\n{'='*70}")
    print("OPTION 2: Price Range Classification (Multi-class)")
    print(f"{'='*70}")
    print("Classify price move into categories")

    days = 5
    df['Forward_Return'] = df['close'].shift(-days) / df['close'] - 1

    # Define ranges
    conditions = [
        df['Forward_Return'] > 0.02,                     # Strong UP (>2%)
        (df['Forward_Return'] > 0.005) & (df['Forward_Return'] <= 0.02),  # Moderate UP (0.5-2%)
        (df['Forward_Return'] >= -0.005) & (df['Forward_Return'] <= 0.005),  # Flat (±0.5%)
        (df['Forward_Return'] >= -0.02) & (df['Forward_Return'] < -0.005),  # Moderate DOWN (-0.5% to -2%)
        df['Forward_Return'] < -0.02,                    # Strong DOWN (<-2%)
    ]
    choices = [4, 3, 2, 1, 0]  # Strong DOWN=0, ..., Strong UP=4
    df['Regime'] = np.select(conditions, choices, default=2)

    df_regime = df.dropna(subset=['Regime'])

    print(f"\n  {days}-day forward return classification:")
    for regime, label in [(0, "Strong DOWN"), (1, "Moderate DOWN"), (2, "Flat"), (3, "Moderate UP"), (4, "Strong UP")]:
        count = (df_regime['Regime'] == regime).sum()
        pct = count / len(df_regime) * 100
        bar = '█' * int(pct / 2)
        print(f"    {label:15} {count:5} ({pct:5.1f}%) {bar}")

    # ============================================================
    # OPTION 3: Volatility Direction (Binary)
    # ============================================================
    print(f"\n{'='*70}")
    print("OPTION 3: Volatility Direction (Binary)")
    print(f"{'='*70}")
    print("Predict if volatility will increase or decrease")

    # Calculate realized volatility
    df['Returns'] = df['close'].pct_change()
    df['RV_20'] = df['Returns'].rolling(window=20).std()

    for days in [5, 10]:
        df['RV_Future'] = df['RV_20'].shift(-days)
        df['RV_Change'] = (df['RV_Future'] - df['RV_20']) / df['RV_20']
        df['Target'] = (df['RV_Change'] > 0).astype(int)
        df_target = df.dropna(subset=['Target'])

        up_count = (df_target['Target'] == 1).sum()
        down_count = (df_target['Target'] == 0).sum()
        total = len(df_target)

        print(f"\n  {days}-day forward volatility:")
        print(f"    INCREASE (1): {up_count:5} ({up_count/total*100:5.1f}%)")
        print(f"    DECREASE (0): {down_count:5} ({down_count/total*100:5.1f}%)")
        print(f"    Samples:      {total}")

    # ============================================================
    # OPTION 4: Option Profitability (Binary)
    # ============================================================
    print(f"\n{'='*70}")
    print("OPTION 4: Option Profitability (Wheel Strategy)")
    print(f"{'='*70}")
    print("Would selling a put have been profitable?")

    # Simulate selling puts 5% below current price
    print(f"\n  Simulating: SELL PUT 5% below current price, 5 DTE")

    put_strike_pct = 0.95  # 5% below price
    dte_days = 5

    df['Strike'] = df['close'] * put_strike_pct
    df['Future_Price'] = df['close'].shift(-dte_days)

    # Put is ITM if future price < strike
    df['Put_ITM'] = (df['Future_Price'] < df['Strike']).astype(int)

    # Premium collected (estimated as 2% of strike)
    df['Premium'] = df['Strike'] * 0.02

    # P&L at expiry
    # If ITM: Loss = Strike - Future_Price - Premium
    # If OTM: Profit = Premium
    df['PnL'] = np.where(
        df['Put_ITM'] == 1,
        df['Strike'] - df['Future_Price'] - df['Premium'],  # Loss
        df['Premium']  # Profit
    )

    df_option = df.dropna(subset=['PnL'])

    profitable = (df_option['PnL'] > 0).sum()
    losing = (df_option['PnL'] <= 0).sum()
    total = len(df_option)

    print(f"    Profitable: {profitable:5} ({profitable/total*100:5.1f}%)")
    print(f"    Losing:     {losing:5} ({losing/total*100:5.1f}%)")
    print(f"    Avg P&L:    ${df_option['PnL'].mean():.2f}")
    print(f"    Total P&L:  ${df_option['PnL'].sum():.2f}")
    print(f"    Samples:    {total}")

    # ============================================================
    # RECOMMENDATION
    # ============================================================
    print(f"\n{'='*70}")
    print("RECOMMENDATION FOR WHEEL STRATEGY")
    print(f"{'='*70}")
    print("\n✓ Use OPTION 1: Forward Price Return (Binary)")
    print("  - forward_days = 5 (weekly options)")
    print("  - threshold = 0.0 (simple up/down)")
    print("  - P(UP) ≥ 70% → SELL PUT")
    print("  - P(UP) ≤ 30% → WAIT or HEDGE")
    print("  - 30% < P(UP) < 70% → NO TRADE")

    print("\n✓ Trading Logic:")
    print("  - We want price to stay ABOVE strike price")
    print("  - Binary prediction aligns with wheel strategy")
    print("  - Easy to interpret and validate")

    print("\n" + "="*70)
    print("NEXT STEP")
    print("="*70)
    print("\nRun: python3 v4/scripts/train_proper_models.py")
    print("\nThis will:")
    print("  1. Extract normalized features from database views")
    print("  2. Create binary target (5-day forward return)")
    print("  3. Train XGBoost models for SPY, QQQ, IWM")
    print("  4. Save models to v4/models/")
    print("\n" + "="*70)


def main():
    """Main entry point."""
    # Explore for all 3 symbols
    for symbol in ['SPY', 'QQQ', 'IWM']:
        explore_targets(symbol)
        print("\n\n")

    print("="*70)
    print("✓ TARGET EXPLORATION COMPLETE")
    print("="*70)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
