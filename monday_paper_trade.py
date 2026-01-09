#!/usr/bin/env python3
"""
Monday Morning Paper Trading Startup Script

This script:
1. Updates QQQ data from TWS (if available)
2. Generates features for the new week
3. Assigns cluster using HDBSCAN
4. Generates trading signal with TP/SL levels
5. Creates weekly trading plan
6. Saves everything needed for paper trading

Run this every Monday morning before market open!
"""

import sys
import subprocess
import json
import pandas as pd
from datetime import datetime, timedelta
import sqlite3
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


def check_tws_connection():
    """Check if TWS is running on port 7496."""
    import socket

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2)
        result = sock.connect_ex(('localhost', 7496))
        sock.close()
        return result == 0
    except:
        return False


def update_qqq_data():
    """Update QQQ data from TWS or use existing data."""

    print_step(1, "UPDATE QQQ DATA")

    # Check if TWS is available
    tws_running = check_tws_connection()

    if tws_running:
        print("✓ TWS detected on port 7496")
        print("  Fetching latest QQQ data from TWS...")

        try:
            result = subprocess.run(
                ['python3', 'tws_data_fetcher.py'],
                capture_output=True,
                text=True,
                timeout=300
            )

            if result.returncode == 0:
                print("✓ QQQ data updated successfully")
                return True
            else:
                print("⚠ TWS fetch failed, using existing data")
                return False

        except Exception as e:
            print(f"⚠ TWS error: {e}")
            print("  Using existing data")
            return False
    else:
        print("⚠ TWS not detected on port 7496")
        print("  Using existing data from database")
        print("  (To enable live updates, start TWS before running this script)")
        return False


def get_current_qqq_price():
    """Get current QQQ price from database."""

    print_step(2, "GET CURRENT QQQ PRICE")

    conn = sqlite3.connect('db/sentiment_data.db')

    query = """
    SELECT date, close, volume
    FROM market_data
    WHERE symbol = 'QQQ'
      AND close > 100  -- Filter out bad data
    ORDER BY date DESC
    LIMIT 1
    """

    df = pd.read_sql_query(query, conn)
    conn.close()

    if len(df) == 0:
        raise ValueError("No valid QQQ price found in database")

    latest_date = pd.to_datetime(df['date'].iloc[0])
    latest_price = df['close'].iloc[0]
    latest_volume = df['volume'].iloc[0]

    print(f"✓ Latest QQQ data:")
    print(f"  Date:   {latest_date}")
    print(f"  Price:  ${latest_price:.2f}")
    print(f"  Volume: {latest_volume:,.0f}")

    # Check if data is recent (within 7 days)
    days_old = (datetime.now() - latest_date).days

    if days_old > 7:
        print(f"\n⚠ WARNING: Data is {days_old} days old!")
        print("  Consider updating database with TWS")

    return latest_price, latest_date


def generate_weekly_signal(qqq_price):
    """Generate trading signal for the week."""

    print_step(3, "GENERATE WEEKLY TRADING SIGNAL")

    print("Running paper trading system...")

    try:
        # Run the paper trading script
        result = subprocess.run(
            ['python3', 'paper_trading_wheel.py'],
            capture_output=True,
            text=True,
            timeout=300
        )

        # Print the output
        print(result.stdout)

        if result.returncode != 0:
            print("⚠ Warning:", result.stderr)
            print("  Signal generated but may have issues")

    except subprocess.TimeoutExpired:
        print("⚠ Timeout: Signal generation took too long")
        return None
    except Exception as e:
        print(f"✗ Error generating signal: {e}")
        return None

    # Load the generated signal
    try:
        with open('weekly_signal.json', 'r') as f:
            signal_data = json.load(f)

        signal = signal_data['signal']
        instructions = signal_data['instructions']

        print("\n✓ Signal loaded successfully")

        return signal, instructions

    except Exception as e:
        print(f"✗ Error loading signal: {e}")
        return None


