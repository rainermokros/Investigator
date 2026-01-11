#!/usr/bin/env python3
"""
Test script to fetch historical data for QQQ options with ~45 DTE at $620 strike.

This script:
1. Connects to IB Gateway (paper trading) on port 4002
2. Finds option contracts for QQQ with:
   - Strike price: 620
   - DTE: ~45 days
   - Both CALL and PUT
3. Fetches as much historical data as possible
4. Saves the data to CSV files

Usage:
    python3 test_fetch_option_historical.py
"""

import datetime
from ib_async import IB, Contract, Option, Stock
from dateutil.parser import parse


def find_expiration_date(ib, target_dte=45):
    """
    Find the expiration date closest to target DTE.

    Args:
        ib: IB connection object
        target_dte: Target days to expiration

    Returns:
        str: Expiration date in YYYYMMDD format
    """
    try:
        # Get current date
        now = datetime.datetime.now()

        # Calculate target date
        target_date = now + datetime.timedelta(days=target_dte)

        # Create stock contract to get option chain
        stock = Stock('QQQ', 'SMART', 'USD')
        qualified_stocks = ib.qualifyContracts(stock)

        if not qualified_stocks:
            print("Warning: Could not qualify stock contract for QQQ")
            return None

        stock_contract = qualified_stocks[0]

        # Request option chain
        chains = ib.reqSecDefOptParams(
            stock_contract.symbol,
            '',
            stock_contract.secType,
            stock_contract.conId
        )

        if not chains or not chains[0].expirations:
            print("Warning: No option chains found for QQQ")
            return None

        # Find expiry closest to target DTE
        closest_expiry = None
        min_diff = float('inf')

        for exp in chains[0].expirations:
            try:
                # Parse expiration date (format may vary: YYYYMMDD or YYYY-MM-DD)
                exp_clean = exp.replace('-', '')
                exp_date = datetime.datetime.strptime(exp_clean, '%Y%m%d')
                diff = abs((exp_date - target_date).days)

                if diff < min_diff:
                    min_diff = diff
                    closest_expiry = exp_clean
            except ValueError as e:
                print(f"Warning: Could not parse expiration date '{exp}': {e}")
                continue

        if closest_expiry:
            # Calculate actual DTE
            exp_date = datetime.datetime.strptime(closest_expiry, '%Y%m%d')
            actual_dte = (exp_date - now).days
            print(f"Found expiration: {closest_expiry} (DTE: {actual_dte} days, target: {target_dte} days)")
            return closest_expiry
        else:
            print("Warning: No suitable expiration date found")
            return None

    except Exception as e:
        print(f"Error finding expiration date: {e}")
        return None


def fetch_option_historical_data(ib, symbol, expiry, strike, right, durations=['6 M', '3 M', '1 M', '2 W'], what_to_show='TRADES'):
    """
    Fetch historical data for an option contract.

    Args:
        ib: IB connection object
        symbol: Underlying symbol (e.g., 'QQQ')
        expiry: Expiration date (YYYYMMDD format)
        strike: Strike price
        right: 'C' for CALL, 'P' for PUT
        durations: List of duration strings to try (e.g., ['6 M', '3 M'])
        what_to_show: Type of data ('TRADES', 'OPTION_IMPLIED_VOLATOLATILITY', etc.)

    Returns:
        list: Historical bars or None if error
    """
    try:
        # Create option contract
        option = Option(
            symbol=symbol,
            lastTradeDateOrContractMonth=expiry,
            strike=strike,
            right=right,
            exchange='SMART'
        )

        # Qualify the contract
        qualified_options = ib.qualifyContracts(option)

        if not qualified_options:
            print(f"Warning: Could not qualify option contract: {symbol} {expiry} ${strike} {right}")
            return None

        option_contract = qualified_options[0]
        print(f"✓ Qualified contract: {option_contract}")

        # Try different durations until we get data
        for duration in durations:
            try:
                print(f"  Trying {duration} duration with {what_to_show}...")

                bars = ib.reqHistoricalData(
                    option_contract,
                    endDateTime='',
                    durationStr=duration,
                    barSizeSetting='1 day',
                    whatToShow=what_to_show,
                    useRTH=True,
                    formatDate=1
                )

                if bars:
                    print(f"  ✓ Received {len(bars)} bars for {duration}")
                    return bars
                else:
                    print(f"  ✗ No bars for {duration}")

            except Exception as e:
                print(f"  ✗ Error with {duration}: {str(e)[:100]}")
                continue

        print(f"✗ No data received for any duration")
        return None

    except Exception as e:
        print(f"Error fetching historical data for {right}: {e}")
        return None


