
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.metrics import f1_score, accuracy_score
import lightgbm as lgb
import warnings

# Suppress potential warnings from StandardScaler
warnings.filterwarnings("ignore", category=UserWarning, module='sklearn')

def main():
    """
    Main function to run the full pipeline using a LightGBM classifier.
    """
    input_path = 'features_correlated_removed.parquet'
    n_pca_components = 150
    
    # --- 1. Load Data ---
    print(f"Loading data from '{input_path}'...")
    try:
        df = pd.read_parquet(input_path)
    except FileNotFoundError:
        print(f"Error: Input file not found at '{input_path}'. Please run the analysis script first.")
        return

    # --- 2. Split Data ---
    print("Splitting data into training and testing sets...")
    X = df.drop(columns='target_event')
    y = df['target_event']
    
    # Calculate scale_pos_weight for handling class imbalance
    # scale_pos_weight = count(negative_class) / count(positive_class)
    scale_pos_weight = y.value_counts()[0] / y.value_counts()[1]
    print(f"Calculated scale_pos_weight for class imbalance: {scale_pos_weight:.2f}")

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    
    # --- 3. Pre-processing Pipeline ---
    print("Preprocessing data: Imputing, Scaling, and applying PCA...")
    
    # Impute NaNs (ffill + fill(0))
    X_train.ffill(inplace=True)
    X_train.fillna(0, inplace=True)
    X_test.ffill(inplace=True)
    X_test.fillna(0, inplace=True)
    
    # Scale Features
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    
    # Apply PCA
    pca = PCA(n_components=n_pca_components)
    X_train_pca = pca.fit_transform(X_train_scaled)
    X_test_pca = pca.transform(X_test_scaled)
    print(f"Data transformed by PCA. New feature shape: {X_train_pca.shape}")

    # --- 4. Train LightGBM Model ---
    print("\n--- Training LightGBM Classifier ---")
    
    lgbm = lgb.LGBMClassifier(
        objective='binary',
        scale_pos_weight=scale_pos_weight,
        random_state=42
    )
    
    print("Training model...")
    lgbm.fit(X_train_pca, y_train)
    
    # --- 5. Evaluate the Model ---
    print("\n--- Final Evaluation on Test Set ---")
    
    y_pred = lgbm.predict(X_test_pca)
    
    accuracy = accuracy_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred)
    
    print(f"Test Accuracy: {accuracy:.4f}")
    print(f"Test F1-Score: {f1:.4f}")

if __name__ == "__main__":
    main()