def create_trading_plan(signal, instructions, qqq_price):
    """Create detailed weekly trading plan."""

    print_step(4, "CREATE WEEKLY TRADING PLAN")

    action = signal['action']
    cluster = signal['cluster']
    confidence = signal['confidence']

    # Create trading plan
    plan = {
        'week_starting': datetime.now().strftime('%Y-%m-%d'),
        'signal_date': signal['date'],
        'cluster': cluster,
        'action': action,
        'confidence': confidence,
        'qqq_entry_price': qqq_price,
        'exit_levels': {
            'take_profit': instructions['exit_levels']['take_profit'],
            'stop_loss': instructions['exit_levels']['stop_loss'],
            'time_exit': instructions['exit_levels']['time_exit']
        },
        'checklist': []
    }

    # Add action-specific checklist
    if action == 'SELL_PUT':
        plan['checklist'] = [
            f"☐ Sell out-of-the-money PUTs on QQQ at ${qqq_price:.2f}",
            f"☐ Target strikes: ${qqq_price * 0.95:.2f} - ${qqq_price * 0.97:.2f}",
            f"☐ Set TP alert at ${qqq_price * (1 + signal['take_profit_pct']/100):.2f}",
            f"☐ Set SL alert at ${qqq_price * (1 - signal['stop_loss_pct']/100):.2f}",
            "☐ Monitor daily for TP/SL hits",
            "☐ Close position Friday if still open"
        ]

    elif action == 'SELL_CALL':
        plan['checklist'] = [
            f"☐ Sell out-of-the-money CALLs on QQQ at ${qqq_price:.2f}",
            f"☐ Target strikes: ${qqq_price * 1.03:.2f} - ${qqq_price * 1.05:.2f}",
            f"☐ Set TP alert at ${qqq_price * (1 - signal['take_profit_pct']/100):.2f}",
            f"☐ Set SL alert at ${qqq_price * (1 + signal['stop_loss_pct']/100):.2f}",
            "☐ Monitor daily for TP/SL hits",
            "☐ Close position Friday if still open"
        ]

    elif action == 'IRON_CONDOR':
        tp_upper = qqq_price * (1 + signal['take_profit_pct']/100)
        tp_lower = qqq_price * (1 - signal['take_profit_pct']/100)

        plan['checklist'] = [
            f"☐ Sell iron condor (strangle) on QQQ at ${qqq_price:.2f}",
            f"☐ Sell PUTs below ${tp_lower:.2f}",
            f"☐ Sell CALLs above ${tp_upper:.2f}",
            f"☐ Set TP alerts: ${tp_lower:.2f} - ${tp_upper:.2f}",
            f"☐ Set SL alerts outside ±{signal['stop_loss_pct']:.2f}%",
            "☐ Monitor daily for SL hits",
            "☐ Close position Friday if still open"
        ]

    elif action == 'HOLD' or action == 'DEFAULT':
        plan['checklist'] = [
            "☐ No trade this week",
            "☐ Review market conditions",
            "☐ Check back next Monday"
        ]

    # Save plan
    plan_filename = f"trading_plan_{datetime.now().strftime('%Y%m%d')}.json"
    with open(plan_filename, 'w') as f:
        json.dump(plan, f, indent=2)

    print(f"\n✓ Trading plan saved to: {plan_filename}")

    return plan, plan_filename


