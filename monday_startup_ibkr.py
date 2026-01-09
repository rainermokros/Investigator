#!/usr/bin/env python3
"""
Monday Morning Startup Script - IBKR Paper Trading

This is the MAIN script to run every Monday morning:
1. Connects to IBKR Paper Trading
2. Generates trading signal
3. Places bracket order with automatic TP/SL
4. Saves order details for tracking

Usage:
  python3 monday_startup_ibkr.py              # Interactive mode
  python3 monday_startup_ibkr.py --auto       # Automatic execution
  python3 monday_startup_ibkr.py --check      # Check positions only

Requirements:
- IBKR Paper Trading TWS running on port 7497
- Sufficient buying power in paper account
"""

import sys
import subprocess
import json
import asyncio
from datetime import datetime
import argparse


async def run_monday_startup(auto_mode=False, check_only=False):
    """Execute Monday morning startup routine."""

    print("\n" + "="*70)
    print("QQQ WHEEL STRATEGY - MONDAY PAPER TRADING STARTUP".center(70))
    print("="*70)

    print(f"\nDate/Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Import IBKR trader
    try:
        from ibkr_paper_trading import IBKRPaperTrader
    except ImportError:
        print("✗ Could not import IBKR trader")
        print("  Ensure ibkr_paper_trading.py is in the same directory")
        sys.exit(1)

    # Initialize trader
    trader = IBKRPaperTrader(port=7497)

    # Step 1: Connect to IBKR
    print("\n" + "-"*70)
    print("STEP 1: CONNECT TO IBKR PAPER TRADING")
    print("-"*70)

    if not await trader.connect():
        print("\n✗ Failed to connect to IBKR")
        print("\nTROUBLESHOOTING:")
        print("  1. Open IBKR Paper Trading TWS")
        print("  2. Configure API:")
        print("     - File → Global Configuration → API → Settings")
        print("     - Enable ActiveX and Socket Clients")
        print("     - Socket Port: 7497 (paper trading)")
        print("     - Check 'Read-Only API' if you don't want trading enabled yet")
        print("  3. Uncheck 'Read-Only API' to allow order placement")
        print("  4. Restart TWS")
        print("  5. Run this script again\n")
        sys.exit(1)

    # If check_only mode, just show status and exit
    if check_only:
        print("\n" + "-"*70)
        print("ACCOUNT STATUS")
        print("-"*70)
        await trader.get_positions()
        await trader.get_open_orders()
        await trader.ib.disconnectAsync()
        sys.exit(0)

    # Step 2: Get current QQQ price
    print("\n" + "-"*70)
    print("STEP 2: GET CURRENT QQQ PRICE")
    print("-"*70)

    qqq_price = await trader.get_qqq_price()

    if qqq_price == 0:
        print("\n✗ Could not get QQQ price. Exiting.")
        await trader.ib.disconnectAsync()
        sys.exit(1)

    # Step 3: Generate trading signal
    print("\n" + "-"*70)
    print("STEP 3: GENERATE WEEKLY TRADING SIGNAL")
    print("-"*70)

    print("\nRunning cluster analysis and signal generation...")

    result = subprocess.run(
        ['python3', 'paper_trading_wheel.py'],
        capture_output=True,
        text=True,
        timeout=300
    )

    if result.returncode != 0:
        print("\n✗ Signal generation failed")
        print(result.stderr)
        await trader.ib.disconnectAsync()
        sys.exit(1)

    print("✓ Signal generated successfully")

    # Load the signal
    try:
        with open('weekly_signal.json', 'r') as f:
            signal_data = json.load(f)
    except Exception as e:
        print(f"\n✗ Could not load signal: {e}")
        await trader.ib.disconnectAsync()
        sys.exit(1)

    signal = signal_data['signal']
    action = signal['action']
    cluster = signal['cluster']
    confidence = signal['confidence']
    reason = signal['reason']

    # Display signal
    print("\n" + "-"*70)
    print("WEEKLY TRADING SIGNAL")
    print("-"*70)

    print(f"\nWeek Starting: {signal['date']}")
    print(f"QQQ Price: ${qqq_price:.2f}")
    print(f"\nSignal Details:")
    print(f"  Cluster:    {cluster}")
    print(f"  Action:     {action}")
    print(f"  Confidence: {confidence}")
    print(f"  Reason:     {reason}")

    # Show probabilities
    probs = signal['probabilities']
    print(f"\nProbabilities:")
    print(f"  UP:       {probs['up']*100:.1f}%")
    print(f"  SIDEWAYS: {probs['sideways']*100:.1f}%")
    print(f"  DOWN:     {probs['down']*100:.1f}%")

    # Check if HOLD
    if action in ['HOLD', 'DEFAULT']:
        print("\n" + "-"*70)
        print("NO TRADE THIS WEEK")
        print("-"*70)
        print("\nSignal: HOLD")
        print("Reason: No clear directional edge")
        print("Action: Stay in cash, wait for next week\n")

        await trader.ib.disconnectAsync()
        sys.exit(0)

    # Step 4: Show trading plan
    print("\n" + "-"*70)
    print("STEP 4: TRADING PLAN")
    print("-"*70)

    tp_pct = signal['take_profit_pct']
    sl_pct = signal['stop_loss_pct']

    print(f"\nRisk Management:")
    print(f"  Take-Profit: {tp_pct:.2f}%")
    print(f"  Stop-Loss:   {sl_pct:.2f}%")

    if action == 'SELL_PUT':
        print(f"\nStrategy: SELL PUTs")
        print(f"  Entry: Sell out-of-the-money PUTs")
        print(f"  Target: Price stays flat or rises")
        print(f"  TP: ${qqq_price * (1 + tp_pct/100):.2f} (price goes up)")
        print(f"  SL: ${qqq_price * (1 - sl_pct/100):.2f} (price drops)")

    elif action == 'SELL_CALL':
        print(f"\nStrategy: SELL CALLs")
        print(f"  Entry: Sell out-of-the-money CALLs")
        print(f"  Target: Price stays flat or falls")
        print(f"  TP: ${qqq_price * (1 - tp_pct/100):.2f} (price goes down)")
        print(f"  SL: ${qqq_price * (1 + sl_pct/100):.2f} (price rises)")

    elif action == 'IRON_CONDOR':
        print(f"\nStrategy: IRON CONDOR")
        print(f"  Entry: Sell strangle")
        print(f"  Target: Price stays in range")
        print(f"  Range: ${qqq_price * (1 - tp_pct/100):.2f} - ${qqq_price * (1 + tp_pct/100):.2f}")
        print(f"  SL: Above ${qqq_price * (1 + sl_pct/100):.2f} or below ${qqq_price * (1 - sl_pct/100):.2f}")

    # Step 5: Confirm and place order
    print("\n" + "-"*70)
    print("STEP 5: PLACE ORDER")
    print("-"*70)

    if not auto_mode:
        print(f"\nREADY TO PLACE {action} ORDER")
        print(f"\nThis will:")
        print(f"  1. Place entry order for {action}")
        print(f"  2. Set take-profit at {tp_pct:.2f}%")
        print(f"  3. Set stop-loss at {sl_pct:.2f}%")
        print(f"  4. Link TP and SL as OCA (One-Cancels-All)")
        print(f"\nOrders will execute automatically in paper trading.")

        response = input(f"\nPlace order now? (yes/no): ").strip().lower()

        if response not in ['yes', 'y']:
            print("\n✗ Order cancelled by user")
            await trader.ib.disconnectAsync()
            sys.exit(0)

    # Place the order
    print(f"\nPlacing {action} order...")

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
            'signal': signal,
            'qqq_price': qqq_price,
            'order_ids': order_ids,
            'status': 'OPEN'
        }

        filename = f"order_{datetime.now().strftime('%Y%m%d')}.json"
        with open(filename, 'w') as f:
            json.dump(order_info, f, indent=2)

        print(f"\n✓ Order placed successfully!")
        print(f"  Order IDs: {order_ids}")
        print(f"  Details saved to: {filename}")

    # Step 6: Show final status
    print("\n" + "-"*70)
    print("STEP 6: FINAL STATUS")
    print("-"*70)

    await trader.get_positions()
    await trader.get_open_orders()

    # Disconnect
    print("\n" + "-"*70)
    print("DISCONNECTING")
    print("-"*70)

    await trader.ib.disconnectAsync()

    # Print next steps
    print("\n" + "="*70)
    print("✅ MONDAY SETUP COMPLETE!".center(70))
    print("="*70)

    print("\nNEXT STEPS:")
    print("\nDURING WEEK (Tue-Thu):")
    print("  1. Check IBKR Paper Trading account")
    print("  2. TP/SL will execute automatically")
    print("  3. Monitor positions in TWS")
    print("  4. No manual intervention needed")

    print("\nFRIDAY:")
    print("  1. If position still open, run:")
    print("     python3 monday_startup_ibkr.py --close")
    print("  2. Close all positions manually in TWS")
    print("  3. Record final P/L")

    print("\nWEEKLY COMMANDS:")
    print("  # Check positions/orders")
    print("  python3 monday_startup_ibkr.py --check")
    print("")
    print("  # Close all positions")
    print("  python3 monday_startup_ibkr.py --close")
    print("")
    print("  # Automatic mode (no prompts)")
    print("  python3 monday_startup_ibkr.py --auto")

    print("\n" + "="*70 + "\n")


def main():
    """Main entry point."""

    parser = argparse.ArgumentParser(
        description='Monday Morning Paper Trading Startup - QQQ Wheel Strategy'
    )
    parser.add_argument(
        '--auto',
        action='store_true',
        help='Automatic execution without confirmation prompts'
    )
    parser.add_argument(
        '--check',
        action='store_true',
        help='Check current positions and orders, then exit'
    )
    parser.add_argument(
        '--close',
        action='store_true',
        help='Close all positions and cancel all orders'
    )

    args = parser.parse_args()

    # Handle close command
    if args.close:
        print("\nClosing all positions...")
        from ibkr_paper_trading import IBKRPaperTrader

        async def close_all():
            trader = IBKRPaperTrader(port=7497)
            if await trader.connect():
                await trader.cancel_all_orders()
                await trader.close_all_positions()
                await trader.ib.disconnectAsync()
                print("\n✓ All positions closed, all orders cancelled")

        asyncio.run(close_all())
        sys.exit(0)

    # Run normal startup
    asyncio.run(run_monday_startup(auto_mode=args.auto, check_only=args.check))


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
