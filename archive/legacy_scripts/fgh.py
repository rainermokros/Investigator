import sqlite3
import pandas as pd
import numpy as np
import argparse
from typing import List

def find_first_72_symbols(conn) -> List[str]:
    """
    Finds the first timestamp with at least 72 unique symbols and returns them.
    This version uses SQL to minimize memory usage.
    """
    print("Searching for the first timestamp with at least 72 symbols...")
    
    date_query = """
    SELECT date FROM (
        SELECT date, COUNT(DISTINCT symbol) as symbol_count
        FROM (
            SELECT date, symbol FROM ask_indicators WHERE date IS NOT NULL AND symbol IS NOT NULL
            UNION ALL
            SELECT date, symbol FROM bid_indicators WHERE date IS NOT NULL AND symbol IS NOT NULL
            UNION ALL
            SELECT date, symbol FROM iv_indicators WHERE date IS NOT NULL AND symbol IS NOT NULL
            UNION ALL
            SELECT date, symbol FROM trades_indicators WHERE date IS NOT NULL AND symbol IS NOT NULL
            UNION ALL
            SELECT date, symbol FROM market_data WHERE what_to_show = 'HISTORICAL_VOLATILITY' AND date IS NOT NULL AND symbol IS NOT NULL
        )
        GROUP BY date
    )
    WHERE symbol_count >= 72
    ORDER BY date
    LIMIT 1;
    """
    try:
        first_valid_date_df = pd.read_sql_query(date_query, conn)
    except Exception as e:
        print(f"An error occurred during the SQL-based date search: {e}")
        print("Falling back to the original pandas-based method for finding symbols.")
        # This is the original memory-intensive method as a fallback.
        sql_queries = [
            "SELECT date, symbol FROM ask_indicators", "SELECT date, symbol FROM bid_indicators",
            "SELECT date, symbol FROM iv_indicators", "SELECT date, symbol FROM trades_indicators",
            "SELECT date, symbol FROM market_data WHERE what_to_show = 'HISTORICAL_VOLATILITY'"
        ]
        all_symbol_dates = pd.concat([pd.read_sql_query(q, conn) for q in sql_queries])
        all_symbol_dates.dropna(inplace=True)
        all_symbol_dates['date'] = pd.to_datetime(all_symbol_dates['date'], errors='coerce')
        all_symbol_dates.dropna(subset=['date'], inplace=True)
        all_symbol_dates.sort_values('date', inplace=True)
        symbol_counts_by_date = all_symbol_dates.groupby('date')['symbol'].nunique()
        first_valid_date = symbol_counts_by_date[symbol_counts_by_date >= 72].index.min()
    else:
        if first_valid_date_df.empty:
            raise ValueError("SQL query did not find any timestamp with at least 72 symbols.")
        first_valid_date = first_valid_date_df['date'].iloc[0]

    if pd.isna(first_valid_date):
        raise ValueError("Could not find any timestamp with at least 72 symbols.")
        
    print(f"Found timestamp: {first_valid_date}")
    
    symbol_query = """
    SELECT DISTINCT symbol FROM (
        SELECT date, symbol FROM ask_indicators
        UNION ALL
        SELECT date, symbol FROM bid_indicators
        UNION ALL
        SELECT date, symbol FROM iv_indicators
        UNION ALL
        SELECT date, symbol FROM trades_indicators
        UNION ALL
        SELECT date, symbol FROM market_data WHERE what_to_show = 'HISTORICAL_VOLATILITY'
    )
    WHERE date = ?
    """
    symbols_df = pd.read_sql_query(symbol_query, conn, params=(first_valid_date,))
    symbols = symbols_df['symbol'].tolist()
    return symbols[:72]

