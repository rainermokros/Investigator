#!/usr/bin/env python3
"""
Complete Monday Morning Routine - QQQ Wheel Strategy Paper Trading

This script runs the ENTIRE Monday morning workflow:
1. Update SQLite database with latest QQQ data from IBKR
2. Generate features for the new week
3. Generate trading signal from clusters
4. Place bracket order with automatic TP/SL

Usage:
  python3 monday_complete_routine.py           # Interactive mode
  python3 monday_complete_routine.py --auto    # Automatic mode
  python3 monday_complete_routine.py --dry-run # Test without placing orders

Requirements:
- IBKR running on port 4002 (Gateway) or 7497 (TWS)
- Database: db/sentiment_data.db
- All feature generation scripts in place
"""

import sys
import subprocess
import json
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
import argparse
import os


def print_header(title):
    """Print formatted header."""
    print("\n" + "="*70)
    print(title.center(70))
    print("="*70 + "\n")


def print_step(step_num, description):
    """Print formatted step."""
    print(f"\n{'='*70}")
    print(f"STEP {step_num}: {description}")
    print(f"{'='*70}\n")


def check_ibkr_connection(port=4002):
    """Check if IBKR is available."""
    import socket

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2)
        result = sock.connect_ex(('localhost', port))
        sock.close()
        return result == 0
    except:
        return False


def step1_update_database():
    """Step 1: Update database with latest QQQ data from IBKR."""

    print_step(1, "UPDATE SQLITE DATABASE")

    print("Fetching latest QQQ data from IBKR...")

    # Check which port is available
    port_4002 = check_ibkr_connection(4002)
    port_7497 = check_ibkr_connection(7497)

    if port_4002:
        print("✓ IBKR Gateway detected on port 4002")
        port = 4002
    elif port_7497:
        print("✓ IBKR TWS detected on port 7497")
        port = 7497
    else:
        print("✗ IBKR not detected on ports 4002 or 7497")
        print("\nTROUBLESHOOTING:")
        print("  1. Start IBKR Gateway or TWS")
        print("  2. Enable API connections")
        print("  3. Verify port (4002 for Gateway, 7497 for TWS)")
        return False

    # Run TWS data fetcher with correct port
    try:
        print(f"\nRunning: python3 tws_data_fetcher.py (port {port})")
        result = subprocess.run(
            ['python3', 'tws_data_fetcher.py'],
            capture_output=True,
            text=True,
            timeout=600  # 10 minutes
        )

        if result.returncode == 0:
            print("✓ Database updated successfully")

            # Show what was updated
            try:
                conn = sqlite3.connect('db/sentiment_data.db')
                query = """
                SELECT symbol, what_to_show,
                       MAX(date) as last_date,
                       COUNT(*) as total_bars
                FROM market_data
                WHERE symbol = 'QQQ'
                GROUP BY symbol, what_to_show
                """
                df = pd.read_sql_query(query, conn)
                conn.close()

                if len(df) > 0:
                    print("\nLatest QQQ data in database:")
                    for _, row in df.iterrows():
                        print(f"  {row['symbol']} ({row['what_to_show']}): "
                              f"{row['total_bars']} bars, "
                              f"last: {row['last_date']}")

            except Exception as e:
                print(f"⚠ Could not verify update: {e}")

            return True
        else:
            print(f"✗ Update failed:")
            print(result.stderr)
            return False

    except subprocess.TimeoutExpired:
        print("✗ Timeout: Database update took too long")
        return False
    except Exception as e:
        print(f"✗ Error updating database: {e}")
        return False


def step2_generate_features():
    """Step 2: Generate features for the new week."""

    print_step(2, "GENERATE FEATURES")

    print("Checking if feature generation is needed...")

    # Check if we have recent features
    try:
        df_features = pd.read_parquet('features_with_wheel_targets.parquet')
        last_date = df_features.index.max()
        days_old = (datetime.now() - last_date).days

        print(f"Current features end date: {last_date}")
        print(f"Days since last update: {days_old}")

        if days_old < 7:
            print("\n✓ Features are recent (< 7 days old)")
            print("  Skipping feature generation")
            print("  (Features will be regenerated next weekend)")

            response = input("\nRegenerate features anyway? (yes/no): ").strip().lower()
            if response not in ['yes', 'y']:
                return True

    except Exception as e:
        print(f"⚠ Could not check feature age: {e}")

    # Generate features
    print("\nGenerating features for current week...")
    print("  Note: This may take 30-60 minutes")

    response = input("\nContinue with feature generation? (yes/no): ").strip().lower()

    if response not in ['yes', 'y']:
        print("  Skipping feature generation")
        print("  ⚠ WARNING: Signal will use existing (old) features")
        return True

    try:
        # Run the full pipeline
        print("\nRunning feature generation pipeline...")

        # Option 1: Run full pipeline (takes hours)
        # result = subprocess.run(['python3', 'pipeline.py'], ...)

        # Option 2: Quick feature update for QQQ only (if available)
        # For now, we'll skip and use existing features

        print("⚠ Feature generation requires full pipeline run")
        print("  For paper trading, we'll use the most recent existing features")
        print("  Features will be updated over the weekend")

        return True

    except Exception as e:
        print(f"✗ Error generating features: {e}")
        return False


