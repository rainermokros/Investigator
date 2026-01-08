import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split, cross_val_score, StratifiedKFold
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.metrics import f1_score, accuracy_score
import lightgbm as lgb
import optuna
import warnings

# Suppress potential warnings
warnings.filterwarnings("ignore", category=UserWarning, module='sklearn')
warnings.filterwarnings("ignore", category=FutureWarning)

def objective(trial, X, y, scale_pos_weight):
    """
    Objective function for Optuna to optimize.
    """
    param = {
        'objective': 'binary',
        'metric': 'binary_logloss',
        'verbosity': -1,
        'boosting_type': 'gbdt',
        'scale_pos_weight': scale_pos_weight,
        'random_state': 42,
        'n_estimators': trial.suggest_int('n_estimators', 100, 1000),
        'learning_rate': trial.suggest_float('learning_rate', 1e-3, 0.1, log=True),
        'num_leaves': trial.suggest_int('num_leaves', 20, 300),
        'max_depth': trial.suggest_int('max_depth', 3, 12),
        'reg_alpha': trial.suggest_float('reg_alpha', 1e-8, 10.0, log=True),
        'reg_lambda': trial.suggest_float('reg_lambda', 1e-8, 10.0, log=True),
    }

    model = lgb.LGBMClassifier(**param)
    
    # Use stratified K-fold for cross-validation to handle imbalance
    cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=42)
    
    # Use F1-score as the metric for optimization
    score = cross_val_score(model, X, y, cv=cv, scoring='f1', n_jobs=-1).mean()
    
    return score

def main():
    """
    Main function to run the full pipeline for tuning and training LightGBM.
    """
    input_path = 'features_correlated_removed.parquet'
    n_pca_components = 150
    N_TRIALS = 50  # Number of optimization trials

    # --- 1. Load and Preprocess Data ---
    print(f"Loading data from '{input_path}'...")
    try:
        df = pd.read_parquet(input_path)
    except FileNotFoundError:
        print(f"Error: Input file not found at '{input_path}'.")
        return

    print("Splitting data...")
    X = df.drop(columns='target_event')
    y = df['target_event']
    
    scale_pos_weight = y.value_counts()[0] / y.value_counts()[1]
    print(f"Calculated scale_pos_weight: {scale_pos_weight:.2f}")

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    
    print("Preprocessing data...")
    X_train.ffill(inplace=True)
    X_train.fillna(0, inplace=True)
    X_test.ffill(inplace=True)
    X_test.fillna(0, inplace=True)
    
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    
    pca = PCA(n_components=n_pca_components)
    X_train_pca = pca.fit_transform(X_train_scaled)
    X_test_pca = pca.transform(X_test_scaled)
    print(f"Data transformed by PCA. Feature shape: {X_train_pca.shape}")

    # --- 2. Hyperparameter Tuning with Optuna ---
    print(f"\n--- Starting Hyperparameter Tuning for LightGBM ({N_TRIALS} trials) ---")
    
    study = optuna.create_study(direction='maximize', study_name='lgbm_f1_tuning')
    # Curry the objective function to pass additional arguments
    func = lambda trial: objective(trial, X_train_pca, y_train, scale_pos_weight)
    
    study.optimize(func, n_trials=N_TRIALS, show_progress_bar=True)
    
    print("\n--- Tuning Complete ---")
    print(f"Best trial F1-score (CV): {study.best_value:.4f}")
    print("Best hyperparameters found:")
    for key, value in study.best_params.items():
        print(f"- {key}: {value}")

    # --- 3. Train Final Model ---
    print("\n--- Training Final LightGBM Model with Best Hyperparameters ---")
    best_params = study.best_params
    final_model = lgb.LGBMClassifier(
        objective='binary',
        metric='binary_logloss',
        scale_pos_weight=scale_pos_weight,
        random_state=42,
        **best_params
    )
    
    final_model.fit(X_train_pca, y_train)

    # --- 4. Evaluate Final Model ---
    print("\n--- Final Evaluation on Test Set ---")
    y_pred = final_model.predict(X_test_pca)
    accuracy = accuracy_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred)
    
    print(f"Test Accuracy: {accuracy:.4f}")
    print(f"Test F1-Score: {f1:.4f}")

if __name__ == "__main__":
    # Set Optuna logging to show only warnings
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    main()
