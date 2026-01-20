import numpy as np
import tensorflow as tf
import json
import keras_tuner as kt
from tensorflow.keras.layers import (
    Input,
    Conv1D,
    Dense,
    concatenate,
    Embedding,
    GlobalAveragePooling1D,
    Flatten,
    Dropout,
    BatchNormalization,
    MultiHeadAttention,
    LayerNormalization,
    Add,
    MaxPooling1D,
    Lambda,
    Reshape,
)
from tensorflow.keras.models import Model
from tensorflow.keras.regularizers import l2


def residual_cnn_block(x, filters, kernel_size, dropout_rate=0.3, l2_reg=1e-4):
    """Residual CNN block with batch normalization"""
    # First conv layer
    conv1 = Conv1D(filters=filters, kernel_size=kernel_size, padding='same',
                   kernel_regularizer=l2(l2_reg))(x)
    bn1 = BatchNormalization()(conv1)
    act1 = tf.keras.activations.relu(bn1)
    drop1 = Dropout(dropout_rate)(act1)

    # Second conv layer
    conv2 = Conv1D(filters=filters, kernel_size=kernel_size, padding='same',
                   kernel_regularizer=l2(l2_reg))(drop1)
    bn2 = BatchNormalization()(conv2)

    # Residual connection (match dimensions if needed)
    if x.shape[-1] != filters:
        x = Conv1D(filters=filters, kernel_size=1, padding='same')(x)

    # Add residual
    added = Add()([x, bn2])
    activated = tf.keras.activations.relu(added)

    return activated


def create_branch_network(input_layer, name_prefix, hp):
    """Create a specialized branch for each data type (ask, bid, iv, trades)"""

    # Hyperparameters for this branch
    n_blocks = hp.Int(f'{name_prefix}_n_blocks', min_value=2, max_value=8, default=3)
    initial_filters = hp.Int(f'{name_prefix}_initial_filters', min_value=32, max_value=96, step=8, default=48)
    kernel_size = hp.Choice(f'{name_prefix}_kernel_size', values=[5, 7, 9], default=7)
    dropout_rate = hp.Float(f'{name_prefix}_dropout', min_value=0.2, max_value=0.5, step=0.1, default=0.3)

    x = input_layer

    # Stack of residual CNN blocks with increasing filters
    for i in range(n_blocks):
        filters = initial_filters * (2 ** min(i, 2))  # Double filters up to 3x
        x = residual_cnn_block(x, filters, kernel_size, dropout_rate)

        # Add pooling after every 2 blocks to reduce temporal dimension
        if (i + 1) % 2 == 0 and i < n_blocks - 1:
            x = MaxPooling1D(pool_size=2)(x)

    # Multi-head attention for temporal dependencies
    n_heads = hp.Choice(f'{name_prefix}_n_heads', values=[2, 4, 6], default=4)
    attention_output = MultiHeadAttention(
        num_heads=n_heads,
        key_dim=x.shape[-1] // n_heads,
        dropout=dropout_rate
    )(x, x)

    # Add & Norm
    x = Add()([x, attention_output])
    x = LayerNormalization()(x)

    # Global pooling
    pooled = GlobalAveragePooling1D()(x)

    # Dense layers for further feature extraction
    dense_units = hp.Int('branch_dense_units', min_value=128, max_value=384, step=64, default=32)
    dense = Dense(dense_units, activation='relu', kernel_regularizer=l2(1e-4))(pooled)
    dense = Dropout(dropout_rate)(dense)
    dense = BatchNormalization()(dense)

    return dense


