
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers
import keras_tuner
from sklearn.metrics import f1_score
import warnings

# Suppress potential warnings from StandardScaler
warnings.filterwarnings("ignore", category=UserWarning, module='sklearn')

class FNNHyperModel(keras_tuner.HyperModel):
    """A tunable FNN classifier model."""
    def __init__(self, n_features):
        self.n_features = n_features

    def build(self, hp):
        model = keras.Sequential()
        model.add(keras.Input(shape=(self.n_features,)))
        for i in range(hp.Int('num_layers', 1, 3)):
            model.add(layers.Dense(
                units=hp.Int(f'units_{i}', min_value=32, max_value=256, step=32),
                activation=hp.Choice('activation', ['relu', 'tanh'])
            ))
            model.add(layers.Dropout(hp.Float('dropout', 0, 0.5, step=0.1)))
        model.add(layers.Dense(1, activation='sigmoid'))
        learning_rate = hp.Float("lr", min_value=1e-4, max_value=1e-2, sampling="log")
        model.compile(
            optimizer=keras.optimizers.Adam(learning_rate=learning_rate),
            loss='binary_crossentropy',
            metrics=['accuracy']
        )
        return model

def main():
    """Main function to run the full pipeline."""
    input_path = 'features_correlated_removed.parquet'
    latent_dim = 150

    # --- 1. Load and Preprocess Data ---
    print(f"Loading data from '{input_path}'...")
    try:
        df = pd.read_parquet(input_path)
    except FileNotFoundError:
        print(f"Error: Input file not found at '{input_path}'.")
        return

    print("Splitting data into training and testing sets...")
    X = df.drop(columns='target_event')
    y = df['target_event']
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    
    print("Preprocessing data: Imputing and Scaling...")
    X_train.ffill(inplace=True)
    X_train.fillna(0, inplace=True)
    X_test.ffill(inplace=True)
    X_test.fillna(0, inplace=True)
    
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    
    n_features = X_train_scaled.shape[1]

    # --- 2. Build and Train Autoencoder ---
    print(f"\n--- Building and Training Autoencoder (Latent Dim: {latent_dim}) ---")
    
    # Encoder
    encoder_inputs = keras.Input(shape=(n_features,))
    x = layers.Dense(n_features // 2, activation="relu")(encoder_inputs)
    x = layers.Dense(n_features // 4, activation="relu")(x)
    encoder_outputs = layers.Dense(latent_dim, activation="relu")(x)
    encoder = keras.Model(encoder_inputs, encoder_outputs, name="encoder")

    # Decoder
    decoder_inputs = keras.Input(shape=(latent_dim,))
    x = layers.Dense(n_features // 4, activation="relu")(decoder_inputs)
    x = layers.Dense(n_features // 2, activation="relu")(x)
    decoder_outputs = layers.Dense(n_features, activation="linear")(x)
    decoder = keras.Model(decoder_inputs, decoder_outputs, name="decoder")

    # Autoencoder
    autoencoder = keras.Model(encoder_inputs, decoder(encoder_outputs), name="autoencoder")
    autoencoder.compile(optimizer='adam', loss='mse')
    autoencoder.summary()
    
    # Train the autoencoder
    autoencoder.fit(X_train_scaled, X_train_scaled,
                    epochs=50,
                    batch_size=32,
                    shuffle=True,
                    validation_split=0.2,
                    callbacks=[tf.keras.callbacks.EarlyStopping(monitor='val_loss', patience=5, restore_best_weights=True)],
                    verbose=2)

    # --- 3. Encode the Data ---
    print("\nEncoding data using the trained encoder...")
    X_train_encoded = encoder.predict(X_train_scaled)
    X_test_encoded = encoder.predict(X_test_scaled)
    print(f"Data encoded. New feature shape: {X_train_encoded.shape}")

    # --- 4. Hyperparameter Tuning for Classifier ---
    print("\n--- Starting Hyperparameter Tuning for Classifier ---")
    
    hypermodel = FNNHyperModel(n_features=latent_dim)
    
    tuner = keras_tuner.RandomSearch(
        hypermodel=hypermodel,
        objective='val_accuracy',
        max_trials=10,
        executions_per_trial=2,
        directory='keras_tuner_dir',
        project_name='fnn_autoencoder_classification',
        overwrite=True
    )
    
    tuner.search(X_train_encoded, y_train, epochs=50, validation_split=0.2, 
                 callbacks=[tf.keras.callbacks.EarlyStopping(monitor='val_loss', patience=5)])

    # --- 5. Summarize and Evaluate ---
    print("\n--- Tuning Complete ---")
    best_hps = tuner.get_best_hyperparameters(num_trials=1)[0]
    print("\nBest Hyperparameters:")
    for param, value in best_hps.values.items():
        print(f"- {param}: {value}")
        
    model = tuner.hypermodel.build(best_hps)
    history = model.fit(X_train_encoded, y_train, epochs=100, validation_split=0.2, 
                        callbacks=[tf.keras.callbacks.EarlyStopping(monitor='val_loss', patience=10, restore_best_weights=True)], 
                        verbose=0)
    
    print("\n--- Final Evaluation on Test Set ---")
    final_model = model
    eval_result = final_model.evaluate(X_test_encoded, y_test, verbose=0)
    print(f"Test Loss: {eval_result[0]:.4f}, Test Accuracy: {eval_result[1]:.4f}")

    y_pred_proba = final_model.predict(X_test_encoded, verbose=0)
    y_pred = (y_pred_proba > 0.5).astype(int)
    f1 = f1_score(y_test, y_pred)
    print(f"Test F1-Score: {f1:.4f}")

if __name__ == "__main__":
    main()