def print_trading_summary(signal, plan, qqq_price):
    """Print human-readable trading summary."""

    print_step(5, "TRADING SUMMARY")

    action = signal['action']
    cluster = signal['cluster']
    confidence = signal['confidence']
    reason = signal['reason']

    print(f"{'='*70}")
    print(f"WEEKLY PAPER TRADING SIGNAL".center(70))
    print(f"{'='*70}\n")

    print(f"Week Starting: {signal['date']}")
    print(f"QQQ Price: ${qqq_price:.2f}\n")

    print(f"SIGNAL:")
    print(f"  Cluster:    {cluster}")
    print(f"  Action:     {action}")
    print(f"  Confidence: {confidence}")
    print(f"  Reason:     {reason}\n")

    if action == 'SELL_PUT':
        tp = qqq_price * (1 + signal['take_profit_pct']/100)
        sl = qqq_price * (1 - signal['stop_loss_pct']/100)

        print("TRADE: SELL PUTS")
        print(f"  Entry:  ${qqq_price:.2f}")
        print(f"  TP:     ${tp:.2f} (+{signal['take_profit_pct']:.2f}%)")
        print(f"  SL:     ${sl:.2f} (-{signal['stop_loss_pct']:.2f}%)")
        print(f"  Exit:   Friday close\n")

        print("INSTRUCTIONS:")
        print("  1. Sell out-of-the-money PUTs")
        print("  2. Target: Price stays flat or rises")
        print("  3. Close if TP hit (price goes up)")
        print("  4. Close if SL hit (price drops)")
        print("  5. Close Friday if still open\n")

    elif action == 'SELL_CALL':
        tp = qqq_price * (1 - signal['take_profit_pct']/100)
        sl = qqq_price * (1 + signal['stop_loss_pct']/100)

        print("TRADE: SELL CALLS")
        print(f"  Entry:  ${qqq_price:.2f}")
        print(f"  TP:     ${tp:.2f} (-{signal['take_profit_pct']:.2f}%)")
        print(f"  SL:     ${sl:.2f} (+{signal['stop_loss_pct']:.2f}%)")
        print(f"  Exit:   Friday close\n")

        print("INSTRUCTIONS:")
        print("  1. Sell out-of-the-money CALLs")
        print("  2. Target: Price stays flat or falls")
        print("  3. Close if TP hit (price goes down)")
        print("  4. Close if SL hit (price rises)")
        print("  5. Close Friday if still open\n")

    elif action == 'IRON_CONDOR':
        tp_upper = qqq_price * (1 + signal['take_profit_pct']/100)
        tp_lower = qqq_price * (1 - signal['take_profit_pct']/100)
        sl_upper = qqq_price * (1 + signal['stop_loss_pct']/100)
        sl_lower = qqq_price * (1 - signal['stop_loss_pct']/100)

        print("TRADE: IRON CONDOR")
        print(f"  Entry:  ${qqq_price:.2f}")
        print(f"  Range: ${tp_lower:.2f} - ${tp_upper:.2f} (±{signal['take_profit_pct']:.2f}%)")
        print(f"  SL:     Above ${sl_upper:.2f} or below ${sl_lower:.2f} (±{signal['stop_loss_pct']:.2f}%)")
        print(f"  Exit:   Friday close\n")

        print("INSTRUCTIONS:")
        print("  1. Sell PUTs below support")
        print("  2. Sell CALLs above resistance")
        print("  3. Profit if price stays in range")
        print("  4. Close if SL hit (price breaks out)")
        print("  5. Close Friday if still open\n")

    elif action == 'HOLD' or action == 'DEFAULT':
        print("NO TRADE THIS WEEK")
        print("  Reason: No clear signal")
        print("  Action: Stay in cash, wait for next week\n")

    print("PROBABILITIES:")
    probs = signal['probabilities']
    print(f"  UP:       {probs['up']*100:.1f}%")
    print(f"  SIDEWAYS: {probs['sideways']*100:.1f}%")
    print(f"  DOWN:     {probs['down']*100:.1f}%\n")

    print("WEEKLY CHECKLIST:")
    for i, item in enumerate(plan['checklist'], 1):
        print(f"  {item}")

    print(f"\n{'='*70}")
    print("PAPER TRADING CHECKLIST COMPLETE".center(70))
    print(f"{'='*70}\n")


