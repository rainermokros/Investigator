#!/usr/bin/env python3
"""
Monday Morning Startup - V2 (XGBoost Classifier)

This is the MAIN script to run every Monday morning for V2:
1. Updates database with latest QQQ data
2. Generates features
3. Makes prediction with XGBoost
4. Places order with IBKR

Usage:
  python3 monday_startup_v2.py              # Interactive mode
  python3 monday_startup_v2.py --auto       # Automatic mode
"""

import sys
import subprocess
import json
import asyncio
from datetime import datetime


async def main():
    """Main execution for V2 Monday startup."""

    print("\n" + "="*70)
    print("QQQ WHEEL STRATEGY - V2 (XGBoost Classifier)".center(70))
    print("="*70)

    print(f"\nDate/Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Import V2 prediction
    sys.path.insert(0, 'v2')
    from predict_with_classifier_v2 import predict_wheel_strategy

    # Step 1: Update database
    print("\n" + "-"*70)
    print("STEP 1: UPDATE DATABASE")
    print("-"*70)

    print("Fetching latest QQQ data from IBKR...")

    # Check if IBKR is available
    import socket
    ibkr_available = False
    for port in [4002, 7497]:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1)
            result = sock.connect_ex(('localhost', port))
            sock.close()
            if result == 0:
                ibkr_available = True
                print(f"✓ IBKR detected on port {port}")
                break
        except:
            continue

    if ibkr_available:
        try:
            result = subprocess.run(
                ['python3', 'tws_data_fetcher.py'],
                capture_output=True,
                text=True,
                timeout=600
            )

            if result.returncode == 0:
                print("✓ Database updated successfully")
            else:
                print("⚠ Update had issues, continuing with existing data")
        except Exception as e:
            print(f"⚠ Update error: {e}")
            print("  Continuing with existing data")
    else:
        print("⚠ IBKR not detected, using existing data")

    # Step 2: Generate prediction
    print("\n" + "-"*70)
    print("STEP 2: GENERATE PREDICTION")
    print("-"*70)

    print("Running XGBoost classifier...")

    result = predict_wheel_strategy()

    if not result:
        print("\n✗ Prediction failed")
        sys.exit(1)

    # Step 3: Get current QQQ price
    print("\n" + "-"*70)
    print("STEP 3: GET CURRENT QQQ PRICE")
    print("-"*70)

    try:
        from ib_async import IB, Stock

        qqq_price = None

        for port in [4002, 7497]:
            try:
                ib = IB()
                await ib.connectAsync('127.0.0.1', port, clientId=1)

                qqq = Stock('QQQ', 'SMART', 'USD')
                [ticker] = await ib.reqTickersAsync(qqq)

                qqq_price = ticker.marketPrice()
                await ib.disconnectAsync()

                if qqq_price:
                    print(f"✓ QQQ Price: ${qqq_price:.2f} (from IBKR)")
                    break

            except Exception as e:
                continue

        if not qqq_price:
            # Fallback to database
            import sqlite3
            import pandas as pd

            conn = sqlite3.connect('db/sentiment_data.db')
            query = """
            SELECT close FROM market_data
            WHERE symbol = 'QQQ' AND close > 100
            ORDER BY date DESC LIMIT 1
            """
            df = pd.read_sql_query(query, conn)
            conn.close()

            if len(df) > 0:
                qqq_price = df['close'].iloc[0]
                print(f"✓ QQQ Price: ${qqq_price:.2f} (from database)")
            else:
                print("✗ Could not get QQQ price")
                sys.exit(1)

    except Exception as e:
        print(f"✗ Error getting price: {e}")
        sys.exit(1)

    # Step 4: Place order
    print("\n" + "-"*70)
    print("STEP 4: PLACE ORDER")
    print("-"*70)

    action = result['trading_action']
    confidence = result['confidence_level']
    reason = result['reason']

    print(f"\nSignal:")
    print(f"  Prediction: {result['prediction_name']}")
    print(f"  Action: {action}")
    print(f"  Confidence: {confidence}")
    print(f"  Reason: {reason}")

    print(f"\nProbabilities:")
    for class_name, prob in result['probabilities'].items():
        print(f"  {class_name}: {prob*100:.1f}%")

    # Check if HOLD (all probabilities similar)
    max_prob = result['confidence']
    if max_prob < 0.40:  # No clear signal
        print("\n" + "-"*70)
        print("NO TRADE THIS WEEK")
        print("-"*70)
        print("Reason: No clear directional signal (max prob < 40%)")
        print("Action: Stay in cash, wait for next week\n")
        sys.exit(0)

    # Confirm order
    print("\n" + "-"*70)
    print("READY TO PLACE ORDER")
    print("-"*70)

    try:
        response = input(f"\nPlace {action} order at ${qqq_price:.2f}? (yes/no): ")

        if response.lower() not in ['yes', 'y']:
            print("\n✗ Order cancelled by user")
            sys.exit(0)
    except (EOFError, KeyboardInterrupt):
        print("\n\n✗ Interrupted")
        sys.exit(0)

    # Place order
    print("\nPlacing order with IBKR...")

    # Import IBKR trader from parent directory
    try:
        from ibkr_paper_trading import IBKRPaperTrader

        trader = IBKRPaperTrader(port=4002)

        if await trader.connect():
            # Get TP/SL (using option-premium-based approach)
            tp_pct = 2.9  # TP at option premium = $0.20
            sl_pct = 3.1  # SL at option premium = $2.00

            order_ids = await trader.place_bracket_order(
                action=action,
                qqq_price=qqq_price,
                tp_pct=tp_pct,
                sl_pct=sl_pct,
                quantity=1
            )

            if order_ids:
                # Save order details
                order_info = {
                    'date': datetime.now().isoformat(),
                    'prediction': result,
                    'qqq_price': qqq_price,
                    'order_ids': order_ids,
                    'status': 'OPEN',
                    'version': 'V2'
                }

                filename = f"order_v2_{datetime.now().strftime('%Y%m%d')}.json"
                with open(filename, 'w') as f:
                    json.dump(order_info, f, indent=2)

                print(f"\n✓ Order placed successfully!")
                print(f"  Order IDs: {order_ids}")
                print(f"  Details saved to: {filename}")

            await trader.get_positions()
            await trader.get_open_orders()
            await trader.ib.disconnectAsync()

    except Exception as e:
        print(f"\n⚠ Could not place IBKR order: {e}")
        print(f"  You can place order manually in IBKR")

    # Summary
    print("\n" + "="*70)
    print("MONDAY SETUP COMPLETE - V2".center(70))
    print("="*70)

    print(f"\nPrediction: {result['prediction_name']}")
    print(f"Action: {action}")
    print(f"QQQ Price: ${qqq_price:.2f}")

    print("\nNEXT STEPS:")
    print("  Tue-Thu: Run python3 daily_monitoring.py")
    print("  Friday:  Run python3 daily_monitoring.py --exit")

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