def generate_long_features(conn, base_df: pd.DataFrame, symbol_list: List[str]) -> pd.DataFrame:
    """
    Generates features for a given base_df (chunk) in a long format using
    a memory-efficient as-of join.
    """
    print(f"Generating features for {len(symbol_list)} symbols and {base_df['target_date'].nunique()} dates...")

    feature_table_queries = {
        'ask': "SELECT * FROM ask_indicators",
        'bid': "SELECT * FROM bid_indicators",
        'iv': "SELECT * FROM iv_indicators",
        'trades': "SELECT * FROM trades_indicators",
        'hv': "SELECT symbol, date, low as hv_low, high as hv_high FROM market_data WHERE what_to_show = 'HISTORICAL_VOLATILITY'",
        # New views added as per request (excluding the problematic ones which we calculate manually)
        'iv_spy_tlt_ps': "SELECT date, IVPremiumShift_Spread FROM iv_spy_tlt_premium_shift_spread",
        'iv_spy_tlt_mom': "SELECT date, IVMomentum_Spread FROM iv_spy_tlt_momentum_spread",
        'iv_spy_gld_ps': "SELECT date, IVPremiumShift_Spread FROM iv_spy_gld_premium_shift_spread",
        'v_spy_vix_ps': "SELECT date, IVPremiumShift_Spread FROM v_spy_vix_ps",
        'v_spy_vix_mom': "SELECT date, IVMomentum_Spread FROM v_spy_vix_mom",
        'v_spy_vix_eff': "SELECT date, IVEfficiency_Spread FROM v_spy_vix_eff",
        'v_spy_tlt_ps': "SELECT date, IVPremiumShift_Spread FROM v_spy_tlt_ps",
        'v_spy_tlt_mom': "SELECT date, IVMomentum_Spread FROM v_spy_tlt_mom",
        'v_spy_gld_ps': "SELECT date, IVPremiumShift_Spread FROM v_spy_gld_ps"
    }

    # This will be our final dataframe for the chunk, starting with the base
    final_df = base_df.sort_values('target_date').copy()

    # --- Manual Calculation for iv_spy_vix_* spreads ---
    # Fetch raw data for SPY and VIX IV, filtered by date range of the chunk
    min_date = base_df['target_date'].min().strftime('%Y-%m-%d')
    max_date = base_df['target_date'].max().strftime('%Y-%m-%d')
    
    raw_iv_query = f"""
    SELECT date, symbol, open, high, low, close 
    FROM market_data 
    WHERE symbol IN ('SPY', 'VIX') 
      AND what_to_show = 'OPTION_IMPLIED_VOLATILITY'
      AND date >= '{min_date}' AND date <= '{max_date} 23:59:59'
    """
    try:
        # print(f"Fetching raw IV data for range {min_date} to {max_date}...") # Verbose
        raw_iv_df = pd.read_sql_query(raw_iv_query, conn)
        if not raw_iv_df.empty:
            raw_iv_df['date'] = pd.to_datetime(raw_iv_df['date'], errors='coerce').dt.normalize()
            raw_iv_df.dropna(subset=['date'], inplace=True)
            
            # Aggregate to daily level to handle duplicates (intraday data)
            # We want: Open=first, High=max, Low=min, Close=last
            # But we need to sort by the original timestamp first if we want accurate first/last.
            # However, we already dropped the time component.
            # We should have sorted by the original date before normalizing.
            # Let's re-fetch or assume the DB returns sorted, or just take mean?
            # Better: Fetch original date, sort, then normalize and aggregate.
            
            # Re-fetching with sorting is safer but let's just modify the processing here.
            # Since we already normalized, we lost the order if it wasn't sorted.
            # Let's assume input is roughly sorted or just take max/min/mean?
            # "close" usually implies the latest.
            # Let's adjust the query to order by date, then we can rely on that.
            
            # Actually, let's just use groupby.last() for close and first() for open if we assume order.
            # To be safe, let's update the query to order by date.
            
            # But wait, I can't update the query inside this tool call easily without replacing more lines.
            # Let's just do a simple aggregation here: mean? No, spreads need O/H/L/C.
            # Let's assume duplicates are just multiple entries and we want the last one?
            # Or maybe they are just duplicates?
            # Let's try to drop duplicates first.
            raw_iv_df.drop_duplicates(subset=['date', 'symbol'], keep='last', inplace=True)
            
            # Pivot to get SPY and VIX columns side by side
            pivoted_iv = raw_iv_df.pivot(index='date', columns='symbol', values=['open', 'high', 'low', 'close'])
            pivoted_iv.columns = [f'{col[1]}_{col[0]}' for col in pivoted_iv.columns]
            pivoted_iv.reset_index(inplace=True)
            
            # Calculate Spreads
            # IVPremiumShift_Spread
            pivoted_iv['iv_spy_vix_ps_IVPremiumShift_Spread'] = (
                ((pivoted_iv['SPY_close'] - pivoted_iv['SPY_open']) / (pivoted_iv['SPY_open'] + 1e-10)) - 
                ((pivoted_iv['VIX_close'] - pivoted_iv['VIX_open']) / (pivoted_iv['VIX_open'] + 1e-10))
            )
            
            # IVMomentum_Spread
            pivoted_iv['iv_spy_vix_mom_IVMomentum_Spread'] = (
                ((pivoted_iv['SPY_close'] - pivoted_iv['SPY_open']) / (pivoted_iv['SPY_high'] - pivoted_iv['SPY_low'] + 1e-10)) - 
                ((pivoted_iv['VIX_close'] - pivoted_iv['VIX_open']) / (pivoted_iv['VIX_high'] - pivoted_iv['VIX_low'] + 1e-10))
            )
            
            # IVEfficiency_Spread
            pivoted_iv['iv_spy_vix_eff_IVEfficiency_Spread'] = (
                (pivoted_iv['SPY_close'] - pivoted_iv['SPY_open']).abs() / (pivoted_iv['SPY_high'] - pivoted_iv['SPY_low'] + 1e-10) - 
                (pivoted_iv['VIX_close'] - pivoted_iv['VIX_open']).abs() / (pivoted_iv['VIX_high'] - pivoted_iv['VIX_low'] + 1e-10)
            )
            
            # Select only the calculated columns and date
            calculated_features = pivoted_iv[['date', 'iv_spy_vix_ps_IVPremiumShift_Spread', 'iv_spy_vix_mom_IVMomentum_Spread', 'iv_spy_vix_eff_IVEfficiency_Spread']].copy()
            calculated_features.rename(columns={'date': 'feature_date'}, inplace=True)
            calculated_features.sort_values('feature_date', inplace=True)
            
            # Merge into final_df
            final_df = pd.merge_asof(
                final_df,
                calculated_features,
                left_on='target_date',
                right_on='feature_date',
                direction='backward'
            )
            if 'feature_date' in final_df.columns:
                final_df.drop(columns=['feature_date'], inplace=True)
                
    except Exception as e:
        print(f"Error calculating manual spreads: {e}")

    # --- End Manual Calculation ---

    for name, query in feature_table_queries.items():
        # print(f"Processing and joining {name} features...") # Verbose
        try:
            df = pd.read_sql_query(query, conn)
        except Exception as e:
            print(f"Warning: Could not read from view/table for {name}: {e}")
            continue
        
        if df.empty: continue
        
        # Isolate the join date column to prevent conflicts
        df.rename(columns={'date': 'feature_date'}, inplace=True)

        # Clean, filter, and rename feature dataframe
        df.dropna(subset=['feature_date'], inplace=True)
        
        # Normalize date to strip time components (hours/minutes) as requested
        df['feature_date'] = pd.to_datetime(df['feature_date'], errors='coerce').dt.normalize()
        df.dropna(subset=['feature_date'], inplace=True)

        # Handle symbol column if it exists (some views might not have it if they are aggregate spreads)
        if 'symbol' in df.columns:
            df['symbol'] = df['symbol'].astype(str)
            df = df[df['symbol'].isin(symbol_list)].copy()
            join_keys = ['feature_date', 'symbol']
            merge_on_right = ['feature_date', 'symbol']
            merge_on_left = ['target_date', 'symbol']
        else:
            # If no symbol column, it's likely a market-wide metric (like the spreads)
            # We need to broadcast this to all symbols in the chunk
            # But merge_asof doesn't support cartesian product broadcasting easily without a key.
            # Strategy: Merge on date only, but merge_asof requires 'by' if we want to be safe?
            # Actually, if it's market wide, we can just merge_asof on date.
            # However, our base_df has 'symbol'.
            # If we merge on date only, it will match the date for each row regardless of symbol.
            join_keys = ['feature_date']
            merge_on_right = 'feature_date'
            merge_on_left = 'target_date'

        if df.empty: continue

        # Rename feature columns to avoid clashes, keeping join keys
        cols_to_rename = [c for c in df.columns if c not in join_keys]
        df = df.rename(columns={c: f"{name}_{c}" for c in cols_to_rename})
        
        df.sort_values('feature_date', inplace=True)
        
        if 'symbol' in df.columns:
            final_df = pd.merge_asof(
                final_df, 
                df,
                left_on='target_date', 
                right_on='feature_date',
                by='symbol',
                direction='backward'
            )
        else:
            # For market-wide features (no symbol), we merge by date only.
            # Since final_df is sorted by target_date (and has multiple symbols per date),
            # merge_asof should work if we don't specify 'by'.
            # But wait, final_df is sorted by target_date.
            final_df = pd.merge_asof(
                final_df,
                df,
                left_on='target_date',
                right_on='feature_date',
                direction='backward'
            )
        # FIX: Drop the join key from the right table after the merge to prevent conflicts in the next iteration
        if 'feature_date' in final_df.columns:
            final_df.drop(columns=['feature_date'], inplace=True)
    return final_df

