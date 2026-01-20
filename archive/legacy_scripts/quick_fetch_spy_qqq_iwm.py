#!/usr/bin/env python3
"""
Quick fetch for SPY, QQQ, IWM - get fresh data immediately
"""
import sqlite3
import datetime
import pytz
import random
from ib_async import IB, Contract, Stock, util
from dateutil.parser import parse

db_path = "/home/bigballs/project/bot/db/sentiment_data.db"
tws_port = 4002
client_id = random.randint(1024, 4096)
us_east_tz = pytz.timezone('US/Eastern')

# Trading targets only
targets = [
    ('SPY', 'TRADES'),
    ('SPY', 'OPTION_IMPLIED_VOLATILITY'),
    ('SPY', 'HISTORICAL_VOLATILITY'),
    ('SPY', 'ASK'),
    ('SPY', 'BID'),
    ('QQQ', 'TRADES'),
    ('QQQ', 'OPTION_IMPLIED_VOLATILITY'),
    ('QQQ', 'HISTORICAL_VOLATILITY'),
    ('QQQ', 'ASK'),
    ('QQQ', 'BID'),
    ('IWM', 'TRADES'),
    ('IWM', 'OPTION_IMPLIED_VOLATILITY'),
    ('IWM', 'HISTORICAL_VOLATILITY'),
    ('IWM', 'ASK'),
    ('IWM', 'BID'),
]

print("Quick fetch for SPY, QQQ, IWM")
print("=" * 70)

ib = IB()
util.logToConsole()
util.startLoop()

try:
    ib.connect('127.0.0.1', tws_port, clientId=client_id)
    print(f"✓ Connected to IB Gateway on port {tws_port} with clientId {client_id}")

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Calculate duration based on last update
    current_time = datetime.datetime.now(us_east_tz)

    for symbol, what_to_show in targets:
        print(f"\nProcessing {symbol} - {what_to_show}...")

        # Get last update
        cursor.execute(
            "SELECT last_update FROM last_updates WHERE symbol = ? AND what_to_show = ?",
            (symbol, what_to_show)
        )
        last_row = cursor.fetchone()

        duration_days = 2  # Default
        if last_row and last_row[0]:
            try:
                last_dt = parse(last_row[0])
                if last_dt.tzinfo is None:
                    last_dt = us_east_tz.localize(last_dt)
                else:
                    last_dt = last_dt.astimezone(us_east_tz)

                time_since = current_time - last_dt
                duration_days = max(2, int(time_since.total_seconds() / 86400) + 1)
            except:
                pass

        duration_days = min(duration_days, 30)  # Cap at 30
        print(f"  Last update: {last_row[0] if last_row else 'Never'}")
        print(f"  Fetching: {duration_days} days")

        # Create contract
        if what_to_show == 'HISTORICAL_VOLATILITY':
            contract = Contract(symbol=symbol, secType='IND', exchange='CBOE', currency='USD') if symbol == 'VIX' else Stock(symbol, 'SMART', 'USD')
        elif what_to_show in ('ASK', 'BID'):
            contract = Stock(symbol, 'SMART', 'USD')
        else:
            contract = Stock(symbol, 'SMART', 'USD')

        try:
            # Qualify contract
            qualified = ib.qualifyContracts(contract)
            if not qualified or not qualified[0]:
                print(f"  ✗ Could not qualify contract")
                continue

            contract = qualified[0]

            # Request historical data
            bars = ib.reqHistoricalData(
                contract,
                endDateTime='',
                durationStr=f"{duration_days} D",
                barSizeSetting='1 day',
                whatToShow=what_to_show,
                useRTH=False,
                timeout=60,
                formatDate=1
            )

            if bars:
                print(f"  ✓ Received {len(bars)} bars")

                # Insert into database
                data = [
                    (symbol, what_to_show, bar.date, bar.open, bar.high, bar.low,
                     bar.close, bar.volume, bar.average, bar.barCount, 'STK')
                    for bar in bars
                ]

                cursor.executemany(
                    "INSERT OR REPLACE INTO market_data "
                    "(symbol, what_to_show, date, open, high, low, close, volume, average, barCount, sec_type) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    data
                )
                conn.commit()
                print(f"  ✓ Inserted {len(data)} bars")
            else:
                print(f"  ✗ No bars received")

        except Exception as e:
            print(f"  ✗ Error: {e}")

    conn.close()
    print("\n" + "=" * 70)
    print("Quick fetch complete!")

finally:
    ib.disconnect()
