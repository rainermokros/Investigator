import pandas as pd
import numpy as np
import sqlite3
import pickle
from tqdm import tqdm
from sklearn.preprocessing import StandardScaler
import os


def prepare_model_data():
    """
    Consolidates data preparation into a single script.
    - MODIFIED: Focuses on predicting targets for a single symbol (QQQ)
      using market-wide aggregated data from all other symbols.
    - Loads targets for QQQ and indicator data from the 'sentiment_data.db' database.
    - For each indicator type (ask, bid, iv, trades, AND HISTORICAL_VOLATILITY), 
      it aggregates the data across ALL symbols to create market-wide average features.
    - Aligns all data to a high-frequency master timeline (from ask_indicators).
    - Creates historical feature windows (192 rows ~ 48 days) from these aggregated features.
    - Performs a chronological train-val-test split (70-15-15).
    - Standardizes numerical features using a scaler fitted only on the training data.
    - Saves the final processed data and scaler.
    """
    db_path = '/home/bigballs/project/bot/db/sentiment_data.db'
    TARGET_SYMBOL = 'QQQ'
    history_rows = 192  # Increased to 192 to cover ~48 days at 4 rows/day
    
    print("Connecting to database...")
    try:
        conn = sqlite3.connect(db_path)
        
        # --- 1. Load Targets for the specified symbol ---
        targets_query = f"SELECT * FROM targets WHERE symbol = '{TARGET_SYMBOL}'"
        targets_df = pd.read_sql_query(targets_query, conn, parse_dates=['date'])
        if targets_df.empty:
            print(f"No targets found for symbol '{TARGET_SYMBOL}'. Aborting.")
            conn.close()
            return
    except Exception as e:
        print(f"Failed to load initial data from database: {e}")
        conn.close()
        return

    targets_df = targets_df.sort_values(by='date').reset_index(drop=True)
    targets_df.replace([np.inf, -np.inf], np.nan, inplace=True)
    initial_target_count = len(targets_df)
    targets_df.dropna(inplace=True)
    print(f"Loaded {len(targets_df)} targets for symbol '{TARGET_SYMBOL}' (out of {initial_target_count} initial).")

    # --- 2. Establish Master Timeline ---
    # We use 'ask_indicators' as the reference for the high-frequency timeline
    print("Establishing master timeline from 'ask_indicators'...")
    try:
        master_timeline_df = pd.read_sql_query("SELECT DISTINCT date FROM ask_indicators ORDER BY date", conn, parse_dates=['date'])
        master_index = pd.DatetimeIndex(master_timeline_df['date']).sort_values().unique()
        print(f"Master timeline has {len(master_index)} points.")
    except Exception as e:
        print(f"Could not load master timeline. Error: {e}")
        conn.close()
        return

    # Define the views/sources to process
    # We treat HISTORICAL_VOLATILITY as a special case source
    sources = [
        {'name': 'ask_indicators', 'type': 'view', 'query': "SELECT * FROM ask_indicators"},
        {'name': 'bid_indicators', 'type': 'view', 'query': "SELECT * FROM bid_indicators"},
        {'name': 'iv_indicators', 'type': 'view', 'query': "SELECT * FROM iv_indicators"},
        {'name': 'trades_indicators', 'type': 'view', 'query': "SELECT * FROM trades_indicators"},
        {'name': 'historical_volatility', 'type': 'table', 'query': "SELECT date, symbol, close, high, low, open FROM market_data WHERE what_to_show = 'HISTORICAL_VOLATILITY'"}
    ]
    
    # --- 3. Process Each Feature Set ---
    for source in sources:
        source_name = source['name']
        print(f"\n----- Processing source: {source_name} ----- ")
        
        try:
            indicator_df = pd.read_sql_query(source['query'], conn, parse_dates=['date'])
        except Exception as e:
            print(f"Could not load source '{source_name}'. Skipping. Error: {e}")
            continue

        if indicator_df.empty:
            print(f"Source '{source_name}' is empty. Skipping.")
            continue

        # Aggregate across symbols
        numerical_cols = [col for col in indicator_df.columns if col not in ['date', 'symbol', 'what_to_show']]
        if not numerical_cols:
            print(f"No numerical columns found in '{source_name}'. Skipping.")
            continue
        
        # Group by date and mean
        aggregated_df = indicator_df.groupby('date')[numerical_cols].mean().sort_index()
        print(f"  - Aggregated {len(indicator_df['symbol'].unique())} symbols.")

        # --- ALIGNMENT ---
        # Reindex to master timeline and forward fill (crucial for daily volatility)
        # We also backfill a bit to handle start of data, but ffill is main goal for lower freq
        aligned_df = aggregated_df.reindex(master_index, method='ffill')
        
        # Handle any remaining NaNs (e.g., if master index starts before data)
        aligned_df.fillna(method='bfill', inplace=True)
        aligned_df.fillna(0, inplace=True) # Final fallback

        print(f"  - Aligned to master timeline. Shape: {aligned_df.shape}")

        data_list = []
        # Create a feature window for each target row
        for i in tqdm(range(len(targets_df)), desc=f"Generating windows for {source_name}"):
            target_row = targets_df.iloc[i]
            target_date = target_row['date']

            # Find the end of the historical window in our ALIGNED data
            # We use searchsorted on the master index
            end_pos = aligned_df.index.searchsorted(target_date, side='right')
            
            # Ensure we have enough history
            if end_pos < history_rows:
                continue

            start_pos = end_pos - history_rows
            historical_window = aligned_df.iloc[start_pos:end_pos]
            
            # Skip samples with incorrect length (shouldn't happen with logic above but safety check)
            if len(historical_window) != history_rows:
                continue
                
            # Check for infs
            if np.isinf(historical_window.values).any():
                continue

            feature_matrix = historical_window.to_numpy()
            target_values = target_row.drop(['date', 'symbol']).to_numpy()
            
            data_list.append({
                'features': feature_matrix,
                'targets': target_values
            })

        if not data_list:
            print(f"No feature sets could be generated for {source_name}.")
            continue
        
        print(f"Generated {len(data_list)} valid feature-target pairs.")

        # --- 4. Split, Scale, and Save ---
        X_numeric = np.array([item['features'] for item in data_list]).astype(np.float32)
        y = np.array([item['targets'] for item in data_list], dtype=np.float32)

        # Chronological split
        n_samples = len(X_numeric)
        train_end = int(n_samples * 0.7)
        val_end = int(n_samples * 0.85)

        X_train_num, X_val_num, X_test_num = X_numeric[:train_end], X_numeric[train_end:val_end], X_numeric[val_end:]
        y_train, y_val, y_test = y[:train_end], y[train_end:val_end], y[val_end:]
        
        print(f"  - Train set: {len(X_train_num)}, Val set: {len(X_val_num)}, Test set: {len(X_test_num)}")

        # Standardize numerical features
        if len(X_train_num) > 0:
            n_features = X_train_num.shape[2]
            scaler = StandardScaler()
            
            scaler.fit(X_train_num.reshape(-1, n_features))

            X_train_scaled = scaler.transform(X_train_num.reshape(-1, n_features)).reshape(X_train_num.shape)
            X_val_scaled = scaler.transform(X_val_num.reshape(-1, n_features)).reshape(X_val_num.shape)
            X_test_scaled = scaler.transform(X_test_num.reshape(-1, n_features)).reshape(X_test_num.shape)
            
            base_name = source_name.replace('_indicators', '')
            
            scaler_filename = f"scaler_{base_name}.pkl"
            with open(scaler_filename, 'wb') as f:
                pickle.dump(scaler, f)
            print(f"  - Scaler saved to {scaler_filename}")

            processed_filename = f"processed_with_embedding_{base_name}.npz"
            np.savez_compressed(
                processed_filename,
                X_train_numeric=X_train_scaled,
                y_train=y_train,
                X_val_numeric=X_val_scaled,
                y_val=y_val,
                X_test_numeric=X_test_scaled,
                y_test=y_test
            )
            print(f"  - Processed data saved to {processed_filename}")
        else:
            print("  - No training data available, skipping scaling and saving.")

    conn.close()
    print("\nData preparation complete.")

if __name__ == '__main__':
    prepare_model_data()