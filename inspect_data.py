import pandas as pd
import numpy as np

def main():
    """
    This script inspects the feature file for NaN and infinite values
    and provides a summary of their extent.
    """
    input_path = 'final_features_flattened.parquet'
    print(f"Inspecting data from '{input_path}'...")
    
    try:
        df = pd.read_parquet(input_path)
        
        if 'target_event' not in df.columns:
            raise ValueError(f"'target_event' column not found in {input_path}.")
        
        X = df.drop(columns='target_event')
        
        # --- NaN Analysis ---
        print("\n--- NaN Value Analysis ---")
        nan_total_count = X.isnull().sum().sum()
        if nan_total_count == 0:
            print("No NaN values found in features.")
        else:
            total_elements = X.size
            nan_percentage = (nan_total_count / total_elements) * 100
            nan_cols_count = X.isnull().any().sum()
            nan_rows_count = X.isnull().any(axis=1).sum()
            
            print(f"Total NaN values: {nan_total_count}")
            print(f"Percentage of all feature elements that are NaN: {nan_percentage:.4f}%")
            print(f"Number of columns containing at least one NaN: {nan_cols_count} (out of {X.shape[1]})")
            print(f"Number of rows containing at least one NaN: {nan_rows_count} (out of {X.shape[0]})")

        # --- Inf Analysis ---
        print("\n--- Infinite Value Analysis ---")
        # Replace string representations of infinity if they exist
        if X.select_dtypes(include=['object']).shape[1] > 0:
             X = X.replace([np.inf, -np.inf], np.nan) # First convert any true infs
             for col in X.select_dtypes(include=['object']).columns:
                 if 'inf' in col.lower(): # A heuristic for object columns
                      X[col] = pd.to_numeric(X[col], errors='coerce')

        inf_df = X.select_dtypes(include=[np.number])
        inf_total_count = np.isinf(inf_df).sum().sum()
        
        if inf_total_count == 0:
            print("No infinite values found in features.")
        else:
            total_elements = inf_df.size
            inf_percentage = (inf_total_count / total_elements) * 100
            inf_cols_count = np.isinf(inf_df).any().sum()
            inf_rows_count = np.isinf(inf_df).any(axis=1).sum()

            print(f"Total infinite values: {inf_total_count}")
            print(f"Percentage of numeric feature elements that are infinite: {inf_percentage:.4f}%")
            print(f"Number of columns containing infinite values: {inf_cols_count} (out of {inf_df.shape[1]})")
            print(f"Number of rows containing infinite values: {inf_rows_count} (out of {inf_df.shape[0]})")
            
    except FileNotFoundError:
        print(f"Error: Input file not found at '{input_path}'. Please ensure the previous script has run successfully.")
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    main()