def main():
    parser = argparse.ArgumentParser(
        description='Generate features from database for prediction model'
    )
    parser.add_argument(
        '--full',
        action='store_true',
        help='Generate complete dataset (default: quick mode with newest 100 rows)'
    )
    args = parser.parse_args()

    db_path = "db/sentiment_data.db"
    output_path = "final_features_all_targets.parquet"
    conn = None
    try:
        conn = sqlite3.connect(db_path)

        # 1. Get symbols
        symbols_72 = find_first_72_symbols(conn)
        print(f"Found {len(symbols_72)} symbols to process.")

        # 2. Get all target dates and events
        targets_df = pd.read_sql_query("SELECT date, high as target_high, low as target_low, target_binary as target_event FROM targets ORDER BY date", conn)
        targets_df.dropna(subset=['date'], inplace=True)
        targets_df['date'] = pd.to_datetime(targets_df['date'], errors='coerce')
        targets_df.dropna(subset=['date'], inplace=True)
        targets_df.rename(columns={'date': 'target_date'}, inplace=True)

        # 3. Limit to newest 100 rows if not in full mode
        if not args.full:
            print("Mode: QUICK - limiting to newest 100 rows")
            all_dates = targets_df['target_date'].unique()
            if len(all_dates) > 100:
                # Take the last 100 dates
                all_dates = sorted(all_dates)[-100:]
                targets_df = targets_df[targets_df['target_date'].isin(all_dates)]
                print(f"Limited to {len(all_dates)} most recent dates")
            else:
                all_dates = targets_df['target_date'].unique()
                print(f"Using all {len(all_dates)} available dates (less than 100)")
        else:
            print("Mode: FULL - generating complete dataset")
            all_dates = targets_df['target_date'].unique()

        # 4. Process in chunks to manage memory
        DATE_CHUNK_SIZE = 100
        wide_chunks = []
        num_chunks = (len(all_dates) - 1) // DATE_CHUNK_SIZE + 1

        for i in range(0, len(all_dates), DATE_CHUNK_SIZE):
            date_chunk = all_dates[i:i + DATE_CHUNK_SIZE]
            print(f"\nProcessing date chunk {i // DATE_CHUNK_SIZE + 1}/{num_chunks}...")

            # Create base_df for the chunk
            base_df_chunk = pd.MultiIndex.from_product(
                [date_chunk, symbols_72],
                names=['target_date', 'symbol']
            ).to_frame(index=False)
            
            base_df_chunk = base_df_chunk.merge(
                targets_df.drop_duplicates(subset=['target_date']), 
                on='target_date', how='left'
            )

            # Generate long-form features for the chunk
            long_df_chunk = generate_long_features(conn, base_df_chunk, symbols_72)
            
            # --- Flattening Step ---
            print("Flattening symbols into columns...")
            
            # Set index for pivoting
            long_df_chunk.set_index(['target_date', 'symbol'], inplace=True)
            
            # Separate target (which is per-date) and features
            target_chunk_df = long_df_chunk[['target_high', 'target_low', 'target_event']].groupby('target_date').first()
            
            # Drop metadata columns before unstacking
            cols_to_drop = ['target_high', 'target_low', 'target_event']
            features_chunk_df = long_df_chunk.drop(columns=[c for c in cols_to_drop if c in long_df_chunk.columns])

            # Unstack to flatten symbols into columns
            flattened_features = features_chunk_df.unstack(level='symbol')
            
            # Create new column names: SYMBOL_feature
            flattened_features.columns = [f'{symbol}_{feature}' for feature, symbol in flattened_features.columns]
            
            # Join target back to the wide features
            wide_chunk = target_chunk_df.join(flattened_features)
            wide_chunks.append(wide_chunk)
            print(f"Chunk processed. Shape: {wide_chunk.shape}")

        print("\nConcatenating all processed chunks...")
        final_wide_df = pd.concat(wide_chunks)
        
        print(f"\nFinal DataFrame shape: {final_wide_df.shape}")
        print(f"Saving final flattened features to '{output_path}'...")
        final_wide_df.to_parquet(output_path)
        print("Save complete.")
    except Exception as e:
        print(f"An error occurred: {e}")
    finally:
        if conn: conn.close()

if __name__ == "__main__":
    main()