def build_model(hp, numeric_shapes, n_categorical_features):
    """
    Multi-branch architecture for parallel processing of different data types
    """

    # ============== INPUT LAYERS ==============
    ask_input = Input(shape=numeric_shapes['ask'], name="ask_input")
    bid_input = Input(shape=numeric_shapes['bid'], name="bid_input")
    iv_input = Input(shape=numeric_shapes['iv'], name="iv_input")
    trades_input = Input(shape=numeric_shapes['trades'], name="trades_input")
    categorical_input = Input(shape=(1,), name="categorical_input")

    # ============== PARALLEL BRANCHES ==============
    # Each branch specializes in one data type
    ask_branch = create_branch_network(ask_input, 'ask', hp)
    bid_branch = create_branch_network(bid_input, 'bid', hp)
    iv_branch = create_branch_network(iv_input, 'iv', hp)
    trades_branch = create_branch_network(trades_input, 'trades', hp)

    # ============== CATEGORICAL EMBEDDING ==============
    embedding_dim = hp.Int('embedding_dim', min_value=5, max_value=30, step=5, default=20)
    embedding_layer = Embedding(
        input_dim=n_categorical_features,
        output_dim=embedding_dim,
        embeddings_regularizer=l2(1e-5),
        name="symbol_embedding"
    )(categorical_input)
    embedding_output = Flatten()(embedding_layer)

    # ============== CROSS-BRANCH ATTENTION ==============
    # Stack branch outputs for cross-attention
    # Shape: (batch, 4, features) where 4 is number of branches
    branch_features = ask_branch.shape[-1]

    # Ensure all branches have same dimension
    reshaper = Reshape((1, -1))
    ask_reshaped = reshaper(ask_branch)
    bid_reshaped = reshaper(bid_branch)
    iv_reshaped = reshaper(iv_branch)
    trades_reshaped = reshaper(trades_branch)

    stacked_branches = concatenate([ask_reshaped, bid_reshaped, iv_reshaped, trades_reshaped], axis=1)

    # Multi-head attention across branches
    cross_attention_heads = hp.Choice('cross_attention_heads', values=[2, 3, 4], default=3)
    cross_attention = MultiHeadAttention(
        num_heads=cross_attention_heads,
        key_dim=branch_features // cross_attention_heads,
        dropout=0.2
    )(stacked_branches, stacked_branches)

    cross_attention = Add()([stacked_branches, cross_attention])
    cross_attention = LayerNormalization()(cross_attention)
    cross_attention_flat = Flatten()(cross_attention)

    # ============== FUSION LAYER ==============
    # Combine all features
    fusion_type = hp.Choice('fusion_type', values=['concat', 'attention_weighted'], default='concat')

    if fusion_type == 'concat':
        # Simple concatenation
        fused = concatenate([
            ask_branch, bid_branch, iv_branch, trades_branch,
            embedding_output, cross_attention_flat
        ])
    else:
        # Attention-weighted fusion
        all_branches = concatenate([ask_branch, bid_branch, iv_branch, trades_branch])
        fused = concatenate([all_branches, embedding_output, cross_attention_flat])

    # ============== SHARED DEEP LAYERS ==============
    n_fusion_layers = hp.Int('n_fusion_layers', min_value=2, max_value=4, default=3)
    fusion_units = hp.Int('fusion_units', min_value=64, max_value=384, step=32, default=256)
    fusion_dropout = hp.Float('fusion_dropout', min_value=0.3, max_value=0.6, step=0.1, default=0.4)

    x = fused
    for i in range(n_fusion_layers):
        units = fusion_units // (2 ** i)  # Gradually reduce units
        x = Dense(units, activation='relu', kernel_regularizer=l2(1e-4))(x)
        x = Dropout(fusion_dropout)(x)
        x = BatchNormalization()(x)

    # ============== OUTPUT HEADS ==============
    # Separate heads for each target with specialized layers

    # Regression output 1 (e.g., price prediction)
    reg1_hidden = Dense(64, activation='relu', kernel_regularizer=l2(1e-4))(x)
    reg1_hidden = Dropout(0.3)(reg1_hidden)
    regression_output_1 = Dense(1, name="regression_output_1")(reg1_hidden)

    # Regression output 2 (e.g., volatility prediction)
    reg2_hidden = Dense(64, activation='relu', kernel_regularizer=l2(1e-4))(x)
    reg2_hidden = Dropout(0.3)(reg2_hidden)
    regression_output_2 = Dense(1, name="regression_output_2")(reg2_hidden)

    # Classification output (e.g., direction or regime)
    class_hidden = Dense(64, activation='relu', kernel_regularizer=l2(1e-4))(x)
    class_hidden = Dropout(0.3)(class_hidden)
    classification_output = Dense(1, activation="sigmoid", name="classification_output")(class_hidden)

    # ============== BUILD MODEL ==============
    model = Model(
        inputs=[ask_input, bid_input, iv_input, trades_input, categorical_input],
        outputs=[regression_output_1, regression_output_2, classification_output],
    )

    # ============== COMPILE ==============
    learning_rate = hp.Choice('learning_rate', values=[5e-3, 1e-3, 5e-4], default=1e-3)

    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=learning_rate, clipnorm=1.0),
        loss={
            "regression_output_1": "mse",
            "regression_output_2": "mse",
            "classification_output": "binary_crossentropy",
        },
        loss_weights={
            "regression_output_1": hp.Float('reg1_weight', 0.5, 2.0, default=0.6),
            "regression_output_2": hp.Float('reg2_weight', 0.5, 2.0, default=1.6),
            "classification_output": hp.Float('class_weight', 0.5, 2.0, default=0.6),
        },
        metrics={
            "regression_output_1": ["mae", "mse"],
            "regression_output_2": ["mae", "mse"],
            "classification_output": ["accuracy", tf.keras.metrics.AUC(name='auc')],
        },
    )

    return model


