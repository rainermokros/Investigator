import os
# Suppress TensorFlow logging to clean up console output
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3' 
# Set environment for potential GPU usage (RTX 3090)
os.environ["CUDA_VISIBLE_DEVICES"] = "0" 

import pandas as pd
import numpy as np
import tensorflow as tf
# NOTE: We will use a manual split for time-series safety instead of the imported train_test_split
# from sklearn.model_selection import train_test_split 
from kerastuner.tuners import RandomSearch 

from tensorflow.keras.models import Model
from tensorflow.keras.layers import Input, LSTM, Dense, Dropout
from tensorflow.keras.utils import to_categorical
from tensorflow.keras.callbacks import EarlyStopping, TensorBoard # Added TensorBoard
from tensorflow.keras.regularizers import l2

# Define global variables for model building (a common pattern for KerasTuner scripts)
X_train = None
y_train = None
WINDOW_SIZE = 97 # Sequence length used for time series data

def create_sequences(features: np.ndarray, target: np.ndarray, window_size: int) -> tuple[np.ndarray, np.ndarray]:
    """
    Converts 2D feature data into 3D time series sequences suitable for LSTM.
    The target is the value *after* the sequence window.
    
    Args:
        features: 2D numpy array (samples, features)
        target: 2D numpy array (samples, num_classes)
        window_size: The number of time steps (rows) to include in each sequence.
    
    Returns:
        A tuple of (X_sequences, y_targets)
    """
    X, y = [], []
    for i in range(len(features) - window_size):
        # The sequence: elements from i up to i + window_size
        X.append(features[i:i + window_size]) 
        # The target: the element immediately following the sequence
        y.append(target[i + window_size])
    return np.array(X), np.array(y)

def build_model(hp: 'kerastuner.HyperParameters') -> tf.keras.Model:
    """
    Builds a stacked LSTM model using KerasTuner's HyperParameters.
    The input shape is dependent on the global X_train variable.
    """
    global X_train
    if X_train is None:
        raise ValueError("X_train must be loaded and assigned globally before calling build_model.")

    # Input layer shape: (window_size, num_features)
    inputs = Input(shape=(X_train.shape[1], X_train.shape[2]))
    
    # Hyperparameters to tune
    hp_units_1 = hp.Int('units_1', min_value=64, max_value=256, step=64)
    hp_units_2 = hp.Int('units_2', min_value=32, max_value=128, step=32)
    hp_dropout = hp.Float('dropout', 0.2, 0.5, step=0.1)
    hp_l2 = hp.Choice('l2_reg', [0.0, 1e-5, 1e-4])
    hp_learning_rate = hp.Choice('learning_rate', values=[1e-3, 5e-4, 1e-4])

    # Stacked LSTM Layers
    # First LSTM returns sequences for the second LSTM layer
    x = LSTM(hp_units_1, 
             return_sequences=True, 
             kernel_regularizer=l2(hp_l2), 
             recurrent_regularizer=l2(hp_l2),
             name='lstm_1')(inputs)
    x = Dropout(hp_dropout, name='dropout_1')(x)
    
    # Second LSTM processes the sequences from the first and returns only the final output
    x = LSTM(hp_units_2, 
             kernel_regularizer=l2(hp_l2), 
             recurrent_regularizer=l2(hp_l2),
             name='lstm_2')(x)
    x = Dropout(hp_dropout, name='dropout_2')(x)
    
    # Output layer for 3-class classification (e.g., UP/DOWN/FLAT)
    outputs = Dense(3, activation='softmax', name='output_dense')(x)
    
    model = Model(inputs=inputs, outputs=outputs)
    
    # Compile the model
    model.compile(optimizer=tf.keras.optimizers.Adam(learning_rate=hp_learning_rate),
                  loss='categorical_crossentropy',
                  metrics=['accuracy'])
    
    return model

if __name__ == '__main__':
    # --- 1. Load Data ---
    # The data is the output of the 'preprocess_and_pca.py' script
    INPUT_FILE = 'pca_features_all_targets.parquet'
    MODEL_OUTPUT_FILE = 'lstm_classification_tuned.keras'
    TEST_SPLIT_RATIO = 0.2 # 20% of data for testing
    
    print(f"Attempting to load data from {INPUT_FILE}...")
    try:
        df = pd.read_parquet(INPUT_FILE)
    except Exception as e:
        print(f"Error loading data: {e}. Please run 'preprocess_and_pca.py' first.")
        exit()

    # --- 2. Prepare Data for Classification ---
    print("Preparing data for time series sequences...")
    
    # Target 'target_event' should be 0, 1, or 2 (for 3 classes)
    target = df['target_event'].values.astype(int) 
    # Features are all columns except the three target columns
    features = df.drop(columns=['target_event', 'high_pct_from_open', 'low_pct_from_open', 'event_time_hours']).values
    
    # Convert integer targets to one-hot encoding (Categorical)
    target_categorical = to_categorical(target, num_classes=3)
    
    # Create sequences: This is where the time dimension is introduced
    X, y = create_sequences(features, target_categorical, WINDOW_SIZE)
    
    print(f"Original data points: {len(df)}")
    print(f"Generated sequences (X) shape: {X.shape}")
    print(f"Generated targets (y) shape: {y.shape}")

    # --- Time-Series Safe Split ---
    # Data quality fix: Do NOT shuffle the data. Split chronologically to avoid look-ahead bias.
    split_index = int(X.shape[0] * (1 - TEST_SPLIT_RATIO))
    

    X_train, X_test = X[:split_index], X[split_index:]
    y_train, y_test = y[:split_index], y[split_index:]
    
    print(f"Train sequences: {X_train.shape[0]} (Data up to index {split_index-1})")
    print(f"Test sequences: {X_test.shape[0]} (Data from index {split_index} onwards)")

    # --- 3. Tune Hyperparameters ---
    print("\n--- Starting Hyperparameter Tuning (RandomSearch) ---")
    
    # Use RandomSearch for efficient exploration of the hyperparameter space
    tuner = RandomSearch(
        build_model,
        objective='val_accuracy', # Maximize accuracy on the validation set
        max_trials=50,             # Number of different models to try
        executions_per_trial=1,    # Number of times to run the model with the same set of hyperparams
        directory='keras_tuner_dir',
        project_name='lstm_classification_tuning'
    )
    
    # Callbacks for better training control and visualization (data quality enhancement)
    callbacks = [
        # Stop training if validation accuracy doesn't improve for 5 epochs
        EarlyStopping(patience=5, monitor='val_accuracy', restore_best_weights=True),
        # TensorBoard for visualization and comparison of the 50 models
        TensorBoard(log_dir='./keras_tuner_dir/logs')
    ]

    tuner.search(X_train, y_train, 
                 epochs=30, 
                 validation_data=(X_test, y_test),
                 callbacks=callbacks,
                 # Set batch size according to your GPU memory (RTX 3090 is large)
                 batch_size=128) 

    # --- 4. Show Results ---
    print("\n--- Hyperparameter Tuning Results ---")
    tuner.results_summary()

    # --- 5. Save the best model ---
    best_model = tuner.get_best_models(num_models=1)[0]
    print(f"\nSaving the best model to '{MODEL_OUTPUT_FILE}'...")
    best_model.save(MODEL_OUTPUT_FILE)
    print("Save complete.")