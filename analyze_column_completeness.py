import pandas as pd
import numpy as np

def main():
    """
    This script analyzes the per-column NaN distribution to understand
    feature completeness.
    """
    input_path = 'final_features_flattened.parquet'
    print(f"Analyzing column completeness from '{input_path}'...")
    
    try:
        df = pd.read_parquet(input_path)
        
        if 'target_event' not in df.columns:
            raise ValueError(f"'target_event' column not found in {input_path}.")
        
        X = df.drop(columns='target_event')
        
        print("\n--- Column NaN Percentage Analysis ---")
        
        # Calculate NaN percentage per column
        nan_pct = X.isnull().mean() * 100
        
        # Define bins for the report
        bins = {
            "100% full (0% NaN)": (nan_pct == 0),
            "99-100% full (<1% NaN)": (nan_pct > 0) & (nan_pct < 1),
            "95-99% full (1-5% NaN)": (nan_pct >= 1) & (nan_pct < 5),
            "90-95% full (5-10% NaN)": (nan_pct >= 5) & (nan_pct < 10),
            "50-90% full (10-50% NaN)": (nan_pct >= 10) & (nan_pct < 50),
            "<50% full (>=50% NaN)": (nan_pct >= 50)
        }
        
        total_cols = len(nan_pct)
        print(f"Total feature columns analyzed: {total_cols}\n")
        
        print("Status of column completeness:")
        for name, mask in bins.items():
            count = mask.sum()
            if total_cols > 0:
                percentage_of_total = (count / total_cols) * 100
                print(f"- {name}: {count} columns ({percentage_of_total:.2f}%)")
            else:
                print(f"- {name}: 0 columns (0.00%)")
            
    except FileNotFoundError:
        print(f"Error: Input file not found at '{input_path}'. Please ensure the previous script has run successfully.")
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    main()