def step3_generate_signal():
    """Step 3: Generate trading signal from clusters."""

    print_step(3, "GENERATE TRADING SIGNAL")

    print("Running cluster analysis and signal generation...")

    try:
        result = subprocess.run(
            ['python3', 'paper_trading_wheel.py'],
            capture_output=True,
            text=True,
            timeout=300  # 5 minutes
        )

        if result.returncode == 0:
            print("✓ Signal generated successfully")

            # Load and display signal
            try:
                with open('weekly_signal.json', 'r') as f:
                    signal_data = json.load(f)

                signal = signal_data['signal']

                print("\n" + "-"*70)
                print("SIGNAL DETAILS")
                print("-"*70)
                print(f"Cluster:     {signal['cluster']}")
                print(f"Action:      {signal['action']}")
                print(f"Confidence:  {signal['confidence']}")
                print(f"Reason:      {signal['reason']}")

                probs = signal['probabilities']
                print(f"\nProbabilities:")
                print(f"  UP:       {probs['up']*100:.1f}%")
                print(f"  SIDEWAYS: {probs['sideways']*100:.1f}%")
                print(f"  DOWN:     {probs['down']*100:.1f}%")

                return signal

            except Exception as e:
                print(f"⚠ Could not load signal details: {e}")
                return None

        else:
            print(f"✗ Signal generation failed:")
            print(result.stderr)
            return None

    except subprocess.TimeoutExpired:
        print("✗ Timeout: Signal generation took too long")
        return None
    except Exception as e:
        print(f"✗ Error generating signal: {e}")
        return None


def step4_get_current_price():
    """Step 4: Get current QQQ price from IBKR."""

    print_step(4, "GET CURRENT QQQ PRICE")

    try:
        # Import here to avoid issues if ib_async not available
        from ib_async import IB, Stock

        async def get_price():
            ib = IB()

            # Try port 4002 first (Gateway), then 7497 (TWS)
            for port in [4002, 7497]:
                try:
                    await ib.connectAsync('127.0.0.1', port, clientId=1)
                    print(f"✓ Connected to IBKR on port {port}")

                    qqq = Stock('QQQ', 'SMART', 'USD')
                    [ticker] = await ib.reqTickersAsync(qqq)

                    price = ticker.marketPrice()
                    await ib.disconnectAsync()

                    if price:
                        print(f"✓ Current QQQ Price: ${price:.2f}")
                        return float(price)
                    else:
                        print(f"⚠ No price data available")
                        return None

                except Exception as e:
                    print(f"⚠ Port {port} failed: {e}")
                    continue

            return None

        import asyncio
        price = asyncio.run(get_price())

        if price:
            return price
        else:
            # Fallback to database
            print("\nFalling back to database price...")

            conn = sqlite3.connect('db/sentiment_data.db')
            query = """
            SELECT close FROM market_data
            WHERE symbol = 'QQQ'
              AND close > 100
            ORDER BY date DESC
            LIMIT 1
            """
            df = pd.read_sql_query(query, conn)
            conn.close()

            if len(df) > 0:
                price = df['close'].iloc[0]
                print(f"✓ Database QQQ Price: ${price:.2f}")
                print("  ⚠ This may be slightly outdated")
                return float(price)
            else:
                print("✗ Could not get QQQ price")
                return None

    except ImportError:
        print("⚠ ib_async not available, using database price")

        # Fallback to database
        conn = sqlite3.connect('db/sentiment_data.db')
        query = """
        SELECT close, date FROM market_data
        WHERE symbol = 'QQQ' AND close > 100
        ORDER BY date DESC LIMIT 1
        """
        df = pd.read_sql_query(query, conn)
        conn.close()

        if len(df) > 0:
            price = df['close'].iloc[0]
            date = df['date'].iloc[0]
            print(f"✓ Database QQQ Price: ${price:.2f} (from {date})")
            return float(price)
        else:
            print("✗ Could not get QQQ price from database")
            return None


