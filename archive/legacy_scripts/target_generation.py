import pandas as pd
from datetime import timedelta
from database import DatabaseManager
from datetime import time
import pandas_market_calendars as mcal

def trading_index(df: pd.DataFrame) -> pd.DatetimeIndex:
    nyse = mcal.get_calendar('NYSE')

    # 2. Get the min and max dates (as naive dates for schedule)
    start = df.index.min().tz_localize(None).normalize()
    end = df.index.max().tz_localize(None).normalize()

    # 3. Get trading schedule (includes early closes)
    schedule = nyse.schedule(start_date=start, end_date=end)
    # Convert individual columns
    schedule['market_open'] = schedule['market_open'].dt.tz_convert('US/Eastern')
    schedule['market_close'] = schedule['market_close'].dt.tz_convert('US/Eastern')

    # Build full list of trading minutes (including exact open)
    trading_minutes_list = []

    for _, row in schedule.iterrows():
        open_time = row['market_open']
        close_time = row['market_close']
            
        # Generate minutes from open (inclusive) to close (exclusive)
        # Use your desired frequency — e.g., '30T' for 30-min bars
        day_minutes = pd.date_range(
            start=open_time,
            end=close_time,
            freq='30 min',          # ⬅️ adjust as needed: '1T', '5T', '30T', etc.
            inclusive='left'     # excludes close_time (NYSE closes at 16:00, so 16:00 not included)
        )
        trading_minutes_list.append(day_minutes)

    # Combine all days
    if trading_minutes_list:
        all_trading_minutes = pd.DatetimeIndex(
            pd.concat([pd.Series(idx) for idx in trading_minutes_list]),
            tz='US/Eastern'
        ).sort_values()
        all_trading_minutes = pd.DatetimeIndex(all_trading_minutes.to_series().apply(lambda x: x.replace(tzinfo=None)))
    else:
        all_trading_minutes = pd.DatetimeIndex([])

    return all_trading_minutes
       

def generate_targets_and_features():
    db_manager = DatabaseManager()

    # 1. Load data
    symbol = 'ULTY'
    what_to_show = 'TRADES'
    df = db_manager.load_historical_data(symbol, what_to_show)

    if df.empty:
        print(f"No data found for {symbol} {what_to_show}.")
        return

    # Data from DB is naive, assume UTC and convert to market time.
    if df.index.tz is None:
        df.index = df.index.tz_localize('US/Eastern')

    df.sort_index(inplace=True)

    # Filter for trading hours.
#    df = df.loc[df.index.intersection(trading_index(df))]

    if df.empty:
        print(f"No data found for {symbol} {what_to_show} within trading hours.")
        return

    # Calculate trading index once
    all_trading_minutes = trading_index(df)
    # 3. Calculate targets and features
    results = []

    for i in range(len(df) - 2):  # -2 because we need a 3-bar window

        T = df.index[i]

            # Ensure T is timezone-aware
        if T.tzinfo is None:
            raise ValueError("Index must be timezone-aware")
        
        # Check if in Daylight Saving Time (e.g., EDT)
        if T.dst() != timedelta(0):
            # It's EDT (or other DST)
            time_to_subtract = pd.Timedelta(hours=9, minutes=30)
        else:
            # It's Standard Time (e.g., EST)
            time_to_subtract = pd.Timedelta(hours=13, minutes=30)

        # Subtract the time
        T_adjusted = (T - time_to_subtract)

        # --- Feature Engineering ---
        day_of_week = T.dayofweek
        day_of_year = T.dayofyear
        hour = T.hour
        minute = T.minute

        # --- Target Calculation ---
        window_end_T = df.index[i + 2]

        if T.date() != window_end_T.date():
            continue

        open_price_T = df['open'].iloc[i]

        window = df.iloc[i:i + 3]

        max_high_in_window = window['high'].max()
        min_low_in_window = window['low'].min()

        max_profit = max_high_in_window - open_price_T
        max_loss = min_low_in_window - open_price_T

        results.append({
            'symbol': symbol,
            'date': T.replace(tzinfo=None),
            'max_profit': max_profit,
            'max_loss': max_loss,
            'minutes_to_eod': T_adjusted.hour * 60 + T_adjusted.minute,
            'day_of_week': day_of_week,
            'day_of_year': day_of_year,
            'hour': hour,
            'minute': minute
        })

    if not results:
        print("No valid targets could be generated.")
        return

    # 4. Save results to database
    target_df = pd.DataFrame(results)
    print(f"\n\n{target_df.columns}\n\n")

    if target_df.empty:
        print("No valid targets found after filtering by trading hours.")
        return

    # Ensure 'date' column is datetime type before saving

    db_manager.create_target_table()  # Ensure table exists
    db_manager.save_targets(target_df[target_df['date'].isin(all_trading_minutes)])

    print(f"Successfully generated and saved {len(target_df[target_df['date'].isin(all_trading_minutes)])} targets.")

if __name__ == "__main__":
    generate_targets_and_features()