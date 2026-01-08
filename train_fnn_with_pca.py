
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers
import keras_tuner
import warnings

# Suppress potential warnings from StandardScaler
warnings.filterwarnings("ignore", category=UserWarning, module='sklearn')

class FNNHyperModel(keras_tuner.HyperModel):
    def __init__(self, n_features):
        self.n_features = n_features

    def build(self, hp):
        """Builds a Keras model with tunable hyperparameters."""
        model = keras.Sequential()
        model.add(keras.Input(shape=(self.n_features,)))
        
        # Tune the number of hidden layers and units per layer
        for i in range(hp.Int('num_layers', 1, 3)):
            model.add(layers.Dense(
                units=hp.Int(f'units_{i}', min_value=32, max_value=512, step=32),
                activation=hp.Choice('activation', ['relu', 'tanh'])
            ))
            model.add(layers.Dropout(hp.Float('dropout', 0, 0.5, step=0.1)))

        # Output layer
        model.add(layers.Dense(1, activation='sigmoid'))
        
        # Tune the learning rate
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
    n_pca_components = 150
    
    # --- 1. Load Data ---
    print(f"Loading data from '{input_path}'...")
    try:
        df = pd.read_parquet(input_path)
    except FileNotFoundError:
        print(f"Error: Input file not found at '{input_path}'. Please run the previous analysis script first.")
        return

    # --- 2. Split Data ---
    print("Splitting data into training and testing sets...")
    X = df.drop(columns='target_event')
    y = df['target_event']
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

    # --- 4. Hyperparameter Tuning ---
    print("\n--- Starting Hyperparameter Tuning ---")
    
    hypermodel = FNNHyperModel(n_features=n_pca_components)
    
    tuner = keras_tuner.RandomSearch(
        hypermodel=hypermodel,
        objective='val_accuracy',
        max_trials=10,
        executions_per_trial=2,
        directory='keras_tuner_dir',
        project_name='fnn_classification',
        overwrite=True
    )
    
    tuner.search_space_summary()
    
    # Early stopping callback
    stop_early = tf.keras.callbacks.EarlyStopping(monitor='val_loss', patience=5)
    
    print("\nRunning tuner search...")
    tuner.search(X_train_pca, y_train, epochs=50, validation_split=0.2, callbacks=[stop_early], verbose=2)
    
    # --- 5. Summarize and Evaluate ---
    print("\n--- Tuning Complete ---")
    
    # Get the optimal hyperparameters
    best_hps = tuner.get_best_hyperparameters(num_trials=1)[0]
    print("\nBest Hyperparameters:")
    # Filter out n_features from the printed summary as it's a fixed value
    for param, value in best_hps.values.items():
        if param != 'n_features':
            print(f"- {param}: {value}")
        
    # Build the model with the best hyperparameters
    model = tuner.hypermodel.build(best_hps)
    history = model.fit(X_train_pca, y_train, epochs=50, validation_split=0.2, callbacks=[stop_early], verbose=0)
    
    # Find the epoch with the best validation accuracy
    if 'val_accuracy' in history.history and history.history['val_accuracy']:
        val_acc_per_epoch = history.history['val_accuracy']
        best_epoch = val_acc_per_epoch.index(max(val_acc_per_epoch)) + 1
        print(f"\nBest epoch during final training: {best_epoch}")
        
        # Re-train the model on the full training data for the optimal number of epochs
        print("Re-training the best model on the full training data...")
        final_model = tuner.hypermodel.build(best_hps)
        final_model.fit(X_train_pca, y_train, epochs=best_epoch, verbose=0)
    else:
        print("\nCould not determine best epoch, using the model from the last epoch of final training.")
        final_model = model

    print("\n--- Final Evaluation on Test Set ---")
    eval_result = final_model.evaluate(X_test_pca, y_test, verbose=0)
    print(f"Test Loss: {eval_result[0]:.4f}, Test Accuracy: {eval_result[1]:.4f}")

    # Calculate F1-score
    y_pred_proba = final_model.predict(X_test_pca, verbose=0)
    y_pred = (y_pred_proba > 0.5).astype(int)
    
    from sklearn.metrics import f1_score
    f1 = f1_score(y_test, y_pred)
    print(f"Test F1-Score: {f1:.4f}")

if __name__ == "__main__":
    main()
