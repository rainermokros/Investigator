
import numpy as np
import pandas as pd
import sqlite3
from pandas.api.types import is_datetime64_any_dtype as is_datetime

def calculate_targets():
    """
    Connects to the database, fetches the market data, and calculates the target columns.
    """
    query = """
    SELECT date, high, low, open
    FROM market_data
    WHERE symbol = 'QQQ'
      AND what_to_show = 'TRADES'
      AND close IS NOT NULL
    ORDER BY date
    """
    conn = sqlite3.connect('/home/bigballs/project/bot/db/sentiment_data.db')
    df = pd.read_sql_query(query, conn)
    conn.close()

    if df.empty:
        print("No data returned from the database.")
        return

    # Convert 'date' column to datetime if it's not already
    if not is_datetime(df['date']):
        df['date'] = pd.to_datetime(df['date'])

    results = []
    for i in range(len(df)):
        current_date = df['date'].iloc[i]
        open_price = df['open'].iloc[i]
        
        # Define the 24-day window
        window_end_date = current_date + pd.Timedelta(days=24)
        
        # Filter the DataFrame for the window
        window_df = df[(df['date'] > current_date) & (df['date'] <= window_end_date)]
        
        if window_df.empty:
            continue

        # Find the max high and min low in the window
        max_high = window_df['high'].max()
        min_low = window_df['low'].min()

        # Calculate target percentages
        target_high = (max_high - open_price) / open_price
        target_low = (min_low - open_price) / open_price

        # Find when the max high and min low occurred
        time_of_max_high = window_df.loc[window_df['high'].idxmax(), 'date']
        time_of_min_low = window_df.loc[window_df['low'].idxmin(), 'date']

        # Determine the event target
        target_event = 1 if time_of_max_high < time_of_min_low else 0
        
        results.append({
            'date': current_date,
            'symbol': 'QQQ',
            'target_high': target_high,
            'target_low': target_low,
            'target_event': target_event
        })

    result_df = pd.DataFrame(results)

    print("Calculation Results:")
    print(result_df.head())

    # Save the results to the database
    conn = sqlite3.connect('/home/bigballs/project/bot/db/sentiment_data.db')
    result_df.to_sql('targets', conn, if_exists='replace', index=False)
    conn.close()
    print("\nResults saved to 'targets' table in the database.")

if __name__ == '__main__':
    calculate_targets()
