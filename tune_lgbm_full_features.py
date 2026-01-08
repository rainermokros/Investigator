import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split, cross_val_score, StratifiedKFold
from sklearn.preprocessing import StandardScaler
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
        'n_estimators': trial.suggest_int('n_estimators', 100, 2000), # Increased range for n_estimators
        'learning_rate': trial.suggest_float('learning_rate', 1e-3, 0.1, log=True),
        'num_leaves': trial.suggest_int('num_leaves', 20, 500), # Increased range for num_leaves
        'max_depth': trial.suggest_int('max_depth', 3, 15), # Increased range for max_depth
        'reg_alpha': trial.suggest_float('reg_alpha', 1e-8, 10.0, log=True),
        'reg_lambda': trial.suggest_float('reg_lambda', 1e-8, 10.0, log=True),
        'colsample_bytree': trial.suggest_float('colsample_bytree', 0.5, 1.0), # Feature subsampling
        'subsample': trial.suggest_float('subsample', 0.5, 1.0), # Data subsampling
    }

    model = lgb.LGBMClassifier(**param)
    
    # Use stratified K-fold for cross-validation to handle imbalance
    # Reduced n_splits for faster tuning, can increase for more robust estimate
    cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=42) 
    
    # Use F1-score as the metric for optimization
    score = cross_val_score(model, X, y, cv=cv, scoring='f1', n_jobs=-1).mean()
    
    return score

def main():
    """
    Main function to run the full pipeline for tuning and training LightGBM on full features.
    """
    input_path = 'features_correlated_removed.parquet'
    N_TRIALS = 50  # Number of optimization trials

    # --- 1. Load and Preprocess Data ---
    print(f"Loading data from '{input_path}'...")
    try:
        df = pd.read_parquet(input_path)
    except FileNotFoundError:
        print(f"Error: Input file not found at '{input_path}'. Please run the analysis script first.")
        return

    print("Splitting data...")
    X = df.drop(columns='target_event')
    y = df['target_event']
    
    scale_pos_weight = y.value_counts()[0] / y.value_counts()[1]
    print(f"Calculated scale_pos_weight: {scale_pos_weight:.2f}")

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    
    print("Preprocessing data: Imputing and Scaling (NO PCA)...")
    X_train.ffill(inplace=True)
    X_train.fillna(0, inplace=True)
    X_test.ffill(inplace=True)
    X_test.fillna(0, inplace=True)
    
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    
    # --- NO PCA STEP HERE ---
    X_train_final = X_train_scaled
    X_test_final = X_test_scaled
    print(f"Using full feature set. Feature shape: {X_train_final.shape}")

    # --- 2. Hyperparameter Tuning with Optuna ---
    print(f"\n--- Starting Hyperparameter Tuning for LightGBM ({N_TRIALS} trials) ---")
    
    study = optuna.create_study(direction='maximize', study_name='lgbm_full_f1_tuning')
    func = lambda trial: objective(trial, X_train_final, y_train, scale_pos_weight)
    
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
    
    final_model.fit(X_train_final, y_train)

    # --- 4. Evaluate Final Model ---
    print("\n--- Final Evaluation on Test Set ---")
    y_pred = final_model.predict(X_test_final)
    accuracy = accuracy_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred)
    
    print(f"Test Accuracy: {accuracy:.4f}")
    print(f"Test F1-Score: {f1:.4f}")

if __name__ == "__main__":
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    main()
