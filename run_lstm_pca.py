
import os
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'  # Suppress TensorFlow logging

import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, Dropout
from tensorflow.keras.utils import to_categorical
from tensorflow.keras.callbacks import EarlyStopping
from sklearn.metrics import f1_score, confusion_matrix
import seaborn as sns
import matplotlib.pyplot as plt

def create_sequences(features, target, window_size):
    X, y = [], []
    for i in range(len(features) - window_size):
        X.append(features[i:i + window_size])
        y.append(target[i + window_size])
    return np.array(X), np.array(y)

def build_model(input_shape, num_classes):
    model = Sequential()
    model.add(LSTM(160, input_shape=input_shape))
    model.add(Dropout(0.3))
    model.add(Dense(num_classes, activation='softmax'))
    model.compile(optimizer='rmsprop',
                  loss='categorical_crossentropy',
                  metrics=['accuracy'])
    return model

if __name__ == '__main__':
    # --- 1. Load Data ---
    print("Loading data...")
    try:
        df = pd.read_parquet('features_correlated_removed.parquet')
    except Exception as e:
        print(f"Error loading data: {e}")
        exit()

    # --- 2. Separate Features and Target ---
    print("Separating features and target...")
    if 'target_event' not in df.columns:
        print("Target column 'target_event' not found.")
        exit()
    
    target = df['target_event']
    features = df.drop(columns=['target_event'])

    # --- 3. Apply PCA ---
    print("Applying PCA...")
    # Standardize the features before PCA
    scaler = StandardScaler()
    features_scaled = scaler.fit_transform(features)
    
    # Apply PCA
    pca = PCA(n_components=30)
    features_pca = pca.fit_transform(features_scaled)

    # --- 4. Create Rolling Window Sequences ---
    print("Creating rolling window sequences...")
    WINDOW_SIZE = 97 # n-1 for a window of 98
    
    # Convert target to categorical
    target_categorical = to_categorical(target)
    
    X, y = create_sequences(features_pca, target_categorical, WINDOW_SIZE)

    # --- 5. Split Data ---
    print("Splitting data into training and testing sets...")
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    # --- 6. Build and Train LSTM Model ---
    print("Building and training the LSTM model...")
    model = build_model(input_shape=(X_train.shape[1], X_train.shape[2]), num_classes=y_train.shape[1])
    
    early_stopping = EarlyStopping(monitor='val_loss', patience=5, restore_best_weights=True)
    
    history = model.fit(X_train, y_train, epochs=50, validation_data=(X_test, y_test), batch_size=64, callbacks=[early_stopping])

    # --- 7. Evaluate the Model ---
    print("Evaluating the model...")
    y_pred_proba = model.predict(X_test)
    y_pred = np.argmax(y_pred_proba, axis=1)
    y_true = np.argmax(y_test, axis=1)

    # F1 Score
    f1 = f1_score(y_true, y_pred, average='weighted')
    print(f"F1 Score: {f1:.4f}")

    # Confusion Matrix
    cm = confusion_matrix(y_true, y_pred)
    plt.figure(figsize=(10, 8))
    sns.heatmap(cm, annot=True, fmt='d', cmap='Blues')
    plt.title('Confusion Matrix')
    plt.ylabel('Actual')
    plt.xlabel('Predicted')
    plt.savefig('confusion_matrix.png')
    print("Confusion matrix saved to confusion_matrix.png")
    model.save('lstm_model.keras')
    print("Model saved to lstm_model.keras")
