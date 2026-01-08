import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler
import warnings

# Suppress potential warnings from StandardScaler with wide data
warnings.filterwarnings("ignore", category=UserWarning, module='sklearn')

def main():
    """
    This script loads the flattened features, scales them, removes highly
    correlated features, and saves the result.
    """
    input_path = 'final_features_flattened.parquet'
    output_path = 'features_correlated_removed.parquet'
    correlation_threshold = 0.9

    try:
        # 1. Load data
        print(f"Loading data from '{input_path}'...")
        df = pd.read_parquet(input_path)
        print(f"Original DataFrame shape: {df.shape}")

        
        # 2. Separate target and features
        if 'target_event' not in df.columns:
            raise ValueError(f"'target_event' column not found in {input_path}.")
        
        X = df.drop(columns='target_event')
        y = df['target_event']

        # 2.1. Filter columns by NaN percentage (new step)
        print("Filtering columns based on NaN percentage (<1% NaN allowed)...")
        nan_pct = X.isnull().mean()
        cols_to_keep = nan_pct[nan_pct < 0.01].index.tolist() # Keep columns with <1% NaN
        X = X[cols_to_keep]
        print(f"Retained {X.shape[1]} columns after NaN percentage filtering (originally {df.shape[1]-1} features).")

        # Handle potential NaN values using the approved ffill -> fill(0) strategy
        nan_count = X.isnull().sum().sum()
        if nan_count > 0:
            print(f"Found {nan_count} NaN values. Applying forward-fill followed by filling remaining NaNs with 0.")
            X.ffill(inplace=True)
            X.fillna(0, inplace=True)

        # Verify no NaNs remain before scaling
        if X.isnull().sum().sum() > 0:
            raise ValueError("NaN values still exist after imputation. Halting execution.")

        # 3. Scale features (as requested by user)
        print("Scaling features using StandardScaler...")
        scaler = StandardScaler()
        X_scaled = pd.DataFrame(scaler.fit_transform(X), index=X.index, columns=X.columns)
        
        # 4. Calculate Correlation Matrix
        print("Calculating correlation matrix...")
        corr_matrix = X_scaled.corr().abs()
        
        # 5. Identify highly correlated features to remove
        print(f"Identifying features to remove with correlation threshold > {correlation_threshold}...")
        # Select upper triangle of correlation matrix
        upper_tri = corr_matrix.where(np.triu(np.ones(corr_matrix.shape), k=1).astype(bool))
        
        # Find index of feature columns with correlation greater than threshold
        to_drop = [column for column in upper_tri.columns if any(upper_tri[column] > correlation_threshold)]
        print(f"Found {len(to_drop)} features to remove.")
        
        # 6. Filter the DataFrame
        print("Dropping highly correlated features...")
        # Drop columns from the original, unscaled features DataFrame
        X_filtered = X.drop(columns=to_drop)
        
        # 7. Re-combine with target
        final_df = pd.concat([y, X_filtered], axis=1)
        
        print(f"New DataFrame shape: {final_df.shape}")
        
        # 8. Save the result
        print(f"Saving filtered data to '{output_path}'...")
        final_df.to_parquet(output_path)
        print("Save complete.")

    except FileNotFoundError:
        print(f"Error: Input file not found at '{input_path}'. Please ensure 'fgh.py' has been run successfully.")
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    main()