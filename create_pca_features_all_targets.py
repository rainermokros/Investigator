
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer

if __name__ == '__main__':
    # --- 1. Load Data ---
    print("Loading data...")
    try:
        df = pd.read_parquet('final_features_all_targets.parquet')
    except Exception as e:
        print(f"Error loading data: {e}")
        exit()

    # --- 2. Separate Features and Targets ---
    print("Separating features and targets...")
    
    targets = df[['target_high', 'target_low', 'target_event']]
    features = df.drop(columns=['target_high', 'target_low', 'target_event'])

    # --- 3. Apply PCA ---
    print("Applying PCA...")
    # Impute missing values
    imputer = SimpleImputer(strategy='mean')
    features_imputed = imputer.fit_transform(features)

    # Standardize the features before PCA
    scaler = StandardScaler()
    features_scaled = scaler.fit_transform(features_imputed)
    
    # Apply PCA
    pca = PCA(n_components=50)
    features_pca = pca.fit_transform(features_scaled)

    # --- 4. Create New DataFrame ---
    print("Creating new DataFrame with PCA features...")
    df_pca = pd.DataFrame(data=features_pca, columns=[f'PC_{i+1}' for i in range(features_pca.shape[1])])
    
    # Add the target columns to the new DataFrame
    df_pca['target_high'] = targets['target_high'].values
    df_pca['target_low'] = targets['target_low'].values
    df_pca['target_event'] = targets['target_event'].values

    # --- 5. Save New DataFrame ---
    print("Saving new DataFrame to 'pca_features_all_targets.parquet'...")
    df_pca.to_parquet('pca_features_all_targets.parquet')
    print("Save complete.")