def save_bars_to_csv(bars, filename, right):
    """Save bars to CSV file."""
    import pandas as pd

    if not bars:
        return

    data = []
    for bar in bars:
        data.append({
            'date': bar.date,
            'open': bar.open,
            'high': bar.high,
            'low': bar.low,
            'close': bar.close,
            'volume': bar.volume,
            'barCount': bar.barCount,
            'average': bar.average
        })

    df = pd.DataFrame(data)
    df.to_csv(filename, index=False)
    print(f"✓ Saved {len(df)} bars to {filename}")


def main():
    print("=" * 80)
    print("QQQ OPTION HISTORICAL DATA FETCHER")
    print("=" * 80)
    print(f"Started at: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    # Configuration
    TWS_PORT = 4002
    SYMBOL = 'QQQ'
    STRIKE = 620
    TARGET_DTE = 45

    # Only 1 week of historical data at daily bars
    DATA_TYPES = ['TRADES']
    DURATIONS = ['1 W']

    # Connect to IB Gateway
    print(f"Connecting to IB Gateway on port {TWS_PORT}...")
    ib = IB()
    try:
        ib.connect('127.0.0.1', TWS_PORT, clientId=1)
        print(f"✓ Connected to IB Gateway")
    except Exception as e:
        print(f"✗ Failed to connect: {e}")
        print("\nMake sure IB Gateway is running on port 4002")
        return

    try:
        # Find expiration date
        print(f"\nSearching for expiration date ~{TARGET_DTE} DTE...")
        expiry = find_expiration_date(ib, TARGET_DTE)

        if not expiry:
            print("\n✗ Could not find suitable expiration date")
            return

        print(f"\nUsing expiration: {expiry}")
        print(f"Strike price: ${STRIKE}")
        print()

        # Try to fetch CALL data with different data types
        print("-" * 80)
        print("FETCHING CALL DATA")
        print("-" * 80)

        call_bars = None
        call_data_type = None

        for data_type in DATA_TYPES:
            print(f"\nTrying data type: {data_type}")
            call_bars = fetch_option_historical_data(ib, SYMBOL, expiry, STRIKE, 'C', DURATIONS, data_type)

            if call_bars:
                call_data_type = data_type
                break
            print()

        if call_bars:
            filename_call = f"QQQ_{expiry}_${STRIKE}_CALL_{call_data_type}_historical.csv"
            save_bars_to_csv(call_bars, filename_call, 'CALL')

            # Display sample data
            if len(call_bars) > 0:
                print("\nSample CALL data (most recent 5 bars):")
                for bar in call_bars[:5]:
                    print(f"  {bar.date}: O={bar.open:.2f} H={bar.high:.2f} L={bar.low:.2f} C={bar.close:.2f} V={bar.volume}")

        print()

        # Try to fetch PUT data with different data types
        print("-" * 80)
        print("FETCHING PUT DATA")
        print("-" * 80)

        put_bars = None
        put_data_type = None

        for data_type in DATA_TYPES:
            print(f"\nTrying data type: {data_type}")
            put_bars = fetch_option_historical_data(ib, SYMBOL, expiry, STRIKE, 'P', DURATIONS, data_type)

            if put_bars:
                put_data_type = data_type
                break
            print()

        if put_bars:
            filename_put = f"QQQ_{expiry}_${STRIKE}_PUT_{put_data_type}_historical.csv"
            save_bars_to_csv(put_bars, filename_put, 'PUT')

            # Display sample data
            if len(put_bars) > 0:
                print("\nSample PUT data (most recent 5 bars):")
                for bar in put_bars[:5]:
                    print(f"  {bar.date}: O={bar.open:.2f} H={bar.high:.2f} L={bar.low:.2f} C={bar.close:.2f} V={bar.volume}")

        # Summary
        print("\n" + "=" * 80)
        print("SUMMARY")
        print("=" * 80)

        if call_bars:
            print(f"✓ CALL data ({call_data_type}): {len(call_bars)} bars saved to {filename_call}")
            if len(call_bars) > 0:
                latest = call_bars[0]
                print(f"  Latest: {latest.date} | Close: ${latest.close:.2f} | Volume: {latest.volume}")
        else:
            print("✗ CALL data: No data received for any data type")

        print()

        if put_bars:
            print(f"✓ PUT data ({put_data_type}): {len(put_bars)} bars saved to {filename_put}")
            if len(put_bars) > 0:
                latest = put_bars[0]
                print(f"  Latest: {latest.date} | Close: ${latest.close:.2f} | Volume: {latest.volume}")
        else:
            print("✗ PUT data: No data received for any data type")

        print()
        print(f"Finished at: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()

    finally:
        # Disconnect
        if ib.isConnected():
            ib.disconnect()
            print("\n✓ Disconnected from IB Gateway")


if __name__ == '__main__':
    main()
