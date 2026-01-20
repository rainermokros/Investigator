import os
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'  # Suppress TensorFlow logging

import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from tensorflow.keras.models import Model
from tensorflow.keras.layers import Input, LSTM, Dense, Dropout, Bidirectional, GRU
from tensorflow.keras.utils import to_categorical
from tensorflow.keras.callbacks import EarlyStopping
from kerastuner.tuners import RandomSearch
import tensorflow as tf

def create_sequences(features, target, window_size):
    X, y = [], []
    for i in range(len(features) - window_size):
        X.append(features[i:i + window_size])
        y.append(target[i + window_size])
    return np.array(X), np.array(y)

def build_model(hp):
    inputs = Input(shape=(X_train.shape[1], X_train.shape[2]))
    
    layer_type = hp.Choice('layer_type', ['lstm', 'bilstm', 'gru', 'stacked_lstm'])
    hp_units = hp.Int('units', min_value=32, max_value=256, step=32)
    
    if layer_type == 'lstm':
        x = LSTM(hp_units)(inputs)
    elif layer_type == 'bilstm':
        x = Bidirectional(LSTM(hp_units))(inputs)
    elif layer_type == 'gru':
        x = GRU(hp_units)(inputs)
    elif layer_type == 'stacked_lstm':
        x = LSTM(hp_units, return_sequences=True)(inputs)
        x = LSTM(hp.Int('units_stacked', min_value=32, max_value=128, step=32))(x)
        
    x = Dropout(0.2)(x)
    outputs = Dense(3, activation='softmax')(x)
    
    model = Model(inputs=inputs, outputs=outputs)
    
    model.compile(optimizer='adam',
                  loss='categorical_crossentropy',
                  metrics=['accuracy'])
    
    return model

if __name__ == '__main__':
    # --- 1. Load Data ---
    print("Loading data...")
    try:
        df = pd.read_parquet('pca_features_all_targets.parquet')
    except Exception as e:
        print(f"Error loading data: {e}")
        exit()

    # --- 2. Prepare Data for Classification ---
    print("Preparing data for classification...")
    
    target = df['target_event'].values
    features = df.drop(columns=['target_high', 'target_low', 'target_event']).values
    
    # Convert target to categorical
    target_categorical = to_categorical(target, num_classes=3)
    
    # Create sequences
    WINDOW_SIZE = 97
    X, y = create_sequences(features, target_categorical, WINDOW_SIZE)
    
    # Split data
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    # --- 3. Search for the Best Layer Type and Number of Units ---
    print("Searching for the best recurrent layer type and number of units...")
    tuner = RandomSearch(
        build_model,
        objective='val_accuracy',
        max_trials=30,
        executions_per_trial=1,
        directory='keras_tuner_dir',
        project_name='classification_layer_search_v3' # Changed project name
    )

    tuner.search(X_train, y_train, epochs=15, validation_data=(X_test, y_test),
                 callbacks=[EarlyStopping(patience=3)])

    # --- 4. Show Results ---
    print("\n--- Layer Search Results ---")
    tuner.results_summary()