def main():
    """
    Loads a trained Keras model, evaluates it on the test dataset,
    makes predictions, and saves the predictions to a file.
    """
    
    # ============== LOAD AND PREPARE TEST DATA ==============
    files = [
        "processed_with_embedding_ask.npz",
        "processed_with_embedding_bid.npz",
        "processed_with_embedding_iv.npz",
        "processed_with_embedding_trades.npz",
    ]
    
    print("\nLoading data files for test set...")
    loaded_data = {}
    for file in files:
        data_type = file.split('_')[-1].replace('.npz', '')
        try:
            loaded_data[data_type] = np.load(file, allow_pickle=True)
        except FileNotFoundError:
            print(f"Error: Data file {file} not found. Please ensure all '.npz' data files are present.")
            return

    # Find minimum number of samples to ensure data alignment for the test set
    try:
        test_counts = [d['X_test_numeric'].shape[0] for d in loaded_data.values()]
        test_counts.append(loaded_data['ask']['X_test_categorical'].shape[0])
        test_counts.append(loaded_data['ask']['y_test'].shape[0])
        min_test_samples = min(test_counts)
    except KeyError as e:
        print(f"Error: Missing key {e} in one of the data files. The data may be corrupt or incomplete.")
        return

    # Prepare data dictionaries for the test set
    X_test = {}
    for data_type in ['ask', 'bid', 'iv', 'trades']:
        X_test[f'{data_type}_input'] = loaded_data[data_type]['X_test_numeric'][:min_test_samples].astype(np.float32)
    
    X_test['categorical_input'] = loaded_data['ask']['X_test_categorical'][:min_test_samples].astype(np.int32)
    
    y_test = loaded_data['ask']['y_test'][:min_test_samples].astype(np.float32)

    # Determine number of categorical features
    n_categorical_features = int(X_test['categorical_input'].max()) + 1

    numeric_shapes = {
        'ask': X_test['ask_input'].shape[1:],
        'bid': X_test['bid_input'].shape[1:],
        'iv': X_test['iv_input'].shape[1:],
        'trades': X_test['trades_input'].shape[1:],
    }
    
    # ============== LOAD MODEL ==============
    model_path = "multi_branch_cnn_attention_best.h5"
    hyperparameters_path = "keras_tuner_dir/multi_branch_cnn_attention/trial_02/trial.json"
    print(f"Loading trained model from: {model_path}")
    
    try:
        # Load hyperparameters
        with open(hyperparameters_path, 'r') as f:
            hp_values = json.load(f)['hyperparameters']['values']
        
        hp = kt.HyperParameters()
        for key, value in hp_values.items():
            hp.values[key] = value

        # Build model with the loaded hyperparameters
        model = build_model(hp, numeric_shapes, n_categorical_features)
        
        # Load the saved weights
        model.load_weights(model_path)

    except (ImportError, IOError, KeyError) as e:
        print(f"---")
        print(f"Error loading model: {e}")
        print(f"Please make sure the model file '{model_path}', and the '{hyperparameters_path}' exists.")
        print(f"---")
        return

    print("✓ Model loaded successfully.")
    model.summary()
    
    y_test_dict = {
        "regression_output_1": y_test[:, 0],
        "regression_output_2": y_test[:, 1],
        "classification_output": y_test[:, 2],
    }

    print(f"\nTest data prepared with {min_test_samples} samples.")

    # ============== EVALUATE ON TEST SET ==============
    print("\n" + "="*50)
    print("EVALUATING ON TEST SET")
    print("="*50)
    
    test_results = model.evaluate(X_test, y_test_dict, verbose=1)
    print("\nTest Results:")
    # The first value is the total loss.
    print(f"  Total Loss: {test_results[0]:.4f}")
    # The rest of the values correspond to the metrics defined during model.compile().
    for metric_name, value in zip(model.metrics_names[1:], test_results[1:]):
         print(f"  {metric_name}: {value:.4f}")

    # ============== MAKE PREDICTIONS ==============
    print("\n" + "="*50)
    print("MAKING PREDICTIONS ON TEST SET")
    print("="*50)
    
    predictions = model.predict(X_test)
    
    # The output is a list of 3 numpy arrays, corresponding to the model's 3 outputs
    regression_pred_1 = predictions[0]
    regression_pred_2 = predictions[1]
    classification_pred = predictions[2]
    
    print(f"Shape of regression_output_1 predictions: {regression_pred_1.shape}")
    print(f"Shape of regression_output_2 predictions: {regression_pred_2.shape}")
    print(f"Shape of classification_output predictions: {classification_pred.shape}")

    # ============== SAVE PREDICTIONS ==============
    predictions_path = "test_predictions.npz"
    np.savez_compressed(
        predictions_path,
        regression_output_1=regression_pred_1,
        regression_output_2=regression_pred_2,
        classification_output=classification_pred,
    )
    print(f"\n✓ Predictions saved to: {predictions_path}")


if __name__ == "__main__":
    main()