def create_tracking_record(signal, qqq_price, plan_filename):
    """Create tracking record for the week."""

    print_step(6, "CREATE TRACKING RECORD")

    # Create CSV record
    tracking_file = 'paper_trading_log.csv'

    # Check if file exists
    file_exists = os.path.exists(tracking_file)

    # Create new record
    record = {
        'week_start': signal['date'],
        'cluster': signal['cluster'],
        'action': signal['action'],
        'confidence': signal['confidence'],
        'entry_price': qqq_price,
        'tp_pct': signal['take_profit_pct'],
        'sl_pct': signal['stop_loss_pct'],
        'status': 'OPEN',
        'exit_price': '',
        'pnl': '',
        'notes': plan_filename
    }

    df = pd.DataFrame([record])

    # Append to file
    if file_exists:
        df_existing = pd.read_csv(tracking_file)
        df_combined = pd.concat([df_existing, df], ignore_index=True)
        df_combined.to_csv(tracking_file, index=False)
        print(f"✓ Appended to existing log: {tracking_file}")
    else:
        df.to_csv(tracking_file, index=False)
        print(f"✓ Created new log: {tracking_file}")

    return tracking_file


def print_final_instructions(plan_filename, tracking_file):
    """Print final instructions for the week."""

    print("\n" + "="*70)
    print("NEXT STEPS".center(70))
    print("="*70 + "\n")

    print("IMMEDIATE (MONDAY):")
    if os.path.exists(plan_filename):
        print(f"  1. ✓ Review trading plan: {plan_filename}")
    else:
        print(f"  1. Review trading plan (saved separately)")
    print("  2. Execute trade based on signal above")
    print("  3. Set price alerts for TP/SL levels")
    print("  4. Record entry details\n")

    print("DURING WEEK (TUE-THU):")
    print("  1. Check QQQ price daily")
    print("  2. Compare to TP/SL levels")
    print("  3. Close position if TP or SL hit")
    print("  4. Document if closed early\n")

    print("FRIDAY:")
    print("  1. Check QQQ price at close")
    print("  2. Close position if still open")
    print("  3. Record final P/L")
    print("  4. Update log with results\n")

    print("FILES CREATED:")
    print(f"  • weekly_signal.json - Current signal details")
    print(f"  • {plan_filename} - Trading plan")
    print(f"  • {tracking_file} - Performance log\n")

    print("WEEKLY COMMANDS:")
    print("  # Check current signal")
    print("  cat weekly_signal.json | jq .")
    print("")
    print("  # Check price")
    print("  python3 -c \"import yfinance as yf; print(yf.Ticker('QQQ').history(period='1d')['Close'].iloc[-1])\"")
    print("")
    print("  # Update tracking log at week end")
    print("  # Edit paper_trading_log.csv manually\n")

    print("="*70)
    print("✅ PAPER TRADING SETUP COMPLETE!".center(70))
    print("="*70)
    print("\nGood luck and trade responsibly!\n")


def main():
    """Main execution."""

    print_header("QQQ WHEEL STRATEGY - MONDAY PAPER TRADING STARTUP")

    print(f"Current Date/Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Market Day: {'Yes' if datetime.now().weekday() < 5 else 'No (Weekend)'}")

    # Step 1: Update data (optional)
    update_qqq_data()

    # Step 2: Get current price
    qqq_price, price_date = get_current_qqq_price()

    # Step 3: Generate signal
    signal_result = generate_weekly_signal(qqq_price)

    if signal_result is None:
        print("\n✗ Failed to generate signal")
        print("  Check error messages above")
        sys.exit(1)

    signal, instructions = signal_result

    # Step 4: Create trading plan
    plan, plan_filename = create_trading_plan(signal, instructions, qqq_price)

    # Step 5: Print summary
    print_trading_summary(signal, plan, qqq_price)

    # Step 6: Create tracking record
    tracking_file = create_tracking_record(signal, qqq_price, plan_filename)

    # Final instructions
    print_final_instructions(plan_filename, tracking_file)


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