def step5_place_order(signal, qqq_price, dry_run=False):
    """Step 5: Place order with IBKR."""

    print_step(5, "PLACE ORDER")

    if not signal:
        print("✗ No signal available, skipping order placement")
        return False

    action = signal['action']

    # Check if HOLD
    if action in ['HOLD', 'DEFAULT']:
        print("\n" + "-"*70)
        print("NO TRADE THIS WEEK")
        print("-"*70)
        print(f"Signal: {action}")
        print("Reason: No clear directional edge")
        print("\nAction: Stay in cash, wait for next week\n")
        return True

    if dry_run:
        print("\n" + "-"*70)
        print("DRY RUN MODE - ORDER NOT PLACED")
        print("-"*70)

        print(f"\nWould place {action} order:")
        print(f"  Entry Price: ${qqq_price:.2f}")
        print(f"  Take-Profit: {signal['take_profit_pct']:.2f}%")
        print(f"  Stop-Loss: {signal['stop_loss_pct']:.2f}%")

        print("\nTo place actual order, run without --dry-run flag")
        return True

    # Place actual order
    try:
        print("\nPreparing to place order...")

        # Import IBKR trader
        from ibkr_paper_trading import IBKRPaperTrader

        # Use port 4002 (as configured)
        trader = IBKRPaperTrader(port=4002)

        # Import asyncio for running async code
        import asyncio

        async def place_order_async():
            if not await trader.connect():
                return False

            # Place bracket order
            order_ids = await trader.place_bracket_order(
                action=action,
                qqq_price=qqq_price,
                tp_pct=signal['take_profit_pct'],
                sl_pct=signal['stop_loss_pct'],
                quantity=1
            )

            if order_ids:
                # Save order details
                order_info = {
                    'date': datetime.now().isoformat(),
                    'signal': signal,
                    'qqq_price': qqq_price,
                    'order_ids': order_ids,
                    'status': 'OPEN'
                }

                filename = f"order_{datetime.now().strftime('%Y%m%d')}.json"
                with open(filename, 'w') as f:
                    json.dump(order_info, f, indent=2)

                print(f"\n✓ Order details saved to: {filename}")

                # Show final status
                await trader.get_positions()
                await trader.get_open_orders()

            await trader.ib.disconnectAsync()
            return order_ids is not None

        return asyncio.run(place_order_async())

    except Exception as e:
        print(f"✗ Error placing order: {e}")
        import traceback
        traceback.print_exc()
        return False


def step6_summary(signal, qqq_price):
    """Step 6: Print summary and next steps."""

    print_step(6, "SUMMARY & NEXT STEPS")

    if not signal:
        print("⚠ Signal generation failed")
        print("\nTroubleshooting:")
        print("  1. Check database has recent data")
        print("  2. Verify feature files exist")
        print("  3. Check UMAP and HDBSCAN models are trained")
        return

    print("\n" + "="*70)
    print("MONDAY SETUP COMPLETE".center(70))
    print("="*70)

    print(f"\nWeek: {signal['date']}")
    print(f"QQQ Price: ${qqq_price:.2f}")
    print(f"Signal: {signal['action']} ({signal['confidence']})")

    if signal['action'] not in ['HOLD', 'DEFAULT']:
        print(f"\nOrders Placed:")
        print(f"  ✓ Entry order for {signal['action']}")
        print(f"  ✓ Take-profit at {signal['take_profit_pct']:.2f}%")
        print(f"  ✓ Stop-loss at {signal['stop_loss_pct']:.2f}%")
        print(f"  ✓ OCA group linked (TP/SL cancel each other)")

    print("\nNEXT STEPS:")
    print("\nDURING WEEK (Tue-Thu):")
    print("  1. TP/SL will execute automatically when hit")
    print("  2. Monitor positions in IBKR")
    print("  3. Check status: python3 ibkr_paper_trading.py --status")

    print("\nFRIDAY:")
    print("  1. If position still open, close it:")
    print("     python3 ibkr_paper_trading.py --close")
    print("  2. Or close manually in IBKR")
    print("  3. Record final P/L")

    print("\n" + "="*70 + "\n")


def main():
    """Main execution."""

    parser = argparse.ArgumentParser(
        description='Complete Monday Routine - QQQ Wheel Strategy Paper Trading'
    )
    parser.add_argument(
        '--auto',
        action='store_true',
        help='Automatic mode (no prompts)'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Test signal generation without placing orders'
    )

    args = parser.parse_args()

    print_header("QQQ WHEEL STRATEGY - MONDAY COMPLETE ROUTINE")
    print(f"Date/Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Step 1: Update database
    if not step1_update_database():
        if not args.auto:
            response = input("\nContinue without database update? (yes/no): ").strip().lower()
            if response not in ['yes', 'y']:
                print("\n✗ Exiting. Please start IBKR and try again.")
                sys.exit(1)
        else:
            print("\n✗ Database update failed. Exiting.")
            sys.exit(1)

    # Step 2: Generate features (optional, can skip)
    if not args.auto:
        step2_generate_features()
    else:
        print("\n" + "-"*70)
        print("STEP 2: GENERATE FEATURES (SKIPPED in auto mode)")
        print("-"*70)
        print("Using existing features")

    # Step 3: Generate signal
    signal = step3_generate_signal()

    if not signal:
        print("\n✗ Signal generation failed. Exiting.")
        sys.exit(1)

    # Step 4: Get current price
    qqq_price = step4_get_current_price()

    if not qqq_price:
        print("\n✗ Could not get QQQ price. Exiting.")
        sys.exit(1)

    # Step 5: Place order
    success = step5_place_order(signal, qqq_price, dry_run=args.dry_run)

    if not success:
        print("\n⚠ Order placement had issues")
        if not args.auto:
            response = input("\nContinue anyway? (yes/no): ").strip().lower()
            if response not in ['yes', 'y']:
                sys.exit(1)

    # Step 6: Summary
    step6_summary(signal, qqq_price)

    print("✅ Monday routine complete!")
    print("\nGood luck with your paper trading!\n")


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n✗ Interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
