
import os
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'  # Suppress TensorFlow logging

import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, Dropout
from tensorflow.keras.callbacks import EarlyStopping
from kerastuner.tuners import RandomSearch
from sklearn.metrics import mean_squared_error, r2_score
import matplotlib.pyplot as plt

def create_sequences(features, target, window_size):
    X, y = [], []
    for i in range(len(features) - window_size):
        X.append(features[i:i + window_size])
        y.append(target[i + window_size])
    return np.array(X), np.array(y)

def build_model(hp):
    model = Sequential()
    model.add(LSTM(hp.Int('units', min_value=32, max_value=512, step=32),
                   input_shape=(X_train.shape[1], X_train.shape[2])))
    model.add(Dropout(hp.Float('dropout', 0.1, 0.5, step=0.1)))
    model.add(Dense(1, activation='linear'))

    hp_learning_rate = hp.Choice('learning_rate', values=[1e-2, 1e-3, 1e-4])

    model.compile(optimizer=tf.keras.optimizers.Adam(learning_rate=hp_learning_rate),
                  loss='mean_squared_error',
                  metrics=['mean_squared_error'])
    return model

if __name__ == '__main__':
    # --- 1. Load Data ---
    print("Loading data...")
    try:
        df = pd.read_parquet('pca_features_regression.parquet')
    except Exception as e:
        print(f"Error loading data: {e}")
        exit()

    # --- 2. Create Rolling Window Sequences ---
    print("Creating rolling window sequences...")
    WINDOW_SIZE = 97 # n-1 for a window of 98
    
    target = df['target_high'].values
    features = df.drop(columns=['target_high']).values
    
    X, y = create_sequences(features, target, WINDOW_SIZE)

    # --- 3. Split Data ---
    print("Splitting data into training and testing sets...")
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    # --- 4. Build and Tune LSTM Model ---
    print("Building and tuning the LSTM model with keras-tuner...")
    tuner = RandomSearch(
        build_model,
        objective='val_mean_squared_error',
        max_trials=15,
        executions_per_trial=3,
        directory='keras_tuner_dir',
        project_name='lstm_regression_v2' # Changed project name to avoid conflicts
    )

    tuner.search(X_train, y_train, epochs=50, validation_data=(X_test, y_test),
                 callbacks=[EarlyStopping(patience=5)])

    # Get the best model
    best_model = tuner.get_best_models(num_models=1)[0]

    # --- 5. Train the Best Model ---
    print("Training the best model...")
    history = best_model.fit(X_train, y_train, epochs=100, validation_data=(X_test, y_test), batch_size=64,
                             callbacks=[EarlyStopping(patience=10)])

    # --- 6. Evaluate the Model ---
    print("Evaluating the model...")
    y_pred = best_model.predict(X_test)
    
    mse = mean_squared_error(y_test, y_pred)
    r2 = r2_score(y_test, y_pred)

    print(f"Mean Squared Error: {mse:.6f}")
    print(f"R-squared: {r2:.4f}")

    # --- 7. Save the Model ---
    print("Saving the model...")
    best_model.save('lstm_regression_model.keras')
    print("Model saved to lstm_regression_model.keras")

    # --- 8. Plot Results ---
    plt.figure(figsize=(10, 6))
    plt.plot(history.history['loss'], label='Training Loss')
    plt.plot(history.history['val_loss'], label='Validation Loss')
    plt.title('Training and Validation Loss')
    plt.xlabel('Epoch')
    plt.ylabel('Loss')
    plt.legend()
    plt.savefig('regression_loss.png')
    print("Loss plot saved to regression_loss.png")
