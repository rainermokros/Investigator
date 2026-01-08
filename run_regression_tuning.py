import os
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3' 
os.environ["CUDA_VISIBLE_DEVICES"] = "0" 

import pandas as pd
import numpy as np
import tensorflow as tf
from kerastuner.tuners import RandomSearch 
from tensorflow.keras.models import Model
from tensorflow.keras.layers import Input, LSTM, Dense, Dropout
from tensorflow.keras.callbacks import EarlyStopping, TensorBoard 
from tensorflow.keras.regularizers import l2
from tensorflow.keras.losses import MeanSquaredError, Huber 

# Define global variables for model building
X_train = None
y_train_high = None
y_train_low = None
y_train_time = None
WINDOW_SIZE = 97 # Sequence length

def create_sequences(features: np.ndarray, targets_df: pd.DataFrame, window_size: int) -> tuple[np.ndarray, list[np.ndarray, np.ndarray, np.ndarray]]:
    """
    Converts 2D feature data into 3D sequences and extracts three target arrays.
    
    Args:
        features: 2D numpy array (samples, features)
        targets_df: DataFrame containing the three regression targets
        window_size: The number of time steps (rows) to include in each sequence.
    
    Returns:
        A tuple of (X_sequences, [y_high, y_low, y_time])
    """
    X, y_h, y_l, y_t = [], [], [], []
    
    targets = targets_df.values
    
    for i in range(len(features) - window_size):
        X.append(features[i:i + window_size]) 
        # The targets are the next day's (at index i + window_size) values
        y_h.append(targets[i + window_size, 0])
        y_l.append(targets[i + window_size, 1])
        y_t.append(targets[i + window_size, 2])

    return np.array(X), [np.array(y_h), np.array(y_l), np.array(y_t)]

def build_model(hp: 'kerastuner.HyperParameters') -> tf.keras.Model:
    """Builds a stacked LSTM multi-output model for Regression using KerasTuner."""
    global X_train
    if X_train is None: raise ValueError("X_train must be loaded.")

    # Input shape: (window_size, num_features)
    inputs = Input(shape=(X_train.shape[1], X_train.shape[2]))
    
    # Hyperparameters
    hp_units_1 = hp.Int('units_1', min_value=128, max_value=512, step=128)
    hp_units_2 = hp.Int('units_2', min_value=64, max_value=256, step=64)
    hp_dropout = hp.Float('dropout', 0.2, 0.5, step=0.1)
    hp_l2 = hp.Choice('l2_reg', [1e-5, 1e-4])
    hp_learning_rate = hp.Choice('learning_rate', values=[1e-3, 5e-4])

    # Stacked LSTM Core
    x = LSTM(hp_units_1, return_sequences=True, kernel_regularizer=l2(hp_l2), recurrent_regularizer=l2(hp_l2), name='lstm_1')(inputs)
    x = Dropout(hp_dropout, name='dropout_1')(x)
    
    x = LSTM(hp_units_2, kernel_regularizer=l2(hp_l2), recurrent_regularizer=l2(hp_l2), name='lstm_2')(x)
    x = Dropout(hp_dropout, name='dropout_2')(x)
    
    # --- Separate Output Heads ---
    
    # 1. High % from Open (Regression)
    output_high = Dense(1, activation='linear', name='high_output')(x)
    
    # 2. Low % from Open (Regression)
    output_low = Dense(1, activation='linear', name='low_output')(x)
    
    # 3. Event Time Hours (Regression / Survival Approximation)
    # Using 'relu' ensures predictions are non-negative, suitable for time.
    output_time = Dense(1, activation='relu', name='time_output')(x) 
    
    model = Model(inputs=inputs, outputs=[output_high, output_low, output_time])
    
    # Compile the multi-output model
    # Using Huber loss for robustness against outliers in percentage returns
    # Using Mean Squared Error (MSE) for the time target
    model.compile(optimizer=tf.keras.optimizers.Adam(learning_rate=hp_learning_rate),
                  loss={
                      'high_output': Huber(delta=0.5), 
                      'low_output': Huber(delta=0.5),  
                      'time_output': MeanSquaredError() 
                  },
                  # Track MSE for all outputs
                  metrics=['mse'])
    
    return model

if __name__ == '__main__':
    INPUT_FILE = 'pca_features_all_targets.parquet'
    MODEL_OUTPUT_FILE = 'lstm_regression_tuned.keras'
    TEST_SPLIT_RATIO = 0.2 
    
    print(f"Loading data from {INPUT_FILE} for MULTI-OUTPUT REGRESSION...")
    try:
        df = pd.read_parquet(INPUT_FILE)
    except Exception as e:
        print(f"Error loading data: {e}. Please run 'preprocess_pca.py' first.")
        exit()

    # --- 2. Prepare Data ---
    # Features: All PCA components (drop all targets)
    features = df.drop(columns=['target_event', 'high_pct_from_open', 'low_pct_from_open', 'event_time_hours']).values
    
    # Targets: Combine the three regression targets into a DataFrame
    targets_df = df[['high_pct_from_open', 'low_pct_from_open', 'event_time_hours']]
    
    X, y_targets = create_sequences(features, targets_df, WINDOW_SIZE)
    y_high, y_low, y_time = y_targets
    
    print(f"Generated sequences (X) shape: {X.shape}")

    # --- Time-Series Safe Split (Chronological) ---
    split_index = int(X.shape[0] * (1 - TEST_SPLIT_RATIO))
    

    X_train, X_test = X[:split_index], X[split_index:]
    
    # Split targets chronologically
    y_train_high, y_test_high = y_high[:split_index], y_high[split_index:]
    y_train_low, y_test_low = y_low[:split_index], y_low[split_index:]
    y_train_time, y_test_time = y_time[:split_index], y_time[split_index:]
    
    # Combine training and testing targets for KerasTuner (must be a list matching model outputs)
    y_train = [y_train_high, y_train_low, y_train_time]
    y_test = [y_test_high, y_test_low, y_test_time]
    
    print(f"Train sequences: {X_train.shape[0]}, Test sequences: {X_test.shape[0]}")

    # --- 3. Tune Hyperparameters ---
    print("\n--- Starting Multi-Output Regression Hyperparameter Tuning ---")
    
    tuner = RandomSearch(
        build_model,
        # Optimize for the overall validation loss
        objective='val_loss', 
        max_trials=50,             
        executions_per_trial=1,    
        directory='keras_tuner_dir',
        project_name='lstm_regression_tuning'
    )
    
    callbacks = [
        # Monitor overall validation loss for early stopping
        EarlyStopping(patience=5, monitor='val_loss', restore_best_weights=True), 
        TensorBoard(log_dir='./keras_tuner_dir/logs_reg')
    ]

    tuner.search(X_train, y_train, 
                 epochs=30, 
                 validation_data=(X_test, y_test),
                 callbacks=callbacks,
                 batch_size=128) 

    # --- 4. Show Results & Save ---
    print("\n--- Regression Tuning Results ---")
    tuner.results_summary()

    best_model = tuner.get_best_models(num_models=1)[0]
    print(f"\nSaving the best model to '{MODEL_OUTPUT_FILE}'...")
    best_model.save(MODEL_OUTPUT_FILE)
    print("Save complete.")