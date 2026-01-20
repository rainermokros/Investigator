import pandas as pd
import pyarrow.parquet as pq
from datetime import datetime
import os
from database import DatabaseManager
from dataprep import DataPrep

def load_historical_data_from_parquet(db_manager: DatabaseManager, 
                                      data_prep: DataPrep,
                                      file_path: str, 
                                      symbol: str, 
                                      bar_type: str, 
                                      what_to_show: str):
    """
    Loads historical data from a Parquet file, saves it to the database,
    and calculates/saves IV indicators if applicable.
    """
    try:
        if not os.path.exists(file_path):
            print(f"Error: Parquet file not found at {file_path}")
            return

        df = pq.read_table(file_path).to_pandas()
        
        if df.empty:
            print(f"Warning: Parquet file {file_path} is empty.")
            return

        if 'date' in df.columns:
            df['date'] = pd.to_datetime(df['date'])
#            df.set_index('date', inplace=True)
        elif not isinstance(df.index, pd.DatetimeIndex):
            print(f"Warning: 'date' column not found and index is not a DatetimeIndex in {file_path}. Skipping.")
            return
        else:
            df = df.reset_index()

        # Save raw historical data
        db_manager.save_historical_data(symbol, what_to_show, df)

        if not df.empty:
            db_manager.set_last_update(symbol, what_to_show, df['data'].max())

        print(f"Successfully loaded historical data from {file_path} for {symbol} ({what_to_show}).")
    except Exception as e:
        print(f"Error loading data file from {file_path}: {e}")


if __name__ == "__main__":
    db_manager = DatabaseManager()
    db_manager.initialize_default_configs()

    print("Starting database preloading...")

    try:
        data_prep = DataPrep()
    except ImportError:
        print("Could not import DataPrep. Make sure dataprep.py is in the same directory.")
        exit()

    base_path = '/home/bigballs/project/ulty/market_data'
    
    files_config = [
        ('BTC', '4 hours', 'AGGTRADES'),
        ('BTC', '4 hours', 'ASK'),
        ('BTC', '4 hours', 'BID'),
        ('GC', '4 hours', 'ASK'),
        ('GC', '4 hours', 'BID'),
        ('GC', '4 hours', 'HISTORICAL_VOLATILITY'),
        ('GC', '4 hours', 'MIDPOINT'),
        ('GC', '4 hours', 'OPTION_IMPLIED_VOLATILITY'),
        ('GC', '4 hours', 'TRADES'),
        ('GLD', '4 hours', 'ASK'),
        ('GLD', '4 hours', 'BID'),
        ('GLD', '4 hours', 'HISTORICAL_VOLATILITY'),
        ('GLD', '4 hours', 'OPTION_IMPLIED_VOLATILITY'),
        ('GLD', '4 hours', 'TRADES'),
        ('SPY', '4 hours', 'ASK'),
        ('SPY', '4 hours', 'BID'),
        ('SPY', '4 hours', 'HISTORICAL_VOLATILITY'),
        ('SPY', '4 hours', 'OPTION_IMPLIED_VOLATILITY'),
        ('SPY', '4 hours', 'TRADES'),
        ('TLT', '4 hours', 'ASK'),
        ('TLT', '4 hours', 'BID'),
        ('TLT', '4 hours', 'HISTORICAL_VOLATILITY'),
        ('TLT', '4 hours', 'OPTION_IMPLIED_VOLATILITY'),
        ('TLT', '4 hours', 'TRADES'),
        ('QQQ', '30 mins', 'ASK'),
        ('QQQ', '30 mins', 'BID'),
        ('QQQ', '30 mins', 'HISTORICAL_VOLATILITY'),
        ('QQQ', '30 mins', 'OPTION_IMPLIED_VOLATILITY'),
        ('QQQ', '30 mins', 'TRADES'),
        ('VIX', '4 hours', 'ASK'),
        ('VIX', '4 hours', 'BID'),
        ('VIX', '4 hours', 'HISTORICAL_VOLATILITY'),
        ('VIX', '4 hours', 'OPTION_IMPLIED_VOLATILITY'),
        ('VIX', '4 hours', 'TRADES'),
    ]

    for symbol, bar_size, what_to_show in files_config:
        bar_size_fname = bar_size.replace(' ', '_')
        file_name = f"{symbol}_{what_to_show}_{bar_size_fname}.parquet"
        file_path = os.path.join(base_path, file_name)

        load_historical_data_from_parquet(
            db_manager=db_manager,
            data_prep=data_prep,
            file_path=file_path,
            symbol=symbol,
            bar_type=bar_size,
            what_to_show=what_to_show
        )

    print("Database preloading script finished.")
