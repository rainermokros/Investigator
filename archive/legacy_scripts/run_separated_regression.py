import os
import pandas as pd
import numpy as np
import tensorflow as tf
import keras_tuner as kt 
from tensorflow.keras.models import Model
from tensorflow.keras.layers import Input, LSTM, Dense, Dropout, GaussianNoise, Lambda, GlobalAveragePooling1D
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
from tensorflow.keras.regularizers import l2
from tensorflow.keras.losses import MeanSquaredError, Huber

# --- Environment Setup ---
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2' 
os.environ["CUDA_VISIBLE_DEVICES"] = "0" 

# GPU Memory Growth
gpus = tf.config.list_physical_devices('GPU')
if gpus:
    try:
        for gpu in gpus:
            tf.config.experimental.set_memory_growth(gpu, True)
    except RuntimeError as e:
        print(e)

# --- Global Config ---
WINDOW_SIZE = 97
PURGE_GAP = 97 
X_train_global = None # Will be set during execution

def create_sequences(features: np.ndarray, targets_df: pd.DataFrame, window_size: int):
    """
    Creates X sequences and separates the three targets.
    """
    X, y_h, y_l, y_t = [], [], [], []
    targets = targets_df.values
    
    for i in range(len(features) - window_size):
        X.append(features[i:i + window_size]) 
        y_h.append(targets[i + window_size, 0])
        y_l.append(targets[i + window_size, 1])
        y_t.append(targets[i + window_size, 2])

    return np.array(X), np.array(y_h), np.array(y_l), np.array(y_t)

def make_model_builder(output_activation, loss_fn, metric_name):
    """
    Returns a build_model function customized for a specific target.
    This solves the 'one size fits all' problem.
    """
    def build_model(hp):
        global X_train_global
        
        # 1. Feature Selection
        if X_train_global is not None:
            max_features = X_train_global.shape[2]
            n_features = hp.Choice('n_pca_features', [30, 35, 40, 45, 50])
            input_shape = (X_train_global.shape[1], max_features)
        else:
            n_features = 10
            input_shape = (WINDOW_SIZE, 10)

        inputs = Input(shape=input_shape)
        
        # Slice inputs
        x = Lambda(lambda z: z[:, :, :n_features])(inputs)

        # 2. Noise (Essential for Regression)
        x = GaussianNoise(hp.Float('noise_std', 0.01, 0.15))(x)

        # 3. LSTM Structure
        units = hp.Int('units', 32, 128, step=8)
        dropout = hp.Float('dropout', 0.2, 0.5, step=0.05)
        reg = hp.Choice('l2_reg', [1e-4, 1e-3])

        x = LSTM(units, return_sequences=True, kernel_regularizer=l2(reg))(x)
        x = Dropout(dropout)(x)
        
        # Optional Second Layer
        if hp.Boolean('use_stacked_lstm'):
            x = LSTM(units // 2, return_sequences=False, kernel_regularizer=l2(reg))(x)
            x = Dropout(dropout)(x)
        else:
            x = GlobalAveragePooling1D()(x)

        # 4. Specific Output Head
        outputs = Dense(1, activation=output_activation)(x)
        
        model = Model(inputs=inputs, outputs=outputs)
        
        model.compile(
            optimizer=tf.keras.optimizers.Adam(learning_rate=hp.Choice('lr', [1e-3, 5e-4])),
            loss=loss_fn,
            metrics=[metric_name]
        )
        return model
    
    return build_model

def run_tuning_session(target_name, y_train, y_test, activation, loss_fn):
    """
    Runs a full tuning session for a single target.
    """
    print(f"\n{'='*40}")
    print(f"STARTING TUNING FOR: {target_name.upper()}")
    print(f"{'='*40}")
    
    # Define the builder for this specific target
    builder = make_model_builder(activation, loss_fn, 'mae')
    
    tuner = kt.RandomSearch(
        builder,
        objective='val_loss',
        max_trials=20,  # 20 trials per model is enough
        executions_per_trial=1,
        directory='separated_tuning',
        project_name=f'model_{target_name.lower()}',
        overwrite=True # Start fresh each time
    )
    
    callbacks = [
        EarlyStopping(monitor='val_loss', patience=5, restore_best_weights=True),
        ReduceLROnPlateau(monitor='val_loss', factor=0.5, patience=3)
    ]
    
    tuner.search(
        X_train_global, y_train,
        epochs=30,
        validation_data=(X_test, y_test),
        callbacks=callbacks,
        batch_size=128,
        verbose=1
    )
    
    best_model = tuner.get_best_models(num_models=1)[0]
    filename = f"lstm_{target_name.lower()}.keras"
    best_model.save(filename)
    
    eval_res = best_model.evaluate(X_test, y_test, verbose=0)
    print(f"--- {target_name} Final MAE: {eval_res[1]:.4f} ---")
    print(f"Saved to {filename}")

if __name__ == '__main__':
    INPUT_FILE = 'pca_features_all_targets.parquet'
    
    # 1. Load Data
    if not os.path.exists(INPUT_FILE):
        print("Data file not found.")
        exit()
    df = pd.read_parquet(INPUT_FILE)
    
    # 2. Prep Features and Targets
    target_cols = ['high_pct_from_open', 'low_pct_from_open', 'event_time_hours']
    features = df.drop(columns=target_cols + ['target_event']).values
    targets_df = df[target_cols]
    targets_df['event_time_hours'] = targets_df['event_time_hours'] / 240  # scaling between [0, 0.1] 
    
    print("Creating sequences...")
    X, y_h, y_l, y_t = create_sequences(features, targets_df, WINDOW_SIZE)
    
    # 3. Purged Split
    split_idx = int(X.shape[0] * 0.8)
    
    X_train_global = X[:split_idx]
    X_test = X[split_idx + PURGE_GAP:]
    
    # Split Targets
    y_h_train, y_h_test = y_h[:split_idx], y_h[split_idx + PURGE_GAP:]
    y_l_train, y_l_test = y_l[:split_idx], y_l[split_idx + PURGE_GAP:]
    y_t_train, y_t_test = y_t[:split_idx], y_t[split_idx + PURGE_GAP:]
    
    print(f"Train Size: {X_train_global.shape[0]}")
    print(f"Test Size:  {X_test.shape[0]}")

    # 4. Run Sequential Tuning
    
    # --- MODEL 1: HIGH (Percentage Return) ---
    # Linear activation (can be negative), Huber loss (robust to spikes)
    run_tuning_session('High', y_h_train, y_h_test, 'linear', Huber(delta=0.5))
    
    # --- MODEL 2: LOW (Percentage Return) ---
    # Linear activation, Huber loss
    run_tuning_session('Low', y_l_train, y_l_test, 'linear', Huber(delta=0.5))
    
    # --- MODEL 3: TIME (Duration) ---
    # ReLU activation (Time must be > 0), MSE loss (Standard for duration)
    run_tuning_session('Time', y_t_train, y_t_test, 'relu', MeanSquaredError())
    
    print("\nAll models tuned and saved successfully.")