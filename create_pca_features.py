
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA

if __name__ == '__main__':
    # --- 1. Load Data ---
    print("Loading data...")
    try:
        df_regression = pd.read_parquet('final_features_regression.parquet')
        df_classification = pd.read_parquet('features_correlated_removed.parquet')
    except Exception as e:
        print(f"Error loading data: {e}")
        exit()

    # --- 2. Filter Columns ---
    print("Filtering columns...")
    
    # Get the feature columns from the classification dataset
    classification_features = df_classification.drop(columns=['target_event']).columns.tolist()
    
    # Find the common features in the regression dataset
    common_features = [col for col in classification_features if col in df_regression.columns]
    
    # Separate features and target from the regression dataset
    target = df_regression['target_high']
    features = df_regression[common_features]

    # --- 3. Apply PCA ---
    print("Applying PCA...")
    # Impute missing values
    from sklearn.impute import SimpleImputer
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
    df_pca['target_high'] = target.values

    # --- 5. Save New DataFrame ---
    print("Saving new DataFrame to 'pca_features_regression.parquet'...")
    df_pca.to_parquet('pca_features_regression.parquet')
    print("Save complete.")
